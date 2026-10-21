"""Redraw a finished 0.4 run's circuits with the current drawing rule (only links most builders chose; links within one
cell kept; arm steps as notes), into a new folder that reads the run's other stages; each kept step remembers its old
step number so the page keeps its step card. No model calls; the source run is never written.
    python scripts/redraw.py RUN OUT"""
import json
import sys
import time
from pathlib import Path

from mechanist import arms, code_stamp, synthesis
from mechanist.runner import Runner

src, out = Path(sys.argv[1]), Path(sys.argv[2])
c = json.loads((src / "circuits.json").read_text())
old = {int(x.get("rank") or 0): x.get("edges") or [] for x in c["circuits"]}
k = len(c.get("attempts") or []) + len(c.get("pooled_from") or [])
built = arms.spine(synthesis.to_plan(c["synthesis"]), k)
contested = (c["synthesis"].get("votes") or {}).get("contested") or []
cs = []
for i, x in enumerate(built, 1):
    for e in x["edges"]:  # the old step this one was, for its card
        for j, o in enumerate(old.get(i, []), 1):
            if (o.get("source"), o.get("target"), o.get("via")) == (e.get("source"), e.get("target"), e.get("via")):
                e["card_step"] = j
                break
    circ = Runner._circuit(x, i)
    if circ:
        d = circ.model_dump()
        d["edges"] = [{**ed, "card_step": x["edges"][n].get("card_step")} for n, ed in enumerate(d["edges"])]
        cs.append(d | {kk: x.get(kk) for kk in ("arms", "links", "distinguishing", "support", "driver", "effector",
                                                "parallel_arms", "inside", "minority")}
                  | {"contested": contested if x["rank"] == 1 else []})
out.mkdir(parents=True, exist_ok=True)
(out / "circuits.json").write_text(json.dumps({**c, "circuits": cs, "redrawn_from": src.name}, indent=1,
                                              ensure_ascii=False, default=str))
(out / "config.yaml").write_text((src / "config.yaml").read_text())
stamp = {**code_stamp(), "redraw": f"circuits redrawn from {src.name}; its evidence, circuit step, cards, experiments and treatments unchanged"}
(out / "code.json").write_text(json.dumps(stamp, indent=1))
t = time.strftime("%Y-%m-%dT%H:%M:%S")
(out / "events.jsonl").write_text(json.dumps({"stage": "circuits", "action": "inputs", "source": str(src.resolve()), "loaded": [], "time": t})
                                  + "\n" + json.dumps({"stage": "circuits", "action": "end", "output": "circuits.json", "time": t}) + "\n")
print(f"{src.name}: lead {len(c['circuits'][0]['edges'])} -> {len(cs[0]['edges'])} steps; cards kept for "
      f"{sum(1 for e in cs[0]['edges'] if e.get('card_step'))}")
