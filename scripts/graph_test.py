"""Variant D of the circuits grid: circuits chosen from the evidence graph (mechanist.graph) on a finished run's
saved evidence. Writes OUT/{circuits.json,readings.txt}; the source run is never written.

    uv run --frozen --extra cells python scripts/graph_test.py --evidence RUN --out OUT [--n 5]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from mechanist import agents, graph
from mechanist.llm import LoggedLLM, make_backend
from mechanist.present import load_run
from mechanist.runner import RunConfig, Runner


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path, help="config for the phenotype and seats (default: the run's own)")
    ap.add_argument("--n", type=int, default=5)
    a = ap.parse_args()
    ctx, _ = load_run(a.evidence)
    cfg = RunConfig.from_yaml(a.config or a.evidence / "config.yaml")
    items = "\n".join(f"{i} [{s}] {t[:300]}" for i, s, t in agents.run_items(ctx, getattr(cfg, "design", "cohort")))
    syn = (ctx.get("revise") or {}).get("synthesis") or {}
    ledger = json.dumps({k: syn.get(k) for k in ("title", "summary", "links", "steps") if syn.get(k)}, ensure_ascii=False)
    a.out.mkdir(parents=True, exist_ok=True)
    r = Runner(cfg, a.out / "_work")
    _ds, fs, _ = r._findings(ctx)
    tb = r.toolbox(fs)
    llm = LoggedLLM(make_backend(cfg.llm), a.out)
    res = graph.run(llm, tb, cfg.disease_phenotype or "", items, ledger, n=a.n, log=lambda m: print(m, flush=True))
    cs = graph.circuits(res)
    (a.out / "circuits.json").write_text(json.dumps({"circuits": cs, "graph": res}, indent=1, ensure_ascii=False,
                                                    default=str))
    lines = []
    for c in cs:
        lines += ["", f"READING {c['rank']} (lead in {c['support']} selections): {c['title']}", f"  {c['summary']}",
                  f"  DRIVER {c['driver']['cell']}: {c['driver']['what']}",
                  f"  EFFECTOR {c['effector']['cell']} {c['effector']['genes']}: {c['effector']['what']} -> "
                  f"{c['effector']['feature']}"]
        lines += [f"  {e['ids'][0]}: {e['source']} -> {e['target']} via {e['via']} [{e['status']}] {e.get('note', '')}"
                  for e in c["edges"]]
    (a.out / "readings.txt").write_text("\n".join(lines))
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    main()
