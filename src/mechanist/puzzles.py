"""Phase 1 of the redesign (docs/REDESIGN.md): what a run sets out to explain.

Code lists the differences that set the disease apart from every other group (the comparator and normal tissue), each
shown per sample. The model reads them against the field's account (the dossier, D01...) and the expectations the
data check did not see (M01...), says which are known and whether their cause is known, and writes the 3-5 puzzles
most worth explaining as "why" questions. Code checks every citation and decides the class (PZ1-PZ5)."""

from __future__ import annotations

from mechanist.synthesis import _ask

MAX_PUZZLES = 5

SYSTEM = """You frame a study for a team that will explain it. You read what sets the disease apart in these cells
against what the field already knows, and choose what is worth explaining.

For each difference (X ids), say whether the field's account (D ids) already reports it ("known": the D id, else
null) and whether it reports what causes it ("cause_known": the D id that gives the cause, else null). Cite a D id
only when that item states it; a general statement about the disease does not make a specific difference known.

For each expectation the data did not show (M ids), say whether it is a puzzle (the data should have shown it) or a
limit of these data (too few cells or samples, the compartment sampled, treatment at biopsy), and why.

Then write the 3-5 puzzles most worth explaining, most surprising first. A puzzle is a "why" question about these
patients' cells, built from X or M ids. Prefer differences the field does not report, or whose cause it does not
know; a difference whose cause the field already explains is an affirmation, not a puzzle. Put together differences
that one question covers (the same cells changing together). Name the cells and say what separates the disease from
the comparator and from normal tissue.

Reply with JSON only: {"differences": [{"id", "known": D id or null, "cause_known": D id or null}],
"missing": [{"id", "kind": "puzzle" | "limit", "why"}], "puzzles": [{"why": the question, "from": [X or M ids]}]}"""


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
          question: str) -> dict:
    """The model's reading, checked: classes from real citations (PZ2), puzzles from real ids and never from
    affirmations alone (PZ3), the submitter's question first (PZ4), each missing expectation marked (PZ5)."""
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
    ans = _ask(llm, tag, SYSTEM, user) or {}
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
    order = ("surprise", "open", "puzzle", "unmarked")
    ps = [{"id": "", "why": question, "from": [], "class": "question"}] if question else []
    for p in ans.get("puzzles") or []:
        if not isinstance(p, dict) or not str(p.get("why") or "").strip():
            continue
        src = [i for i in p.get("from") or [] if i in cls or i in mk]
        kinds = [cls.get(i) or mk.get(i) for i in src]
        if not src or all(k in ("affirmation", "limit") for k in kinds):
            continue
        best = min((k for k in kinds if k in order), key=order.index)
        ps.append({"id": "", "why": str(p["why"]).strip(), "from": src, "class": best})
        if len(ps) >= MAX_PUZZLES + bool(question):
            break
    for i, p in enumerate(ps, 1):
        p["id"] = f"P{i}"
    return {"differences": out_d, "missing": out_m, "puzzles": ps}


def run(runner, source, question: str = "", per_lineage: int = 4, limit: int = 40, by_fold: int = 4) -> dict:
    """Phase 1 on a source run's records (findings, dossier, data check), written to the new run's puzzles.json."""
    import json
    from pathlib import Path

    from mechanist import agents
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
    out = frame(runner.llm, f"puzzles:{src.name}", diffs, items, missing, runner.cfg.disease_phenotype or "",
                question)
    # a probe on another build's records records both trees; a real run makes them in one tree (SPEC S7)
    pre = src / "preflight.json"
    out = {"source": src.name, "source_code": json.loads(pre.read_text()).get("code") if pre.exists() else None,
           "disease": disease, "question": question, **out}
    (runner.dir / "puzzles.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out
