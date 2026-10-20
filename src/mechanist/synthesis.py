"""Circuit synthesis by roles (experimental, 2026-10-20).

After the evidence is gathered, one agent used to do everything at once: write circuits, answer the PI, account for
every item, tag the evidence. Here the work is split:

1. curator (model): the arms, i.e. the verified pieces, from every attempt (mechanist.arms, step 1);
2. builder (model): one job, chain the arms into a story ending in the disease's features, every link a cell-to-cell
   step (sender makes a signal, receiver carries its receptor and responds); arms that cannot be chained stay as
   parallel arms; a genuinely different root or wiring is an alternative reading;
3. link check (code): each link's three legs in the data: signal in the sender, receptor on the receiver, response in
   the receiver;
4. critic (model): the whole story against the standard (key players placed, logic, end phenotype, the check), with
   demands back to the builder; at most two revisions.
"""

from __future__ import annotations

import json

from mechanist.agents import WORKFLOW, parse_json

PRESENT = 5.0  # % of cells expressing, in at least one disease sample, for a gene to count as present in a cell type

CURATOR_SYSTEM = f"""You read several independent attempts at the disease's circuits, built from the same evidence, and
list the verified pieces they are made of. {WORKFLOW}
An arm is one chain of steps about one process: a sender, the route it acts through, the receiver and its direct
output. Two arms from different attempts are the same arm when they describe the same cells acting through the same
route, however worded or bundled. For each arm give its steps (take the best-grounded wording; one step per arrow;
keep each step's evidence tag and ids as the attempts gave them) and which attempts contain it. Do not build circuits.
Return JSON only:
{{{{"answer": {{{{"arms": [{{{{"id": "A1", "title": str, "cells": [cell types], "attempts": [int], "steps":
[{{{{"source": str, "target": str, "via": str, "status": "observed"|"likely"|"analogy"|"speculative",
"ids": [ids], "note": str}}}}]}}}}]}}}}}}}}"""

BUILDER_SYSTEM = f"""You build the disease's circuit from verified pieces. {WORKFLOW}
You get the arms (chains of steps the evidence supports), the cell types in these data, and the disease's features.
Your one job: say how the pieces fit together, the way an investigator would at the bench. A clean story, logical and
plausible, from a root to the disease's features. Not proof, and no strained fitting.
- Chain arms through links. A link is a cell-to-cell step: a sender cell type makes a signal (named genes), a receiver
  cell type carries its receptor (named genes) and responds (named output or response genes, often the start of the
  next arm). Use the cell type names exactly as listed. Example of the standard: cell A makes ligand L, cell B carries
  receptor R and switches on product P, P recruits cell C: that is a circuit.
- Every arm found in two or more attempts is a key player: place it in the reading, chained where a link fits, or as
  a parallel arm (present in the disease, no link known) where none does. Never drop a key player; never force a link.
- End in the disease's features: say which features the story produces and through which arm (cite the item ids).
- Write a second or third reading only where there is a genuinely different root or wiring the evidence cannot
  decide between; say what would tell them apart.
Return JSON only:
{{{{"answer": {{{{"readings": [{{{{"rank": int, "title": str (the integrated claim), "summary": str (3 to 6 plain
sentences: root, the chain, parallel arms, how it produces the disease), "root": str, "arms": [arm ids in the order of
the story], "parallel": [arm ids], "links": [{{{{"from": arm id, "to": arm id, "sender": cell type, "signal": [genes],
"receiver": cell type, "receptor": [genes], "response": [genes], "why": str}}}}], "produces": [{{{{"item": id,
"how": str}}}}], "distinguishing": str}}}}]}}}}}}}}"""

CRITIC_SYSTEM = f"""You are the PI reading the team's integrated circuit before it goes out. {WORKFLOW}
The standard is a clean story an investigator would draw: logical, plausible, every link a cell-to-cell step, all the
key players placed, and ending in the disease's features. Plausible inference is the goal; do not ask for proof.
You get the readings and a code check of every link's three legs in the data (signal in the sender, receptor on the
receiver, response in the receiver). A link with all three legs is sound inference. A link missing a leg needs a
reason (the signal is not measured in these data, the receptor is protein-level only) or another route, or the arm
goes parallel.
Check: Is every key player (an arm in two or more attempts) placed? Does each link follow (the sender's signal really
reaches the receiver's receptor, and the response is what the next arm starts from)? Does the story reach the
disease's features, and are any of them left unexplained that an arm already explains? Is anything forced: a link
that only joins two arms to make one story, or a parallel arm that a clear link would join? Are the alternative
readings genuinely different?
Reply with JSON only: {{{{"verdict": "pass"|"revise", "assessment": str (3 to 5 sentences), "demands": [str]}}}}"""


def _ask(llm, tag: str, system: str, user: str) -> dict | None:
    for t in (tag, tag + "#retry"):
        try:
            raw = parse_json(llm.complete(t, system, user)) or {}
        except Exception:  # noqa: BLE001
            continue
        if isinstance(raw, dict):
            return raw.get("answer", raw)
    return None


def curate(llm, tag: str, phenotype: str, attempts: list[dict]) -> list[dict]:
    body = "\n\n".join(f"ATTEMPT {i}:\n" + json.dumps([{k: c.get(k) for k in ("rank", "title", "summary", "root", "edges")}
                                                       for c in a.get("circuits") or []], ensure_ascii=False)[:30000]
                       for i, a in enumerate(attempts, 1))
    ans = _ask(llm, tag, CURATOR_SYSTEM, f"Disease phenotype: {phenotype}\n\n{body}\n\nList the arms of these "
                                         f"{len(attempts)} attempts.")
    return [a for a in (ans or {}).get("arms") or [] if isinstance(a, dict) and a.get("id")]


def build(llm, tag: str, phenotype: str, items: str, lineages: list[str], arms: list[dict], k: int,
          previous: str = "") -> list[dict]:
    user = (f"Disease phenotype: {phenotype}\n\nDISEASE FEATURES TO ACCOUNT FOR:\n{items}\n\n"
            f"CELL TYPES IN THESE DATA (use these names): {', '.join(lineages)}\n\n"
            f"ARMS (from {k} attempts; 'attempts' says which found each):\n{json.dumps(arms, ensure_ascii=False)[:60000]}"
            + (f"\n\n{previous}" if previous else ""))
    ans = _ask(llm, tag, BUILDER_SYSTEM, user)
    return [r for r in (ans or {}).get("readings") or [] if isinstance(r, dict)]


def critique(llm, tag: str, phenotype: str, items: str, arms: list[dict], readings: list[dict], checks: str) -> dict:
    user = (f"Disease phenotype: {phenotype}\n\nDISEASE FEATURES:\n{items}\n\nARMS:\n"
            + json.dumps([{k: a.get(k) for k in ("id", "title", "attempts")} for a in arms], ensure_ascii=False)
            + f"\n\nREADINGS:\n{json.dumps(readings, ensure_ascii=False)[:40000]}\n\nLINK CHECK (code):\n{checks}")
    return _ask(llm, tag, CRITIC_SYSTEM, user) or {"verdict": "pass", "assessment": "(critic reply unusable)", "demands": []}


# ---- the link check (code) ---------------------------------------------------------------------------------------
def _lineage(tb, name: str) -> str | None:
    lins = [str(x) for x in tb.cells.obs.lineage.unique()]
    low = str(name or "").strip().lower()
    for ln in lins:
        if ln.lower() == low:
            return ln
    for ln in lins:  # "Fibroblasts" -> "Fibroblast", "T/NK cells" -> "T/NK"
        if low.startswith(ln.lower()) or ln.lower().startswith(low.rstrip("s")):
            return ln
    return None


def _gene(tb, lineage: str, gene: str) -> dict | None:
    """Per-sample % expressing in one cell type: disease samples, reference samples; None when the gene is absent."""
    c = tb.cells
    try:
        x = c.gene(gene)
    except Exception:  # noqa: BLE001
        return None
    vals = tb._per_sample(c.lineage_mask(lineage), x)
    case = [vals[s] for s in c.samples[c.samples.group == tb.case]["sample"] if vals.get(s) is not None]
    ref = [vals[s] for s in c.samples[c.samples.group == tb.ref]["sample"] if vals.get(s) is not None] if tb.ref else []
    if not case:
        return None
    return {"case": case, "ref": ref, "present": max(case) >= PRESENT, "raised": bool(ref) and min(case) > max(ref)}


def check_link(tb, link: dict) -> dict:
    """The three legs of one link: the signal in the sender, the receptor on the receiver, a response in the receiver."""
    snd, rcv = _lineage(tb, link.get("sender")), _lineage(tb, link.get("receiver"))
    out = {"sender": snd, "receiver": rcv}

    def leg(lineage, genes, need):
        if lineage is None:
            return {"ok": False, "why": "cell type not in these data", "genes": {}}
        seen = {g: _gene(tb, lineage, g) for g in (genes or [])[:6]}
        got = {g: v for g, v in seen.items() if v is not None}
        if not got:
            return {"ok": False, "why": "not measured in these data", "genes": {}}
        hit = [g for g, v in got.items() if v["present"] and (v["raised"] if need == "raised" else True)]
        return {"ok": bool(hit), "why": ", ".join(f"{g} {max(v['case']):.0f}%" + (" (raised)" if v["raised"] else "")
                                                   for g, v in got.items()), "genes": hit}
    out["signal"] = leg(snd, link.get("signal"), "present")
    out["receptor"] = leg(rcv, link.get("receptor"), "present")
    out["response"] = leg(rcv, link.get("response"), "raised")
    n = sum(out[k]["ok"] for k in ("signal", "receptor", "response"))
    out["legs"] = n
    out["verdict"] = "three legs" if n == 3 else f"{n} of 3 legs"
    return out


def check_text(readings: list[dict], checks: dict) -> str:
    lines = []
    for r in readings:
        for i, ln in enumerate(r.get("links") or [], 1):
            c = checks.get((r.get("rank"), i)) or {}
            lines.append(f"reading {r.get('rank')} link {i} ({ln.get('from')} -> {ln.get('to')}): {ln.get('sender')} "
                         f"{'/'.join(ln.get('signal') or [])} -> {ln.get('receiver')} {'/'.join(ln.get('receptor') or [])}"
                         f" -> {'/'.join(ln.get('response') or [])}: {c.get('verdict', '?')}. signal: "
                         f"{(c.get('signal') or {}).get('why', '')}; receptor: {(c.get('receptor') or {}).get('why', '')};"
                         f" response: {(c.get('response') or {}).get('why', '')}")
    return "\n".join(lines) or "(no links)"


def run(llm, tb, phenotype: str, items: str, attempts: list[dict], rounds: int = 2, log=print) -> dict:
    k = len(attempts)
    arms = curate(llm, "synthesis:curate", phenotype, attempts)
    log(f"curator: {len(arms)} arms")
    lineages = sorted(str(x) for x in tb.cells.obs.lineage.unique())
    readings, history, previous = [], [], ""
    for n in range(1, rounds + 2):
        readings = build(llm, f"synthesis:build{n}", phenotype, items, lineages, arms, k, previous) or readings
        checks = {(r.get("rank"), i): check_link(tb, ln) for r in readings for i, ln in enumerate(r.get("links") or [], 1)}
        ctext = check_text(readings, checks)
        legs = [c["legs"] for c in checks.values()]
        log(f"builder {n}: {len(readings)} readings, {len(legs)} links, three-leg {sum(x == 3 for x in legs)}")
        if n > rounds:
            history.append({"round": n, "checks": ctext})
            break
        crit = critique(llm, f"synthesis:critic{n}", phenotype, items, arms, readings, ctext)
        history.append({"round": n, "checks": ctext, "critic": crit})
        log(f"critic {n}: {crit.get('verdict')} ({len(crit.get('demands') or [])} demands)")
        if crit.get("verdict") == "pass":
            break
        demands = crit.get("demands") or [crit.get("assessment") or "address the weaknesses in the assessment"]
        previous = ("YOUR PREVIOUS READINGS:\n" + json.dumps(readings, ensure_ascii=False)[:30000]
                    + f"\n\nLINK CHECK (code):\n{ctext}\n\nTHE PI's DEMANDS (address each, then give the full readings):\n"
                    + "\n".join(f"- {d}" for d in demands))
    return {"arms": arms, "readings": readings, "history": history,
            "checks": {f"{a}:{b}": v for (a, b), v in checks.items()}, "attempts": k}


def text(res: dict) -> str:
    arms = {a["id"]: a for a in res["arms"]}
    k = res["attempts"]
    out = ["ARMS"] + [f"  {a['id']} [{len(set(a.get('attempts') or []))} of {k}] {a.get('title')}" for a in res["arms"]]
    for r in sorted(res["readings"], key=lambda x: x.get("rank") or 9):
        out += ["", f"READING {r.get('rank')}: {r.get('title')}", f"  {r.get('summary')}",
                f"  root: {r.get('root')} | arms: {', '.join(r.get('arms') or [])} | parallel: {', '.join(r.get('parallel') or []) or '-'}"]
        for i, ln in enumerate(r.get("links") or [], 1):
            c = res["checks"].get(f"{r.get('rank')}:{i}") or {}
            out.append(f"  link {ln.get('from')}->{ln.get('to')}: {ln.get('sender')} {'/'.join(ln.get('signal') or [])} -> "
                       f"{ln.get('receiver')} {'/'.join(ln.get('receptor') or [])} -> {'/'.join(ln.get('response') or [])}"
                       f"  [{c.get('verdict', '?')}]")
        for p in r.get("produces") or []:
            out.append(f"  produces {p.get('item')}: {str(p.get('how'))[:160]}")
        missing = [a for a in arms if len(set(arms[a].get("attempts") or [])) >= 2
                   and a not in (r.get("arms") or []) + (r.get("parallel") or [])]
        out.append(f"  key players not placed: {', '.join(missing) or 'none'}")
    last = res["history"][-1] if res["history"] else {}
    if last.get("critic"):
        out += ["", f"CRITIC (last round): {last['critic'].get('verdict')}: {last['critic'].get('assessment')}"]
    return "\n".join(out)
