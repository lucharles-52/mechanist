"""Read a finished ruled-out stage again: the read-out, the decision before the answer (docs/SPEC.md, section A) and
the answer to the submitter's question, from the stress tests the stage already ran. The decision's role threads and
the answer's own in-data checks query the cell data, so run it on a compute node (a login node kills it). With
--no-decide and no cells it is two model calls: the read-out and the answer, its checks reported as not run.

    uv run python scripts/ruled_out_readout.py --from runs/<run with ruled_out.json> --out runs/<new>

The new folder records its source like a partial rerun (scripts/run_stage.py), so pages and reports built from it
follow the earlier stages back through the source run. It must hold no stage file of its own. The decision and the
answer are given the results the stage had when its stress tests ended, not those the source's own decision and answer
added afterwards. The report's first lines and the script's last line say what was redone as it happened (SPEC B8):
the read-out unless it was kept, the decision only when one was made (otherwise why none was: --no-decide, the source
run's config, or the stage's own reason) with how many results its roles added, the answer always. The last line calls
an order decided only when the decision settled first place. A replay follows the source run's config, so a source
with `decide: false` is replayed without the decision. The job fails when the submitter's question is left without an
answer.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mechanist import decide, report
from mechanist.present import load_run
from mechanist.records import Question
from mechanist.runner import RunConfig, Runner

THREAD_CHECKS = ("Numbers not found",)  # objections from the stress-test threads themselves, kept as they were


def refusal(src: Path, out: Path) -> str:
    """Why --out cannot be written to ("" when it can). A replay reads every other stage through its source, so a
    stage file already in the folder would be read in place of the source's, and a run would get a second ruled-out
    stage. A replay that died part-way left none (it writes its one stage file last) and can use its folder again."""
    if out == src:
        return "--out must be a new folder, not the source run"
    held = sorted(p.name for p in out.glob("*.json")) if out.is_dir() else []
    if held:
        return (f"--out already holds stage files ({', '.join(held[:4])}{', ...' if len(held) > 4 else ''}): "
                f"give a new folder, a replay never writes into a run")
    return ""


def thread_results(ro: dict, entries=()) -> list[dict]:
    """The stage's results as they stood when its stress tests ended: those of its threads and any a kept entry
    cites. The source's own decision and answer added theirs after that (role threads, the answer's checks); a
    stage that decides now does not have them yet, so a replay does not hand them to its roles either."""
    ids = {i for q in ro.get("questions") or [] for i in q.get("result_ids") or []}
    ids |= {i for e in entries for t in e.get("tests") or [] for i in t.get("ids") or []}
    return [x for x in ro.get("results") or [] if x.get("id") in ids]


def no_decision_why(no_decide: bool, cfg_decide: bool, objections: list[str]) -> str:
    """B8. Why a replay made no decision, in words: switched off on the command line, switched off in the source
    run's config (which a replay follows), or the reason the stage itself gave."""
    if no_decide:
        return "switched off with --no-decide"
    if not cfg_decide:
        return "switched off in the source run's config: decide is false"
    why = next((o.split(": ", 1)[1].rstrip(".") for o in objections if o.startswith("No decision was made: ")), "")
    return why or "no reason was given"


def roles_added(decision: dict, results) -> str:
    """B8. What the decision's roles added, as it happened: how many of the replay's new results came from the
    decision's own threads (the others are the answer's checks). A decision whose roles added none is not said to
    have run new tests."""
    ids = {i for q in decision.get("questions") or [] for i in q.get("result_ids") or []}
    n = sum(1 for r in results if r.id in ids)
    return f"its roles added {n or 'no'} new result{'' if n < 2 else 's'}"


def decided(decision: dict, why_none: str) -> str:
    """The decision in the script's last line: the order, in words why a decision has none, or why none was made. An
    order whose first place the decision left open (A7, `decide.first_unsettled`) is not called decided."""
    if decision.get("order"):
        said = "order with first place left open: " if decide.first_unsettled(decision) else "decided order: "
        return said + ", ".join(decide.names(decision).get(k, k) for k in decision["order"])
    if decision:
        words = decide.no_order_words(decision).rstrip(".")
        return words[0].lower() + words[1:]
    return f"no decision ({why_none})"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", type=Path, required=True, help="a run folder with ruled_out.json")
    ap.add_argument("--out", type=Path, required=True, help="the new run folder")
    ap.add_argument("--answer-only", action="store_true",
                    help="keep the source's read-out when every entry already has a standing; redo only the decision and the answer")
    ap.add_argument("--no-decide", action="store_true", help="skip the decision before the answer (SPEC A)")
    a = ap.parse_args()
    src, out = a.src.resolve(), a.out.resolve()
    if refusal(src, out):
        raise SystemExit(refusal(src, out))
    cfg = RunConfig.from_yaml(src / "config.yaml")
    ctx, _res = load_run(src)
    ro = ctx.get("ruled_out")
    if not ro or not ro.get("items"):
        raise SystemExit(f"{src} has no ruled-out stage to read")
    r = Runner(cfg, out)
    r.event(stage="ruled_out", action="inputs", source=str(src), loaded=[k for k in ctx if k != "ruled_out"])
    circs, _ms = r._agenda(ctx)
    qs = [Question.model_validate(q) for q in ro.get("questions") or []]
    kept = bool(a.answer_only and ro.get("entries") and all("standing" in e for e in ro["entries"]))
    had = thread_results(ro, ro["entries"] if kept else ())
    every = {x.id: x for x in r._prior_results({**ctx, "ruled_out": {**ro, "results": had}})}
    if kept:
        entries, robjs = ro["entries"], []  # the read-out already carries a call per entry: keep it
    else:
        entries, robjs = r.readout_ruled_out(circs, ro["items"], qs, every)
    done = r.decide_and_answer(ctx, circs, entries, every, qs, decide_on=not a.no_decide)  # exactly as the stage does
    entries, decision, answers, whats_new = (done[k] for k in ("entries", "decision", "answers", "whats_new"))
    new = {**ro, "entries": entries, "decision": decision, "answers": answers, "whats_new": whats_new,
           "results": had + [c.model_dump() for c in done["results"]],
           "objections": ([o for o in ro.get("objections") or [] if o.startswith(THREAD_CHECKS)] + robjs
                          + done["objections"])}
    (out / "ruled_out.json").write_text(json.dumps(new, indent=1, default=str))
    ctx["ruled_out"] = new
    md, _ = report.build(cfg, ctx, out)
    head, _, rest = md.partition("\n\n")
    # B8: what was redone is said as it happened, so a decision that was not made is not said to have been redone
    why_none = "" if decision else no_decision_why(a.no_decide, cfg.decide, done["objections"])
    redone = ([] if kept else ["the read-out"]) + ([
        f"the decision before the answer ({roles_added(decision, done['results'])})"] if decision else []) + [
        "the answer and its own checks"]
    (out / "report.md").write_text(
        f"{head}\n\n> **A replay of the ruled-out stage.** Redone on the stress tests of `{src.name}`: "
        f"{', '.join(redone)}." + (f" No decision before the answer was made ({why_none})." if not decision else "")
        + f" Every earlier stage is that run's, unchanged.\n\n{rest}")
    print(f"wrote {out / 'ruled_out.json'}: {len(entries)} entries, {len(answers)} answers, "
          f"{len(whats_new)} new findings, {len(new['objections'])} objections; {decided(decision, why_none)}")
    if r._question_text(ctx) and not answers:  # said to the job as well as on the page: a run with no answer failed
        raise SystemExit(f"{out}: the submitter's question was not answered (the objections in ruled_out.json say why)")


if __name__ == "__main__":
    main()
