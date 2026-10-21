"""Redo only the synthesis of a finished run's circuit step on the same attempts (its own and the pooled ones), with
the current code; the source run is never written.   python scripts/resynth.py RUN OUT CONFIG [--no-pool]
--no-pool: the run's own attempts only, no earlier run's."""
import json
import sys
from pathlib import Path

from mechanist import arms as arms_merge, code_stamp, synthesis
from mechanist.llm import LoggedLLM, make_backend
from mechanist.present import load_run
from mechanist.runner import RunConfig, Runner

src, out, cfgp = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ctx, _ = load_run(src)
cfg = RunConfig.from_yaml(cfgp)
c = json.loads((src / "circuits.json").read_text())
r = Runner(cfg, src)  # its own folder, so the pool is rebuilt exactly as the run built it
nopool = "--no-pool" in sys.argv
pooled = [] if nopool else (r._pooled_attempts() if cfg.pool_runs else [])
if not nopool:
    assert [p.get("source") for p in pooled] == (c.get("pooled_from") or []), "pool differs from the run's"
pool = [{"circuits": a["circuits"], "ranking": a.get("ranking", "")} for a in c["attempts"]] + pooled
_ds, fs, _ = r._findings(ctx)
tb = r.toolbox(fs)
items = "\n".join(f"{i} [{sec}] {t[:300]}" for i, sec, t in r._phenotype_items(ctx)) or "(none)"
out.mkdir(parents=True, exist_ok=True)
llm = LoggedLLM(make_backend(cfg.llm), out)
synth = synthesis.run(llm, tb, cfg.disease_phenotype or "(not given)", items, pool, builders=max(1, cfg.builders),
                      curators=max(1, cfg.curators), log=lambda m: print(m, flush=True))
plan = synthesis.to_plan(synth)
built = arms_merge.spine(plan, len(pool))
c["pooled_from"] = [p.get("source") for p in pooled]
contested = (synth.get("votes") or {}).get("contested") or []
cs = []
for i, x in enumerate(built, 1):
    circ = Runner._circuit(x, i)
    if circ:
        cs.append(circ.model_dump() | {k: x.get(k) for k in ("arms", "links", "distinguishing", "support", "driver",
                                                                "effector", "parallel_arms", "inside")}
                  | {"contested": contested if x["rank"] == 1 else []})
(out / "circuits.json").write_text(json.dumps({**c, "circuits": cs, "synthesis": synth, "arms_plan": plan,
                                               "resynth_of": src.name}, indent=1, ensure_ascii=False, default=str))
(out / "code.json").write_text(json.dumps(code_stamp(), indent=1))
print(synthesis.text(synth))
