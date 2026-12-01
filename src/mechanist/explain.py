"""Phases 2-3 of the redesign (docs/REDESIGN.md, EX1-EX7): explanations built per puzzle, backward, and chosen on
explicit criteria.

For each puzzle code puts the case together (the observation per sample, the upstream screen, what is known to induce
the gene, the signals the disease raises); the specialists propose apart; code runs the standard checks for every
explanation and reads each criterion; the specialists debate the lead and the strongest rival, asking for checks that
code runs at once; the judge ranks and says where it goes against the criteria. Ligand-receptor pairs enter here, as
part of an explanation."""

from __future__ import annotations

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from mechanist import agents
from mechanist.records import ToolCall
from mechanist.synthesis import _ask
from mechanist.tools import MIN_PCT, ToolError

MEMBERS = ("clinician", "immunologist", "tissue", "outsider")
MAX_PER_MEMBER = 2
CRITERIA = ("known", "receptor", "footprint", "sender", "link", "early", "explains")
SCORED = ("known", "receptor", "footprint", "sender", "link", "explains")  # code's provisional order; "early" is judged
READINGS = ("met", "partly", "not met", "not checked")
POINTS = {"met": 2, "partly": 1}
CHECK_TOOLS = ("gene_profile", "coexpression", "covary", "subset_contrast", "program_score", "contamination_check",
               "gene_by_state", "state_composition", "robustness", "literature_search", "ligand_targets", "known_pairs")
CARD_CAP = 6000
_SYMBOL = re.compile(r"\b[A-Z][A-Z0-9]{1,9}(?:-[A-Z0-9]{1,4})?\b")
_PMID = re.compile(r"\d{5,9}")


def _s(x, cap: int = 600) -> str:
    return str(x or "").strip()[:cap]


def _genes(x) -> list[str]:
    """Gene symbols named in a field (a list or text such as "TNF/IL1B", "LTBR (and TNFRSF1A)" or "WIF1 loss (a cause
    rather than a ligand)"). Symbols are read in the case written, so prose around them adds nothing; an item that is
    one lower-case word ("tgfb1") is read as a symbol."""
    out = []
    for item in (x if isinstance(x, (list, tuple)) else [x]):
        text = str(item or "")
        found = _SYMBOL.findall(text)
        if not found and re.fullmatch(r"\s*[A-Za-z][A-Za-z0-9]{1,9}\s*", text):
            found = [text.strip().upper()]
        out += found
    return list(dict.fromkeys(out))


def _pmid(x) -> str:
    m = _PMID.search(str(x or ""))
    return m.group(0) if m else ""


# ---- EX1: the case for one puzzle -------------------------------------------------------------------------------
def observation(puzzle: dict, diffs: dict[str, dict]) -> dict | None:
    """The gene raised or lost in a cell type that the puzzle asks about, or None when this build cannot explain it
    (a change in what the tissue is made of, a missing expectation, the submitter's question)."""
    x = diffs.get((puzzle.get("from") or [""])[0])
    if not x or x.get("direction") not in ("up", "down") or x.get("by") == "composition":
        return None
    return {"id": x["id"], "gene": str(x["gene"]), "cell": str(x["lineage"]), "text": x.get("text", ""),
            "direction": x["direction"]}


def _down(obs: dict) -> bool:
    return obs.get("direction", "up") == "down"


def route_direction(e: dict, obs: dict) -> tuple[str, int]:
    """Which way the explanation's cause should move in the disease, and the sign its link to the observation should
    have: a cause that induces the gene moves with it (raised for a gain, withdrawn for a loss); one that represses it
    moves against it."""
    sign = -1 if e.get("effect") == "represses" else 1
    up = (not _down(obs)) == (sign > 0)
    return ("up" if up else "down"), sign


def gather(tb, puzzle: dict, obs: dict, search, disease: str) -> dict:
    """EX1: everything the proposers see, put together by code before anyone proposes."""
    gene, cell = obs["gene"], obs["cell"]
    case = {"screen": "", "screen_data": None, "screen_error": None, "papers": [], "search_error": None,
            "raised": tb.raised_signals(disease) if tb.findings else ""}
    try:
        if tb.kb is None:
            raise ToolError("no knowledge base: the curated routes are not available")
        text, data, _cav = tb.upstream_screen(gene, cell)
        case["screen"] = text
        case["screen_data"] = data
    except ToolError as exc:
        case["screen_error"] = str(exc)
    if search is not None:
        seen = set()
        for q in ((f"{gene} downregulation", f"{gene} expression repressed by") if _down(obs) else
                  (f"{gene} induction", f"{gene} expression induced by")):
            try:
                _t, d = search(q, n=8)
            except Exception as exc:  # noqa: BLE001  a failed search is marked, not hidden
                case["search_error"] = f"{type(exc).__name__}: {exc}"
                continue
            for p in d.get("papers") or []:
                if p.get("pmid") and str(p["pmid"]) not in seen:
                    seen.add(str(p["pmid"]))
                    case["papers"].append({"pmid": str(p["pmid"]), "title": p.get("title", ""),
                                           "quotes": list(p.get("quotes") or [])[:2], "query": q})
    return case


def _papers_text(papers: list[dict]) -> str:
    return "\n".join(f"PMID {p['pmid']} {p.get('title', '')}" + "".join(f'\n    "{q}"' for q in p.get("quotes") or [])
                     for p in papers) or "(none retrieved)"


PURE_MIN = 20  # true cells of the type pooled per comparator group, before its rate is read


def premise(tb, obs: dict) -> dict:
    """EX0: is the observation about the cells, or about what the cluster is made of? A cell of the type is one carrying
    at least two of the type's own markers (genes detected in many of its cells and few of any other type). Per group:
    how many of the cluster's cells are true cells, and the gene's rate in the true cells only. 'fails' when a
    comparator group's true cells carry the gene as often as the disease's do (the difference was the cluster's
    makeup); 'questionable' when the comparators' clusters are mostly other cells, or hold too few true cells to
    compare; 'holds' otherwise."""
    c, groups, case = tb.cells, tb._groups(), tb.case
    lm = c.lineage_mask(obs["cell"])
    own = {str(v) for v in c.obs.lineage[lm].unique()}
    idx = sorted({j for k, v in tb._lineage_markers().items() if k in own for j in v})
    if not idx:
        return {"reading": "not checked", "basis": f"no markers found for {obs['cell']}"}
    B = c.X[:, idx]
    need = 2 if len(idx) >= 2 else 1
    pure = np.asarray((B > 0).sum(1)).ravel() >= need
    x = c.gene(obs["gene"]) > 0
    smp = c.obs["sample"].to_numpy()
    rows, per = {}, {}
    for g, ss in groups.items():
        m = lm & np.isin(smp, ss)
        n, npure = int(m.sum()), int((m & pure).sum())
        rows[g] = {"cells": n, "true": npure, "purity": npure / n * 100 if n else None,
                   "pct_all": float(x[m].mean() * 100) if n else None,
                   "pct_true": float(x[m & pure].mean() * 100) if npure >= PURE_MIN else None}
        if g == case:
            per = {s_: float(x[lm & pure & (smp == s_)].mean() * 100) for s_ in ss
                   if (lm & pure & (smp == s_)).sum() >= PURE_MIN}
    mk = ", ".join(str(c.gene_names[j]) for j in idx[:8])
    text = "; ".join(f"{g}: {r['true']} of {r['cells']} cells carry the markers"
                     + (f" ({r['purity']:.0f}%)" if r["purity"] is not None else "")
                     + (f", {obs['gene']} in {r['pct_true']:.1f}% of them" if r["pct_true"] is not None else
                        ", too few to read") for g, r in rows.items())
    basis = f"{obs['cell']} markers ({mk}). {text}"
    cr = rows.get(case, {})
    if not per or cr.get("purity") is None:
        return {"reading": "not checked", "basis": basis, "groups": rows}
    others = {g: r for g, r in rows.items() if g != case and r["cells"]}
    if _down(obs):  # a loss: the comparators' true cells must carry the gene more often than every disease sample
        case_high = max(per.values())
        caught = [g for g, r in others.items() if r["pct_true"] is not None and r["pct_true"] <= case_high]
        if caught:
            return {"reading": "fails", "groups": rows, "basis": basis + f". In true {obs['cell']} cells "
                    f"{', '.join(caught)} carry {obs['gene']} as rarely as the highest {case} sample ({case_high:.1f}%): "
                    f"the loss is what the cluster is made of, not the cells switching {obs['gene']} off"}
    case_low = min(per.values())
    caught = [] if _down(obs) else [g for g, r in others.items() if r["pct_true"] is not None and r["pct_true"] >= case_low]
    mixed = [g for g, r in others.items() if r["purity"] is not None and r["purity"] < 0.5 * cr["purity"]]
    thin = [g for g, r in others.items() if r["pct_true"] is None]
    if caught:
        return {"reading": "fails", "groups": rows, "basis": basis + f". In true {obs['cell']} cells {', '.join(caught)} "
                f"carry {obs['gene']} as often as the lowest {case} sample ({case_low:.1f}%): the difference is what the "
                f"cluster is made of, not the cells switching {obs['gene']} on"}
    if mixed or thin:
        return {"reading": "questionable", "groups": rows, "basis": basis + ". " + "; ".join(
            [f"the {', '.join(mixed)} cluster is mostly other cells"] * bool(mixed)
            + [f"{', '.join(thin)} has too few true cells to compare"] * bool(thin))}
    return {"reading": "holds", "basis": basis, "groups": rows}


def case_text(puzzle: dict, obs: dict, case: dict, puzzles: list[dict], lineages: list[str], phenotype: str,
              pathways: list[str] | None = None) -> str:
    other = "\n".join(f"{p['id']} {p['why']}" for p in puzzles if p["id"] != puzzle["id"])
    screen = case["screen"] or f"(no screen: {case['screen_error'] or 'not run'})"
    loss = _down(obs)
    return "\n\n".join([
        f"Disease phenotype (study configuration, not data): {phenotype or '(not given)'}",
        f"THE PUZZLE {puzzle['id']}: {puzzle['why']}",
        f"THE OBSERVATION ({obs['id']}): {obs['text']}",
        f"DIRECTION: a {'LOSS' if loss else 'GAIN'}: {obs['cell']} {'lose' if loss else 'gain'} {obs['gene']} in the "
        f"disease.",
        *([f"PREMISE CHECK by code ({case['premise']['reading']}): {case['premise']['basis']}"]
          if case.get("premise") else []),
        *([(f"Switched on in the same cells (program members or partners): "
            f"{', '.join(g for g in (puzzle.get('program') or puzzle.get('partners') or []) if g != obs['gene'])}")]
          if puzzle.get("program") or puzzle.get("partners") else []),
        f"CELL TYPES IN THESE DATA (use these names): {', '.join(lineages)}",
        f"THE UPSTREAM SCREEN, run by code for {obs['gene']} in {obs['cell']} (routes known to induce it"
        + ("; for a loss, an inducer that is withdrawn" if loss else "") + f"):\n{screen}",
        f"WHAT IS KNOWN TO {'REPRESS' if loss else 'INDUCE'} {obs['gene']} (any tissue; a literature search, abstracts "
        f"only):\n" + _papers_text(case["papers"]),
        *([f"PATHWAYS whose activity code can score in the responding cells (from their target genes): "
           f"{', '.join(pathways)}; or any transcription factor symbol (its regulon)"] if pathways else []),
        *([case["raised"]] if case["raised"] else []),
        f"THE OTHER PUZZLES OF THIS RUN:\n{other or '(none)'}"])


# ---- EX2-EX3: proposals apart, merged ---------------------------------------------------------------------------
def _norm(e: dict, member: str, lineages: list[str], cell: str = "", resolve=None) -> dict | None:
    effect = "represses" if str(e.get("effect") or "").lower().startswith("repress") else "induces"
    if e.get("kind") == "pathway":  # a pathway active (or silenced) in the responding cells themselves
        raw = _s(e.get("pathway"), 60)
        if not raw:
            return None
        # a name that is both a PROGENy pathway and a TF symbol ("NFkB") means the pathway; "TF X" asks for the regulon
        name = (None if raw.upper().startswith("TF ") else resolve(f"PROGENy {raw}")) or resolve(raw) if resolve \
            else None
        n = _norm({**e, "kind": "signal", "signal": raw, "sender": cell}, member, lineages, cell)
        return {**n, "title": _s(e.get("title"), 160), "kind": "pathway", "effect": effect,
                "pathway": name or "", "pathway_asked": raw, "signal": [short_pathway(name) if name else raw],
                "sender": cell, "sender_in_data": True, "upstream": _genes(e.get("upstream")),
                "upstream_sender": _s(e.get("upstream_sender"), 80)}
    signal = _genes(e.get("signal"))
    if not signal and not _s(e.get("signal")):
        return None
    sender = _s(e.get("sender"), 80)
    match = next((ln for ln in lineages if ln.lower() == sender.lower()), None) or next(
        (ln for ln in lineages if ln.lower() in sender.lower() or sender.lower() in ln.lower()), None) if sender else None
    known = e.get("known") if isinstance(e.get("known"), dict) else {"pmid": e.get("known")}
    bridge = [{"from": _s(b.get("from"), 80), "to": _s(b.get("to"), 80), "pmid": _pmid(b.get("pmid"))}
              for b in known.get("bridge") or [] if isinstance(b, dict)][:4]
    return {"title": _s(e.get("title"), 160), "proposers": [member], "kind": "signal", "effect": effect,
            "signal": signal or [_s(e.get("signal"), 60)],
            "sender": match or sender, "sender_in_data": match is not None,
            "receptor": _genes(e.get("receptor")), "route": _s(e.get("route"), 300),
            "known": {"pmid": _pmid(known.get("pmid")), "bridge": bridge},
            "footprint": _genes(e.get("footprint"))[:6], "starter": _s(e.get("starter"), 500),
            "early_pmid": _pmid(e.get("early_pmid")), "explains": [_s(p, 8) for p in e.get("explains") or []][:6],
            "predicts": _s(e.get("predicts"), 400)}


def short_pathway(name: str) -> str:
    """"PROGENy JAK-STAT targets" -> "JAK-STAT"; "TF STAT3 targets" -> "STAT3 regulon"."""
    m = re.match(r"^(PROGENy|TF) (.+) targets$", name)
    return name if not m else m.group(2) if m.group(1) == "PROGENy" else f"{m.group(2)} regulon"


def propose(llm, tag: str, text: str, lineages: list[str], workers: int = 4, cell: str = "",
            resolve=None) -> list[dict]:
    """EX2: each specialist proposes from the case alone, none seeing another's; EX3: same signal from the same sender
    merged, proposers kept, and each signal of a bundle also checked alone."""
    def one(m):
        name, persona = agents.CONFERENCE_MEMBERS[m]
        ans = _ask(llm, f"{tag}:propose:{m}", agents.EXPLAIN_SYSTEM.format(role=name, persona=persona), text) or {}
        return m, [e for e in ans.get("explanations") or [] if isinstance(e, dict)][:MAX_PER_MEMBER]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        got = list(ex.map(one, MEMBERS))
    out: dict[tuple, dict] = {}
    for m, es in got:
        for e in es:
            n = _norm(e, m, lineages, cell, resolve)
            if n is None:
                continue
            key = (frozenset(n["signal"]), n["sender"].lower(), n["kind"], n["effect"])
            if key in out:
                if m not in out[key]["proposers"]:
                    out[key]["proposers"].append(m)
                for k in ("footprint", "receptor", "explains"):
                    out[key][k] = list(dict.fromkeys(out[key][k] + n[k]))
            else:
                out[key] = n
    # a bundle's score depends on what the proposer packed together, so each of its signals is also checked alone,
    # from the same sender: a signal is then judged on its own evidence, whatever bundle a run happens to propose
    for e in [e for e in out.values() if len(e["signal"]) > 1]:
        for g in e["signal"]:
            key = (frozenset([g]), e["sender"].lower(), e["kind"], e["effect"])
            if key in out:
                out[key]["proposers"] = list(dict.fromkeys(out[key]["proposers"] + e["proposers"]))
                continue
            out[key] = {**e, "title": f"{g} from {e['sender']} (alone, from: {e['title']})"[:160], "signal": [g],
                        "proposers": list(e["proposers"]), "known": {"pmid": e["known"]["pmid"], "bridge": []},
                        "receptor": list(e["receptor"]), "footprint": list(e["footprint"]),
                        "explains": list(e["explains"]), "alone_from": sorted(e["signal"])}
    es = list(out.values())
    for i, e in enumerate(es, 1):
        e["id"] = f"E{i}"
    return es


# ---- EX4: the standard checks, by code --------------------------------------------------------------------------
def _counts(tb) -> dict[tuple[str, str], int]:
    obs = tb.cells.obs
    return {(str(k[0]), str(k[1])): int(v) for k, v in obs.groupby(["lineage", "sample"], observed=True).size().items()}


def separation(vals: dict, groups: dict[str, list[str]], case: str, direction: str = "up",
               floor: float | None = 1.0) -> str:
    """beyond: every disease sample above every sample of every other group; raised: the disease's mean above each
    other group's mean; not raised otherwise. With direction "down" the same, below (a loss): beyond is every disease
    sample under every other sample. floor: the side that has the gene must reach it (a % of cells) for beyond; None
    for scores that are not percentages."""
    sg = -1.0 if direction == "down" else 1.0
    cv = [sg * vals[s] for s in groups.get(case, []) if vals.get(s) is not None]
    others = {g: [sg * vals[s] for s in ss if vals.get(s) is not None] for g, ss in groups.items() if g != case}
    others = {g: v for g, v in others.items() if v}
    if not cv or not others:
        return "not measured"
    present = np.mean(cv) if sg > 0 else min(-np.mean(v) for v in others.values())
    if all(min(cv) > max(v) for v in others.values()) and (floor is None or present >= floor):
        return "beyond"
    if all(np.mean(cv) > np.mean(v) for v in others.values()):
        return "raised"
    return "not raised"


def _per_sample_text(vals: dict, groups: dict, counts: dict, lineage: str) -> str:
    return "; ".join(f"{g} " + ", ".join(f"{s} {vals[s]:.1f}% of {counts.get((lineage, s), 0)}" for s in ss
                                         if vals.get(s) is not None)
                     for g, ss in groups.items() if any(vals.get(s) is not None for s in ss))


def check_sender(tb, e: dict, groups: dict, case: str, counts: dict, direction: str = "up") -> dict:
    """The signal in its sender, beyond the comparators in the direction the route needs (raised; lowered for an
    inducer withdrawn from a loss)."""
    rows, best = [], "not met"
    for g in e["signal"][:4]:
        try:
            table = tb._pct_table(tb.cells.gene(g))
        except ToolError:
            rows.append({"gene": g, "error": "not in the single-cell object"})
            continue
        sep = {ln: separation(v, groups, case, direction) for ln, v in table.items()}
        mine = sep.get(e["sender"], "not measured")
        strong = sorted((ln for ln in table if ln != e["sender"] and sep[ln] in ("beyond", "raised")),
                        key=lambda ln: (sep[ln] != "beyond", -np.mean([table[ln][s] for s in groups[case]
                                                                       if table[ln].get(s) is not None] or [0])))
        rows.append({"gene": g, "sender": e["sender"], "reading": mine,
                     "per_sample": _per_sample_text(table.get(e["sender"], {}), groups, counts, e["sender"]),
                     "other_senders": [{"cell": ln, "reading": sep[ln],
                                        "per_sample": _per_sample_text(table[ln], groups, counts, ln)}
                                       for ln in strong[:3]]})
        best = "met" if mine == "beyond" else ("partly" if mine == "raised" and best != "met" else best)
    if not any("reading" in r for r in rows):
        best = "not checked"
    text = ("" if direction == "up" else "expected lowered (a withdrawn inducer); beyond = below every other "
            "sample. ") + " | ".join(f"{r['gene']}: " + (r["error"] if "error" in r else
                      f"{r['reading']} in {r['sender']} ({r['per_sample']})"
                      + (f"; also {', '.join(o['cell'] + ' ' + o['reading'] for o in r['other_senders'])}"
                         if r["other_senders"] else "")) for r in rows)
    return {"reading": best, "basis": text, "rows": rows}


def check_activity(tb, e: dict, obs: dict, groups: dict, case: str, direction: str = "up") -> dict:
    """A pathway explanation's sender criterion: the pathway's activity in the responding cells (a per-sample score
    from its target genes), beyond the comparators in the direction the route needs."""
    if not e.get("pathway"):
        return {"reading": "not checked", "basis": f"{e.get('pathway_asked') or 'the pathway'!r} is not a pathway or "
                                                   f"regulon code can score"}
    try:
        vals = tb._score_feature(e["pathway"], obs["cell"])
    except ToolError as exc:
        return {"reading": "not checked", "basis": str(exc)}
    sep = separation(vals, groups, case, direction, floor=None)
    reading = {"beyond": "met", "raised": "partly"}.get(sep, "not met" if sep != "not measured" else "not checked")
    other = "down" if direction == "up" else "up"
    reversed_ = (f" The opposite of the claim: {short_pathway(e['pathway'])} is "
                 f"{'raised' if other == 'up' else 'lowered'} beyond every other sample, so the data point to the "
                 f"pathway acting the other way." if separation(vals, groups, case, other, floor=None) == "beyond"
                 else "")
    per = "; ".join(f"{g} " + ", ".join(f"{vals[s]:+.2f}" for s in ss if vals.get(s) is not None)
                    for g, ss in groups.items())
    return {"reading": reading, "values": vals, "basis": f"{short_pathway(e['pathway'])} activity in {obs['cell']} "
            f"(target-gene score per sample), expected {'raised' if direction == 'up' else 'lowered'}: {sep}. {per}."
            f"{reversed_}", "reversed": bool(reversed_)}


def _pos_neg(tb, cell: str, gene: str, samples: list[str]):
    """Per disease sample: the cell type's mask, and its gene-positive cells."""
    c = tb.cells
    x = c.gene(gene) > 0
    lm = c.lineage_mask(cell)
    smp = c.obs["sample"].to_numpy()
    for s in samples:
        m = lm & (smp == s)
        if m.sum() >= 20 and 0 < (x & m).sum() < m.sum():
            yield s, m, x & m, m & ~x


def check_receptor(tb, e: dict, obs: dict, groups: dict, case: str) -> dict:
    if _down(obs):
        return _receptor_on_cells(tb, e, obs, groups, case)
    c, rows = tb.cells, []
    for r in e["receptor"][:4]:
        try:
            y = c.gene(r) > 0
        except ToolError:
            rows.append({"gene": r, "error": "not in the single-cell object"})
            continue
        per = {s: (float(y[pos].mean() * 100), float(y[neg].mean() * 100), int(pos.sum()))
               for s, _m, pos, neg in _pos_neg(tb, obs["cell"], obs["gene"], groups.get(case, []))}
        if not per:
            rows.append({"gene": r, "error": f"too few {obs['gene']}+ {obs['cell']} cells to compare"})
            continue
        on = [p for p, _n, _k in per.values()]
        reading = ("met" if min(on) >= MIN_PCT else "partly" if max(on) >= MIN_PCT or min(on) > 0 else "not met")
        rows.append({"gene": r, "reading": reading, "per_sample": per})
    good = [r["reading"] for r in rows if "reading" in r]
    best = ("met" if "met" in good else "partly" if "partly" in good else "not met" if good else "not checked")
    text = " | ".join(f"{r['gene']}: " + (r["error"] if "error" in r else
                      f"{r['reading']}; % of {obs['gene']}+ vs {obs['gene']}- {obs['cell']} cells: "
                      + ", ".join(f"{s} {p:.0f}% of {k} vs {n:.0f}%" for s, (p, n, k) in r["per_sample"].items()))
                      for r in rows) or "no receptor named"
    return {"reading": best, "basis": text, "rows": rows}


def _receptor_on_cells(tb, e: dict, obs: dict, groups: dict, case: str) -> dict:
    """For a loss there are few or no gene-positive cells to compare, so the receptor is read on the responding cells
    of each disease sample."""
    rows = []
    for r in e["receptor"][:4]:
        try:
            v = tb._pct_table(tb.cells.gene(r)).get(obs["cell"], {})
        except ToolError:
            rows.append({"gene": r, "error": "not in the single-cell object"})
            continue
        on = {s: v[s] for s in groups.get(case, []) if v.get(s) is not None}
        if not on:
            rows.append({"gene": r, "error": f"too few {obs['cell']} cells"})
            continue
        reading = ("met" if min(on.values()) >= MIN_PCT else "partly" if max(on.values()) >= MIN_PCT else "not met")
        rows.append({"gene": r, "reading": reading, "per_sample": on})
    good = [r["reading"] for r in rows if "reading" in r]
    best = ("met" if "met" in good else "partly" if "partly" in good else "not met" if good else "not checked")
    text = " | ".join(f"{r['gene']}: " + (r["error"] if "error" in r else f"{r['reading']}; % of {obs['cell']} "
                      f"cells in {case}: " + ", ".join(f"{s} {p:.0f}%" for s, p in r["per_sample"].items()))
                      for r in rows) or "no receptor named"
    return {"reading": best, "basis": text, "rows": rows}


def _footprint_by_sample(tb, e: dict, obs: dict, groups: dict, case: str, direction: str) -> dict:
    """The route's other genes in the responding cells, per sample, beyond the comparators in the observation's direction:
    used when there are no gene-positive cells to set against negative ones (a loss) or the route represses."""
    genes = [g for g in e["footprint"] if g != obs["gene"] and g not in e["signal"]]
    present = [g for g in genes if g in set(map(str, tb.cells.gene_names))]
    if not present:
        return {"reading": "not checked", "basis": "no footprint gene named that is in the object" if genes else
                "no footprint named", "rows": {}}
    _t, sc, _c = tb.program_score(obs["cell"], present)
    sep = separation(sc["pct"], groups, case, direction)
    reading = {"beyond": "met", "raised": "partly"}.get(sep, "not met" if sep != "not measured" else "not checked")
    by_group = {g: [sc["pct"][s] for s in ss if sc["pct"].get(s) is not None] for g, ss in groups.items()}
    return {"reading": reading, "genes": present, "rows": {},
            "basis": f"{', '.join(present)} in {obs['cell']} per sample, expected "
                     f"{'raised' if direction == 'up' else 'lowered'}: {sep}; per group "
                     + ", ".join(f"{g} " + "/".join(f"{v:.0f}" for v in vs) + "%" for g, vs in by_group.items() if vs)}


def check_footprint(tb, e: dict, obs: dict, groups: dict, case: str, seed: int = 0) -> dict:
    """The route's other genes in observation-positive against -negative cells, against the same ratio for genes the
    cell type expresses at random (positive cells often have more RNA, so every gene is detected more in them). For a
    loss, or a route that represses, read per sample instead."""
    _d, sign = route_direction(e, obs)
    if _down(obs) or sign < 0:  # the footprint moves the way the observation does, whatever the cause does
        return _footprint_by_sample(tb, e, obs, groups, case, "down" if _down(obs) else "up")
    c = tb.cells
    genes = [g for g in e["footprint"] if g != obs["gene"] and g not in e["signal"]]
    present = [g for g in genes if g in set(map(str, c.gene_names))]
    if not present:
        return {"reading": "not checked", "basis": "no footprint gene named that is in the object" if genes else
                "no footprint named", "rows": {}}
    F = np.mean([c.gene(g) > 0 for g in present], axis=0)
    lm = c.lineage_mask(obs["cell"])
    names = np.asarray(c.gene_names).astype(str)
    sub = c.X[np.where(lm)[0]]
    det = np.asarray((sub > 0).mean(0)).ravel()
    pool = [g for g in names[det >= 0.05] if g not in present and g != obs["gene"]]
    rng = np.random.default_rng(seed)
    bg = list(rng.choice(pool, size=min(200, len(pool)), replace=False)) if pool else []
    B = np.mean([c.gene(g) > 0 for g in bg], axis=0) if bg else None
    rows = {}
    for s, _m, pos, neg in _pos_neg(tb, obs["cell"], obs["gene"], groups.get(case, [])):
        fr = float(F[pos].mean() / max(F[neg].mean(), 1e-3))
        br = float(B[pos].mean() / max(B[neg].mean(), 1e-3)) if B is not None else 1.0
        rows[s] = {"pos": float(F[pos].mean() * 100), "neg": float(F[neg].mean() * 100), "ratio": round(fr, 2),
                   "background": round(br, 2), "beyond_background": round(fr / br, 2)}
    if not rows:
        return {"reading": "not checked", "basis": f"too few {obs['gene']}+ cells to compare", "rows": {}}
    k = [r["beyond_background"] for r in rows.values()]
    reading = "met" if min(k) >= 1.5 else "partly" if max(k) >= 1.5 or min(k) >= 1.2 else "not met"
    _t, score, _c = tb.program_score(obs["cell"], present)
    by_group = {g: [score["pct"][s] for s in ss if score["pct"].get(s) is not None] for g, ss in groups.items()}
    text = (f"{', '.join(present)}: mean % detected in {obs['gene']}+ vs {obs['gene']}- {obs['cell']} cells "
            + ", ".join(f"{s} {r['pos']:.0f}% vs {r['neg']:.0f}% (x{r['ratio']}; random genes x{r['background']})"
                        for s, r in rows.items())
            + "; per group " + ", ".join(f"{g} " + "/".join(f"{v:.0f}" for v in vs) + "%" for g, vs in by_group.items()
                                         if vs))
    return {"reading": reading, "basis": text, "rows": rows, "genes": present}


def check_link(tb, e: dict, obs: dict) -> dict:
    """The sender's signal against the observation across samples. 'met' needs all three: strong (rho >= 0.5),
    specific (fewer than 25% of disease-up genes correlate as well), and holding within a group, not only across the
    group contrast. The sender's share of the tissue is checked too: when it tracks the observation as well as the
    signal does and the signal adds nothing once it is held constant, the link follows how many sender cells there
    are, not what they make.
    The sign follows the route: a repressor should correlate negatively, and its strength and specificity are read
    on that side; for a loss the specificity null is genes lowered in the disease. A pathway explanation correlates
    the pathway's activity in the responding cells; when the observation gene is one of the pathway's own targets the
    link is partly circular and is capped at partly."""
    direction, sign = route_direction(e, obs)
    b = f"{obs['gene']}@{obs['cell']}"
    circular = ""
    if e.get("kind") == "pathway":
        if not e.get("pathway"):
            return {"reading": "not checked", "basis": "no pathway or regulon code can score"}
        a, ab = f"score:{e['pathway']}@{obs['cell']}", f"lineage:{obs['cell']}"
        targets = (getattr(tb, "_target_genes", None) or (lambda n: []))(e["pathway"])
        if obs["gene"] in targets:
            circular = f"{obs['gene']} is one of {short_pathway(e['pathway'])}'s own target genes"
    else:
        sig = next((g for g in e["signal"] if g in set(map(str, tb.cells.gene_names))), None)
        if sig is None or not e["sender_in_data"]:
            return {"reading": "not checked", "basis": "no signal gene and sender in these data to correlate"}
        a, ab = f"{sig}@{e['sender']}", f"lineage:{e['sender']}"
    try:
        text, data, _c = tb.covary(a, b)
    except Exception as exc:  # noqa: BLE001 - a check that cannot run is said, not hidden
        return {"reading": "not checked", "basis": f"{type(exc).__name__}: {exc}"}
    rho, null = data.get("rho_all"), data.get("null") or {}
    if rho is None or math.isnan(rho):
        return {"reading": "not checked", "basis": text[:600]}
    if _down(obs) or sign < 0:  # the default null is disease-up genes correlating positively
        null = tb._covary_null(data.get("a") or {}, b, rho, against="down" if _down(obs) else "up", sign=sign) or {}
    frac = null.get("frac")
    within = {g: r for g, r in (data.get("rho_within") or {}).items() if r is not None and not math.isnan(r)}
    holds = any(r * sign >= 0.3 for r in within.values())
    abund = partial = abund_err = None
    try:
        _t, d2, _c = tb.covary(ab, b)
        abund = d2.get("rho_all")
        if abund is not None and not math.isnan(abund) and abund >= 0.5:
            _t, d3, _c = tb.covary(a, b, control=[ab])
            partial = (d3.get("partial_all") or [None, None])[1]
    except Exception as exc:  # noqa: BLE001 - the abundance control is extra; the link is still read without it
        abund_err = f"{type(exc).__name__}: {exc}"
    follows_abundance = (abund is not None and not math.isnan(abund) and abund * sign >= rho * sign - 0.1
                         and abund * sign >= 0.5 and (partial is None or partial * sign < 0.3))
    pool = f"disease-{'down' if _down(obs) else 'up'} genes"
    gaps = []
    if frac is not None and frac >= 0.25:
        gaps.append(f"not specific ({frac:.0%} of {pool} correlate as well)")
    if circular:
        gaps.append(f"partly circular ({circular})")
    if not holds:
        gaps.append("only across the group contrast (" + (", ".join(f"within {g} {r:.2f}" for g, r in within.items())
                                                           or "no group has >= 4 samples") + ")")
    if follows_abundance:
        gaps.append(f"follows sender abundance ({e['sender']} share of cells rho {abund:.2f}"
                    + (f"; holding it constant, partial rho {partial:+.2f}" if partial is not None else "") + ")")
    reading = "not met" if rho * sign < 0.5 else "partly" if gaps else "met"
    basis = (f"{a} against {b} across samples: Spearman {rho:.2f}"
             + (" (a repressor: expected negative)" if sign < 0 else "")
             + (f"; {frac:.0%} of {pool} correlate as well" if frac is not None else "")
             + ("; " + ", ".join(f"within {g} {r:.2f}" for g, r in within.items()) if within else "")
             + (f"; {e['sender']} share of cells rho {abund:.2f}" if abund is not None and not math.isnan(abund) else "")
             + (f"; sender abundance not checked ({abund_err})" if abund_err else "")
             + (". Partly: " + "; ".join(gaps) if gaps and rho * sign >= 0.5 else ""))
    return {"reading": reading, "basis": basis, "rho": rho, "null_frac": frac, "within": within,
            "abundance_rho": abund, "partial_rho": partial}


_STEP_SYMBOL = re.compile(r"NF-[κk]B|[A-Z]{2,4}-(?:[0-9]{1,2}[αβγ]?|[αβγκ])|(?:[A-Z][A-Z0-9]{2,14}|[A-Z][0-9])(?![a-z])")
_STOP = {"the", "a", "an", "of", "in", "and", "or", "to", "by", "via", "with", "state", "program", "module", "cells",
         "cell", "activation", "induction", "transcription", "co-expression", "member", "also"}


def _step_query(b: dict) -> str:
    """A bridge step as a search: the gene and pathway symbols on each side (a proposer writes the step as prose, and
    prose ANDed word by word finds nothing); two per side, and a side naming no symbol keeps two content words."""
    def side(text: str) -> list[str]:
        # drop asides of three or more words ("(no paper shown links ...)"); keep "(CXCL5)" or "(IL1A/IL1R1)"
        text = re.sub(r"\((?:[^)\s]*\s+){2,}[^)]*\)?", " ", str(text))
        syms = list(dict.fromkeys(_STEP_SYMBOL.findall(text)))
        if syms:
            return syms[:2]
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z-]+", text) if w.lower() not in _STOP]
        return words[:2]
    return " ".join(dict.fromkeys(side(b.get("from", "")) + side(b.get("to", ""))))


def literature(llm, tag: str, es: list[dict], obs: dict, case_papers: list[dict], search) -> None:
    """EX4 literature: code searches each explanation's step ("<signal> <gene>" for each signal gene), its receptor's
    route ("<receptor> <gene>") and each bridge step; a reader says which retrieved paper shows the step, the route or
    each bridge step. A PMID counts only if it was retrieved for that step; a route paper counts for every explanation
    acting through that receptor, since a receptor shown to induce the gene is known for each of its ligands."""
    case_ids = {p["pmid"] for p in case_papers}
    blocks = []
    for e in es:
        e["papers"], steps = [], []
        heads = e["signal"][:LIT_GENES] + (e.get("upstream") or [])[:1] if e.get("kind") == "pathway" else \
            e["signal"][:LIT_GENES]
        queries = ([("direct", f"{g} {obs['gene']}") for g in heads]
                   + [(f"route {r}", f"{r} {obs['gene']}") for r in e["receptor"][:LIT_GENES]]
                   + [(f"step {i}", _step_query(b)) for i, b in enumerate(e["known"]["bridge"], 1)])
        for label, q in queries:
            got = []
            if search is not None and q.strip():
                # relevance ranking favours recent reviews; the step itself is often shown in older work that names
                # the proteins (LIGHT, lymphotoxin beta receptor), so every step searches that window too
                for kw in [{}, {"until": LIT_OLDER, "names": True}]:
                    try:
                        _t, d = search(q, n=5, **kw)
                        got += [{"pmid": str(p["pmid"]), "title": p.get("title", ""),
                                 "quotes": list(p.get("quotes") or [])[:2]}
                                for p in d.get("papers") or [] if p.get("pmid")
                                and str(p["pmid"]) not in {x["pmid"] for x in got}]
                    except Exception as exc:  # noqa: BLE001
                        e["search_error"] = f"{type(exc).__name__}: {exc}"
            steps.append({"label": label, "query": q, "papers": got})
            e["papers"] += [p["pmid"] for p in got]
        e["lit_steps"] = steps
        cited = [e["known"]["pmid"]] + [b["pmid"] for b in e["known"]["bridge"]]
        verb = "represses" if e.get("effect") == "represses" else "induces"
        who = (f"{e['signal'][0]} activity in {obs['cell']}" + (f" (set off by {', '.join(e['upstream'])}"
               f"{' from ' + e['upstream_sender'] if e.get('upstream_sender') else ''})" if e.get("upstream") else "")
               if e.get("kind") == "pathway" else f"{', '.join(e['signal'])} from {e['sender']}")
        blocks.append(f"{e['id']} {who} via {', '.join(e['receptor']) or '?'} "
                      f"{verb} {obs['gene']} in {obs['cell']}. Cited: {', '.join(p for p in cited if p) or 'none'}."
                      + "".join(f"\n  BRIDGE step {i}: {b['from']} -> {b['to']} (cited {b['pmid'] or 'none'})"
                                for i, b in enumerate(e["known"]["bridge"], 1))
                      + "".join(f"\n  Papers for {s['label']} ({s['query']}):\n" + "\n".join(
                          f"    PMID {p['pmid']} {p['title']}" + "".join(f'\n      "{q}"' for q in p["quotes"])
                          for p in s["papers"]) for s in steps if s["papers"]))
    receptors = list(dict.fromkeys(r for e in es for r in e["receptor"]))
    if receptors:
        blocks.append("RECEPTORS: " + ", ".join(receptors))
    blocks.append(f"PAPERS ON WHAT {'LOWERS' if _down(obs) else 'INDUCES'} " + obs["gene"]
                  + " (any explanation may cite these):\n"
                  + _papers_text(case_papers))
    ans = _ask(llm, f"{tag}:literature", agents.EXPLAIN_LITERATURE_SYSTEM, "\n\n".join(blocks)) or {}
    got = {d.get("id"): d for d in ans.get("explanations") or [] if isinstance(d, dict)}
    # receptor -> every paper retrieved for an explanation acting through it (a paper on that receptor inducing the
    # gene can surface under a sibling receptor's query); the reader still has to say it shows this receptor's route
    route_papers: dict[str, set] = {}
    for e in es:
        for r in e["receptor"]:
            route_papers.setdefault(r, set()).update(p["pmid"] for st in e["lit_steps"] for p in st["papers"])
    # a receptor's route is read once and holds for every ligand acting through it, so it cannot hinge on whether
    # the reader repeats it under each explanation
    shown = {}
    for x in ans.get("routes") or []:
        r, pm = (x.get("receptor"), _pmid(x.get("pmid"))) if isinstance(x, dict) else ("", "")
        if r in route_papers and pm and pm in case_ids | route_papers[r]:
            shown.setdefault(r, pm)
    for e in es:
        d = got.get(e["id"], {})
        direct_papers = {p["pmid"] for st in e["lit_steps"] if st["label"] == "direct" for p in st["papers"]}
        direct_ok = case_ids | direct_papers
        direct = _pmid(d.get("direct"))
        route = _pmid(d.get("route"))
        route_via = next((r for r in e["receptor"] if route and route in case_ids | route_papers.get(r, set())), "")
        if not route_via:
            route_via = next((r for r in e["receptor"] if r in shown), "")
            route = shown.get(route_via, "")
        steps_ok = []
        for i, st in enumerate([st for st in e["lit_steps"] if st["label"].startswith("step ")], 1):
            ok = case_ids | {p["pmid"] for p in st["papers"]} | direct_papers
            said = next((_pmid(b.get("pmid")) for b in d.get("bridge") or [] if isinstance(b, dict)
                         and str(b.get("step")) == str(i)), "")
            steps_ok.append(said if said in ok else "")
        direct = direct if direct in direct_ok else ""
        if direct:
            e["criteria"]["known"] = {"reading": "met", "basis": f"PMID {direct} shows the step directly", "by": "code"}
        elif route_via:
            e["criteria"]["known"] = {"reading": "partly", "basis": f"the route is shown: PMID {route} shows "
                                      f"{route_via} signalling "
                                      f"{'repressing' if e.get('effect') == 'represses' else 'inducing'} "
                                      f"{obs['gene']}; that this signal acts through "
                                      f"{route_via} here is the explanation's claim", "by": "code"}
        elif steps_ok and all(steps_ok):
            e["criteria"]["known"] = {"reading": "partly", "basis": "a composed bridge, each step shown: "
                                      + "; ".join(f"{b['from']} -> {b['to']} PMID {p}" for b, p in
                                                  zip(e["known"]["bridge"], steps_ok)), "by": "code"}
        else:
            e["criteria"]["known"] = {"reading": "not met", "basis": "no retrieved paper shows the step"
                                      + (f" (cited {', '.join(p for p in [e['known']['pmid']] if p)}: not retrieved "
                                         f"or not showing it)" if e["known"]["pmid"] else ""), "by": "code"}
        e["known"]["verified"] = direct
        e["known"]["route_verified"] = route if route_via else ""
        e["known"]["bridge_verified"] = steps_ok


LIT_GENES = 3  # signal and receptor genes searched per explanation
LIT_OLDER = 2016  # the second search window for every step: published up to this year
SCREEN_MAX = 10
AUTOCRINE_MAX = 3


def screen_candidates(screen_data: dict | None, es: list[dict], cap: int = SCREEN_MAX) -> list[dict]:
    """EX3b: every screen candidate a specialist did not propose, with its receptor on the responding cells, becomes
    an explanation that code checks like the rest (proposer "screen"), so a signal the data support cannot go
    missing because no one thought of it. Matrix and contact ligands are left out; the cap keeps the table readable."""
    covered = {(g.upper(), e["sender"].lower()) for e in es for g in e["signal"]}
    out, n, own = [], len(es), 0
    cands = (screen_data or {}).get("candidates") or []
    for d in sorted(cands, key=lambda d: d.get("kind") != "paracrine"):  # other cells first; the screen's order within
        if len(out) >= cap:
            break
        if d.get("kind") == "autocrine" and own >= AUTOCRINE_MAX:  # its own ligands are mostly its program
            continue
        lig, sender = str(d.get("ligand", "")).upper(), str(d.get("sender", ""))
        if (not lig or not sender or d.get("kind") == "matrix" or not d.get("receptor_on_cell")
                or (lig, sender.lower()) in covered):
            continue
        covered.add((lig, sender.lower()))
        own += d.get("kind") == "autocrine"
        recs = [r for r in d.get("receptors") or [] if not r.endswith("(low)")]
        n += 1
        out.append({"id": f"E{n}", "title": f"{lig} from {sender} (from the screen)", "proposers": ["screen"],
                    "kind": "signal", "effect": "induces", "signal": [lig], "sender": sender, "sender_in_data": True, "receptor": recs, "route": "",
                    "starter": "", "known": {"pmid": "", "bridge": []}, "footprint": [], "early_pmid": "",
                    "explains": [], "predicts": "", "criteria": {}})
    return out


def standard_checks(tb, es: list[dict], obs: dict, puzzle_ids: set[str]) -> None:
    """EX4-EX5: every explanation's code-checked criteria; 'early' is the proposer's claim, marked judgment."""
    groups = tb._groups()
    case, counts = tb.case, _counts(tb)
    for e in es:
        e.setdefault("criteria", {})
        direction, _sign = route_direction(e, obs)
        sender = (check_activity(tb, e, obs, groups, case, direction) if e.get("kind") == "pathway"
                  else check_sender(tb, e, groups, case, counts, direction))
        e["checks"] = {"sender": sender,
                       "receptor": check_receptor(tb, e, obs, groups, case),
                       "footprint": check_footprint(tb, e, obs, groups, case),
                       "link": check_link(tb, e, obs)}
        for k, v in e["checks"].items():
            e["criteria"][k] = {"reading": v["reading"], "basis": v["basis"], "by": "code"}
        e["criteria"]["early"] = {"reading": "judgment", "basis": e["starter"] or ("no proposer argued it (from the "
                                  "screen)" if e["proposers"] == ["screen"] else "no starter given"),
                                  "by": "proposer", "pmid": e["early_pmid"]}
        ex = [p for p in e["explains"] if p in puzzle_ids]
        e["criteria"]["explains"] = {"reading": "met" if ex else "not met",
                                     "basis": f"also explains {', '.join(ex)}" if ex else "no other puzzle",
                                     "by": "code"}


def score(e: dict) -> int:
    return sum(POINTS.get(e["criteria"].get(k, {}).get("reading"), 0) for k in SCORED)


def different_starter(a: dict, b: dict) -> bool:
    return a["sender"].lower() != b["sender"].lower() or not set(a["signal"]) & set(b["signal"])


def head_to_head(es: list[dict]) -> tuple[dict | None, dict | None]:
    """EX6: the lead by criteria met, and the strongest rival with a different starter."""
    ranked = sorted(es, key=lambda e: (-score(e), int(e["id"][1:])))
    if not ranked:
        return None, None
    lead = ranked[0]
    return lead, next((e for e in ranked[1:] if different_starter(lead, e)), None)


# ---- EX6: the debate --------------------------------------------------------------------------------------------
def table_text(es: list[dict]) -> str:
    out = []
    for e in es:
        what = (f"{e['signal'][0]} activity in the responding cells"
                + (f", set off by {', '.join(e['upstream'])}" + (f" from {e['upstream_sender']}"
                   if e.get("upstream_sender") else "") if e.get("upstream") else "")
                if e.get("kind") == "pathway" else f"{', '.join(e['signal'])} from {e['sender']}")
        out.append(f"{e['id']} [{', '.join(e['proposers'])}] {e['title']}: {what} "
                   f"{'represses' if e.get('effect') == 'represses' else 'induces'}"
                   f" via {', '.join(e['receptor']) or '?'} ({e['route'] or 'route not given'}); starter: "
                   f"{e['starter'] or '?'}; predicts: {e['predicts'] or '?'}. Code's score {score(e)}.")
        for k in CRITERIA:
            c = e["criteria"].get(k, {})
            out.append(f"   {k}: {c.get('reading', 'not checked')} ({c.get('by', '')}) - {c.get('basis', '')[:900]}")
    return "\n".join(out)


def _args(tool: str, args: dict) -> dict:
    """The argument forms agents send, put in the tool's form: a comma list where a gene list is meant, and covary
    given gene and lineage separately. A member is shown the tools' names and not their descriptions, so its search
    with no number keeps the 5 papers it has had (SPEC E13 a)."""
    a = dict(args or {})
    if tool == "literature_search":
        a.setdefault("n", 5)
    for key in ("genes_a", "genes_b", "genes"):
        if isinstance(a.get(key), str) and "," in a[key]:
            a[key] = [g.strip() for g in a[key].split(",") if g.strip()]
    if tool == "covary":  # every name seen for the two sides: the sender's signal (a) and the observation (b)
        side = {"a": (("gene_a", "ligand", "signal", "source_gene"), ("lineage_a", "sender", "source_lineage")),
                "b": (("gene_b", "target_gene", "target", "gene"), ("lineage_b", "target_lineage", "lineage"))}
        for x, (gks, lks) in side.items():
            g = next((k for k in gks if a.get(k)), None)
            lin = next((k for k in lks if a.get(k)), None)
            if x not in a and g and lin:
                a[x] = f"{a.pop(g)}@{a.pop(lin)}"
    return a


def _card(tb, k: int, tool: str, args: dict, asked_by: str) -> dict:
    if tool not in CHECK_TOOLS:
        return {"id": f"C{k}", "tool": tool, "args": args, "ok": False, "asked_by": asked_by,
                "summary": f"not run: {tool!r} is not one of {', '.join(CHECK_TOOLS)}"}
    r = tb.run(ToolCall(tool=tool, args=_args(tool, args)), f"R{9000 + k:04d}")
    return {"id": f"C{k}", "tool": tool, "args": args, "ok": r.ok, "asked_by": asked_by,
            "summary": agents.clip(r.summary, CARD_CAP), "caveats": list(r.caveats or [])}


def debate(llm, tag: str, tb, es: list[dict], lead: dict, rival: dict, case: str, rounds: int = 2,
           max_checks: int = 6) -> tuple[list[dict], list[dict], list[dict]]:
    """Lead against rival, each specialist in turn; a message is posted only if it changes a criterion's reading
    with evidence that exists, brings a result, or asks for a check (which code runs at once)."""
    posted, dropped, cards = [], [], []
    pmids = {p for e in es for p in e.get("papers") or []} | {p for e in es for p in [e["known"].get("pmid")] if p}
    by = {e["id"]: e for e in es}
    for r in range(1, rounds + 1):
        for m in MEMBERS:
            name, persona = agents.CONFERENCE_MEMBERS[m]
            user = "\n\n".join([case, f"HEAD TO HEAD: the lead {lead['id']} against the rival {rival['id']}.",
                                "THE EXPLANATIONS AND THEIR CRITERIA:\n" + table_text([lead, rival]),
                                "CHECKS RUN SO FAR (cards):\n" + ("\n\n".join(
                                    f"{c['id']} {c['tool']}({json.dumps(c['args'])}) asked by {c['asked_by']}:\n"
                                    f"{c['summary']}" for c in cards) or "(none)"),
                                "THE DEBATE SO FAR:\n" + ("\n".join(f"{p['id']} {p['speaker']}: {p['text']}"
                                                                    for p in posted) or "(nothing posted yet)"),
                                f"Round {r} of {rounds}. Tools you may ask for: {', '.join(CHECK_TOOLS)}."])
            d = _ask(llm, f"{tag}:debate:{r}:{m}", agents.EXPLAIN_DEBATE_SYSTEM.format(role=name, persona=persona),
                     user) or {}
            msg = {"id": f"T{len(posted) + len(dropped) + 1}", "round": r, "speaker": m, "kind": _s(d.get("kind"), 20),
                   "text": _s(d.get("text"), 1200)}
            ev = [str(x) for x in d.get("evidence") or []]
            known_ev = [x for x in ev if x in {c["id"] for c in cards} or _pmid(x) in pmids]
            if msg["kind"] == "check" and isinstance(d.get("check"), dict) and len(cards) < max_checks:
                ch = d["check"]
                card = _card(tb, len(cards) + 1, _s(ch.get("tool"), 40),
                             ch.get("args") if isinstance(ch.get("args"), dict) else {}, m)
                card["why"] = _s(ch.get("why"), 400)
                cards.append(card)
                msg["card"] = card["id"]
                posted.append(msg)
            elif msg["kind"] == "reading" and known_ev and d.get("explanation") in (lead["id"], rival["id"]) \
                    and d.get("criterion") in CRITERIA and d.get("reading") in READINGS:
                e = by[d["explanation"]]
                old = e["criteria"].get(d["criterion"], {}).get("reading")
                msg.update({"explanation": d["explanation"], "criterion": d["criterion"], "from": old,
                            "to": d["reading"], "evidence": known_ev})
                e.setdefault("debate_readings", []).append({k: msg[k] for k in ("criterion", "from", "to", "evidence",
                                                                                  "speaker", "text")})
                posted.append(msg)
            elif msg["kind"] == "result" and known_ev:
                msg["evidence"] = known_ev
                posted.append(msg)
            else:
                msg["why_dropped"] = ("no change, result or check" if msg["kind"] not in ("check", "reading", "result")
                                      else "its evidence is not a card or a retrieved paper" if not known_ev
                                      and msg["kind"] != "check" else "malformed or over the check budget")
                dropped.append(msg)
    return posted, dropped, cards


# ---- EX7: the judge ---------------------------------------------------------------------------------------------
def judge(llm, tag: str, case: str, es: list[dict], lead: dict | None, rival: dict | None, posted: list[dict],
          cards: list[dict]) -> dict:
    user = "\n\n".join([case, "THE EXPLANATIONS AND THEIR CRITERIA (code's readings, with any changed in the debate "
                              "listed under each):\n" + table_text(es) + "".join(
                                  f"\n{e['id']} debate: " + "; ".join(f"{d['criterion']} {d['from']} -> {d['to']} "
                                                                      f"({d['speaker']}, {', '.join(d['evidence'])})"
                                                                      for d in e["debate_readings"])
                                  for e in es if e.get("debate_readings")),
                        f"Code's provisional lead {lead['id'] if lead else '-'}, rival {rival['id'] if rival else '-'}.",
                        "CARDS:\n" + ("\n\n".join(f"{c['id']} {c['tool']}: {c['summary'][:2500]}" for c in cards)
                                      or "(none)"),
                        "DEBATE:\n" + ("\n".join(f"{p['id']} {p['speaker']}: {p['text']}" for p in posted) or "(none)")])
    d = _ask(llm, f"{tag}:judge", agents.EXPLAIN_JUDGE_SYSTEM, user) or {}
    ids = [e["id"] for e in es]
    order = sorted(es, key=lambda e: (-score(e), int(e["id"][1:])))
    ranking = [i for i in dict.fromkeys(d.get("ranking") or []) if i in ids]
    ranking += [e["id"] for e in order if e["id"] not in ranking]
    overrides = [{"explanation": o.get("explanation"), "criterion": o.get("criterion"), "why": _s(o.get("why"), 600)}
                 for o in d.get("overrides") or [] if isinstance(o, dict) and o.get("criterion") in CRITERIA
                 and o.get("explanation") in ids]
    sc = {e["id"]: score(e) for e in es}
    said = {o["explanation"] for o in overrides}
    unstated = [f"{a} above {b}" for k, a in enumerate(ranking) for b in ranking[k + 1:]
                if sc[b] > sc[a] and not ({a, b} & said)]
    lead_id = d.get("lead") if d.get("lead") in ids else (ranking[0] if ranking else None)
    rival_id = d.get("rival") if d.get("rival") in ids and d.get("rival") != lead_id else next(
        (i for i in ranking if i != lead_id), None)
    pr = d.get("premise") if isinstance(d.get("premise"), dict) else {}
    card_ids = {c["id"] for c in cards if c.get("ok")}
    ev = [x for x in pr.get("evidence") or [] if x in card_ids]
    fails = pr.get("verdict") == "fails" and bool(ev)  # a premise is ruled out only on cards that ran
    premise_v = {"verdict": "fails" if fails else "holds", "why": _s(pr.get("why"), 1200), "evidence": ev,
                 **({"unsupported": "the judge said it fails but cited no card that ran"}
                    if pr.get("verdict") == "fails" and not ev else {})}
    return {"premise": premise_v, "ranking": ranking, "lead": lead_id, "rival": rival_id, "tie": bool(d.get("tie")),
            "split_by": _s(d.get("split_by"), 600), "why": _s(d.get("why"), 2000), "overrides": overrides,
            "unstated_overrides": unstated}


# ---- one puzzle, the run ----------------------------------------------------------------------------------------
def _pathway_names(tb) -> list[str]:
    """The pathways and TF regulons code can score, for a pathway explanation to name (empty without the knowledge
    base)."""
    if getattr(tb, "kb", None) is None:
        return []
    from mechanist import findings as fnd
    try:
        return list(fnd.gene_sets(tb.kb))
    except Exception:  # noqa: BLE001 - without the sets a pathway explanation is simply not offered
        return []


def explain_puzzle(llm, tag: str, tb, puzzle: dict, obs: dict, puzzles: list[dict], search, disease: str,
                   phenotype: str, rounds: int = 2, workers: int = 4) -> dict:
    lineages = sorted(map(str, tb.cells.obs.lineage.unique()))
    case = gather(tb, puzzle, obs, search, disease)
    case["premise"] = premise(tb, obs)
    if case["premise"] and case["premise"]["reading"] == "fails":  # nothing to explain: said, and no one proposes
        return {"id": puzzle["id"], "why": puzzle["why"], "status": "premise fails", "observation": obs,
                "case": {k: v for k, v in case.items() if k != "screen_data"}, "explanations": [],
                "provisional": {"lead": None, "rival": None}, "debate": [], "dropped": [], "cards": [],
                "judgment": {}}
    sets = _pathway_names(tb)
    pathways = [short_pathway(n) for n in sets if n.startswith("PROGENy ")]  # TF regulons are named by symbol
    text = case_text(puzzle, obs, case, puzzles, lineages, phenotype, pathways)
    resolve = (lambda n: tb._resolve_set(n, sets)) if sets else None
    es = propose(llm, tag, text, lineages, workers, cell=obs["cell"], resolve=resolve)
    es += screen_candidates(case.get("screen_data"), es)
    for e in es:
        e["criteria"] = {}
    standard_checks(tb, es, obs, {p["id"] for p in puzzles if p["id"] != puzzle["id"]})
    literature(llm, tag, es, obs, case["papers"], search)
    lead, rival = head_to_head(es)
    posted, dropped, cards = (debate(llm, tag, tb, es, lead, rival, text, rounds) if lead and rival else ([], [], []))
    verdict = judge(llm, tag, text, es, lead, rival, posted, cards) if es else {}
    status = "premise fails" if (verdict.get("premise") or {}).get("verdict") == "fails" else "explained"
    for e in es:
        e["score"] = score(e)
    return {"id": puzzle["id"], "why": puzzle["why"], "status": status, "observation": obs,
            "case": {k: v for k, v in case.items() if k != "screen_data"},
            "explanations": es, "provisional": {"lead": lead["id"] if lead else None,
                                                "rival": rival["id"] if rival else None},
            "debate": posted, "dropped": dropped, "cards": cards, "judgment": verdict}


def run(runner, source, puzzles_dir, only: list[str] | None = None, rounds: int = 2) -> dict:
    """Phases 2-3 on a source run's records and a phase 1 run's puzzles, written to the new run's explanations.json."""
    from pathlib import Path

    from mechanist.records import Finding

    src, pz = Path(source), json.loads((Path(puzzles_dir) / "puzzles.json").read_text())
    rows = json.loads((src / "findings.json").read_text())["findings"]
    tb = runner.toolbox([Finding.model_validate(f) for f in rows])
    if tb.kb is None:  # EX1 needs the curated routes; a case gathered without them is not the case
        raise SystemExit(f"no knowledge base at {runner.kb_dir}: pass --kb-dir (the routes upstream_screen reads)")
    lit = tb.lit
    search = lit.search if lit is not None else None
    diffs = {x["id"]: x for x in pz["differences"]}
    out = []
    for p in pz["puzzles"]:
        if only and p["id"] not in only:
            continue
        obs = observation(p, diffs)
        if obs is None:
            out.append({"id": p["id"], "why": p["why"], "status": "not explained in this build",
                        "reason": "not a gene raised in a cell type (a question, a missing expectation or a loss)"})
            continue
        out.append(explain_puzzle(runner.llm, f"explain:{p['id']}", tb, p, obs, pz["puzzles"], search,
                                  runner.cfg.disease, runner.cfg.disease_phenotype or "", rounds))
        (runner.dir / "explanations.json").write_text(json.dumps(
            {"source": src.name, "puzzles_run": Path(puzzles_dir).name, "literature": "searched" if search else
             "not searched", "puzzles": out}, indent=1, ensure_ascii=False, default=str))
    res = {"source": src.name, "puzzles_run": Path(puzzles_dir).name,
           "literature": "searched" if search else "not searched", "puzzles": out}
    (runner.dir / "explanations.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    return res
