"""Research report: assembled by code from records, so every statement traces to a record ID. No LLM.

Order: the integrated model (what the investigation concluded and how sure each link is), the critic's review, the
investigation itself as a question tree (question -> data pulled -> answer), required-question coverage, data limits,
the starting hypotheses, run metrics, and appendices with every tool result and finding referenced.
"""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from pathlib import Path

from mechanist import decide
from mechanist import investigate as inv
from mechanist.agents import run_items
from mechanist.findings import digest_line
from mechanist.llm import billed_cost
from mechanist.records import (
    Circuit,
    Dataset,
    Finding,
    Hypothesis,
    Objection,
    Question,
    Synthesis,
    ToolResult,
    Verification,
    role_text,
)

STATUS_ORDER = {"supported": 0, "partial": 1, "rejected": 2, "withdrawn": 3}


def hypothesis_metrics(hyps: list[Hypothesis], ver: dict[str, dict]) -> dict:
    vs = [Verification.model_validate(ver[h.id]["verification"]) for h in hyps if h.id in ver]
    objs = [Objection.model_validate(o) for h in hyps if h.id in ver for o in ver[h.id]["objections"]]
    steps = [s for v in vs for s in v.steps]
    cited = sum(len(s.valid_finding_ids) + len(s.invalid_finding_ids) for s in steps)
    invalid = sum(len(s.invalid_finding_ids) for s in steps)
    step_status = Counter(s.status for s in steps)
    return {
        "n_hypotheses": len(hyps),
        "hypothesis_status": dict(Counter(v.status for v in vs)),
        "n_steps": len(steps),
        "step_status": dict(step_status),
        "citations": cited,
        "invalid_citations": invalid,
        "overreach_steps": sum(o.kind == "overreach_level" for o in objs),
        "not_specific_steps": sum(o.kind == "not_specific" for o in objs),
        "has_non_mechanistic_alternative": any(h.non_mechanistic for h in hyps),
    }


def investigation_metrics(qs: list[Question], results: list[ToolResult], cov: list[dict],
                          answer_objs: list[Objection]) -> dict:
    n_req = len(cov)
    key = [c for c in cov if c["requirement"].get("priority", 3) == 1]
    return {
        "n_questions": len(qs),
        "by_kind": dict(Counter(q.kind for q in qs)),
        "by_status": dict(Counter(q.status for q in qs)),
        "by_asker": dict(Counter(q.asked_by for q in qs)),
        "max_chain_depth": inv.depth(qs),
        "follow_up_questions": sum(bool(q.parent_id) for q in qs),
        "tool_calls": len(results),
        "failed_tool_calls": sum(not r.ok for r in results),
        "required_questions": n_req,
        "required_asked": round(sum(bool(c["asked_by"]) for c in cov) / n_req, 3) if n_req else None,
        "required_resolved": round(sum(bool(c["resolved_by"]) for c in cov) / n_req, 3) if n_req else None,
        "key_required_resolved": round(sum(bool(c["resolved_by"]) for c in key) / len(key), 3) if key else None,
        "upstream_chains_complete": sum(bool(c.get("chain", {}).get("complete")) for c in cov),
        "candidates_judged": len({(j["question"], j["ligand"].upper()) for c in cov
                                  for j in c.get("chain", {}).get("judged", [])}),
        "candidates_by_verdict": dict(Counter(cd.verdict for q in qs for cd in q.candidates)),
        **reasoning_metrics(qs, results, cov),
        **thread_metrics(qs, results),
        "answers_observed": sum(q.conclusion == "observed" for q in qs),
        "answers_with_prior_knowledge": sum(bool(q.prior_knowledge) for q in qs),
        "open_at_end": sum(q.status == "open" for q in qs),
        "answer_citation_problems": len(answer_objs),
    }


def thread_metrics(qs: list[Question], results: list[ToolResult]) -> dict:
    """How the tool loops went: calls per thread, threads that never answered, repeated calls, follow-ups taken."""
    th = [q for q in qs if q.steps]
    if not th:
        return {}
    by_id = {r.id: r for r in results}
    calls = [sum(1 for s in q.steps if s.get("tool")) for q in th]
    return {
        "threads": len(th),
        "thread_calls_mean": round(sum(calls) / len(th), 2),
        "thread_calls_max": max(calls),
        "threads_without_answer": sum(any(s.get("no_answer") for s in q.steps) for q in th),
        "thread_repeat_calls": sum(1 for q in th for s in q.steps if s.get("repeat")),
        "threads_following_up": sum(bool(q.parent_id) for q in th),
        "threads_with_literature": sum(any((r := by_id.get(rid)) is not None and r.tool == "literature_search"
                                           for rid in q.result_ids) for q in th),
        "thread_reviews": sum(1 for q in th for s in q.steps if s.get("review")),
    }


def reasoning_metrics(qs: list[Question], results: list[ToolResult], cov: list[dict]) -> dict:
    """Disease-agnostic signs of thinking rather than sweeping: candidates weighed and rejected, verdicts backed by
    tests and by literature, ideas from outside the screen, and whether 'supported' just copies the screen's top line."""
    by_id = {r.id: r for r in results}
    by_q = {q.id: q for q in qs}
    judged = list({(j["question"], j["ligand"].upper()): j for c in cov
                   for j in c.get("chain", {}).get("judged", [])}.values())
    verdicts = [cd for q in qs for cd in q.candidates if cd.verdict != "untested"]
    screened, tops = set(), set()
    for r in results:
        if r.ok and r.tool == "upstream_screen":
            parts = (r.data or {}).get("by_tissue") or {"": r.data or {}}  # SPEC I4: each tissue's screen
            cands = [d for p in parts.values() for d in (p or {}).get("candidates", [])]
            screened |= {d["ligand"].upper() for d in cands}
            para = [d for d in cands if d.get("kind") == "paracrine"]
            if para:
                tops.add(para[0]["ligand"].upper())

    def lit(j):
        q = by_q.get(j["question"])
        return q is not None and any((r := by_id.get(rid)) is not None and r.ok and r.tool == "literature_search"
                                     for x in inv._thread(q, qs) for rid in x.result_ids)
    supported = [j for j in judged if j["verdict"] == "supported"]
    sizes = [len(r.args["gene"]) if isinstance(r.args.get("gene"), list) else 1 for r in results
             if r.tool in ("gene_profile", "gene_by_state")]
    return {
        "candidates_weighed": len(verdicts),
        "candidates_rejected_or_weakened": sum(cd.verdict in ("rejected", "weakened") for cd in verdicts),
        "verdicts_backed_by_test": round(len(judged) / len(verdicts), 3) if verdicts else None,
        "verdicts_with_literature": sum(lit(j) for j in judged),
        "candidates_outside_screen": sum(cd.ligand.upper() not in screened for cd in verdicts) if screened else None,
        "supported_equal_screen_top": (round(sum(j["ligand"].upper() in tops for j in supported) / len(supported), 3)
                                       if supported and tops else None),
        "largest_gene_query": max(sizes, default=0),
    }


def synthesis_metrics(syn: Synthesis | None, objs: list[Objection]) -> dict:
    if syn is None:
        return {"present": False}
    return {"present": True, "links": len(syn.links), "links_by_evidence": dict(Counter(lk.evidence for lk in syn.links)),
            "has_disease_link": bool(syn.disease_link.strip()), "open_questions": len(syn.open_questions),
            "experiments": len(syn.experiments), "competing_explanations": len(syn.competing_explanations),
            "unexamined_links": sum(not lk.question_ids for lk in syn.links),
            "link_depth_mean": (round(sum(lk.depth for lk in syn.links if lk.depth) / max(1, sum(1 for lk in syn.links
                                                                                          if lk.depth)), 2)
                                if any(lk.depth for lk in syn.links) else None),
            "links_with_disease_linkage": sum(bool(lk.disease_linkage and "not searched" not in lk.disease_linkage.lower())
                                              for lk in syn.links),
            "link_citation_problems": sum(o.kind == "invalid_citation" for o in objs)}


def llm_usage(run_dir: Path) -> dict:
    log = run_dir / "llm_calls.jsonl"
    if not log.exists():
        return {"calls": 0}
    rows = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    return {"calls": len(rows), "models": sorted({r["model"] for r in rows}),
            "prompt_chars": sum(r.get("prompt_chars", 0) for r in rows),
            "prompt_tokens": sum((r.get("usage") or {}).get("prompt_tokens", 0) for r in rows),
            "completion_tokens": sum((r.get("usage") or {}).get("completion_tokens", 0) for r in rows),
            "seconds": round(sum(r.get("seconds", 0) for r in rows), 1),
            "cost_usd": round(sum(billed_cost(r.get("usage") or {}, r.get("model", "")) for r in rows), 2),
            "accounts": dict(Counter((r.get("usage") or {}).get("account") for r in rows
                                                 if (r.get("usage") or {}).get("account"))),
            "models_used": sorted({(r.get("usage") or {}).get("model") for r in rows} - {None}),
            # calls a safety classifier refused and the API's server-side fallback answered with another model
            "substituted_calls": [{"tag": r["tag"], "requested": (r.get("usage") or {}).get("model"),
                                   "served_by": r["usage"]["served_by"]}
                                  for r in rows if (r.get("usage") or {}).get("served_by")]}


def substitution_lines(run_dir: Path) -> list[str]:
    """Report section: every call answered by a fallback model after a refusal."""
    subs = llm_usage(run_dir).get("substituted_calls") or []
    if not subs:
        return []
    by: dict[str, list[str]] = {}
    for x in subs:
        by.setdefault(x["served_by"], []).append(x["tag"])
    lines = ["## Calls answered by a fallback model", "",
             (f"{len(subs)} calls were refused by the requested model's safety classifier and answered by the API's "
              f"server-side fallback. The answers below came from the model named, not the requested one."), ""]
    for model, tags in by.items():
        lines.append(f"- **{model}** ({len(tags)}): " + ", ".join(f"`{t}`" for t in tags))
    return lines + [""]


def _ids(ids: list[str]) -> str:
    return f" [{', '.join(ids)}]" if ids else ""


def _tree(qs: list[Question], results: dict[str, ToolResult]) -> list[str]:
    kids: dict[str | None, list[Question]] = {}
    ids = {q.id for q in qs}
    for q in qs:
        kids.setdefault(q.parent_id if q.parent_id in ids else None, []).append(q)
    out: list[str] = []

    def walk(q: Question, level: int):
        pad = "  " * level
        who = f"{q.asked_by}, round {q.round}" if q.round else q.asked_by
        about = ", ".join(q.cells + q.genes)
        out.append(f"{pad}- **{q.id}** `{q.kind}`{f' ({about})' if about else ''} — {q.text} _({who})_")
        if q.why:
            out.append(f"{pad}  - _why this thread:_ {q.why}")
        if q.steps:  # a thread: the reasoning before each call, then what the call returned
            for k, st in enumerate(q.steps, 1):
                r = results.get(st.get("result_id") or "")
                got = ("" if r is None else f" → {r.id}: " + (r.summary.splitlines()[0][:200] if r.ok
                                                             else f"FAILED: {r.summary[:140]}"))
                act = f"`{st['tool']}`" if st.get("tool") else "answer"
                out.append(f"{pad}  - step {k}, {act}: _{st.get('thought', '')[:400]}_{got}")
        else:
            for rid in q.result_ids:
                r = results.get(rid)
                if r:
                    first = r.summary.splitlines()[0][:220] if r.ok else f"FAILED: {r.summary[:160]}"
                    out.append(f"{pad}  - data {r.id} `{r.tool}`: {first}")
        if q.status == "open":
            out.append(f"{pad}  - **open** — not answered")
        else:
            out.append(f"{pad}  - **{q.status}** ({q.conclusion}): {q.answer}{_ids(q.answer_ids)}")
        if q.prior_knowledge:
            out.append(f"{pad}  - _background the model brought in (unsourced):_ " + "; ".join(q.prior_knowledge))
        if q.follow_ups:
            out.append(f"{pad}  - _raised:_ " + " | ".join(q.follow_ups[:3]))
        for k in kids.get(q.id, []):
            walk(k, level + 1)

    for q in kids.get(None, []):
        walk(q, 0)
    return out


GATED = (("dossier", "reviews", "1 Pathology dossier"), ("check", "reviews", "2 Do we see the pathology?"),
         ("candidates", "reviews", "3 Candidates"), ("linkage", "reviews", "6a Disease linkage"),
         ("experiment", "reviews", "8 Experiments"), ("therapy", "reviews", "9 Therapeutic hypotheses"),
         ("novelty", "reviews", "10 Novelty and publishability"), ("drylab", "reviews", "7a Dry-lab completion"),
         ("revise", "final_reviews", "6 Integrated model"), ("circuits", "reviews", "7 Circuits"))


EDGE_ARROW = {"observed": "==>", "likely": "-->", "analogy": "-.->", "speculative": "-.->"}


def _node(name: str, ids: dict[str, str]) -> str:
    if name not in ids:
        ids[name] = f"n{len(ids) + 1}"
    return ids[name]


def circuits_section(ctx: dict) -> list[str]:
    """Stage 7, the final model: each proposed circuit with a diagram (edge style = how it is known)."""
    cs = [Circuit.model_validate(c) for c in (ctx.get("circuits") or {}).get("circuits") or []]
    if not cs:
        return []
    L = ["## Final model: proposed circuits", "", (
        "With the facts settled (the evidence ledger below), the hypothesizer proposed complete circuits that could "
        "produce the disease as seen. Edges: thick = observed in this dataset, solid = likely (the data point to it, "
        "untested), dotted = published analogy or speculation. These are hypotheses for the experiments to decide."), ""]
    circ = ctx.get("circuits") or {}
    if circ.get("consensus"):
        k = len(circ.get("attempts") or [])
        L += [(f"Merged from {k} independent attempts on the same evidence: support says how many proposed each "
               "circuit. What recurs is the model; what one attempt alone proposed is an alternative or a lead to "
               "chase."), ""]
    for c in cs:
        L += [f"### {c.rank}. {c.title}" + (f" (support: {c.support})" if c.support else ""), "", c.summary, ""]
        if c.root:
            L += [f"**Root, and why here and not in the comparators:** {c.root}", ""]
        if c.edges:
            ids: dict[str, str] = {}
            lines = ["```mermaid", "graph LR"]
            for e in c.edges:
                a, b = _node(e.source, ids), _node(e.target, ids)
                label = (e.via or "").replace('"', "'").replace("|", "/")[:40]
                lab = f'|"{label} ({e.status})"|' if label else f'|"{e.status}"|'
                lines.append(f"  {a}{EDGE_ARROW.get(e.status, '-.->')}{lab}{b}")
            lines += [f'  {v}["{k.replace(chr(34), chr(39))[:60]}"]' for k, v in ids.items()] + ["```", ""]
            L += lines
            L += ["| From | Via | To | Known as | Ids | Note |", "|---|---|---|---|---|---|"]
            L += [f"| {e.source} | {e.via} | {e.target} | {e.status} | {', '.join(e.ids) or '—'} | {e.note} |"
                  for e in c.edges] + [""]
        if c.roles:
            L += ["**What the cells are doing:**", "", "| Cell | State | Role | What it does | Known as | Ids |",
                  "|---|---|---|---|---|---|"]
            L += [f"| {r.cell} | {r.state or '—'} | {r.role.replace('_', ' ')} | {r.does} | {r.status}"
                  + (f" ({r.support} attempts)" if r.support else "") + f" | {', '.join(r.ids) or '—'} |"
                  for r in c.roles] + [""]
        for title, items in (("Loops", c.loops), ("Not used, and why", c.unused)):
            if items:
                L += [f"**{title}:**", ""] + [f"- {x}" for x in items] + [""]
        if c.phenotype:
            L += ["**How it produces the disease:**", ""] + [f"- {p.get('item', '')}: {p.get('how', '')}"
                                                             for p in c.phenotype] + [""]
        if c.predictions:
            L += ["**Predictions that tell it apart:**", ""] + [
                f"- {p.get('test', '')} → {p.get('expects', '')} ({'this dataset' if p.get('in_this_data') else 'needs new data'})"
                for p in c.predictions] + [""]
        if c.analogue:
            L += [f"**Closest published circuit:** {c.analogue}", ""]
        if c.confidence:
            L += [f"Confidence: {c.confidence}", ""]
    rk = (ctx.get("circuits") or {}).get("ranking")
    if rk:
        L += [f"**What would change the ranking:** {rk}", ""]
    objs = (ctx.get("circuits") or {}).get("objections") or []
    if objs:
        L += ["Verifier notes on the edge tags:", ""] + [f"- {o['text'] if isinstance(o, dict) else o.text}"
                                                         for o in objs] + [""]
    attempts = (ctx.get("circuits") or {}).get("attempts") or []
    if len(attempts) > 1:
        L += ["### Every attempt, as it stood (including alternatives that did not recur)", ""]
        for at in attempts:
            L += [f"#### Attempt {at.get('attempt')}", "", f"*Ranking:* {at.get('ranking', '')}", ""]
            for c in at.get("circuits") or []:
                L += [f"**{c.get('rank')}. {c.get('title', '')}**", "", c.get("summary", ""), ""]
                if c.get("root"):
                    L += [f"*Root:* {c['root']}", ""]
                edges = c.get("edges") or []
                if edges:
                    L += ["| From | Via | To | Known as | Ids |", "|---|---|---|---|---|"]
                    L += [f"| {e.get('source', '')} | {e.get('via', '')} | {e.get('target', '')} | {e.get('status', '')} | "
                          f"{', '.join(e.get('ids') or []) or '—'} |" for e in edges] + [""]
                if c.get("confidence"):
                    L += [f"*Confidence:* {c['confidence']}", ""]
    leads = (ctx.get("circuits") or {}).get("leads") or []
    if leads:
        L += ["### Leads found by one attempt only", "", ("Observations a single attempt used and the others did not: "
                                                          "worth chasing, not yet part of the model."), ""]
        L += [f"- {x.get('text', '')} ({', '.join(map(str, x.get('ids') or [])) or 'no id'}; attempt {x.get('attempt', '?')})"
              for x in leads] + [""]
    return L


def staged_gates(ctx: dict) -> dict:
    """Per stage: PI reviews, how the stage closed, and the progress counts the PI gave."""
    out = {}
    for key, field, name in GATED:
        rv = (ctx.get(key) or {}).get(field) or []
        if rv:
            out[name] = {"reviews": len(rv), "closed_by": rv[-1].get("closed_by"),
                         "new_tests": sum(r.get("new_tests", 0) for r in rv),
                         "new_testable_predictions": sum(r.get("new_testable_predictions", 0) for r in rv)}
    pr = (ctx.get("chase") or {}).get("pi_reviews") or []
    if out and pr:
        out["4 Chase"] = {"reviews": len(pr), "closed_by": (ctx.get("chase") or {}).get("stop") or "?",
                          "new_tests": sum(r.get("new_tests", 0) for r in pr),
                          "new_testable_predictions": sum(r.get("new_testable_predictions", 0) for r in pr)}
    return dict(sorted(out.items()))


def _staged_sections(ctx: dict, syn: Synthesis | None, gates: dict, design: str = "cohort") -> list[str]:
    L = ["## The PI's gates", "", "| Stage | Reviews | Closed by | New tests | New testable predictions |",
         "|---|---|---|---|---|"]
    L += [f"| {k} | {g['reviews']} | {g['closed_by']} | {g['new_tests']} | {g['new_testable_predictions']} |"
          for k, g in gates.items()]
    last = [((ctx.get(k) or {}).get(f) or [{}])[-1] for k, f, _ in GATED]
    L += [""] + [f"- **{name}**: {r.get('assessment', '')}" for (_, _, name), r in zip(GATED, last) if r.get("assessment")]
    if syn is not None:
        steps = [(i, st) for i, lk in enumerate(syn.links, 1) for st in lk.steps]
        if steps:
            L += ["", "### Chain steps by kind", "", "| Link | Kind | Step | Ids | Test |", "|---|---|---|---|---|"]
            L += [f"| {i} | {st.kind} | {st.claim} | {', '.join(st.ids) or '—'} | {st.test or '—'} |" for i, st in steps]
        if any(lk.involved or lk.specific for lk in syn.links):
            L += ["", "### Involved vs specific", "", ("Involved: changed against healthy tissue (part of the pathology). "
                  "Specific: different from the related comparator disease. Involved but shared is still a real "
                  "driver."), "", "| Link | Involved (vs healthy) | Specific (vs comparator) |", "|---|---|---|"]
            L += [f"| {lk.source} → {lk.mediator} → {lk.target} | {lk.involved or '—'} | {lk.specific or '—'} |"
                  for lk in syn.links]
        if syn.phenotype_fit:
            items = {i: (sec, t) for i, sec, t in run_items(ctx, design)}
            counts = Counter(f.verdict for f in syn.phenotype_fit)
            L += ["", "### How the model accounts for the disease", "", (
                  "Each item of the stage 1 dossier (from the literature), as the final model accounts for it: "
                  + ", ".join(f"{counts.get(v, 0)} {v.replace('_', ' ')}" for v in
                              ("explained", "consistent", "contradicted", "not_testable"))
                  + (f"; {len(set(items) - {f.item for f in syn.phenotype_fit})} not accounted for." if items else ".")),
                  "", "| Item | Kind | What is known | Verdict | Through | Why |", "|---|---|---|---|---|---|"]
            for f in syn.phenotype_fit:
                sec, txt = items.get(f.item.strip().upper(), ("—", "(not a dossier item)"))
                L.append(f"| {f.item} | {sec} | {txt[:180]} | {f.verdict.replace('_', ' ')} | "
                         f"{'; '.join(f.links) or '—'} | {f.reason} |")
        if syn.best_guesses:
            L += ["", "### Best guesses where the data ran out", "", ("Evidence rungs: 1 a perturbation (published or at "
                  "the bench), 2 a separating test here, 3 an association within one sample, 4 a correlation across "
                  "samples, 5 plausibility alone. Runs before 31 October 2026 used 1 a separating test here, 2 an "
                  "association, 3 a correlation, 4 published work, 5 plausibility."), ""]
            for bg in syn.best_guesses:
                L.append(f"**{bg.step}**")
                L += [f"{c.rank}. {c.explanation} (rung {c.evidence_rung or '?'}; {c.confidence or 'confidence not given'})"
                      + (f": {c.evidence}" if c.evidence else "") + (f" [{', '.join(c.ids)}]" if c.ids else "")
                      for c in sorted(bg.candidates, key=lambda c: c.rank)]
                if bg.decisive_test:
                    L.append(f"   - would decide: {bg.decisive_test}")
                L.append("")
        if syn.alternatives:
            L += ["", "### Ranked hypotheses", "", f"Confidence in the lead model: **{syn.confidence or '—'}**", ""]
            for a in sorted(syn.alternatives, key=lambda a: a.rank):
                L += [f"{a.rank}. **{a.title}** ({a.confidence or '—'}): {a.summary}"]
                if a.evidence_for:
                    L.append(f"   - for: {'; '.join(a.evidence_for)}")
                if a.evidence_against:
                    L.append(f"   - against: {'; '.join(a.evidence_against)}")
        if syn.experiments_planned and not any("tests" in e for e in syn.experiments_planned):
            L += experiments_section(ctx)
    lk = (ctx.get("linkage") or {}).get("links") or []
    if lk:
        L += ["", "## Disease linkage (each link across medicine)", "", ("Literature and Open Targets, per link: this "
              "disease, the diseases it occurs with, related diseases, the same state in other tissues, genetics and "
              "therapy. Other studies, not evidence about these samples."), ""]
        for x in lk:
            L += [f"**{x['link']}**: {x['suggests']}", ""]
            L += [f"- *{f['aspect']}*: {f['text']} [{', '.join(f['ids'])}]" for f in x["findings"]] + [""]
    dos = (ctx.get("dossier") or {}).get("dossier")
    if dos:
        from mechanist.agents import check_text, dossier_text
        L += ["", "## Stage 1: pathology dossier", "", dossier_text(dos)]
        if (ctx.get("check") or {}).get("summary"):
            L += ["", "## Stage 2: do we see the pathology?", "", check_text(ctx["check"]["summary"])]
    return L + [""]


def build(cfg, ctx: dict, run_dir: Path) -> tuple[str, dict]:
    ds = Dataset.model_validate(ctx["load"])
    fs = {f["id"]: Finding.model_validate(f) for f in ctx["findings"]["findings"]}
    hsrc = "single" if cfg.mode == "single" else "candidates" if ctx.get("candidates") else "generate"
    hyps = [Hypothesis.model_validate(h) for h in (ctx[hsrc]["hypotheses"] if hsrc == "candidates" else ctx[hsrc])]
    hyps += [Hypothesis.model_validate(h) for h in (ctx.get("scout") or {}).get("new_hypotheses", [])]
    ver = {r["hypothesis_id"]: r for r in ctx["verify_r0"] + (ctx.get("scout") or {}).get("verification", [])}
    inv_d = ctx.get("chase") or ctx["investigate"]
    qs = [Question.model_validate(q) for q in inv_d["questions"]]
    results = {r["id"]: ToolResult.model_validate(r) for r in inv_d["results"]}
    cov = inv_d["coverage"]
    answer_objs = [Objection.model_validate(o) for o in inv_d.get("answer_objections", [])]
    syn_d = ctx.get("revise") or ctx["synthesize"]
    qs += [Question.model_validate(q) for q in syn_d.get("final_questions", [])]  # stage 6 demands chased
    for r in syn_d.get("final_results", []) + (ctx.get("experiment") or {}).get("results", []):
        results.setdefault(r["id"], ToolResult.model_validate(r))
    syn = Synthesis.model_validate(syn_d["synthesis"]) if syn_d.get("synthesis") else None
    if syn is not None and (ctx.get("experiment") or {}).get("experiments"):
        syn.experiments_planned = ctx["experiment"]["experiments"]  # designed on the final ranked hypotheses
    syn_objs = [Objection.model_validate(o) for o in syn_d.get("objections", [])]
    crit = ctx.get("critique")
    scout = ctx.get("scout") or {}

    m = {"study": ds.study, "disease": cfg.disease, "mode": cfg.mode, "model": cfg.llm.model or cfg.llm.backend,
         "findings_total": len(fs), "starting_hypotheses": hypothesis_metrics(hyps, ver),
         "investigation": investigation_metrics(qs, list(results.values()), cov, answer_objs),
         "synthesis": synthesis_metrics(syn, syn_objs), "llm": llm_usage(run_dir)}
    if scout.get("results") or scout.get("assessments"):
        papers = {p["pmid"] for r in scout.get("results", []) for p in (r.get("data") or {}).get("papers", [])}
        m["scout"] = {"searches": len(scout.get("results", [])),
                      "failed_searches": sum(not r["ok"] for r in scout.get("results", [])),
                      "papers": len(papers),
                      "assessments": dict(Counter(a["support"] for a in scout.get("assessments", []))),
                      "unverified_assessments": sum(not a["verified"] for a in scout.get("assessments", [])),
                      "new_hypotheses": len(scout.get("new_hypotheses", []))}
    lit_results = [r for r in results.values() if r.tool == "literature_search" and r.ok]
    m["investigation"]["literature_searches"] = len(lit_results)
    m["investigation"]["answers_from_literature"] = sum(q.conclusion == "literature" for q in qs)
    gates = staged_gates(ctx)
    if gates:
        m["gates"] = gates
        if syn is not None:
            kinds = Counter(st.kind for lk in syn.links for st in lk.steps)
            m["synthesis"]["step_kinds"] = dict(kinds)
            m["synthesis"]["alternatives"] = len(syn.alternatives)
            m["synthesis"]["best_guesses"] = len(syn.best_guesses)
            m["synthesis"]["experiments_planned"] = len(syn.experiments_planned)
        dos = (ctx.get("dossier") or {}).get("dossier") or {}
        m["dossier"] = {"items": sum(len(v) for k, v in dos.items() if k != "novelty_leads"),
                        "novelty_leads": len(dos.get("novelty_leads") or []),
                        "dropped_unbacked": (ctx.get("dossier") or {}).get("dropped", 0),
                        "searches": len((ctx.get("dossier") or {}).get("results", []))}
    if crit:
        m["critic"] = {"verdict": crit.get("verdict"), "objections": len(crit.get("objections", [])),
                       "questions": len(crit.get("questions", []))}

    L: list[str] = []
    L += [f"# Mechanist investigation — {ds.study}, {cfg.disease} ({cfg.mode}-agent)", "",
          ("> **Research hypotheses only.** Not clinical conclusions, not evidence of causality, and not treatment "
          "recommendations. All evidence is single-cell transcript abundance."), "",
          (f"Run `{run_dir.name}` · {dt.date.today().isoformat()} · model `{m['model']}` · "
          f"{len(qs)} questions · {len(results)} data queries"), ""]

    L += answer_section(ctx, cfg.disease)
    L += decision_section(ctx)
    circ = circuits_section(ctx)
    L += circ
    dry = drylab_section(ctx)
    L += dry + ([""] if dry else [])
    neg = ruled_out_section(ctx)
    L += neg + ([""] if neg else [])
    if circ and (ctx.get("experiment") or {}).get("experiments") and any("tests" in e for e in ctx["experiment"]["experiments"]):
        L += experiments_section(ctx) + [""]
    L += therapy_section(ctx) + ([""] if (ctx.get("therapy") or {}).get("hypotheses") else [])
    nov = novelty_section(ctx)
    L += nov + ([""] if nov else [])
    L += ["## Evidence ledger (the grounded model behind the circuits)" if circ else "## Integrated model", ""]
    if syn is None:
        L += ["_No usable synthesis was produced._", ""]
    else:
        L += [f"### {syn.title}", "", syn.summary, "",
              ("Each arrow is an inference. What transcript data can show is whether the source expresses the mediator "
              "and whether the target expresses its receptor or response genes."), "",
              ("| # | From | Mediator | To | Mediator in source | Receptor/response in target | Status | Depth | Data | "
              "Questions | Note | Disease linkage |"), "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        L += [f"| {i} | {lk.source} | {lk.mediator} | {lk.target} | {lk.mediator_in_source} | "
              f"{lk.receptor_in_target} | **{lk.evidence}** | {lk.depth or '—'}/7 | {', '.join(lk.ids) or '—'} | "
              f"{', '.join(lk.question_ids) or '**unexamined**'} | {lk.note} | {lk.disease_linkage or '—'} |"
              for i, lk in enumerate(syn.links, 1)]
        L += ["", ("Depth is the highest level of the PI ladder the link reached: 1 real, 2 where, 3 regulation, "
                   "4 signal, 5 upstream of the sender, 6 downstream, 7 disease linkage.")]
        L += ["", f"**Link to the disease:** {syn.disease_link or '—'}", ""]
        for title, items in (("Competing explanations", syn.competing_explanations),
                             ("Open questions", syn.open_questions),
                             ("Experiments that would decide", syn.experiments)):
            if items:
                L += [f"**{title}:**", ""] + [f"- {x}" for x in items] + [""]
        if syn_objs:
            L += ["Verifier notes on the model:", ""] + [f"- `{o.kind}` ({o.target}): {o.text}" for o in syn_objs] + [""]

    if gates:
        L += _staged_sections(ctx, syn, gates, cfg.design)
    reviews = (ctx.get("chase") or {}).get("pi_reviews") or []
    if len(reviews) > 1:
        L += ["## PI review rounds", "", ("| Round | Verdict | Signed off | Demands | New tests | New predictions | "
              "Shallowest links |"), "|---|---|---|---|---|---|---|"]
        for rv in reviews:
            shallow = sorted([d for d in rv.get("depth", []) if isinstance(d.get("level"), int)],
                             key=lambda d: d["level"])[:3]
            L.append(f"| {rv['round']} | {rv.get('verdict')} | {'yes' if rv.get('sign_off') else 'no'} | "
                     f"{rv.get('demands')} | {rv.get('new_tests', '—')} | {rv.get('new_testable_predictions', '—')} | "
                     + "; ".join(f"{d.get('link')} ({d.get('level')})" for d in shallow) + " |")
        L.append("")
    if crit:
        L += ["## Critic review (of the first model; its questions were chased before revision)", "",
              f"Verdict: **{crit.get('verdict')}**", ""]
        for o in crit.get("objections", []):
            ob = Objection.model_validate(o)
            L.append(f"- `{ob.kind}` ({ob.target}): {ob.text}{_ids(ob.finding_ids)}"
                     + ("" if ob.valid else " **— cites evidence that does not exist**"))
        L.append("")

    if scout.get("assessments") or scout.get("new_hypotheses"):
        L += ["## Prior work (literature scout)", "",
              ("Searches of PubMed abstracts and curated databases before the data investigation. Literature describes "
               "other studies; it proposes, the data investigation tests."), "",
              "| Hypothesis | Step | Prior work | Results | PMIDs | Quote / note |", "|---|---|---|---|---|---|"]
        for a in scout.get("assessments", []):
            quote = f"“{a['quote']}” " if a.get("quote") else ""
            L.append(f"| {a['hypothesis_id']} | {a['step_id']} | **{a['support']}**"
                     f"{'' if a['verified'] else ' (unverified)'} | {', '.join(a['result_ids']) or '—'} | "
                     f"{', '.join(a['pmids']) or '—'} | {quote}{a['note']} |")
        if scout.get("new_hypotheses"):
            L += ["", "New hypotheses suggested by the reading (tested in the investigation below):", ""]
            for h in scout["new_hypotheses"]:
                chain = "; ".join(f"{st['source_cell']} → {st['mediator']}"
                                  + (f" → {st['target_cell']}" if st.get("target_cell") else "") for st in h["steps"])
                L.append(f"- **{h['id']}** {h['title']} — {chain} (from {', '.join(h['inspired_by'])}; PMID "
                         f"{', '.join(h['pmids']) or '—'})")
        L.append("")

    reg = inv.step_registry(qs)
    if reg:
        L += ["## Causal steps", "", ("Every question names the causal step it works on. Exhausted: the data could not "
              "settle the step; its decisive observation is the experiment."), "",
              "| Step | Questions | Tests tried | Exhausted | Would be settled by |", "|---|---|---|---|---|"]
        L += [f"| {st['id']} {st['label']} | {', '.join(f'{i} ({s})' for i, s in st['questions'])} | "
              f"{', '.join(st['tools']) or '—'} | {'yes' if st['exhausted'] else 'no'} | "
              f"{st['decisive'][-1] if st['decisive'] else '—'} |" for st in reg]
        dfr = (ctx.get("chase") or {}).get("deferred") or []
        if dfr:
            L += ["", "Asks for an exhausted step that named no new kind of test (not run; their best guesses stand):", ""]
            L += [f"- {d['step']} ({d['asked_by']}): {d['text'][:300]}" for d in dfr]
        L.append("")
    L += ["## Investigation", "", ("Each question, the data pulled to answer it, and the answer. Indented questions "
          "follow from the one above."), ""]
    L += _tree(qs, results) or ["_No questions were asked._"]
    if answer_objs:
        L += ["", "Verifier notes on answers:", ""] + [f"- `{o.kind}` ({o.target}): {o.text}" for o in answer_objs]

    L += ["", "## Required questions", "", "Priority 1 = key mediator of a starting hypothesis.", "",
          "| Priority | Kind | Question | Asked | Resolved |", "|---|---|---|---|---|"]
    for c in cov:
        r = c["requirement"]
        chain = ""
        if c.get("chain"):
            st = c["chain"]["steps"]
        if c.get("chain", {}).get("premise_failed"):
            chain = " (premise fails: the gene is not elevated in this cell)"
        elif c.get("chain"):
            chain = (" (chain: regulators " + ("✓" if st["regulators"] else "✗") + " → receptor routes "
                     + ("✓" if st["routes"] else "✗") + " → receptor on the cell "
                     + (f"✓ {len(c['chain']['receptors_on_cell'])}" if st["receptor_on_cell"] else "✗")
                     + " → ligands that differ in the disease "
                     + (f"✓ {len(c['chain']['ligands_profiled'])}" if st["ligand_profiled"] else "✗")
                     + (" → candidates judged and tested " + ("✓ " + "; ".join(
                         f"{j['ligand']}{'@' + j['sender'] if j['sender'] else ''} {j['verdict']} ({j['question']})"
                         for j in c["chain"].get("judged", [])) if st["candidate_judged"] else "✗")
                        if "candidate_judged" in st else "") + ")")
        if c.get("function_chain"):
            fc, fs = c["function_chain"], c["function_chain"]["steps"]
            chain = (" (chain: states " + ("✓" if fs["states"] else "✗") + " → changes against the comparators "
                     + ("✓" if fs["changes"] else "✗") + " → program read " + ("✓" if fs["program"] else "✗")
                     + (" → competing roles judged " + ("✓ " + "; ".join(
                         f"{j['role'].replace('_', ' ')} {j['verdict']} ({j['question']})" for j in fc["judged"])
                         if fs["roles_judged"] else "✗") if "roles_judged" in fs else "") + ")")
        L.append(f"| {r.get('priority', 3)} | {r['kind']} | {r['text']}{chain} | {', '.join(c['asked_by']) or '**no**'} | "
                 f"{', '.join(c['resolved_by']) or '**no**'} |")

    L += ["", "## Data and its limits", "", "| Group | Samples | n |", "|---|---|---|"]
    tissues = ctx["load"].get("tissues") or {None: {"groups": ds.groups}}  # SPEC I4: each tissue's groups
    L += [f"| {g}{f' ({t})' if t else ''} | {', '.join(s)} | {len(s)} |"
          for t, d in tissues.items() for g, s in d["groups"].items()]
    L += [""] + [f"- {c}" for c in ds.caveats]
    chance = ctx["findings"].get("chance_separations") or {}
    if chance:
        L += ["- chance: full sample separations expected across the scanned genes by chance alone: "
              + "; ".join(f"{k} ≈ {v}" for k, v in chance.items())]
    if cfg.disease_phenotype:
        L += [f"- phenotype given to the agents (configuration, not data): {cfg.disease_phenotype}"]
    L += ["", "Source files:", ""] + [f"- `{f.path}` (sha256 {f.sha256[:12]})" for f in ds.files]

    if ctx.get("panel"):
        L += ["", "## Specialist panel", "", ("Each specialist proposed hypotheses independently (high temperature); "
              "the PI merged them (low temperature). Origin shows whose ideas each starting hypothesis carries."), ""]
        for who, hs in ctx["panel"].items():
            L.append(f"- **{who}**: " + ("; ".join(h["title"] for h in hs) or "no usable proposal"))
    L += ["", "## Starting hypotheses", ""]
    for h in sorted(hyps, key=lambda h: (STATUS_ORDER.get(ver.get(h.id, {}).get("verification", {}).get("status"), 9),
                                         h.id)):
        v = ver.get(h.id)
        st = v["verification"]["status"] if v else "?"
        tag = " · non-mechanistic" if h.non_mechanistic else ""
        chain = "; ".join(f"{s.source_cell} → {s.mediator}" + (f" → {s.target_cell}" if s.target_cell else "")
                          for s in h.steps)
        chain += (" · roles: " + role_text(h.roles)) if h.roles else ""
        origin = f" (from {', '.join(h.origin)})" if h.origin else ""
        L.append(f"- **{h.id}** {h.title}{origin} — checked against findings: **{st}**{tag}. {chain}")

    L += [""] + substitution_lines(run_dir)
    L += ["", "## Run metrics", "", "```json", json.dumps(m, indent=1), "```", "",
          "## Appendix A — data queries", ""]
    for r in results.values():
        L += [f"**{r.id}** `{r.tool}({json.dumps(r.args)})`" + ("" if r.ok else " — failed"), "", "```",
              r.summary, "```"] + ([f"_caveats: {'; '.join(r.caveats)}_"] if r.caveats else []) + [""]
    cited = sorted({i for q in qs for i in q.answer_ids if i.startswith("F")}
                   | {i for lk in (syn.links if syn else []) for i in lk.ids if i.startswith("F")}
                   | {fid for r in ver.values() for s in r["verification"]["steps"] for fid in s["valid_finding_ids"]})
    L += ["## Appendix B — findings referenced", ""]
    L += [f"- {digest_line(fs[i])}" + (f"  \n  per sample: {fs[i].per_sample}" if fs[i].per_sample else "")
          for i in cited if i in fs]
    return "\n".join(L) + "\n", m


def experiments_section(ctx: dict) -> list[str]:
    """Experiments ranked by code (how much the circuits disagree on the outcome, then tier), with each circuit's
    predicted outcome; older runs (one prediction text per explanation) are shown as they were written."""
    ex = (ctx.get("experiment") or {})
    exps = ex.get("experiments") or []
    if not exps:
        return []
    if not any("tests" in e for e in exps):  # written before the circuits-based stage
        L = ["", "### Experiments", "", ("| Link | Precedent | Model | Perturbation | Readout | What each explanation "
                                       "predicts |"), "|---|---|---|---|---|---|"]
        for e in sorted(exps, key=lambda e: e.get("priority") or 9):
            prec = "; ".join(f"{p['what']} [{', '.join(p['ids'])}]" for p in e.get("precedent") or []) or "—"
            pred = "; ".join(f"{p.get('explanation')}: {p.get('expects')}" for p in e.get("predictions") or [])
            L.append(f"| {e.get('link')} | {prec} | {e.get('model')} | {e.get('perturbation')} | {e.get('readout')} | "
                     f"{pred or '—'} |")
        return L
    ranks = sorted({p["circuit"] for e in exps for p in e.get("predictions") or []})
    L = ["", "### Experiments that would decide between the circuits", "",
         ("Ranked by code: first by how much the circuits disagree on the outcome (weighted by their support), then by "
          "the cheapest tier that decides. M ids are the missing links each experiment tests."), "",
         "| # | Experiment | Tests | Tier | " + " | ".join(f"Circuit {r}" for r in ranks) + " |",
         "|---|---|---|---|" + "---|" * len(ranks)]
    for e in exps:
        pr = {p["circuit"]: p["outcome"] for p in e.get("predictions") or []}
        L.append(f"| {e.get('rank')} | **{e.get('title') or e.get('perturbation', '')[:60]}**: {e.get('perturbation')}; "
                 f"readout {e.get('readout')} | {', '.join(e.get('tests') or []) or '—'} | {e.get('tier') or '—'} | "
                 + " | ".join(pr.get(r, "—") for r in ranks) + " |")
    if ex.get("not_testable"):
        L += ["", "Not testable with feasible experiments: " + "; ".join(f"{x['id']} ({x['why']})"
                                                                        for x in ex["not_testable"])]
    if ex.get("uncovered"):
        L += ["", f"Missing links left without an experiment: {', '.join(ex['uncovered'])}."]
    return L


def therapy_section(ctx: dict) -> list[str]:
    """Therapeutic hypotheses for research, not recommendations: drugs from Open Targets lookups, with stage, action
    and evidence level set by code."""
    th = ctx.get("therapy") or {}
    hs = th.get("hypotheses") or []
    if not hs and not th.get("pathways"):
        return []
    L = ["", "## Therapeutic hypotheses (research only, not recommendations)", "",
         ("Drugs acting on the circuits' steps, from Open Targets lookups that ran. Clinical stage, action and evidence "
          "level are set by code from the lookup. A hypothesis that depends on an untested link (M id) should wait for "
          "that link's experiment."), "",
         "| # | Drug | Target | Evidence | Action | Circuits | Breaks | Should fail under | Depends on |",
         "|---|---|---|---|---|---|---|---|---|"]
    for h in hs:
        L.append(f"| {h['rank']} | {h['drug']} | {h['target']} | {h['level']} ({h['stage'] or '?'}) | "
                 f"{', '.join(h['actions']) or '?'}{'' if h['blocks'] else ' (not a blocker)'} | "
                 f"{', '.join(map(str, h['circuits'])) or '—'} | {h['breaks']} | "
                 f"{', '.join(map(str, h['fails_under'])) or '—'} | {', '.join(h['depends_on']) or '—'} |")
    if th.get("pathways"):
        L += ["", "**Pathways the circuits converge on** (weight: summed support of the circuits carrying them):", ""]
        L += [f"- {p['name']} ({p['weight']}): {', '.join(p['genes'])}; drugs: {', '.join(p['drugs']) or 'none checked'}"
              + (f". {p['note']}" if p.get("note") else "") for p in th["pathways"]]
    return L


NOVELTY_WORDS = {"known_in_disease": "known in this disease", "known_elsewhere": "known elsewhere only",
                 "partly_known": "partly known", "not_found": "not found", "contested": "contested (see objections)"}
VERDICT_WORDS = {"known": "known", "incremental": "incremental", "new_combination": "new combination of known pieces",
                 "new": "new", "ready": "ready", "needs_validation": "needs validation", "not_yet": "not yet"}


def _papers(cs: list[dict], n: int = 3) -> str:
    return "; ".join(f"PMID {c['pmid']} ({c.get('year') or '?'})" for c in cs[:n]) or "—"


def novelty_section(ctx: dict) -> list[str]:
    """Stage 10: what is new and what is publishable, from a literature sweep code ran over every piece of the
    circuits and the senior author's reading of it. Every cited paper was returned by a search that ran."""
    nv = ctx.get("novelty") or {}
    if not nv.get("pieces"):
        return []
    pub = nv.get("publishability") or {}
    L = ["", "## Novelty and publishability", "",
         (f"Code searched every piece of the circuits (whole circuits, links, genes) with and without "
          f"'{', '.join(nv.get('disease_terms') or [])}'; the senior author read the results, searched further "
          f"(recent work: {nv.get('since')} on) and graded each piece. Every paper below was returned by a logged search; "
          f"a quote that was not verbatim, or a PMID the search did not return, was dropped "
          f"({len(nv.get('dropped') or [])} dropped)."), ""]
    if pub:
        L += [f"**Verdict: {VERDICT_WORDS.get(pub.get('verdict'), pub.get('verdict'))}.** {pub.get('why', '')}", ""]
        if pub.get("story"):
            L += [f"> {pub['story']}", ""]
        if pub.get("minimal_package"):
            L += [f"Minimal experiment package: {', '.join(pub['minimal_package'])}."]
        if pub.get("venue"):
            L += [f"Fits: {pub['venue']}"]
        if pub.get("gaps"):
            L += ["", "Gaps:"] + [f"- {g}" for g in pub["gaps"]]
        L += [""]
    if nv.get("claims"):
        L += ["### Publishable claims", "", "| # | Claim | Novelty | Rests on | Reviewers will ask | Experiments | Risk |",
              "|---|---|---|---|---|---|---|"]
        L += [f"| {c['rank']} | {c['claim']} | {c['novelty'].replace('_', ' ')} | {', '.join(c['pieces']) or '—'} | "
              f"{'; '.join(c['reviewers_will_ask']) or '—'} | {', '.join(c['experiments']) or '—'} | {c['risk'] or '—'} |"
              for c in nv["claims"]]
        L += [""]
    if nv.get("circuits"):
        L += ["### Each circuit as a whole", "", "| Circuit | Verdict | What the whole adds | Closest prior work |",
              "|---|---|---|---|"]
        L += [f"| {c['rank']} | {VERDICT_WORDS.get(c['verdict'], c['verdict'])} | {c['new_in_whole'] or '—'} | "
              f"{_papers(c['closest_prior'])} |" for c in nv["circuits"]]
        L += [""]
    L += ["### The pieces", "", ("Abstracts: how many match the piece's search (co-mention, not a report). "
                                 "Status: the senior author's reading, checked by code; 'code' means the author did not "
                                 "assess it and the sweep's reading stands."), "",
          "| Piece | Kind | Genes | Circuits | Abstracts | Status | Prior work | Note |", "|---|---|---|---|---|---|---|---|"]
    for p in nv["pieces"]:
        sw = p.get("sweep") or {}
        note = "; ".join(x for x in (p.get("note"), p.get("flag")) if x)
        L.append(f"| {p['id']} | {p['kind'].replace('_', ' ')} | {' + '.join(p['genes'])} | "
                 f"{', '.join(map(str, p['circuits']))} | {sw.get('hits', '?')} | "
                 f"{NOVELTY_WORDS.get(p['status'], p['status'])}{' (code)' if p.get('by', '').startswith('code') else ''} | "
                 f"{_papers(p.get('prior') or [])} | {note or '—'} |")
    if nv.get("recent"):
        L += ["", "### Recent work to cite or watch", ""]
        L += [f"- PMID {c['pmid']} ({c.get('year')}): {c['title']}. \"{c['quote']}\" {c.get('context', '')}"
              for c in nv["recent"]]
    if nv.get("objections"):
        L += ["", "Code objections: " + " ".join(nv["objections"])]
    return L


def lean(e: dict) -> str:
    """Where a set-aside explanation stands: still a candidate worth testing, or set aside on bench results or the literature."""
    return {"set_aside": "set aside", "candidate": "still a candidate"}.get(e.get("standing") or "", "no call made")


NOVELTY_WORDS = {"new": "new", "new_in_disease": "new in this disease", "new_combination": "a new combination"}


def contrast_table(rows: list[dict], groups: tuple[str, str, str]) -> list[str]:
    """One row per measure: the disease, the chosen comparator and normal skin, side by side."""
    if not rows:
        return []
    d, c, n = groups
    return ([f"| What it means | Measure | {d} | {c} | {n} | Results |", "|---|---|---|---|---|---|"]
            + [f"| {r.get('plain') or '—'} | {r['measure']} | {r['disease'] or '—'} | {r['comparator'] or '—'} | "
               f"{r['normal'] or 'not measured'} | {', '.join(r['ids']) or '—'} |" for r in rows] + [""])


# one layout per kind of finding: a positive result argues from what was seen; a negative one from what the premise
# predicts and what was seen instead; an exploratory one says what is unknown and how to find out
KIND_LAYOUT = {
    "positive": (("What we see", "observed"), ("Why it holds", "so")),
    "negative": (("If the premise were true", "expected"), ("What we see instead", "observed"), ("So", "so")),
    "exploratory": (("What we see", "observed"), ("Why it matters", "so")),
}
KIND_WORDS = {"positive": "Finding", "negative": "Ruled against", "exploratory": "Lead"}


def page_groups(load: dict, case: str | None) -> tuple[dict, dict]:
    """The page's groups in reading order (disease, comparators, reference) and, for a run over several tissues,
    each tissue's own ordered groups (SPEC I4). With tissues the flat groups carry their tissue in the name."""
    def order(d):
        groups, ref = d.get("groups") or {}, d.get("reference_group")
        dz = case if case in groups else next(iter(groups), "")
        keep = [dz] + [g for g in groups if g not in (dz, ref)] + ([ref] if ref in groups else [])
        return {g: groups[g] for g in keep if g in groups}
    if not load.get("tissues"):
        return order(load), {}
    by = {t: order(d) for t, d in load["tissues"].items()}
    return {f"{g} ({t})": s for t, d in by.items() for g, s in d.items()}, by


def _groups(ctx: dict, case: str | None = None) -> tuple[str, str, str]:
    """(disease, comparators, reference) column heads. The stored groups are in name order, so the disease is the
    run's `disease` (`case`), not the first name."""
    load = ctx.get("load") or {}
    if load.get("tissues"):  # SPEC I4: each tissue's comparators and reference, tagged
        parts = load["tissues"]
        others = [f"{g} ({t})" for t, d in parts.items() for g in d.get("groups") or {}
                  if g not in (case, d.get("reference_group"))]
        refs = [f"{d['reference_group']} ({t})" for t, d in parts.items() if d.get("reference_group")]
        return case or "Disease", " / ".join(others) or "Comparator", " / ".join(refs) or "Normal"
    names = list((load.get("groups") or {}).keys())
    ref = load.get("reference_group") or ""
    disease = case if case in names else names[0] if names else "Disease"
    others = [g for g in names if g not in (disease, ref)]
    return disease, " / ".join(others) or "Comparator", ref or "Normal"


BASIS_WORDS = {"bench": "the lab's bench results", "literature": "a published finding", "clinical": "a clinical response",
               "data_for": "these data, in its favour", "data_against": "a controlled test against the other",
               "timing": "established timing", "story": "it explains the phenotype more completely"}


def decision_section(ctx: dict) -> list[str]:
    """How the order behind the answer was decided (docs/SPEC.md, section A): the mechanisms in the decided order,
    each pair with its winner, what the choice rests on and what would flip it, and the challenger's test."""
    d = (ctx.get("ruled_out") or {}).get("decision") or {}
    if not (d.get("order") or d.get("unheard") or d.get("pairs")):
        return []
    by_key = {c["key"]: c for c in d.get("contenders") or []}

    named = decide.names(d)

    def name(k):  # by its title; a contender without one by the name it has everywhere else (Q8), never by nothing
        return (by_key.get(k) or {}).get("title") or named.get(k, k)

    def say(t):  # Q8: a role's sentence with seat labels replaced by the mechanisms' names
        return decide.in_words(t, named)

    def basis(g):  # a basis of the PI's fixed list (A6), in words
        return BASIS_WORDS.get(g, g)
    not_heard = ("Not heard, so not ranked (the advocate's write-up could not be used; still candidates, and their "
                 "absence from the order says nothing against them): " + "; ".join(name(k) for k in d.get("unheard") or []) + ".")
    asked = (("Every pair of the mechanisms that were heard" if d.get("unheard") else "Every pair of mechanisms")
             + " was put to the PI with one question: only one can go to the bench first, which? "
             "Each pair was asked in both seats, so that the first seat is no advantage. An evidence basis counts only "
             "when the roles' material carries it: a quoted bench result or paper, results of this run, or a test "
             "against the other mechanism that had a positive control. A choice made on argument alone is marked.")
    if not d.get("order"):  # A7: fewer than two advocates heard (no pair was asked), or no pair won
        L = ["## How the order was decided", "",
             (f"{asked} {decide.no_order_words(d)} What came of each pair is listed below." if d.get("pairs") else
              f"{decide.no_order_words(d)} So no pair was put to the PI.")]
        L += [""] if d.get("pairs") else []  # the list of pairs follows; any other paragraph brings its own blank line
    else:
        L = ["## How the order was decided", "", f"{asked} Last place is still a candidate.", "",
             "| # | Mechanism | From | Pairs won | Its brief carries |", "|---|---|---|---|---|"]
    level = decide.level_of(d)  # A7: mechanisms the pairs did not order hold one place between them
    for n, k in enumerate(d.get("order") or [], 1):
        c, b = by_key.get(k) or {}, (d.get("briefs") or {}).get(k) or {}
        src = (f"circuit {c.get('rank')}" if c.get("source") == "circuit" and c.get("rank") is not None
               else f"entry {c['entry']}" if c.get("entry") else "-")
        L.append(f"| {f'{d['order'].index(level[k][0]) + 1}=' if k in level else n} | {name(k)} | {src} | "
                 f"{(d.get('wins') or {}).get(k, 0)} | "
                 f"{', '.join(BASIS_WORDS.get(g, g) for g in b.get('grounds') or []) or 'argument only'} |")
    L += [""] if d.get("order") else []
    if d.get("order") and level:
        L += [('Mechanisms marked "=" are level: the pairs between them did not order them, and their order in the '
               "table decides nothing."), ""]
    backed = decide.backed_words(d, name)  # E11: which mechanism the bench result supports, and who tied it to it
    if backed:
        L += ([] if L[-1] == "" else [""]) + ["**The bench result.** " + " ".join(backed), ""]
    # E11: said once, and only where it decided: a reply that stands, or an asking of first place
    if any(x.get("rule") for x in list(decide.latest_replies(d.get("decisions")).values()) + decide.first_rows(d)):
        L += [("**The bench rule.** Between a mechanism that the lab's bench result supports and one that it does not, a "
               "choice of the second stands only on evidence against the first. What speaks for the second does not put "
               "it ahead: such an asking goes to the first, and the PI's own choice is shown with it."), ""]
    f = d.get("first") or {}
    out = d.get("unheard") or []
    if out and d.get("order"):  # A7: a seated mechanism was compared with nothing
        k = len(d["order"])
        lead = decide.lead_words(f, d["order"], name)  # as the askings of the top pair went
        L += [(f"**First place is open.** {k} of the {k + len(out)} seated mechanisms were compared. Not compared, "
               f"because no write-up of its advocate could be used: {'; '.join(name(x) for x in out)}. "
               f"{lead} only among the {k} compared; a mechanism that was not compared holds no "
               "place, high or low."), ""]
    if f.get("pair"):  # A7: the askings of the pair at the top
        a, b = f["pair"]
        n, won = f.get("askings", 0), f.get("won") or {}
        alone, left = f.get("story_alone") or 0, decide.left_out_words(f)  # A6, and the replies that were no asking
        # E11: an asking the bench rule decided is not a choice of the PI, and is not written as one
        r, rule = f.get("ruled") or 0, decide.ruled_words(f, decide.first_rows(d), name, basis)
        flips = decide.first_place_flips(d)
        settle = "; ".join(f"when it chose {name(k)}: {decide.pair_in_words(flips[k]['flip'], flips[k], named)}"
                           for k in (a, b) if k in flips)
        settle = f" What the PI said would make it choose the other: {settle}" if settle else ""
        again = (f"Among the {len(d['order'])} compared, the first two were put to the PI again: " if out else
                 "**First place.** The first two were put to the PI again: ")
        if f.get("firm") and r:
            L += [(f"{again}{name(a)} is ahead of {name(b)} in all {n} askings of that pair, {n - r or 'none'} by the "
                   "PI's choice" + (f" ({alone} of them on argument alone, with no evidence basis)" if alone else "")
                   + f" and {r} by the bench rule." + (f" {left}" if left else "") + f" {rule}" + settle), ""]
        elif f.get("firm"):
            L += [(f"{again}it named {name(a)} ahead of {name(b)} in all {n} askings of that pair"
                   + (f" ({alone} of the {n} on argument alone, with no evidence basis)" if alone else "") + "."
                   + (f" {left}" if left else "")), ""]
        else:
            none = n - won.get(a, 0) - won.get(b, 0)
            L += [(f"**First place is not separated.** Of {n} askings of the first two, "
                   + (f"{name(a)} came first {_times(won.get(a, 0))} and {name(b)} {_times(won.get(b, 0))}"
                      + (f" ({_times(none)} the choice rested on nothing the material carries)" if none else "") if r else
                      f"the PI chose {name(a)} {_times(won.get(a, 0))} and {name(b)} {_times(won.get(b, 0))}"
                      + (f" ({_times(none)} its choice rested on nothing the material carries)" if none else "")) + "."
                   + (f" {_times(alone).capitalize()} it chose on argument alone, with no evidence basis." if alone else "")
                   + ((f" In the pair itself no asking went to {name(a)} on a basis that counts: it is listed first by the order of the table "
                       f"({decide.ORDER_WORDS})." if r else
                       f" In the pair itself the PI never named {name(a)} on a basis that counts: it is listed first by the order of the table "
                       f"({decide.ORDER_WORDS}).") if not won.get(a) and won.get(b) else "")
                   + (f" {left}" if left else "") + (f" {rule}" if rule else "") +
                   " The order of these two in the table decides nothing between them." + settle), ""]
    rests = decide.rests_on(d, name, basis, say)  # E12: what that first place rests on, and what a bench result leaves open
    if rests:
        L += [f"**What first place {'among those compared ' if out else ''}rests on.** " + " ".join(rests), ""]
    latest = decide.latest_replies(d.get("decisions"))
    for p in d.get("pairs") or []:
        x = latest.get((p["a"], p["b"])) or {}
        if p["result"] in by_key:
            other = p["b"] if p["result"] == p["a"] else p["a"]
            why, flip = decide.pair_in_words(x.get("why"), x, named), decide.pair_in_words(x.get("flip"), x, named)
            o = latest.get((p["b"], p["a"])) or {}  # E11: the pair's other asking
            too = o.get("rule")
            both, one, the_other, other_asking = decide.asking_words(decide.asked_again(d, p["a"], p["b"]))
            if x.get("rule"):  # the PI's reason and its "flip" are about the mechanism it chose, and are headed so
                own = ("argument alone: " if o.get("story_alone") else "") + ", ".join(basis(g) for g in o.get("basis") or [])
                L.append(f"- **{name(p['result'])}** before {name(other)}: by the bench rule"
                         + (f" in {both}" if too else
                            f" in {one} (in {the_other} the PI itself chose {name(p['result'])}, on {own})")
                         + f": {decide.ruled_choice([x], name, basis)}. "
                         f"*The PI's reason for {name(other)}:* {why or decide.NO_REASON} "
                         f"*What it said would make it choose {name(p['result'])}:* {flip or decide.NO_REASON}")
                continue
            L.append(f"- **{name(p['result'])}** before {name(other)}: "
                     + ("on argument alone: " if x.get("story_alone") else "") +
                     f"{', '.join(basis(g) for g in x.get('basis') or [])}"
                     + (f"; in {other_asking} by the bench rule (the PI chose {name(other)} there)" if too else "")
                     + f". {why} *Would flip it:* {flip or 'not given'}")
        else:  # E11: with an asking of the rule's, said per asking ("named different winners" would be untrue)
            rule = decide.ruled_split(x, latest.get((p["b"], p["a"])), name, basis,
                                      again=decide.asked_again(d, p["a"], p["b"]))
            L.append(f"- {name(p['a'])} and {name(p['b'])}: " + (
                f"{rule[0].lower()}{rule[1:]} No order from this pair." if rule else
                "the two askings named different winners; no order from this pair." if p["result"] == "split"
                else "no choice on a basis that counts; no order from this pair."))
    ch = d.get("challenge") or {}
    if ch.get("rival"):
        # headed by what it is: after it there may be no leader left (A7); which way it went is said in words (Q8)
        went, said = decide.challenge_went(ch, name), say(ch.get("text"))
        L += ["", " ".join(x for x in (
            (f"**The challenger's test.** What would put {name(ch['rival'])} ahead of {name(ch['leader'])}: "
             f"{say(ch.get('observation', ''))}"),
            (f"Tested in these data, {went}" + (f": {said}" if said else ".")) if went else said,
            "" if ch.get("counts") else f"This moved nothing: {say(ch.get('note')) or 'the test was not run'}.",
            decide.level_then_words(ch, name), decide.lost_again_words(d)) if x)]  # A5: no leader at a level top
    elif ch.get("leader"):  # L4: said, so its absence is not read as a leader that was tested
        L += ["", " ".join(x for x in (
            f"**The challenger's test.** None was made: {say(ch.get('note')) or 'no rival was named'}.",
            decide.level_then_words(ch, name)) if x)]
    if d.get("unheard"):
        L += ["", not_heard]
    if d.get("unseated"):
        still = [u["claim"] for u in d["unseated"] if u.get("rests_on") != decide.ARTIFACT]
        L += ["", "Not at the table, still candidates: " + "; ".join(still) + "."] if still else []
        art = [u["claim"] for u in d["unseated"] if u.get("rests_on") == decide.ARTIFACT]
        L += ["", "Explanations that are not biology (site, batch, depth, capture), left to the checks and not at the "
              "table: " + "; ".join(art) + "."] if art else []
    return L + [""]


def answer_section(ctx: dict, case: str | None = None) -> list[str]:
    """The submitter's question answered, then what is new (docs/BETS.md): each with a committed call, how sure, why,
    what would prove it wrong, the cheapest test and a contrast with the comparator and normal skin."""
    ro = ctx.get("ruled_out") or {}
    new, ans = ro.get("whats_new") or [], ro.get("answers") or []
    if not new and not ans:
        return []
    g = _groups(ctx, case)
    L = []
    if ans:
        L += ["## Our answer", ""]
    for a in ans:
        L += [f"### {a['question']}", "", f"**{a['answer']}**", ""] + ([a["why_first"], ""] if a.get("why_first") else [])
        L += [f"{i}. {w['text']}" + (f" ({', '.join(w['ids'])})" if w["ids"] else "") for i, w in enumerate(a["why"], 1)]
        if a.get("cheapest_test"):
            L += ["", f"**Next test.** {a['cheapest_test']}"]
        if a.get("kill"):
            L += ["", f"- **We are wrong if:** {a['kill']}"]
        L += [""] + contrast_table(a.get("contrast") or [], g)
        if a.get("checked"):
            L += ["Checked in this data:", ""] + [f"- {x['what']}: {x['result']} ({', '.join(x['ids'])})"
                                                  for x in a["checked"]] + [""]
        if a.get("runners_up"):
            label = "Competing explanations" if decide.first_unsettled(ro.get("decision")) else "Next in line:"
            L += [label, ""] + [f"{i}. {r['answer']}" + (f" {r['why_lower']}" if r.get("why_lower") else "")
                                          + (f" Test that splits it from our answer: {r['splits']}" if r.get("splits") else "")
                                          for i, r in enumerate(a["runners_up"], 1)] + [""]
        if a.get("against"):
            L += [f"**Evidence against.** {a['against']}", ""]
    if new:
        L += ["## What's new", ""]
        for w in new:
            kind = w.get("kind") or "exploratory"
            L += [f"### {KIND_WORDS[kind]}: {w['claim']}", "",
                  f"*{NOVELTY_WORDS.get(w['novelty'], w['novelty'])}*. {w['why_new']}", ""]
            L += [f"**{k}.** {w[f]}" for k, f in KIND_LAYOUT[kind] if w.get(f)] + [""]
            L += contrast_table(w["contrast"], g)
            if w.get("checked"):
                L += ["Checked in this data:", ""] + [f"- {x['what']}: {x['result']} ({', '.join(x['ids'])})"
                                                      for x in w["checked"]] + [""]
            later = "How to find out" if kind == "exploratory" else "Still to test, outside this data"
            L += [f"- **{k}:** {w[f]}" for k, f in (("We are wrong if", "kill"), (later, "cheapest_test")) if w.get(f)] + [""]
    return L


NEGATIVE_WORDS = {"ruled_out": "Ruled out", "weakened": "Argued against here, still a candidate",
                  "not_shown": "Not shown either way", "reinstated": "Reinstated"}
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
# A8, E3: what the verdict of a placed entry rests on. A verdict that stands on a quoted passage (the entry's
# test_kind is "bench" or "literature" and it keeps the passage, `inv.check_ruled_out`) does not say what this
# tissue could show. A verdict read down to "not shown" keeps the kind of test and no passage: it rests on none.
VERDICT_RESTS = {"": "The verdict here says only what this tissue could show.",
                 "bench": "The verdict here rests on a passage quoted from the researcher's bench results.",
                 "literature": "The verdict here rests on a passage quoted from a published paper."}


def _times(n: int) -> str:
    return {0: "never", 1: "once", 2: "twice"}.get(n, f"{n} times")


def place_words(p: dict) -> str:
    """A8. Where a seated mechanism came in the decided order, in words; "" when it holds no place. The two of a top
    pair that is not separated (A7) are both joint first. Mechanisms the pairs did not order are level: they hold
    one place between them, and that is what is said."""
    n, of = (p or {}).get("place"), (p or {}).get("of")
    if not n:
        return ""
    if (p or {}).get("level"):
        lo, hi = p["level"]
        others = f"{hi - lo} other{'' if hi - lo == 1 else 's'}"
        return (f"joint first with {others}" if lo == 1 else
                f"level with {others} in places {lo} {'and' if hi - lo == 1 else 'to'} {hi}") + (
                    f" of the {of} mechanisms compared (the pairs did not order them)")
    if (p or {}).get("tied"):
        return f"joint first of the {of} mechanisms compared (the first two could not be separated)"
    return f"{ORDINALS[n - 1] if n <= len(ORDINALS) else f'number {n}'} of the {of} mechanisms compared"


def ruled_out_section(ctx: dict) -> list[str]:
    """Stage 7b: every explanation the run argued against, why, on what data, and whether that data could have shown
    it. Grouped by the verdict the stress test left: ruled out, not shown either way, reinstated."""
    ro = ctx.get("ruled_out") or {}
    es = ro.get("entries") or []
    if not ro.get("items"):
        return []
    L = ["", "## Ruled out, and why", "",
         (f"Every explanation the run argued against ({len(ro['items'])}: starting hypotheses, cell roles, ledger links "
          f"the circuits set aside, ranked alternatives, candidate inducers, dry-lab tests that went against a circuit) "
          f"was stress-tested in the data: the right cells, the comparator disease, enough donors and cells to have "
          f"shown an effect, and no control that removes the effect being tested. With one or two disease samples, "
          f"no test in this data rules an explanation out: **ruled out** means the researcher's bench results or a "
          f"published paper argue against it; **not shown either way** means the data are silent, or argue against "
          f"it without bench or literature behind them; **argued against here** means a test in this data went "
          f"against it and showed it could have seen the effect (a positive control): it ranks lower and stays a "
          f"candidate; **reinstated** means the stress test supports it after all."),
         ""]
    for v in inv.NEGATIVE_VERDICTS:
        group = [e for e in es if e["verdict"] == v]
        if not group:
            continue
        L += [f"### {NEGATIVE_WORDS[v]} ({len(group)})", ""]
        for e in group:
            L += [f"**{e['id']}. {e['claim']}** — {lean(e)}; {e['kind']}, recorded as {e['recorded']} ({e['source']})"
                  + (f"; stress test {e['question_id']}" if e.get("question_id") else ""), ""]
            if place_words(e.get("place")):  # A8: the place is the comparison's; the verdict rests on something else
                L += [(f"*In the comparison of mechanisms behind the answer, this one came {place_words(e['place'])}. "
                       f"{VERDICT_RESTS.get(e.get('test_kind') if e.get('quote') else '', VERDICT_RESTS[''])}*"), ""]
            elif (e.get("place") or {}).get("heard"):  # fewer than two advocates were heard, or no pair was won
                L += [("*This mechanism was seated for the comparison and was heard, but no order was decided (why is "
                       "said under \"How the order was decided\"). That says nothing for or against it.*"), ""]
            elif e.get("place"):
                L += [("*This mechanism was seated for the comparison and not heard, so it holds no place in the order; "
                       "that says nothing against it.*"), ""]
            if e.get("because"):
                L += [e["because"], ""]
            if e.get("tests"):
                L += ["| Test | Found | Results |", "|---|---|---|"]
                L += [f"| {t['what']} | {t['result']} | {', '.join(t['ids'])} |" for t in e["tests"]] + [""]
            # A8: nothing was put in the place of the first-placed mechanism, nor of either of a top pair not
            # separated, nor of any of those level at the top (their place is 1)
            first = (e.get("place") or {}).get("place") == 1 or bool((e.get("place") or {}).get("tied"))
            L += [f"- **{k}:** {e[f]}" for k, f in (("Could the data have shown it", "power"),
                                                     ("Supported instead", "instead"),
                                                     ("What would bring it back", "would_revive"))
                  if e.get(f) and not (first and f == "instead")] + [""]
    left = [it for it in ro["items"] if it["id"] not in {e["id"] for e in es}]
    if left:
        L += ["### Not stress-tested", ""] + [f"- {it['id']}. {it['claim']} — {it['recorded']} ({it['source']})"
                                              for it in left] + [""]
    if ro.get("objections"):
        L += ["Checks by code: " + " ".join(ro["objections"]), ""]
    return L


def drylab_section(ctx: dict) -> list[str]:
    """Stage 7a: every analysis of this dataset the run named but did not do, and what each found once run."""
    dl = ctx.get("drylab") or {}
    if not dl.get("candidates"):
        return []
    cand = {c["id"]: c for c in dl["candidates"]}
    L = ["", "## Settled in the data after the circuits (dry-lab completion)", "",
         (f"Code collected {len(dl['candidates'])} places where the run named an analysis it did not do (missing links, "
          f"decisive observations the investigators said this data can make, 'untested' notes in the circuits and "
          f"step cards, the PI's demands). The analyst ran {len(dl.get('tests') or [])} of them as tests with the full "
          f"data toolset, found {len(dl.get('answered') or [])} already answered, and called "
          f"{len(dl.get('not_in_data') or [])} not answerable in this dataset."
          + (f" Not accounted for: {', '.join(dl['unaccounted'])}." if dl.get("unaccounted") else "")), ""]
    if dl.get("readout"):
        L += ["| Test | Settles | Question | Verdict | Finding | Bears on | Results |", "|---|---|---|---|---|---|---|"]
        L += [f"| {a['test']} | {', '.join(a['tests']) or '—'} | {a['question']} | {a['verdict']} | {a['finding'] or '—'} | "
              + ("; ".join(f"circuit {b['circuit']} {b['outcome']}" for b in a["bears_on"]) or "—")
              + f" | {', '.join(a['ids'][:8]) or '—'} |" for a in dl["readout"]]
    ch = [c for c in dl.get("changes") or [] if c.get("edge")]
    moves = [c for c in dl.get("changes") or [] if c.get("rank_to")]
    if moves:
        L += ["", "**The tests changed the ranking:** " + "; ".join(
            f"circuit {c['rank_from']} is now {c['rank_to']} ({', '.join(c['tests'])})" for c in moves) + "."]
    if ch or dl.get("change_text"):
        L += ["", "**How the tests changed the circuits** (the circuits above are shown as regraded):", ""]
        if dl.get("change_text"):
            L += [dl["change_text"], ""]
        if ch:
            L += ["| Circuit | Step | Status | Tests | Outcome | Note |", "|---|---|---|---|---|---|"]
            L += [f"| {c.get('rank_now', c['circuit'])} | {c['step']} | {c['from']} → {c['to']} | {', '.join(c['tests'])} | "
                  f"{', '.join(c['outcome'])} | {c['note']} |" for c in ch]
        if dl.get("regrade_objections"):
            L += ["", "Regrade checks: " + " ".join(dl["regrade_objections"])]
    if dl.get("not_in_data"):
        L += ["", "Not answerable in this dataset:", ""]
        L += [f"- {x['id']} ({cand.get(x['id'], {}).get('source', '')}): {cand.get(x['id'], {}).get('text', '')[:200]} "
              f"— {x['why']}" for x in dl["not_in_data"]]
    if dl.get("objections"):
        L += ["", "Code objections: " + " ".join(dl["objections"][:12])]
    return L
