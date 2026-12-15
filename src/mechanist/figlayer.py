"""Figures behind the page's comparisons (10 Dec 2026).

Every comparison row on the Mechanist page (a finding's or an answer's `contrast` list) names a measure such as
"Myeloid ABCA1" or "Fibroblast CXCL9 / myeloid CHIT1". When the run measured that gene in that lineage per sample
(gene_profile, lineage_share), this module attaches the per-sample values and a short list of tutor steps to the row,
so the page can draw the comparison as a figure and walk the reader through it one step at a time.

Rules:
- Only measured values go in. A sample with no cells of the lineage is left out, never drawn as zero.
- Rows about a subset of cells or one platform ("PLIN2+", "10x", a score, a ratio) get no figure: the whole-lineage
  values would not be what the row reports.
- Step text is either a fixed description of what is drawn, a number computed here from the drawn values, or the
  row's own wording. No new claim is written.
"""
from __future__ import annotations

import re
from statistics import median

# rows that report something other than whole-lineage, all-platform share of expressing cells
SUBSET = re.compile(r"\b10x\b|\bParse\b|\+|score|ratio|composite|relative|observed|expected|paired|minus|slope|"
                    r"\bwith [A-Z0-9]{3,}\b|low-T|per cell|within", re.IGNORECASE)
LIN_WORDS = {"myeloid": "Myeloid", "macrophage": "Myeloid", "fibroblast": "Fibroblast", "t-cell": "T cell",
             "t cell": "T cell", "endothelial": "Endothelial", "b cell": "B cell", "b-cell": "B cell",
             "keratinocyte": "Keratinocyte", "nk": "NK cell", "mast": "Mast cell", "plasma": "Plasma cell",
             "pericyte": "Pericyte", "smooth muscle": "Smooth muscle", "dendritic": "Dendritic cell"}


def index(analyses: list[dict]) -> dict:
    """(gene, lineage) -> {sample: % expressing}, ('share', lineage) -> {sample: % of all cells}, plus the
    leave-one-out results keyed the same way, and the result ids each came from."""
    vals, src, rob = {}, {}, {}
    flat = []
    for a in analyses:  # SPEC I4: a call run in every tissue holds each tissue's data under by_tissue
        d = a.get("data")
        by = d.get("by_tissue") if isinstance(d, dict) else None
        flat += [{**a, "data": x} for x in by.values()] if isinstance(by, dict) else [a]
    for a in flat:
        d, t = a.get("data"), a.get("tool")
        if not isinstance(d, dict):
            continue
        if t == "gene_profile":
            for g, by in d.items():
                if not isinstance(by, dict):
                    continue
                for lin, per in by.items():
                    if isinstance(per, dict) and per and all(v is None or isinstance(v, (int, float)) for v in per.values()):
                        vals[(g, lin)] = {**vals.get((g, lin), {}), **per}  # each tissue's samples, side by side
                        src[(g, lin)] = a["id"]
        elif t == "lineage_share" and isinstance(d.get("pct"), dict):
            lin = (a.get("args") or {}).get("lineage")
            if lin:
                vals[("share", lin)] = {**vals.get(("share", lin), {}), **d["pct"]}
                src[("share", lin)] = a["id"]
        elif t == "robustness" and "@" in str(d.get("feature", "")):
            g, lin = d["feature"].split("@", 1)
            rob[(g, lin)] = {"loo": d.get("loo") or {}, "id": a["id"]}
    return {"vals": vals, "src": src, "rob": rob}


def _sit(hits) -> str:
    return "sits" if len(hits) == 1 else "sit"


def _adds(reported, med) -> bool:
    """True when the row's reported text says more than the median the figure already states: a different number,
    or anything beyond the number and its n."""
    if not reported:
        return False
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*%?\s*(.*)$", reported)
    if not m:
        return True
    same = abs(float(m.group(1)) - med) < 0.06
    rest = re.sub(r"\(\s*n\s*=\s*\d+\s*\)", "", m.group(2)).strip(" ;,.")
    return not same or bool(rest)


def _drop_name(text, group: str):
    """The row's comparator text without the group's own name in front, so "Sarcoidosis 39.68%" reads as a number."""
    if not text:
        return text
    return re.sub(r"^\s*" + re.escape(group.replace("_", " ")) + r"\s*:?\s*", "", text.replace("_", " "), flags=re.IGNORECASE)


def _lineages(idx) -> dict[str, str]:
    have = {lin for (_, lin) in idx["vals"]}
    out = {k: v for k, v in LIN_WORDS.items() if v in have}
    out.update({lin.lower(): lin for lin in have})
    return out


def features(measure: str, idx) -> list[tuple[str, str]]:
    """The (gene, lineage) pairs a measure names, each gene taking the nearest lineage word before it."""
    if not measure or SUBSET.search(measure):
        return []
    lins = _lineages(idx)
    low = measure.lower()
    marks = sorted((m.start(), lins[w]) for w in lins for m in re.finditer(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low))
    out = []
    if re.search(r"\bshare\b", low):
        for _, lin in marks[:1]:
            if ("share", lin) in idx["vals"]:
                out.append(("share", lin))
        return out
    for m in re.finditer(r"\b[A-Z][A-Z0-9-]{1,9}\b", measure):
        lin = [l for p, l in marks if p < m.start()]
        lin = lin[-1] if lin else (marks[0][1] if marks else None)
        if lin and (m.group(0), lin) in idx["vals"]:
            out.append((m.group(0), lin))
    return out


def _named_groups(text: str, groups: list[str]) -> list[str]:
    low = (text or "").lower()
    alias = {"sarcoid": "Sarcoidosis", "plaque": "Atherosclerosis", "granuloma annulare": "Granuloma_annulare"}
    out = [g for g in groups if g.lower().replace("_", " ") in low.replace("_", " ")]
    out += [g for a, g in alias.items() if g in groups and a in low and g not in out]
    return out


def _fmt(v: float) -> str:
    return f"{v:.1f}" if v < 100 else f"{v:.0f}"


def _p(x: float) -> str:
    return f"{x:.2g}"


def view(row: dict, feat: tuple[str, str], idx, groups: dict[str, list[str]]) -> dict | None:
    gname, lin = feat
    per = idx["vals"][feat]
    order = list(groups)
    dz, ref = order[0], order[-1]
    cmp = [g for g in _named_groups(row.get("comparator", ""), order[1:-1])] or order[1:-1]
    show = [dz] + cmp + [ref]
    pts = {g: [[s, round(per[s], 2)] for s in groups[g] if per.get(s) is not None] for g in show}
    if len(pts[dz]) < 2:
        return None
    med = {g: round(median(v for _, v in p), 2) for g, p in pts.items() if p}
    word = re.sub(r"\s*cells?$", "", lin if re.match(r"^(T|B|NK)\b", lin) else lin.lower())  # "T cell" must not read "T cell cells"
    what = (f"{word} cells as a share of all cells in the sample" if gname == "share"
            else f"the share of {word} cells that make {gname}")
    label = f"{lin} share" if gname == "share" else f"{gname} in {lin}"
    steps = [{"say": f"Each dot is one sample: {what}. Lesions of the same disease share a row.", "focus": show, "mark": "dots"}]
    steps.append({"say": f"The {len(pts[dz])} {dz} samples. The bar is their median, {_fmt(med[dz])}%."
                         + (f" Reported: {row['disease']}." if _adds(row.get("disease"), med[dz]) else ""),
                  "focus": [dz], "mark": "median", "groups": [dz]})
    for g in cmp:
        if not pts.get(g):
            continue
        hi = max(v for _, v in pts[g])
        above = [s for s, v in pts[dz] if v > hi]
        below = [s for s, v in pts[dz] if v < min(v2 for _, v2 in pts[g])]
        side = (f"{len(above)} of {len(pts[dz])} {dz} samples {_sit(above)} above the highest {g} sample." if above else
                f"{len(below)} of {len(pts[dz])} {dz} samples {_sit(below)} below the lowest {g} sample." if below else
                f"The {dz} and {g} samples overlap.")
        steps.append({"say": f"Against {g} ({len(pts[g])} samples, median {_fmt(med[g])}%). {side}"
                             + (f" Reported: {row['comparator']}." if _adds(_drop_name(row.get("comparator"), g), med[g]) else ""),
                      "focus": [dz, g], "mark": "bracket", "groups": [dz, g], "edge": "max" if above else "min" if below else "",
                      "hit": above or below})
    if pts.get(ref):
        steps.append({"say": f"Against {ref} ({len(pts[ref])} samples, median {_fmt(med[ref])}%)."
                             + (f" Reported: {row['normal']}." if row.get("normal") and row["normal"] != "not measured" else
                                " No test against it was reported for this row."),
                      "focus": [dz, ref], "mark": "bracket", "groups": [dz, ref]})
    rob = idx["rob"].get(feat)
    if rob:
        for g in cmp:
            lo = (rob["loo"] or {}).get(g)
            if lo and lo.get("min") is not None:
                w = lo.get("worst_without")
                rest = [v2 for x, v2 in pts[dz] if x != w]
                steps.append({"say": f"Leaving out one {dz} sample at a time: p against {g} stays between "
                                     f"{_p(lo['min'])} and {_p(lo['max'])}. The weakest case is without {w}, which moves "
                                     f"the {dz} median to {_fmt(median(rest))}%.",
                              "focus": [dz, g], "mark": "drop", "groups": [dz, g], "hit": [w], "rid": rob["id"]})
                break
    # samples the row itself names ("without GP45_L"): ringed, with the row's own clause
    own = " ".join(str(row.get(k, "")) for k in ("measure", "disease", "comparator", "normal"))
    for s in [s for s in groups[dz] if re.search(r"(?<![A-Za-z0-9_])" + re.escape(s) + r"(?![A-Za-z0-9_])", own)][:2]:
        v = next((v for x, v in pts[dz] if x == s), None)
        if v is None:
            continue
        rest = [v2 for x, v2 in pts[dz] if x != s]
        steps.append({"say": f"{s} is {_fmt(v)}%. The row also reports the comparison without it; the {dz} median "
                             f"without {s} is {_fmt(median(rest))}%.",
                      "focus": [dz], "mark": "drop", "groups": [dz], "hit": [s]})
    unit = "% of all cells" if gname == "share" else f"% of {lin} cells"
    return {"label": label, "gene": None if gname == "share" else gname, "lin": lin, "unit": unit,
            "groups": show, "pts": pts, "med": med, "steps": steps, "rid": idx["src"].get(feat)}


def figure(row: dict, idx, groups) -> dict | None:
    views = [v for f in features(row.get("measure", ""), idx) if (v := view(row, f, idx, groups))]
    return {"views": views} if views else None


def attach(data: dict, analyses: list[dict]) -> dict:
    """Give every comparison row that the run measured per sample a `fig`. Returns counts for the build log."""
    idx = index(analyses)
    groups = data.get("groups") or {}
    by = data.get("tissue_groups") or {}  # SPEC I4: a figure draws only the tissue whose samples it measured
    if len(groups) < 2 and not by:
        return {"rows": 0, "figures": 0}

    def figure_of(row):
        if not by:
            return figure(row, idx, groups)
        # the tissue the row names ("[blood]", "(blood)") first; otherwise the tissue with the most disease samples
        text = " ".join(str(row.get(k) or "") for k in ("plain", "measure", "disease")).lower()
        named = [t for t in by if f"[{t.lower()}]" in text or f"({t.lower()})" in text]
        best = None
        for t, g in by.items():
            f = figure(row, idx, g) if len(g) >= 2 else None
            if f:
                for v in f["views"]:
                    v["tissue"] = t
                n = sum(len(v["pts"][v["groups"][0]]) for v in f["views"])
                if len(named) == 1 and t == named[0]:
                    return f
                if best is None or n > best[0]:
                    best = (n, f)
        return best and best[1]

    R = data.get("ruled_out") or {}
    rows = figs = 0
    for item in (R.get("whats_new") or []) + (R.get("answers") or []):
        for row in item.get("contrast") or []:
            rows += 1
            f = figure_of(row)
            if f:
                row["fig"] = f
                figs += 1
    return {"rows": rows, "figures": figs}
