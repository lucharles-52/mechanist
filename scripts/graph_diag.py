import sys, json
from pathlib import Path
import numpy as np
from mechanist import graph
from mechanist.present import load_run
from mechanist.runner import RunConfig, Runner
src, cfgp = Path(sys.argv[1]), Path(sys.argv[2])
ctx, _ = load_run(src); cfg = RunConfig.from_yaml(cfgp)
r = Runner(cfg, Path("/tmp/graphcheck")); _ds, fs, _ = r._findings(ctx); tb = r.toolbox(fs)
pc = graph.Pct(tb)
print("lineages", pc.lineages, "case", pc.case, "others", pc.others)
names = list(pc.genes)
def raised(ln):
    d = pc.P[ln]; C = np.vstack([d[s] for s in pc.case]); O = np.vstack([d[s] for s in pc.others if s in d])
    ok = C.max(0) >= 5
    return {names[i] for i in np.where(ok & (C.min(0) > O.max(0)))[0] if not graph.HOUSE.match(names[i])}, {names[i] for i in np.where(ok)[0] if not graph.HOUSE.match(names[i])}
for s, lig, rr, rec in [("Neutrophil","OSM","Fibroblast","IL6ST_OSMR"),("Macrophage","OSM","Fibroblast","IL6ST_OSMR"),("Fibroblast","CXCL13","B cell","CXCR5"),("Fibroblast","CXCL5","Neutrophil","CXCR2"),("Macrophage","TNF","Fibroblast","TNFRSF1A"),("Macrophage","IL1B","Fibroblast","IL1R1_IL1RAP")]:
    lp, rp = lig.split("_"), rec.split("_")
    t = graph._downstream(tb.kb, rp, steps=2)
    ra, ex = raised(rr)
    resp = (t & ex & ra) - set(rp) - set(lp)
    enr = (len(resp)/max(1,len(t & ex)))/(len(ra)/max(1,len(ex)))
    print(f"{s} {lig} -> {rr} {rec}: lig present {[pc.present(s,x) for x in lp]} up {[pc.up(s,x) for x in lp]} pct {[round(pc.pct(s,x),1) for x in lp]}; rec present {[pc.present(rr,x) for x in rp]} pct {[round(pc.pct(rr,x),1) for x in rp]}; targets {len(t)} expressed {len(t & ex)} resp {len(resp)} enrich {enr:.2f}; raised in receiver {len(ra)}/{len(ex)}")
