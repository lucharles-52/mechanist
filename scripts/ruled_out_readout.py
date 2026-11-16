"""Read a finished ruled-out stage again: the read-out, the decision before the answer (docs/SPEC.md, section A) and
the answer to the submitter's question, from the stress tests the stage already ran. The decision's role threads and
the answer's own in-data checks query the cell data, so run it on a compute node (a login node kills it). With
--no-decide and no cells it is two model calls: the read-out and the answer, its checks reported as not run.

    uv run python scripts/ruled_out_readout.py --from runs/<run with ruled_out.json> --out runs/<new>

The new folder records its source like a partial rerun (scripts/run_stage.py), so pages and reports built from it
follow the earlier stages back through the source run.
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", type=Path, required=True, help="a run folder with ruled_out.json")
    ap.add_argument("--out", type=Path, required=True, help="the new run folder")
    ap.add_argument("--answer-only", action="store_true",
                    help="keep the source's read-out when every entry already has a standing; redo only the decision and the answer")
    ap.add_argument("--no-decide", action="store_true", help="skip the decision before the answer (SPEC A)")
    a = ap.parse_args()
    src, out = a.src.resolve(), a.out.resolve()
    if out == src:
        raise SystemExit("--out must be a new folder, not the source run")
    cfg = RunConfig.from_yaml(src / "config.yaml")
    ctx, _res = load_run(src)
    ro = ctx.get("ruled_out")
    if not ro or not ro.get("items"):
        raise SystemExit(f"{src} has no ruled-out stage to read")
    r = Runner(cfg, out)
    r.event(stage="ruled_out", action="inputs", source=str(src), loaded=[k for k in ctx if k != "ruled_out"])
    circs, _ms = r._agenda(ctx)
    every = {x.id: x for x in r._prior_results(ctx)}
    qs = [Question.model_validate(q) for q in ro.get("questions") or []]
    if a.answer_only and ro.get("entries") and all("standing" in e for e in ro["entries"]):
        entries, robjs = ro["entries"], []  # the read-out already carries a call per entry: keep it
    else:
        entries, robjs = r.readout_ruled_out(circs, ro["items"], qs, every)
    decision, dres, dobjs = ({}, [], []) if a.no_decide else r._decide(ctx, circs, entries, every, qs)
    entries = decide.place_entries(entries, decision)  # as the stage does: A8, and Q8 for the objections
    dobjs = [decide.in_words(o, decide.names(decision)) for o in dobjs]
    every.update({x.id: x for x in dres})
    answers, whats_new, aobjs, checked = r._answer_question(ctx, circs, entries, every, decision)
    new = {**ro, "entries": entries, "decision": decision, "answers": answers, "whats_new": whats_new,
           "results": list(ro.get("results") or []) + [c.model_dump() for c in dres + checked],
           "objections": [o for o in ro.get("objections") or [] if o.startswith(THREAD_CHECKS)] + robjs + dobjs + aobjs}
    (out / "ruled_out.json").write_text(json.dumps(new, indent=1, default=str))
    ctx["ruled_out"] = new
    md, _ = report.build(cfg, ctx, out)
    head, _, rest = md.partition("\n\n")
    (out / "report.md").write_text(f"{head}\n\n> **Read-out only.** The ruled-out stage's read-out and answer were "
                                   f"redone on the stress tests of `{src.name}`; nothing else was rerun.\n\n{rest}")
    print(f"wrote {out / 'ruled_out.json'}: {len(entries)} entries, {len(answers)} answers, "
          f"{len(whats_new)} new findings, {len(new['objections'])} objections; decided order: "
          f"{', '.join(decide.names(decision).get(k, k) for k in decision.get('order') or []) or 'no decision'}")


if __name__ == "__main__":
    main()
