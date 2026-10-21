"""Mini test (2026-10-21): how stable is the builder alone? The arms a C run's curator listed are given to the builder
N times independently (first round only: no PI, no revisions); code then votes on exact link keys (sender cell,
receiver cell, ligand).   python scripts/builder_repeat.py EVIDENCE_RUN GRID_RUN CONFIG OUT [N]"""
import json, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from mechanist import agents, arms, synthesis
from mechanist.llm import LoggedLLM, make_backend
from mechanist.present import load_run
from mechanist.runner import RunConfig

src, grid, cfgp, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
n = int(sys.argv[5]) if len(sys.argv) > 5 else 5
ctx, _ = load_run(src); cfg = RunConfig.from_yaml(cfgp)
items = "\n".join(f"{i} [{s}] {t[:300]}" for i, s, t in agents.run_items(ctx, getattr(cfg, "design", "cohort")))
syn = json.loads((grid / "circuits.json").read_text())["synthesis"]
arm_list, k = syn["arms"], syn["attempts"]
lineages = sorted({str(x) for a in arm_list for x in a.get("cells") or []})
out.mkdir(parents=True, exist_ok=True)
llm = LoggedLLM(make_backend(cfg.llm), out)
def one(i):
    return synthesis.build(llm, f"repeat:build{i}", cfg.disease_phenotype or "", items, lineages, arm_list, k)
with ThreadPoolExecutor(max_workers=n) as ex:
    runs = list(ex.map(one, range(1, n + 1)))
def keys(rs):
    return {(arms._cell(l.get("sender")), arms._cell(l.get("receiver")), str(g).upper())
            for l in (rs[0].get("links") or [] if rs else []) for g in (l.get("signal") or [])[:3]}
ks = [keys(r) for r in runs]
cnt = Counter(x for s in ks for x in s)
pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
jac = [len(ks[i] & ks[j]) / max(1, len(ks[i] | ks[j])) for i, j in pairs]
lines = [f"{n} builder runs on the same {len(arm_list)} arms (from {grid.name}); lead links per run: {[len(s) for s in ks]}",
         f"pairwise agreement on exact links: mean {sum(jac) / len(jac):.2f} (min {min(jac):.2f}, max {max(jac):.2f})",
         f"links in a majority (>= {n // 2 + 1} of {n}): {sum(v > n // 2 for v in cnt.values())} of {len(cnt)} distinct",
         "", "MAJORITY CORE:"] + [f"  {a} -> {b} {g}: {v}/{n}" for (a, b, g), v in cnt.most_common() if v > n // 2] + \
        ["", "CONTESTED (2 of n):"] + [f"  {a} -> {b} {g}: {v}/{n}" for (a, b, g), v in cnt.most_common() if v == 2] + \
        ["", "LEAD TITLES:"] + [f"  {i + 1}. {(r[0].get('title') if r else '(none)')}" for i, r in enumerate(runs)] + \
        ["", "DRIVERS:"] + [f"  {i + 1}. {((r[0].get('driver') or {}).get('what') if r else '')}"[:200] for i, r in enumerate(runs)]
(out / "repeat.txt").write_text("\n".join(lines)); (out / "repeat.json").write_text(json.dumps(runs, ensure_ascii=False))
print("\n".join(lines))
