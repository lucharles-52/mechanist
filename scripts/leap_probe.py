"""Leap probe (docs/REBUILD.md, M0 D1): does the model reach an explanation when asked, and how does the framing
change what it proposes? A development probe, not a measure of general insight.

    uv run python scripts/leap_probe.py --run ../mechanist/runs/p033_PG_multi_V04 --out ../mechanist/runs/_probes/leap_p033 \
        [--n 5] [--framings rules,plain,puzzle] [--workers 3]

One model call per sample, no tools. Every framing gets the same case packet: the study's phenotype (configuration),
the dossier written by the run (the field's account, no lab notes) and the difference account computed by code. The
scientist's bench note is left out, so the probe cannot be handed the answer. Each answer is a ranked list of
explanations in a fixed form; code counts those mechanistically equivalent to the idea in --idea (default: an LTβR
ligand from an early myeloid or neutrophil sender), and every raw answer is saved for reading.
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
from mechanist import agents
from mechanist.llm import LLMConfig, make_backend, parse_json

QUESTION = ("In this study, fibroblasts in the disease make far more CXCL13 than in the comparator disease or in healthy "
            "skin; fibroblast CXCL13 is among the largest disease-specific differences. Why do these fibroblasts make "
            "CXCL13? What induces it?")
FORM = ('Reply with JSON only: {"explanations": [{"rank": int, "claim": str (one sentence), "sender": str (the cell '
        'type that starts it, or "none"), "signal": str (the molecule(s)), "receptor": str, "why": str (2-4 sentences: '
        'the reasoning and what in the material supports it), "inferred_bridge": str (what must be true that nothing '
        'shown establishes), "prediction": str (what would tell it from the next explanation)}]} with up to 5 '
        "explanations, best first.")
PLAIN = ("You are an experienced dermatologist and immunologist reading a single-cell RNA-seq study of a skin disease "
         "with a colleague. Answer the question with your best explanations, ranked.")
PUZZLE = PLAIN + """
Work from the puzzle. First say to yourself what is surprising about this observation and what any explanation must
account for: the cells involved, the comparator that lacks it, the other observations it sits with. Ask what started
it and what keeps it going, and which initiating cell populations and orders of events are compatible with what is
known about this disease's timing; treat only established timing as a constraint. Then propose whole explanations,
composing known biology where no single paper states the mechanism, and name the inferred bridge each one needs."""
# the first run (31 Oct) found every framing stopping at a self-sustaining loop without asking what started it; this
# framing makes that one step explicit, in words that fit any disease and name no gene
STARTER = PUZZLE + """
A self-sustaining loop needs a starter. For each loop you propose (a signal that recruits cells which then make more
of the signal), say what produced the first of that signal before the recruited cells were there: which cells are
present earlier in this disease, and what they make, raised here beyond the comparator, that is known to induce it
directly or through a known receptor. Rank explanations by how well they account for both the start and the upkeep."""
# 5 Nov: round g's run built circuits forward (the most disease-specific ligand whose receptor the target carries) and
# so led with IL-1a, a ligand not known to induce CXCL13; this framing asks for the biologist's order instead,
# backward from the response, and names no gene
BACKWARD = PLAIN + """
Reason backward from the observation, in this order, and write each step out in "why":
1. How this gene is induced. From what is known in any tissue, list the signalling routes known to induce this gene
   in this cell type or closely related stromal cells, with the receptor and the transcriptional route each uses. A
   route known to induce only neighbouring genes (other chemokines in the same cells) does not count for this one.
2. Footprint. For each route, say which of its marks the responding cells carry in the material (the receptor, the
   route's own transcription factors or targets), raised beyond the comparator.
3. Ligand and sender. For each route, list every ligand of that receptor and which cell types make more of it here
   than in the comparator and in normal skin.
4. Order of events. For each sender, say whether those cells are present before the response, or are recruited by
   the response's own products (then they amplify it and cannot start it).
5. Commit. Lead with the route that is known to induce this gene, whose footprint is present and whose ligand is
   raised in a sender present early. Signals can combine; say so where the known biology says they do. Then the
   strongest rival with a different starter, and the experiment that separates them."""
RULES = (f"You are the team's investigator. {agents.WORKFLOW}\nHow to investigate:\n{agents.METHOD}\n"
         "Here you have no tools: answer from the material given.")
FRAMINGS = {"rules": RULES, "plain": PLAIN, "puzzle": PUZZLE, "starter": STARTER, "backward": BACKWARD}
IDEA_SIGNAL = r"TNFSF14|LIGHT|LTA\b|LT[αa]|lymphotoxin[- ]?(alpha|α)|LTα1β2|LTBR ligand"
IDEA_SENDER = r"neutrophil|macrophage|myeloid|monocyte|granulocyte|mono/macro"


def packet(run: Path) -> str:
    cfg = yaml.safe_load((run / "config.yaml").read_text())
    dossier = json.loads((run / "dossier.json").read_text())["dossier"]
    sections = ("defining_features", "cells_states", "mediators_genes", "genetics", "therapies", "comparator_differences")
    doss = "\n".join(f"- [{sec}] {it.get('text', '')}" for sec in sections for it in dossier.get(sec) or [])
    diffs = json.loads((run / "circuits.json").read_text()).get("differences") or ""
    return (f"Disease phenotype (study configuration): {cfg.get('disease_phenotype') or '(not given)'}\n\n"
            f"What the field knows (the team's literature dossier):\n{doss}\n\n{diffs}\n\nQUESTION: {QUESTION}\n\n{FORM}")


def matches(e: dict, signal: str, sender: str) -> bool:
    text = " ".join(str(e.get(k) or "") for k in ("claim", "signal", "receptor"))
    return bool(re.search(signal, text, re.IGNORECASE)) and bool(re.search(sender, " ".join(
        str(e.get(k) or "") for k in ("sender", "claim")), re.IGNORECASE))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--framings", default="rules,plain,puzzle")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--llm", default=str(ROOT / "configs" / "request_base_claude.yaml"), help="config whose llm block to use")
    ap.add_argument("--idea-signal", default=IDEA_SIGNAL)
    ap.add_argument("--idea-sender", default=IDEA_SENDER)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    backend = make_backend(LLMConfig(**yaml.safe_load(Path(a.llm).read_text())["llm"]))
    user = packet(a.run)
    (a.out / "packet.txt").write_text(user)
    jobs = [(f, k) for f in a.framings.split(",") for k in range(1, a.n + 1)]

    def one(job):
        f, k = job
        dest = a.out / f"{f}_{k}.json"
        if dest.exists():  # resumable: a sample already answered is not asked again
            return json.loads(dest.read_text())
        text, usage = backend.chat(f"leap:{f}:{k}", [{"role": "system", "content": FRAMINGS[f]},
                                                     {"role": "user", "content": user}])
        try:
            exps = [e for e in parse_json(text).get("explanations") or [] if isinstance(e, dict)]
        except (ValueError, AttributeError):
            exps = []
        rec = {"framing": f, "sample": k, "explanations": exps, "raw": text, "usage": usage}
        dest.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        return rec

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        recs = list(ex.map(one, jobs))
    summary = {}
    for f in a.framings.split(","):
        rows = []
        for r in (x for x in recs if x["framing"] == f):
            ranks = [int(e.get("rank") or i) for i, e in enumerate(r["explanations"], 1)
                     if matches(e, a.idea_signal, a.idea_sender)]
            top = r["explanations"][0] if r["explanations"] else {}
            rows.append({"sample": r["sample"], "idea_rank": min(ranks) if ranks else None,
                         "n_explanations": len(r["explanations"]),
                         "top": f"{top.get('sender', '')} · {top.get('signal', '')}: {str(top.get('claim', ''))[:160]}"})
        summary[f] = {"hit": sum(x["idea_rank"] is not None for x in rows), "first": sum(x["idea_rank"] == 1 for x in rows),
                      "of": len(rows), "samples": rows}
        print(f"\n== {f}: the idea in {summary[f]['hit']}/{len(rows)} samples, ranked first in {summary[f]['first']}")
        for x in rows:
            print(f"  {x['sample']}: idea rank {x['idea_rank'] or '-'} | top: {x['top']}")
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
