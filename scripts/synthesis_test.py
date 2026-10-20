"""Run the role-split circuit synthesis (mechanist.synthesis) on sets of existing circuit attempts.

    uv run --frozen --extra cells python scripts/synthesis_test.py --evidence RUN --out DIR [--llm-config C] \
        NAME=RUN[,RUN,...] [NAME=...]

The link check needs the study's cells (compute node). Writes DIR/NAME/{synthesis.json,readings.txt}. Sets run one
after another (they share the loaded cells).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mechanist import agents, synthesis
from mechanist.llm import LoggedLLM, make_backend
from mechanist.present import load_run
from mechanist.runner import RunConfig, Runner


def attempts_of(runs: list[Path]) -> list[dict]:
    if len(runs) == 1:
        c = json.loads((runs[0] / "circuits.json").read_text())
        if c.get("attempts"):
            return [{"circuits": a["circuits"]} for a in c["attempts"]]
    return [{"circuits": json.loads((r / "circuits.json").read_text())["circuits"]} for r in runs]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--llm-config", type=Path)
    ap.add_argument("sets", nargs="+")
    a = ap.parse_args()
    ctx, _ = load_run(a.evidence)
    cfg = RunConfig.from_yaml(a.evidence / "config.yaml")
    items = "\n".join(f"{i} [{s}] {t[:300]}" for i, s, t in agents.run_items(ctx, getattr(cfg, "design", "cohort")))
    llm_cfg = RunConfig.from_yaml(a.llm_config).llm if a.llm_config else cfg.llm
    a.out.mkdir(parents=True, exist_ok=True)
    r = Runner(cfg, a.out / "_work")
    _ds, fs, _ = r._findings(ctx)
    tb = r.toolbox(fs)
    _ = tb.cells
    for spec in a.sets:
        name, runs = spec.split("=", 1)
        paths = [Path(x) if x.startswith("/") else a.evidence.parent / x for x in runs.split(",")]
        d = a.out / name
        d.mkdir(parents=True, exist_ok=True)
        llm = LoggedLLM(make_backend(llm_cfg), d)
        res = synthesis.run(llm, tb, cfg.disease_phenotype or "", items, attempts_of(paths),
                            log=lambda m, n=name: print(f"{n}: {m}", flush=True))
        (d / "synthesis.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
        (d / "readings.txt").write_text(synthesis.text(res))
        print(f"{name}: done", flush=True)


if __name__ == "__main__":
    main()
