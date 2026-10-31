"""Redraw a finished 0.4 run's circuits with the current drawing rule (links most builders chose; links within one cell
kept; a wired arm's step that names the signalling inside its receiving cell; other arm steps as notes), into a new
folder that reads the run's other stages. RUN may be a version or partial rerun: its circuits are the newest in its
rerun chain, and the new folder reads RUN's chain, so later stages (cards, experiments, treatments) carry over. Each
kept step remembers the step number its card was made for, so the page keeps its step card; a step the rule adds has
none. No model calls; no folder of the chain is written.
    python scripts/redraw.py RUN OUT"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_stage import sources

from mechanist import arms, code_stamp, synthesis
from mechanist.runner import Runner

src, out = Path(sys.argv[1]), Path(sys.argv[2])
if out.exists() and any(out.iterdir()):
    raise SystemExit(f"{out} exists and is not empty: write a new folder")
chain = sources(src)
cdir = next(d for d in chain if (d / "circuits.json").exists())
kdir = next((d for d in chain if (d / "cards.json").exists()), None)
# cards made before these circuits are numbered as the circuits they were made for (each old step's card_step)
cards_older = kdir is not None and chain.index(kdir) > chain.index(cdir)
c = json.loads((cdir / "circuits.json").read_text())
old = {int(x.get("rank") or 0): x.get("edges") or [] for x in c["circuits"]}
k = len(c.get("attempts") or []) + len(c.get("pooled_from") or [])
built = arms.spine(synthesis.to_plan(c["synthesis"]), k)
contested = (c["synthesis"].get("votes") or {}).get("contested") or []
cs = []
for i, x in enumerate(built, 1):
    for e in x["edges"]:  # the old step this one was, for its card
        for j, o in enumerate(old.get(i, []), 1):
            if (o.get("source"), o.get("target"), o.get("via")) == (e.get("source"), e.get("target"), e.get("via")):
                e["card_step"] = o.get("card_step") if cards_older else j
                break
    circ = Runner._circuit(x, i)
    if circ:
        d = circ.model_dump()
        d["edges"] = [{**ed, "card_step": x["edges"][n].get("card_step")} for n, ed in enumerate(d["edges"])]
        cs.append(d | {kk: x.get(kk) for kk in ("arms", "links", "distinguishing", "support", "driver", "effector",
                                                "parallel_arms", "inside", "minority")}
                  | {"contested": contested if x["rank"] == 1 else []})
out.mkdir(parents=True, exist_ok=True)
(out / "circuits.json").write_text(json.dumps({**c, "circuits": cs, "redrawn_from": cdir.name}, indent=1,
                                              ensure_ascii=False, default=str))
(out / "config.yaml").write_text((src / "config.yaml").read_text())
stamp = {**code_stamp(), "redraw": f"circuits redrawn from {cdir.name}; its evidence, circuit step, cards, experiments and treatments unchanged"}
(out / "code.json").write_text(json.dumps(stamp, indent=1))
t = time.strftime("%Y-%m-%dT%H:%M:%S")
(out / "events.jsonl").write_text(json.dumps({"stage": "circuits", "action": "inputs", "source": str(src.resolve()), "loaded": [], "time": t})
                                  + "\n" + json.dumps({"stage": "circuits", "action": "end", "output": "circuits.json", "time": t}) + "\n")
print(f"{src.name}: lead {len(c['circuits'][0]['edges'])} -> {len(cs[0]['edges'])} steps; cards kept for "
      f"{sum(1 for e in cs[0]['edges'] if e.get('card_step'))}")
