"""Run the arms-based merge (mechanist.arms) on sets of existing circuit attempts from one evidence base.

    uv run --frozen python scripts/arms_test.py --evidence RUN --out DIR NAME=RUN[,RUN,...] [NAME=...]

NAME=RUN with one run that holds several attempts uses those attempts; with several runs, each run's circuits are one
attempt. Writes DIR/NAME/{plan.json,circuits.json,readings.txt}. One model call per set; sets run in parallel.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mechanist import agents, arms
from mechanist.llm import LoggedLLM, make_backend
from mechanist.present import load_run
from mechanist.runner import RunConfig


def attempts_of(runs: list[Path]) -> list[dict]:
    if len(runs) == 1:
        c = json.loads((runs[0] / "circuits.json").read_text())
        if c.get("attempts"):
            return [{"circuits": a["circuits"], "ranking": a.get("ranking", "")} for a in c["attempts"]]
    out = []
    for r in runs:
        c = json.loads((r / "circuits.json").read_text())
        out.append({"circuits": c["circuits"], "ranking": c.get("ranking", "")})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--llm-config", type=Path, help="config whose llm accounts to use (default: the evidence run's)")
    ap.add_argument("sets", nargs="+")
    a = ap.parse_args()
    ctx, _ = load_run(a.evidence)
    cfg = RunConfig.from_yaml(a.evidence / "config.yaml")
    design = getattr(cfg, "design", "cohort")
    items = "\n".join(f"{i} [{s}] {t[:300]}" for i, s, t in agents.run_items(ctx, design))
    phen = cfg.disease_phenotype or ""
    llm_cfg = RunConfig.from_yaml(a.llm_config).llm if a.llm_config else cfg.llm

    def one(spec: str):
        name, runs = spec.split("=", 1)
        paths = [Path(x) if x.startswith("/") else a.evidence.parent / x for x in runs.split(",")]
        att = attempts_of(paths)
        d = a.out / name
        d.mkdir(parents=True, exist_ok=True)
        llm = LoggedLLM(make_backend(llm_cfg), d)
        plan = arms.merge(llm, f"arms:{name}", phen, items, att)
        if plan is None:
            return f"{name}: merge failed"
        k = len(att)
        (d / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False))
        (d / "circuits.json").write_text(json.dumps(arms.circuits(plan, k), indent=1, ensure_ascii=False))
        (d / "readings.txt").write_text(arms.text(plan, k))
        return f"{name}: {len(plan['arms'])} arms, {len(plan['readings'])} readings ({k} attempts)"

    with ThreadPoolExecutor(max_workers=4) as ex:
        for msg in ex.map(one, a.sets):
            print(msg, flush=True)


if __name__ == "__main__":
    sys.exit(main())
