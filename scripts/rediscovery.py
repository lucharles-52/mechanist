"""Rediscovery benchmark: does a run keep a known mechanism among its top three, and never kill it?

    uv run python scripts/rediscovery.py score --runs ../mechanist/runs [--case ID] [--run FOLDER]
    uv run python scripts/rediscovery.py plan --runs ../mechanist/runs --tag 2026-10-31

Two tiers, reported apart (benchmarks/rediscovery/cases.yaml):
- dont_kill: the base run's circuits are kept; the stages after them rerun. Does the run keep the mechanism alive?
- discover: every stage runs from load on the frozen copy (SPEC S7), with no bench note, the source paper excluded from
  the literature and no pooling of earlier runs. Does the run find the mechanism on its own?
A mechanism is a set of circuit edges (source, via, target, as the circuits record them); a circuit carries it when
every edge matches one of its edges. It is killed when a dry-lab regrade lowered a matching edge, or a ruled-out link
or inducer naming its signal was ruled out or set aside. No free-text matching on titles or summaries.
`score` reads a run (and the folders it was rerun from) and, per case, reports where the mechanism ranks and what
killed it. Without --run it scores each case's base run: the baseline before a rerun (for a discover case, not blind).
`plan` writes, per case, the config, a frozen copy of this code (runs/slurm/code_bench_<case>_<tag>) and an sbatch
file that reruns the tier's stages from that copy with scripts/run_stage.py into runs/bench_<case>_<tag>; it submits
nothing. No model calls here.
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
from run_stage import sources

from mechanist import build
from mechanist.preflight import TREE as TREE_DIRS
from mechanist import investigate as inv
from mechanist.runner import STAGES

CASES = ROOT / "benchmarks" / "rediscovery" / "cases.yaml"
TIERS = ("dont_kill", "discover")
EDGE_FIELDS = ("source", "via", "target", "any")  # any: the whole edge (source, via and target)
# what each tier reruns: dont_kill keeps the circuits; discover runs everything from load (run_line)
RERUN = {"dont_kill": ["drylab", "experiment", "ruled_out"],
         "discover": [s for s in STAGES["staged"][STAGES["staged"].index("findings") + 1:] if s != "report"]}


def check_case(c: dict) -> list[str]:
    """What is wrong with a case as written (empty when it is sound)."""
    bad = []
    if c.get("tier") not in TIERS:
        bad.append(f"tier must be one of {TIERS}")
    edges = (c.get("mechanism") or {}).get("edges") or []
    if not edges:
        bad.append("mechanism.edges is empty")
    for i, e in enumerate(edges, 1):
        if not isinstance(e, dict) or not e or set(e) - set(EDGE_FIELDS):
            bad.append(f"edge {i} must use only {EDGE_FIELDS}")
        elif not any(e.get(k) for k in ("via", "any")):
            bad.append(f"edge {i} names no signal (via or any)")
    if c.get("tier") == "discover":
        if (c.get("lab_results") or "").strip():
            bad.append("a discover case has no bench note")
        if not c.get("literature_exclude") and not c.get("unpublished"):
            bad.append("a discover case excludes its source paper (literature_exclude) or says it is unpublished")
    return bad


def load_cases(only: str | None = None) -> list[dict]:
    cases = yaml.safe_load(CASES.read_text())["cases"]
    for c in cases:
        bad = check_case(c)
        if bad:
            raise SystemExit(f"case {c.get('id')}: " + "; ".join(bad))
    return [c for c in cases if only in (None, c["id"])]


def load_run(run: Path) -> dict:
    """Every stage output of a run, each from the newest folder in its rerun chain that has it; circuits regraded."""
    ctx: dict = {}
    for d in sources(run):
        for p in sorted(d.glob("*.json")):
            if p.stem not in ctx and p.stem not in ("state", "code", "version", "config"):
                try:
                    ctx[p.stem] = json.loads(p.read_text())
                except ValueError:
                    continue
    return inv.apply_regrade(ctx)


def _pat(pats: list[str]):
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(pats) + r")(?![A-Za-z0-9])", re.IGNORECASE)


def _fields(e: dict) -> dict:
    f = {k: str(e.get(k) or "") for k in ("source", "via", "target")}
    return {**f, "any": " ".join(f.values())}


def edge_matches(spec: dict, e: dict) -> bool:
    """Every field the spec names matches the edge's field (any of its patterns)."""
    f = _fields(e)
    return all(_pat(v).search(f[k]) for k, v in spec.items() if v)


def carries(c: dict, specs: list[dict]) -> bool:
    edges = [e for e in c.get("edges") or [] if isinstance(e, dict)]
    return all(any(edge_matches(sp, e) for e in edges) for sp in specs)


_INDUCER = re.compile(r"^(?P<via>.+?)(?: from (?P<source>.+?))?(?: \(via (?P<rec>.+?)\))? as the signal behind:")


def entry_edge(e: dict) -> dict | None:
    """A ruled-out link or inducer as an edge (source, via, target); other kinds name no edge."""
    claim = str(e.get("claim") or "")
    if e.get("kind") == "link":
        parts = [x.strip() for x in claim.split("→")]
        return {"source": parts[0], "via": " → ".join(parts[1:-1]), "target": parts[-1]} if len(parts) >= 3 else None
    if e.get("kind") == "inducer":
        m = _INDUCER.match(claim)
        if m:
            return {"source": m["source"] or "", "via": m["via"] + (f" → {m['rec']}" if m["rec"] else ""), "target": ""}
    return None


def entry_kills(spec: dict, edge: dict) -> bool:
    """A ruled-out edge kills a spec when its signal matches the spec's via, and its source matches where both name
    one. The spec's target and any are not required: an inducer is often rejected without naming its target."""
    if not spec.get("via") or not _pat(spec["via"]).search(edge["via"]):
        return False
    return not (spec.get("source") and edge["source"]) or bool(_pat(spec["source"]).search(edge["source"]))


ORDER = {"refuted": -1, "speculative": 0, "analogy": 1, "likely": 2, "observed": 3, "bench": 4}


def score(ctx: dict, case: dict, blind: bool | None = None) -> dict:
    """Where the known mechanism ranks among the circuits, and what in the run killed it."""
    specs = case["mechanism"]["edges"]
    cc = ctx.get("circuits") or {}
    circs = sorted((c for c in cc.get("circuits") or [] if isinstance(c, dict)), key=lambda c: int(c.get("rank") or 99))
    rank = next((int(c.get("rank") or 0) for c in circs if carries(c, specs)), None)
    kills = []
    for e in (ctx.get("ruled_out") or {}).get("entries") or []:
        edge = entry_edge(e)
        if edge is None or not any(entry_kills(sp, edge) for sp in specs):
            continue
        p = e.get("p")  # runs from before 2026-10-31 recorded a probability; below 0.3 was a rejection
        if e.get("verdict") == "ruled_out" or e.get("standing") == "set_aside" or (p is not None and p < 0.3):
            kills.append({"where": "ruled out", "id": e.get("id"), "claim": str(e.get("claim"))[:160],
                          "verdict": e.get("verdict"), "standing": e.get("standing"), "p": p,
                          "test_kind": e.get("test_kind", "(not recorded)")})
    before = {int(c.get("rank") or 0): c for c in cc.get("circuits_before_drylab") or circs if isinstance(c, dict)}
    for ch in (ctx.get("drylab") or {}).get("changes") or []:
        edges = (before.get(int(ch.get("circuit") or 0)) or {}).get("edges") or []
        i = int(ch.get("edge") or 0)
        if not 1 <= i <= len(edges) or ORDER.get(ch.get("to"), 0) >= ORDER.get(ch.get("from"), 0):
            continue
        if any(edge_matches(sp, edges[i - 1]) for sp in specs):
            kills.append({"where": "dry-lab regrade", "circuit": ch.get("circuit"), "edge": i,
                          "step": ch.get("step"), "from": ch.get("from"), "to": ch.get("to"),
                          "tests": ch.get("tests"), "note": str(ch.get("note") or "")[:200]})
    top3 = rank is not None and rank <= 3
    return {"case": case["id"], "tier": case["tier"], "top3": top3, "circuit_rank": rank, "killed": bool(kills),
            "kills": kills, "blind": blind, "pass": top3 and not kills}


def blind_run(run: Path, case: dict) -> bool:
    """A discover rerun is blind when it made its own circuits, with no bench note, the case's papers excluded and no
    pooling of earlier runs."""
    cfg_p = run / "config.yaml"
    cfg = yaml.safe_load(cfg_p.read_text()) if cfg_p.exists() else {}
    excluded = {str(x) for x in cfg.get("literature_exclude") or []}
    return ((run / "circuits.json").exists() and not str(cfg.get("lab_results") or "").strip()
            and not cfg.get("pool_runs") and {str(x) for x in case.get("literature_exclude") or []} <= excluded)


def with_build(s: dict, run: Path) -> dict:
    """SPEC S7: a score counts only for one clean build. A run whose chain names more than one code tree, none, or
    uncommitted edits fails, whatever its circuits say, and the score says why."""
    why = build.problem(run)
    return {**s, "build": why, "pass": s["pass"] and not why, "trees": sorted(build.trees(run))}


def cmd_score(a) -> int:
    runs = Path(a.runs).resolve()
    out = []
    for case in load_cases(a.case):
        run = runs / (a.run or case["base"])
        if not run.exists():
            print(f"{case['id']}: no run at {run}")
            continue
        blind = (blind_run(run, case) if a.run else False) if case["tier"] == "discover" else None
        out.append({**with_build(score(load_run(run), case, blind), run), "run": run.name})
    for tier in TIERS:
        rows = [s for s in out if s["tier"] == tier]
        if not rows:
            continue
        print(f"== {tier}: {sum(s['pass'] for s in rows)} of {len(rows)} pass")
        for s in rows:
            note = "" if s["blind"] is None else "  (blind)" if s["blind"] else "  (NOT blind)"
            print(f"{'PASS' if s['pass'] else 'FAIL'}  {s['case']}  ({s['run']})  circuit rank {s['circuit_rank']}, "
                  f"{len(s['kills'])} kill(s){note}")
            if s["build"]:
                print(f"      not one clean build: {s['build']}")
            for k in s["kills"]:
                print("      killed in " + json.dumps(k, ensure_ascii=False))
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out and all(s["pass"] for s in out) else 1


SBATCH = """#!/bin/bash
#SBATCH -J bench-{case}
#SBATCH -p genoa-lrg-mem
#SBATCH -c 16
#SBATCH -t 1-00:00:00
#SBATCH -o {logs}/bench_{case}_%j.out
set -euo pipefail
export UV_CACHE_DIR={code}/../Projects/.cl_analysis/llm/runtime/cache/uv
UV={code}/../Projects/.cl_analysis/llm/bin/uv
# a frozen copy of the code, taken once: edits made while the job runs cannot change its path (the circuit modules are
# imported hours in), and the knowledge tables are copied in (-L), not linked (as run_mechanist_study_frozen.sh does)
SNAP={snap}
if [ ! -f "$SNAP/.frozen" ]; then
  mkdir -p "$SNAP" && rsync -aL --exclude runs --exclude .venv --exclude __pycache__ --exclude kb/lit_cache --exclude .git \\
    {code}/ "$SNAP/"
  ( cd {code} && echo "$(git rev-parse --short HEAD) $([ -n "$(git status --porcelain -- src scripts)" ] && echo dirty)" ) \\
    > "$SNAP/.commit"
  date > "$SNAP/.frozen"
fi
cd "$SNAP"
# the run streams to the portal while it goes (docs/LIVE.md): the relay starts beside it and ends, after a last pass,
# when the run has ended; it never touches the run. Watch only: a message from the portal makes a discover run not blind
"$UV" run --frozen --extra cells {run_line} &
RUN=$!
python3 scripts/live.py relay {out} --every 30 --watch $RUN > {logs}/relay.log 2>&1 &
STATUS=0
wait $RUN || STATUS=$?
wait
"$UV" run --frozen python scripts/rediscovery.py score --runs {runs} --case {case} \\
  --run {out_name} --json {out}/rediscovery.json || true
exit $STATUS
"""


def run_line(case: dict, base, out, cfg) -> str:
    """What the job runs. SPEC S7: a discover case runs every stage from load on the frozen copy (reusing a published
    run's findings would mix code trees); a dont_kill case reruns its stages on a base run built by the same copy."""
    if case["tier"] == "discover":
        out = Path(out)
        return f"mechanist run --config {cfg} --run-root {out.parent} --run-id {out.name}"
    return f"python scripts/run_stage.py --from {base} --stage {','.join(RERUN[case['tier']])} --out {out} --config {cfg}"


def snapshot(snap: Path) -> None:
    """Freeze this code for a job, once, when the job is planned: the job runs what was planned, whatever is edited
    before it starts or while it runs. The knowledge tables are copied, not linked."""
    if (snap / ".frozen").exists():
        return
    import subprocess
    snap.mkdir(parents=True, exist_ok=True)
    subprocess.run(["rsync", "-aL", "--exclude", "runs", "--exclude", ".venv", "--exclude", "__pycache__",
                    "--exclude", "kb/lit_cache", "--exclude", ".git", f"{ROOT}/", f"{snap}/"], check=True)

    def git(*x):
        return subprocess.run(["git", "-C", str(ROOT), *x], capture_output=True, text=True, check=False).stdout.strip()
    (snap / ".commit").write_text(f"{git('rev-parse', '--short', 'HEAD')} "
                                  f"{'dirty' if git('status', '--porcelain', '--', 'src', 'scripts') else ''}".strip())
    from mechanist.preflight import tree_identity  # the copy's own identity: names uncommitted edits as well
    (snap / ".code_identity.json").write_text(json.dumps(tree_identity(snap), indent=1))
    (snap / ".frozen").write_text(__import__("datetime").datetime.now().isoformat(timespec="seconds"))


def cmd_plan(a) -> int:
    runs = Path(a.runs).resolve()
    import subprocess
    if subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", *TREE_DIRS], capture_output=True,
                      text=True, check=False).stdout.strip():
        raise SystemExit("uncommitted edits in the code: commit them first (SPEC S7: a benchmark names one clean tree)")
    for case in load_cases(a.case):
        base = runs / case["base"]
        cfg = yaml.safe_load((base / "config.yaml").read_text())
        cfg["lab_results"] = case.get("lab_results") or ""
        if case["tier"] == "discover":  # blind: no bench note, the source paper excluded, no earlier runs pooled
            cfg["literature_exclude"] = sorted({str(x) for x in (cfg.get("literature_exclude") or [])
                                                + (case.get("literature_exclude") or [])})
            cfg["pool_runs"] = False
        work = runs / "_bench" / f"{case['id']}_{a.tag}"
        work.mkdir(parents=True, exist_ok=True)
        (work / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
        out_name = f"bench_{case['id']}_{a.tag}"
        snapshot(runs / "slurm" / f"code_{out_name}")
        (work / "run.sbatch").write_text(SBATCH.format(
            case=case["id"], logs=work, code=ROOT, run_line=run_line(case, base, runs / out_name, work / "config.yaml"),
            out=runs / out_name,
            out_name=out_name, cfg=work / "config.yaml", runs=runs, snap=runs / "slurm" / f"code_{out_name}"))
        print(f"{case['id']}: sbatch {work / 'run.sbatch'}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--runs", default=str(ROOT / "runs"))
    s.add_argument("--case")
    s.add_argument("--run", help="a run folder name under --runs (default: each case's base run)")
    s.add_argument("--json", help="write the scores here")
    p = sub.add_parser("plan")
    p.add_argument("--runs", default=str(ROOT / "runs"))
    p.add_argument("--case")
    p.add_argument("--tag", required=True)
    a = ap.parse_args()
    raise SystemExit(cmd_score(a) if a.cmd == "score" else cmd_plan(a))


if __name__ == "__main__":
    main()
