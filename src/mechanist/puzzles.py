"""Phase 1 of the redesign (docs/REDESIGN.md): what a run sets out to explain.

Code lists the differences that set the disease apart from every other group (the comparator and normal tissue), each
shown per sample. The model reads them against the field's account (the dossier, D01...) and the expectations the
data check did not see (M01...), says which are known and whether their cause is known, and writes the 3-5 puzzles
most worth explaining as "why" questions. Code checks every citation and decides the class (PZ1-PZ5)."""

from __future__ import annotations

from mechanist import agents
from mechanist.synthesis import _ask

MAX_PUZZLES = 5
MAX_CANDIDATES = 8  # nominated, then searched; an affirmation drops out and the next takes its place




def _fmt(v) -> str:
    return f"{float(v):.1f}" if isinstance(v, (int, float)) else str(v)


def describe(lineage: str, gene: str, direction: str, rows: list[dict], disease: str, groups: dict[str, list[str]],
             gap: float | None = None) -> str:
    """One difference in words (PZ1): beyond every sample of every other group (as Toolbox.striking and separated
    composition rows find it), with each sample's value from the findings rows, labelled by the study's own groups."""
    others = [g for g in groups if g != disease]
    head = f"{lineage} {gene} {direction} in {disease}, beyond every {' and '.join(others)} sample"
    vals = {}
    for r in rows:
        vals.update(r.get("per_sample") or {})
    if not vals:
        return head + (f" (gap {gap:.1f} points of % expressing; per-sample values not in the findings scan)"
                       if gap is not None else " (per-sample values not in the findings scan)")
    parts = [f"{g} " + ", ".join(f"{s} {_fmt(vals[s])}" for s in ss if s in vals)
             for g, ss in sorted(groups.items(), key=lambda kv: kv[0] != disease) if any(s in vals for s in ss)]
    return f"{head}. Per sample: " + "; ".join(parts)


def differences(striking: list[dict], findings: list[dict], disease: str, groups: dict[str, list[str]]) -> list[dict]:
    """The differences the run may explain: genes beyond every other group (Toolbox.striking, by gap and by fold) and
    cell or state shares separated from every other group, each with its per-sample text."""
    by = {}
    for r in findings:
        if r.get("case") == disease and r.get("separated"):
            by.setdefault((r.get("kind"), r.get("cell_type"), r.get("feature"), r.get("direction")), []).append(r)
    refs = {g for g in groups if g != disease}
    out = []
    for s in striking:
        rows = by.get(("expression", s["lineage"], s["gene"], s["direction"]), [])
        out.append({"lineage": s["lineage"], "gene": s["gene"], "direction": s["direction"], "gap": s.get("gap"),
                    "by": s.get("by", "gap"),
                    "text": describe(s["lineage"], s["gene"], s["direction"], rows, disease, groups, s.get("gap"))})
    for (kind, ln, feat, d), rows in sorted(by.items(), key=lambda kv: str(kv[0])):
        if kind == "composition" and {r["reference"] for r in rows} >= refs:
            out.append({"lineage": ln, "gene": feat, "direction": d, "gap": None, "by": "composition",
                        "text": describe(ln or "", feat, d, rows, disease, groups)})
    for i, x in enumerate(out, 1):
        x["id"] = f"X{i:02d}"
    return out


def _cls(known, cause) -> str:
    return "affirmation" if known and cause else "open" if known else "surprise"


def frame(llm, tag: str, diffs: list[dict], items: list[tuple[str, str, str]], missing: list[dict], phenotype: str,
          question: str, search=None, disease_terms: list[str] | None = None, programs=None, disease: str = "",
          others: list[str] | None = None) -> dict:
    """The model's reading, checked: classes from real citations (PZ2), the candidates' papers searched and read
    (PZ2a; search(query, n) -> (text, {"papers": [...]}), the run's literature tool), puzzles from real ids and never
    from affirmations (PZ3), the submitter's question first (PZ4), each missing expectation marked (PZ5)."""
    dids = {i for i, _s, _t in items}
    ms = [{"id": f"M{k:02d}", "text": str(m.get("text", "") if isinstance(m, dict) else m)} for k, m in
          enumerate(missing, 1)]
    user = "\n\n".join([
        f"Disease phenotype (study configuration, not data): {phenotype or '(not given)'}",
        *([f"THE SUBMITTER'S QUESTION (answered first; the puzzles serve it): {question}"] if question else []),
        "WHAT SETS THE DISEASE APART IN THESE CELLS (beyond every sample of the comparator and of normal tissue):\n"
        + "\n".join(f"{x['id']} {x['text']}" for x in diffs),
        "WHAT THE FIELD KNOWS (the dossier):\n" + "\n".join(f"{i} [{s}] {t[:400]}" for i, s, t in items),
        "EXPECTED BUT NOT SEEN IN THESE DATA (the data check):\n" + ("\n".join(f"{m['id']} {m['text'][:400]}"
                                                                        for m in ms) or "(none)")])
    ans = _ask(llm, tag, agents.PUZZLES_SYSTEM, user) or {}
    said = {d.get("id"): d for d in ans.get("differences") or [] if isinstance(d, dict)}
    out_d = []
    for x in diffs:
        d = said.get(x["id"], {})
        known = d.get("known") if d.get("known") in dids else None
        cause = d.get("cause_known") if d.get("cause_known") in dids else None
        out_d.append({**x, "known": known or cause, "cause_known": cause, "class": _cls(known or cause, cause)})
    cls = {x["id"]: x["class"] for x in out_d}
    marks = {m.get("id"): m for m in ans.get("missing") or [] if isinstance(m, dict)}
    out_m = []
    for m in ms:
        k = marks.get(m["id"], {})
        out_m.append({**m, "kind": k.get("kind") if k.get("kind") in ("puzzle", "limit") else "unmarked",
                      "why": str(k.get("why") or "")})
    mk = {m["id"]: m["kind"] for m in out_m}
    lineage = {x["id"]: x["lineage"] for x in out_d}
    feature = {x["id"]: str(x["gene"]) for x in out_d}
    cands = []
    for p in ans.get("puzzles") or []:
        if not isinstance(p, dict) or not str(p.get("why") or "").strip():
            continue
        why = str(p["why"]).strip()
        ids = [i for i in list(p.get("from") or []) + list(p.get("context") or []) if i in cls or i in mk]
        if not ids or (cls.get(ids[0]) or mk.get(ids[0])) in ("affirmation", "limit"):
            continue
        obs = ids[0]  # one observation (PZ3); the question must name it, so it cannot be swapped for a framing
        if obs in feature and feature[obs].lower() not in why.lower():
            continue
        ctx = [i for i in dict.fromkeys(ids[1:]) if i in lineage and i != obs
               and lineage.get(i) == lineage.get(obs)][:3]
        cands.append({"id": "", "why": why, "from": [obs], "context": ctx, "papers": []})
        if len(cands) >= MAX_CANDIDATES:
            break
    terms = [t for t in (disease_terms or ans.get("disease_terms") or []) if str(t).strip()]
    if search is not None and cands:
        _literature(llm, tag, cands, out_d, feature, search, terms)
    if programs is not None:
        _programs(cands, out_d, programs, disease, others or [])
    cls = {x["id"]: x["class"] for x in out_d}
    ps = [{"id": "", "why": question, "from": [], "class": "question"}] if question else []
    for c in cands:
        k = cls.get(c["from"][0]) or mk.get(c["from"][0])
        if k == "affirmation":
            continue
        ps.append({**c, "class": k})
        if len(ps) >= MAX_PUZZLES + bool(question):
            break
    for i, p in enumerate(ps, 1):
        p["id"] = f"P{i}"
    return {"differences": out_d, "missing": out_m, "disease_terms": terms,
            "literature": "searched" if search is not None else "not searched", "puzzles": ps}


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _programs(cands, out_d, programs, disease, others) -> None:
    """PZ6: where code finds a strong program around a candidate's (raised) gene, the program is the puzzle, asked in
    fixed words that name only the genes; the model's question is kept as `asked`."""
    by = {x["id"]: x for x in out_d}
    for c in cands:
        x = by.get(c["from"][0])
        if not x or x["direction"] != "up":
            continue
        try:
            prog = programs(x["lineage"], x["gene"])
        except Exception as exc:  # noqa: BLE001  no program found is the safe reading; the failure is marked
            c["program_error"] = f"{type(exc).__name__}: {exc}"
            continue
        if not prog:
            continue
        if not prog.get("members"):
            if prog.get("partners"):
                c["partners"] = list(prog["partners"])
                c["enrichment"] = prog.get("enrichment")
            continue
        ln, g, ms = x["lineage"], x["gene"], list(prog["members"])
        c["asked"], c["program"] = c["why"], [g] + ms
        c["enrichment"] = prog.get("enrichment")
        c["why"] = (f"Why do {disease} {ln} cells switch on {g} together with {_and(ms)} in the same cells, when "
                    f"{' and '.join(others)} {ln} cells do not?")


def _literature(llm, tag, cands, out_d, feature, search, terms) -> None:
    """PZ2a: each candidate observation searched with the disease, the papers read, and a PMID kept only if it was
    retrieved for that observation."""
    term = terms[0] if terms else ""
    blocks = []
    for c in cands:
        obs = c["from"][0]
        if obs not in feature:
            continue
        try:
            _text, data = search(f"{feature[obs]} {term}".strip(), n=5)
        except Exception as exc:  # noqa: BLE001  a failed search leaves the candidate as the dossier left it, marked
            data = {}
            c["search_error"] = f"{type(exc).__name__}: {exc}"
        papers = [x for x in data.get("papers") or [] if x.get("pmid")]
        c["papers"] = [str(x["pmid"]) for x in papers]
        blocks.append(f"{obs} ({c['why']})\n" + ("\n".join(
            f"  PMID {x['pmid']} {x.get('title', '')}" + "".join(f'\n    "{q}"' for q in x.get("quotes") or [])
            for x in papers) or "  no papers found"))
    if not blocks:
        return
    ans = _ask(llm, f"{tag}:literature", agents.PUZZLES_JUDGE_SYSTEM, "\n\n".join(blocks)) or {}
    got = {d.get("id"): d for d in ans.get("candidates") or [] if isinstance(d, dict)}
    retrieved = {c["from"][0]: set(c["papers"]) for c in cands}
    for x in out_d:
        if x["id"] not in got:
            continue
        d, ok = got[x["id"]], retrieved.get(x["id"], set())
        k = str(d.get("known") or "").replace("PMID", "").strip()
        ca = str(d.get("cause_known") or "").replace("PMID", "").strip()
        x["known"] = x["known"] or (f"PMID {k}" if k in ok else None)
        x["cause_known"] = x["cause_known"] or (f"PMID {ca}" if ca in ok else None)
        x["known"] = x["known"] or x["cause_known"]
        x["class"] = _cls(x["known"], x["cause_known"])


def run(runner, source, question: str = "", per_lineage: int = 4, limit: int = 40, by_fold: int = 4) -> dict:
    """Phase 1 on a source run's records (findings, dossier, data check), written to the new run's puzzles.json."""
    import json
    from pathlib import Path

    from mechanist.records import Finding

    src = Path(source)
    ctx = {n: json.loads((src / f"{n}.json").read_text()) for n in ("findings", "dossier", "check")}
    rows = ctx["findings"]["findings"]
    tb = runner.toolbox([Finding.model_validate(f) for f in rows])
    disease = runner.cfg.disease
    groups = json.loads((src / "load.json").read_text())["groups"]
    diffs = differences(tb.striking(per_lineage=per_lineage, limit=limit, by_fold=by_fold), rows, disease, groups)
    items = agents.run_items(ctx, runner.cfg.design)
    missing = (ctx["check"].get("summary") or {}).get("expected_absent") or []
    lit = tb.lit  # None when the config turns literature off: puzzles.json then says "not searched"
    out = frame(runner.llm, f"puzzles:{src.name}", diffs, items, missing, runner.cfg.disease_phenotype or "",
                question, search=lit.search if lit is not None else None,
                disease_terms=[t for t in runner.cfg.disease_terms if str(t).strip()],
                programs=(tb.program_around if tb.has_cells else None), disease=disease,
                others=[g for g in groups if g != disease])
    # a probe on another build's records records both trees; a real run makes them in one tree (SPEC S7)
    pre = src / "preflight.json"
    out = {"source": src.name, "source_code": json.loads(pre.read_text()).get("code") if pre.exists() else None,
           "disease": disease, "question": question, **out}
    (runner.dir / "puzzles.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out
