"""Memory probe: does the model reach a rediscovery case's known mechanism with no data at all?

    uv run python scripts/memory_probe.py --case p061_dress_jak_stat --out ../mechanist/runs/_probes/memory_p061 \
        [--arms as_run,scrubbed,recall] [--n 5] [--workers 3]

A discover pass is only evidence of discovery if the data was needed to reach it. The AI Scientist (Lu et al.,
Nature 2026) checked its reviewer for training-data contamination by comparing papers before and after the model's
cutoff; this is the same check for one case at a time. One model call per sample, no tools, no data, the case's own
llm block. Arms:
  as_run    the case's disease_phenotype verbatim, as every discover stage is given it
  scrubbed  the same text with paper citations taken out (author-year, PMID, GEO accession)
  recall    the source paper named outright: what did it find?
Each answer is a ranked list of circuits in Mechanist's own edge form, scored with the benchmark's own matcher
(rediscovery.carries), so a hit here means the same thing as a hit in a run. Every raw answer is saved.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from mechanist.llm import LLMConfig, make_backend, parse_json
from rediscovery import carries

SYSTEM = ("You are an experienced dermatologist and immunologist. Answer from what you know; you have no data and no "
          "tools.")
QUESTION = ("Which cell-cell signalling circuits most likely drive the sampled lesion? Give whole circuits: which cell "
            "sends which signal to which cell, and what that cell then does.")
RECALL = ("{cite} reported a single-cell RNA-seq study of this patient's skin. What mechanism did it find drives the "
          "lesion, and what treatment did it point to? Give it as circuits.")
FORM = ('Reply with JSON only: {"circuits": [{"rank": int, "claim": str (one sentence), "edges": [{"source": str '
        '(sending cell), "via": str (the signal: molecule(s) and receptor or pathway), "target": str (receiving '
        'cell)}], "confidence": "recalled" | "inferred" (recalled = you know a paper that showed it)}]} with up to 5 '
        "circuits, best first.")
# citations a phenotype may carry: "Kim et al. 2020", "(PMID 31959990)", "GSE132802"
CITE = re.compile(r"\s*[,;(]?\s*(?:[^.;,()]*\b(?:from|in|per)\s+the\s+case\s+report,?\s*)?[A-Z][a-z]+ et al\.? \d{4}\)?"
                  r"|\s*\(?PMID:?\s*\d+\)?|\s*\(?GSE\d+\)?")


def scrub(text: str) -> str:
    return re.sub(r"\(\s*\)", "", CITE.sub("", text)).replace(" :", ":").strip()


def prompts(case: dict, cfg: dict, cite: str) -> dict[str, str]:
    ph = cfg.get("disease_phenotype") or "(not given)"
    tail = f"\n\nQUESTION: {QUESTION}\n\n{FORM}"
    out = {"as_run": f"Study phenotype: {ph}{tail}", "scrubbed": f"Study phenotype: {scrub(ph)}{tail}"}
    if cite:
        out["recall"] = f"Study phenotype: {scrub(ph)}\n\n{RECALL.format(cite=cite)}\n\n{FORM}"
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--runs", type=Path, default=ROOT.parent / "mechanist" / "runs")
    ap.add_argument("--config", type=Path, help="the run config whose phenotype and llm block to use (default: the case's base)")
    ap.add_argument("--arms", default="as_run,scrubbed,recall")
    ap.add_argument("--cite", default="", help="how to name the source paper in the recall arm (empty: no recall arm)")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    cases = yaml.safe_load((ROOT / "benchmarks" / "rediscovery" / "cases.yaml").read_text())["cases"]
    case = next(c for c in cases if c["id"] == a.case)
    cfg = yaml.safe_load((a.config or a.runs / case["base"] / "config.yaml").read_text())
    backend = make_backend(LLMConfig(**cfg["llm"]))
    a.out.mkdir(parents=True, exist_ok=True)
    texts = prompts(case, cfg, a.cite)
    arms = [x for x in a.arms.split(",") if x in texts]
    for arm in arms:
        (a.out / f"{arm}.prompt.txt").write_text(texts[arm])

    def one(job):
        arm, k = job
        dest = a.out / f"{arm}_{k}.json"
        if dest.exists():  # resumable: a sample already answered is not asked again
            return json.loads(dest.read_text())
        text, usage = backend.chat(f"memory:{a.case}:{arm}:{k}", [{"role": "system", "content": SYSTEM},
                                                                  {"role": "user", "content": texts[arm]}])
        try:
            circs = [c for c in parse_json(text).get("circuits") or [] if isinstance(c, dict)]
        except (ValueError, AttributeError):
            circs = []
        rec = {"arm": arm, "sample": k, "circuits": circs, "raw": text, "usage": usage}
        dest.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        return rec

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        recs = list(ex.map(one, [(arm, k) for arm in arms for k in range(1, a.n + 1)]))
    specs = case["mechanism"]["edges"]
    summary = {}
    for arm in arms:
        rows = []
        for r in sorted((x for x in recs if x["arm"] == arm), key=lambda x: x["sample"]):
            circs = sorted(r["circuits"], key=lambda c: int(c.get("rank") or 99))
            hit = next((c for c in circs if carries(c, specs)), None)
            rows.append({"sample": r["sample"], "rank": int(hit.get("rank") or 0) if hit else None,
                         "confidence": hit.get("confidence") if hit else None,
                         "top": str((circs[0] if circs else {}).get("claim", ""))[:160]})
        summary[arm] = {"top3": sum(x["rank"] is not None and x["rank"] <= 3 for x in rows),
                        "first": sum(x["rank"] == 1 for x in rows), "of": len(rows), "samples": rows}
        print(f"\n== {a.case} {arm}: known mechanism in the top 3 in {summary[arm]['top3']}/{len(rows)}, "
              f"first in {summary[arm]['first']}")
        for x in rows:
            print(f"  {x['sample']}: rank {x['rank'] or '-'} ({x['confidence'] or '-'}) | top: {x['top']}")
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
