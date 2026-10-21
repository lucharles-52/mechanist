"""Score the circuits grid (runs/grid/<study>_<variant>_r<n>) on one fixed scorecard.

    python scripts/grid_score.py [STUDY ...]

Per run: the lead circuit's title and size; evidence tags; key genes of the study's reference story found in the lead;
for synthesis runs, links passing all three data legs, known pairs, literature support, driver and effector. Per
variant: agreement of the two repeats (Jaccard of the genes named on the lead circuit's steps)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

G = Path(__file__).resolve().parents[1] / "runs" / "grid"
# the genes of each study's reference story (what a reader would call the key players)
KEY = {"p033": ["OSM", "IL1A", "IL1B", "CXCL13", "CXCR5", "CXCL5", "MMP3", "MMP1"],
       "p044": ["IL36G", "IL1A", "CXCL8", "CXCL1", "CXCR2", "TNF", "IL18", "IFNG", "CSF3"],
       "p061": []}
GENE = re.compile(r"\b[A-Z][A-Z0-9]{1,}[0-9A-Z]*\b")


def genes(c: dict) -> set[str]:
    txt = " ".join(f"{e.get('source', '')} {e.get('target', '')} {e.get('via', '')}" for e in c.get("edges") or [])
    return {g for g in GENE.findall(txt) if len(g) >= 3}


def score(d: Path, study: str) -> dict:
    c = json.loads((d / "circuits.json").read_text())
    cs = c.get("circuits") or []
    if not cs:
        return {"run": d.name, "lead": "(none)"}
    lead = cs[0]
    tags: dict[str, int] = {}
    for e in lead.get("edges") or []:
        tags[e.get("status", "?")] = tags.get(e.get("status", "?"), 0) + 1
    text = json.dumps(lead, ensure_ascii=False).upper()
    key = KEY.get(study) or []
    out = {"run": d.name, "lead": lead.get("title", "")[:150], "circuits": len(cs), "steps": len(lead.get("edges") or []),
           "tags": tags, "key": f"{sum(k in text for k in key)}/{len(key)}" if key else "-",
           "missing": [k for k in key if k not in text], "genes": sorted(genes(lead))}
    if c.get("arms_plan"):
        from mechanist import arms
        sp = arms.spine(c["arms_plan"], 3 + len(c.get("pooled_from") or []))[0]
        out["arrows"] = len(sp["edges"])
    s = c.get("synthesis")
    if s:
        r1 = (s.get("readings") or [{}])[0]
        ch = [v for k, v in (s.get("checks") or {}).items() if k.startswith(f"{r1.get('rank')}:")]
        pr = [v for k, v in (s.get("pairs") or {}).items() if k.startswith(f"{r1.get('rank')}:")]
        out.update(links=len(ch), three_leg=sum(x.get("legs") == 3 for x in ch), known=sum(str(v).startswith("known") for v in pr),
                   driver=str((r1.get("driver") or {}).get("what", ""))[:140],
                   effector=str((r1.get("effector") or {}).get("what", ""))[:140],
                   pi=[h.get("critic", {}).get("verdict") for h in s.get("history") or [] if h.get("critic")])
    return out


def main(studies: list[str]) -> None:
    for st in studies or sorted({p.name.split("_")[0] for p in G.glob("p*_r*")}):
        print(f"\n######## {st}")
        by: dict[str, list[dict]] = {}
        for d in sorted(G.glob(f"{st}_*_r*")):
            if (d / "circuits.json").exists():
                by.setdefault(d.name.split("_")[1], []).append(score(d, st))
        for v, rs in by.items():
            for r in rs:
                print(f"{r['run']}: {r['circuits']} circuits; lead {r['steps']} steps"
                      + (f" ({r['arrows']} cell-level arrows)" if r.get("arrows") else "") + f" {r['tags']}; key {r['key']}"
                      + (f" missing {','.join(r['missing'])}" if r.get("missing") else ""))
                print(f"    {r['lead']}")
                if "links" in r:
                    print(f"    links {r['links']}, three-leg {r['three_leg']}, known pairs {r['known']}, PI {r['pi']}")
                    print(f"    DRIVER {r['driver']}\n    EFFECTOR {r['effector']}")
            if len(rs) == 2:
                a, b = set(rs[0]["genes"]), set(rs[1]["genes"])
                print(f"  -> {v} repeat agreement (lead genes): {len(a & b) / max(1, len(a | b)):.2f}")


if __name__ == "__main__":
    main(sys.argv[1:])
