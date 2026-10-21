"""Mini test (2026-10-21): how stable is the curator? The same pooled attempts a C run used (its own 3 plus the pooled
earlier runs, rebuilt the same way) go to the curator N times; code compares the arms on exact keys: the link keys
inside them (sender cell, receiver cell, gene named on the step) and which arms count as key players.
    python scripts/curator_repeat.py GRID_RUN CONFIG OUT [N]"""
import json, re, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from mechanist import arms, synthesis
from mechanist.llm import LoggedLLM, make_backend
from mechanist.runner import RunConfig, Runner

grid, cfgp, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
n = int(sys.argv[4]) if len(sys.argv) > 4 else 3
cfg = RunConfig.from_yaml(cfgp)
c = json.loads((grid / "circuits.json").read_text())
own = [{"circuits": a["circuits"], "ranking": a.get("ranking", "")} for a in c["attempts"]]
pooled = Runner(cfg, out / "_work")._pooled_attempts() if cfg.pool_runs else []
assert [p.get("source") for p in pooled] == (c.get("pooled_from") or []), "pool differs from the grid run's"
pool = own + pooled
out.mkdir(parents=True, exist_ok=True)
llm = LoggedLLM(make_backend(cfg.llm), out)
with ThreadPoolExecutor(max_workers=n) as ex:
    runs = list(ex.map(lambda i: synthesis.curate(llm, f"repeat:curate{i}", cfg.disease_phenotype or "", pool), range(1, n + 1)))
GENE = re.compile(r"\b[A-Z][A-Z0-9]{2,}[A-Z0-9-]*\b")
def link_keys(arm_list):
    ks = set()
    for a in arm_list:
        for s in a.get("steps") or []:
            x, y = arms._cell(s.get("source")), arms._cell(s.get("target"))
            for g in GENE.findall(f"{s.get('source', '')} {s.get('via', '')}"):
                ks.add((x, y, g))
    return ks
def arm_genes(a):
    return {g for s in a.get("steps") or [] for g in GENE.findall(f"{s.get('source', '')} {s.get('target', '')} {s.get('via', '')}")}
lk = [link_keys(r) for r in runs]
pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
lines = [f"{n} curator runs on the same {len(pool)} attempts ({len(own)} own + {len(pooled)} pooled) from {grid.name}",
         f"arms per run: {[len(r) for r in runs]}; key players (arm in 2+ attempts): "
         f"{[sum(len(set(a.get('attempts') or [])) >= 2 for a in r) for r in runs]}",
         "link keys inside the arms, pairwise agreement: " + ", ".join(
             f"{i + 1}v{j + 1} {len(lk[i] & lk[j]) / max(1, len(lk[i] | lk[j])):.2f}" for i, j in pairs)]
# arm matching: for each arm of run 1, the best-matching arm of each other run by gene overlap
lines.append("\nARMS OF RUN 1 and their best match in the other runs (gene overlap):")
for a in runs[0]:
    ga = arm_genes(a)
    row = []
    for j in range(1, n):
        best = max(runs[j], key=lambda b: len(ga & arm_genes(b)) / max(1, len(ga | arm_genes(b))), default=None)
        jac = len(ga & arm_genes(best)) / max(1, len(ga | arm_genes(best))) if best else 0
        row.append(f"run{j + 1} {jac:.2f} '{(best or {}).get('title', '')[:45]}'")
    lines.append(f"  {a['id']} [{len(set(a.get('attempts') or []))} att] {a.get('title', '')[:70]}\n      -> " + " | ".join(row))
for j, r in enumerate(runs, 1):
    lines.append(f"\nRUN {j} ARM TITLES: " + " / ".join(f"{a['id']}[{len(set(a.get('attempts') or []))}] {a.get('title', '')[:50]}" for a in r))
(out / "curator.txt").write_text("\n".join(lines)); (out / "curator.json").write_text(json.dumps(runs, ensure_ascii=False))
print("\n".join(lines))
