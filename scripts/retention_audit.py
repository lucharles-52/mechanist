"""Retention audit (docs/REBUILD.md, M0 D2): where does an idea a human reached appear in a run, and does it survive?

    uv run python scripts/retention_audit.py --runs ../mechanist/runs [--case ID] [--run FOLDER] [--json out.json]

For each case (benchmarks/retention/cases.yaml) and each run of its study that has circuits, the records are read in
the order the run made them (investigation, evidence ledger, circuit attempts, curated arms, builder readings, final
circuits, dry lab, experiments, ruled out, the answer), and each stage reports how many records name the idea. The
verdict per run rests on structured records only (edges, links, arm steps, candidate inducers), because free text
cannot be read for direction ("B cells signal to macrophages through CCL4" names the same genes as the reverse); text
mentions are counted apart. The verdict is one of:
- never: no structured record carries it;
- dropped: it appears before the final circuits but no final circuit carries it as an edge;
- kept: a final circuit carries it as an edge and names it in its title (its rank, and whether it is the circuit's
  first step, are given);
- secondary: a final circuit carries it and mentions it only in its summary or driver (a mention can be a dismissal:
  "LIGHT demoted to a near-null co-input");
- buried: a final circuit carries it only inside an edge, never naming it (p033's LIGHT ended inside a macrophage
  IL-1α edge);
and, separately, whether an experiment develops it. No model calls; it reads saved records only.

A case conference (mechanist/conference.py) is scored from its own records with --conference FOLDER: an explanation
carries the idea when its structured parts (sender, signal, receptor, responding cells, and its starter) name the
signal, and the sender and receiver where the case names them. Verdict: never; lowered (carried, then lowered with a
control); or ranked k of n at the end (first when k = 1). Developed: a planned experiment makes a prediction for an
explanation that carries it. Written before the first conference on p061 and p043 was read (31 October).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from rediscovery import load_run
from run_stage import sources

CASES = ROOT / "benchmarks" / "retention" / "cases.yaml"
STAGES = ("investigation", "ledger", "attempts", "arms", "readings", "final", "drylab", "experiments", "ruled_out",
          "answer")


def _pat(pats):
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(pats) + r")(?![A-Za-z0-9])", re.IGNORECASE) if pats else None


class Case:
    def __init__(self, c: dict):
        self.id, self.study, self.insight = c["id"], c["study"], c.get("insight", "")
        self.signal, self.sender = _pat(c["signal"]), _pat(c.get("sender") or [])
        self.target, self.product = _pat(c.get("target") or []), _pat(c.get("product") or [])

    def edge(self, sender, signal, target) -> bool:
        """A structured cell-to-cell record: the signal, and the sender and receiver where the case names them."""
        txt = lambda x: " ".join(map(str, x)) if isinstance(x, (list, tuple)) else str(x or "")
        return (bool(self.signal.search(txt(signal)))
                and (self.sender is None or bool(self.sender.search(txt(sender))))
                and (self.target is None or bool(self.target.search(txt(target)))))

    def text(self, s) -> bool:
        """Free text: one sentence names the signal and the receiver or a product."""
        for sent in re.split(r"(?<=[.;!?])\s+", str(s or "")):
            if self.signal.search(sent) and ((self.target and self.target.search(sent))
                                             or (self.product and self.product.search(sent))):
                return True
        return False


def records(ctx: dict):
    """(stage, where, kind, payload) for every record the audit reads, in the order the run made them."""
    for name in ("investigate", "chase", "drylab"):
        for q in (ctx.get(name) or {}).get("questions") or []:
            stage = "drylab" if name == "drylab" else "investigation"
            for c in q.get("candidates") or []:
                yield stage, f"{name} {q.get('id')} candidate", "edge", (c.get("sender"), [c.get("ligand"), c.get("receptor")],
                                                                        q.get("text"), c.get("verdict"))
            yield stage, f"{name} {q.get('id')} answer", "text", q.get("answer")
    for q in (ctx.get("revise") or {}).get("final_questions") or []:
        yield "investigation", f"revise {q.get('id')} answer", "text", q.get("answer")
    syn = ((ctx.get("revise") or {}).get("synthesis") or (ctx.get("synthesize") or {}).get("synthesis") or {})
    for lk in syn.get("links") or []:
        yield "ledger", "ledger link", "edge", (lk.get("source"), lk.get("mediator"), lk.get("target"), None)
    for alt in syn.get("alternatives") or []:
        for lk in alt.get("links") or []:
            yield "ledger", f"ledger alternative {alt.get('rank')}", "edge", (lk.get("source"), lk.get("mediator"), lk.get("target"), None)
        yield "ledger", f"ledger alternative {alt.get('rank')}", "text", f"{alt.get('title', '')}. {alt.get('summary', '')}"
    for bg in syn.get("best_guesses") or []:
        for c in bg.get("candidates") or []:
            yield "ledger", f"best guess: {str(bg.get('step'))[:40]}", "text", c.get("explanation")
    circ = ctx.get("circuits") or {}
    for at in circ.get("attempts") or []:
        for c in at.get("circuits") or []:
            for e in c.get("edges") or []:
                yield "attempts", f"attempt {at.get('attempt')} circuit {c.get('rank')}", "edge", (e.get("source"), e.get("via"), e.get("target"), None)
            yield "attempts", f"attempt {at.get('attempt')} circuit {c.get('rank')}", "text", f"{c.get('title', '')}. {c.get('summary', '')}"
    synth = circ.get("synthesis") or {}
    for arm in synth.get("arms") or []:
        for st in arm.get("steps") or []:
            yield "arms", f"arm {arm.get('id')}", "edge", (st.get("source"), st.get("via"), st.get("target"), None)
    for rd in synth.get("readings") or []:
        for ln in rd.get("links") or []:
            yield "readings", f"reading {rd.get('rank')}", "edge", (ln.get("sender"), ln.get("signal"), ln.get("receiver"), None)
    for c in circ.get("circuits") or []:
        for i, e in enumerate(c.get("edges") or [], 1):
            yield "final", f"circuit {c.get('rank')} step {i}", "edge", (e.get("source"), e.get("via"), e.get("target"), None)
    for a in (ctx.get("drylab") or {}).get("readout") or []:
        yield "drylab", f"dry-lab {a.get('test')}", "text", f"{a.get('question', '')}. {a.get('finding', '')}"
    for e in (ctx.get("experiment") or {}).get("experiments") or []:
        yield "experiments", f"experiment: {str(e.get('title'))[:50]}", "text", " ".join(
            str(e.get(k) or "") for k in ("title", "model", "perturbation", "readout", "refutes_if"))
    ro = ctx.get("ruled_out") or {}
    for e in ro.get("entries") or []:
        yield "ruled_out", f"ruled out {e.get('id')} ({e.get('verdict')})", "text", e.get("claim")
    for a in ro.get("answers") or []:
        yield "answer", "answer", "text", " ".join([a.get("answer") or ""] + [r.get("answer") or "" for r in a.get("runners_up") or []])


def audit(ctx: dict, case: Case) -> dict:
    hits: dict[str, list[str]] = {s: [] for s in STAGES}
    text: dict[str, list[str]] = {s: [] for s in STAGES}
    for stage, where, kind, payload in records(ctx):
        if kind == "edge":
            sender, signal, target, verdict = payload
            if case.edge(sender, signal, target):
                hits[stage].append(f"{where}: {verdict}" if verdict else where)
        elif case.text(payload):
            text[stage].append(where)
    final = [w for w in hits["final"]]
    circs = {int(c.get("rank") or 0): c for c in (ctx.get("circuits") or {}).get("circuits") or []}
    ranks = sorted({int(re.search(r"circuit (\d+)", w).group(1)) for w in final})

    def says(r, keys):
        return bool(case.signal.search(" ".join(json.dumps(circs.get(r, {}).get(k) or "") for k in keys)))
    named = [r for r in ranks if says(r, ("title",))]
    mentioned = [r for r in ranks if says(r, ("summary", "driver"))]
    rank = (named or mentioned or ranks or [None])[0]
    first = any(w == f"circuit {rank} step 1" for w in final) if rank else False
    before = [s for s in STAGES[:STAGES.index("final")] if hits[s]]
    developed = bool(text["experiments"])
    verdict = ("kept" if named else "secondary" if mentioned else "buried" if final else "dropped" if before
               else "never")
    statuses = sorted({str(e.get("status")) for r in ranks for e in circs.get(r, {}).get("edges") or []
                       if case.edge(e.get("source"), e.get("via"), e.get("target"))})
    return {"case": case.id, "verdict": verdict, "final_rank": rank, "first_step": first, "final_status": statuses,
            "developed": developed, "first_seen": before[0] if before else None,
            "counts": {s: len(v) for s, v in hits.items()}, "text_mentions": {s: len(v) for s, v in text.items() if v},
            "examples": {s: v[:4] for s, v in hits.items() if v}}


def audit_conference(run: Path, case: Case) -> dict:
    """The idea in a case conference's final comparison (conference_state.json, conference.jsonl)."""
    st = json.loads((run / "conference_state.json").read_text())
    turns = [json.loads(x) for x in (run / "conference.jsonl").read_text().splitlines() if x.strip()]
    rank = {e: k for k, e in enumerate(st.get("ranking") or [], 1)}
    carriers = []
    for e in st.get("explanations") or []:
        s = e.get("starter") or {}
        sender = f"{e.get('sender', '')} {s.get('from', '')}"
        signal = f"{e.get('signal', '')} {s.get('signal', '')}"
        target = f"{e.get('receptor', '')} {e.get('responder', '')} {s.get('receptor', '')}"
        if case.edge(sender, signal, target):
            carriers.append(e)
    by = {e["id"]: e for e in carriers}
    standing = [e for e in carriers if not e.get("lowered")]
    best = min(standing, key=lambda e: rank.get(e["id"], 999), default=None)
    developed = [x["id"] for x in (st.get("plan") or {}).get("experiments") or []
                 if any(k in by for k in x.get("predictions") or {})]
    mentions = sum(1 for t in turns if t.get("kind") == "message" and case.text(t.get("text")))
    verdict = ("never" if not carriers else "lowered" if not standing else
               f"ranked {rank.get(best['id'], '?')} of {len(rank)}" + (" (first)" if rank.get(best["id"]) == 1 else ""))
    return {"run": run.name, "verdict": verdict, "carriers": [f"{e['id']} by {e['by']} ({e['turn']})" for e in carriers],
            "developed": developed, "mentions": mentions, "explanations": len(rank), "finished": bool(st.get("finished"))}


def runs_of(runs: Path, study: str) -> list[Path]:
    """Every run of the study whose chain (the folder and the runs it was rerun from) has circuits."""
    return sorted(d for d in runs.glob(f"{study}_*") if d.is_dir() and any((x / "circuits.json").exists()
                                                                            for x in sources(d)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", default=str(ROOT / "runs"))
    ap.add_argument("--case")
    ap.add_argument("--run", help="one run folder name; default: every run of the case's study that has circuits")
    ap.add_argument("--json")
    ap.add_argument("--conference", nargs="+", help="case-conference run folders to score instead of pipeline runs")
    a = ap.parse_args()
    runs = Path(a.runs).resolve()
    if a.conference:
        for c in yaml.safe_load(CASES.read_text())["cases"]:
            if a.case and c["id"] != a.case:
                continue
            case = Case(c)
            print(f"\n== {case.id}: {case.insight}\nrun | verdict | carried by | experiments for it | messages naming it")
            for name in a.conference:
                r = audit_conference(runs / name, case)
                print(f"{r['run']} | {r['verdict']}{'' if r['finished'] else ' (not finished)'} | "
                      f"{', '.join(r['carriers']) or '-'} | {', '.join(r['developed']) or '-'} | {r['mentions']}")
        return
    out = []
    for c in yaml.safe_load(CASES.read_text())["cases"]:
        if a.case and c["id"] != a.case:
            continue
        case = Case(c)
        print(f"\n== {case.id}: {case.insight}")
        print("run | verdict | final rank (first step) [edge status] | experiment | first seen | "
              + " ".join(s[:5] for s in STAGES))
        for run in ([runs / a.run] if a.run else runs_of(runs, case.study)):
            r = {**audit(load_run(run), case), "run": run.name}
            out.append(r)
            fr = (f"{r['final_rank']}{' (first)' if r['first_step'] else ''} [{'/'.join(r['final_status'])}]"
                  if r["final_rank"] else "-")
            print(f"{run.name} | {r['verdict']} | {fr} | {'yes' if r['developed'] else 'no'} | {r['first_seen'] or '-'} | "
                  + " ".join(f"{r['counts'][s]:>5}" for s in STAGES))
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
