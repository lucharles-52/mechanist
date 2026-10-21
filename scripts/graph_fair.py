"""Quick test 1 of variant D: is an evidence graph built with rules fixed in advance a fair menu? Builds it (curated
pairs; ligand and receptor in >=10% of their cell type's cells in a disease sample; ligand above every comparator
sample in every disease sample; no caps, scores or bonuses) and reports which cell-to-cell links of the grid's
independently built circuits (A, B, C, C0) it contains.   python scripts/graph_fair.py EVIDENCE_RUN CONFIG STUDY"""
import json, re, sys
from pathlib import Path
import numpy as np
from mechanist import arms, graph
from mechanist.present import load_run
from mechanist.runner import RunConfig, Runner

EXPR = 10.0
src, cfgp, study = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
ctx, _ = load_run(src); cfg = RunConfig.from_yaml(cfgp)
r = Runner(cfg, Path("/tmp/graphfair")); _ds, fs, _ = r._findings(ctx); tb = r.toolbox(fs)
pc = graph.Pct(tb)
lr = tb.kb.table("lr_consensus.csv")
def expr(ln, g):
    v = pc.vals(ln, g, pc.case); return bool(v) and max(v) >= EXPR
def above_all(ln, g):
    c, o = pc.vals(ln, g, pc.case), pc.vals(ln, g, pc.others)
    return bool(c) and bool(o) and min(c) > max(o)
links = set()
for lig, rec in zip(lr.ligand.astype(str), lr.receptor.astype(str)):
    lp, rp = lig.split("_"), rec.split("_")
    if any(x not in pc.genes for x in lp + rp):
        continue
    for s in pc.lineages:
        if not (all(expr(s, x) for x in lp) and any(above_all(s, x) for x in lp)):
            continue
        for t in pc.lineages:
            if all(expr(t, x) for x in rp):
                links.add((s, lig, t, rec))
lig_by_pair = {}
for s, lig, t, rec in links:
    lig_by_pair.setdefault((arms._cell(s), arms._cell(t)), set()).update(lig.split("_"))
print(f"{study}: graph has {len(links)} links over {len(lig_by_pair)} cell pairs (lineages: {', '.join(pc.lineages)})")
# every cell-to-cell link the grid circuits proposed: sender cell, receiver cell, genes named on the step
G = Path("runs/grid")
tot = hit = 0; miss = []
for d in sorted(G.glob(f"{study}_*_r*")):
    f = d / "circuits.json"
    if not f.exists():
        continue
    c = json.loads(f.read_text())
    edges = arms.spine(c["arms_plan"], 15)[0]["edges"] if c.get("arms_plan") else c["circuits"][0]["edges"]
    for e in edges:
        a, b = arms._cell(e.get("source")), arms._cell(e.get("target"))
        if a not in arms.CELLS or b not in arms.CELLS or a == b or e.get("arm") == "effector":
            continue
        named = set(re.findall(r"\b[A-Z][A-Z0-9]{1,}[0-9A-Z]*\b", f"{e.get('via', '')} {e.get('source', '')}"))
        ligs = lig_by_pair.get((a, b), set())
        tot += 1
        if named & ligs:
            hit += 1
        else:
            miss.append(f"{d.name}: {a} -> {b} via {str(e.get('via', ''))[:70]}")
print(f"{study}: grid circuits proposed {tot} cell-to-cell links; {hit} ({hit / max(1, tot):.0%}) are in the graph "
      f"(same sender, receiver and a ligand named on the step)")
print("not in the graph:"); print("\n".join(f"  {m}" for m in miss))
