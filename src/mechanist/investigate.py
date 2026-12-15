"""Investigation bookkeeping (no LLM): which questions must be asked, whether they were, and whether answers and
synthesis links cite evidence that exists.

The investigator decides what to ask; code decides what it may not skip. For every hypothesis step the run must ask
why the target cell is there, what it is doing, and why the source cell makes the mediator; for every hypothesis, how
its steps relate, how it explains the disease, whether it is specific, and whether it could be an artifact.
"""

from __future__ import annotations

import html
import itertools
import json
import math
import re
import unicodedata
from collections.abc import Callable

from mechanist.records import Hypothesis, Objection, Question, Requirement, Synthesis, ToolResult
from mechanist.verify import CELL_FAMILIES, cell_family

RESOLVED = {"answered", "partial", "unanswerable_with_data", "needs_literature"}
ID_RE = re.compile(r"^([FR])0*(\d+)$")


KIND_SYNONYMS = {
    "expansion": "presence", "abundance": "presence", "recruitment": "presence", "composition": "presence",
    "lineage_share": "presence",
    "output": "output", "secretion": "output", "secreted": "output", "effector": "output", "product": "output",
    "products": "output", "effector_output": "output",
    "state": "function", "phenotype": "function", "program": "function", "markers": "function",
    "state_markers": "function", "state_composition": "function", "gene_by_state": "function",
    "program_score": "function",
    "induction": "upstream", "inducer": "upstream", "source": "upstream", "mechanism": "upstream",
    "incoming_signals": "upstream", "ligand_targets": "upstream",
    "covariation": "relation", "correlation": "relation", "coexpression": "relation", "covary": "relation",
    "co-expression": "relation", "link": "relation",
    "disease": "disease_link", "pathology": "disease_link", "phenotype_link": "disease_link",
    "specific": "specificity", "comparison": "specificity",
    "batch": "artifact", "confound": "artifact", "contamination": "artifact", "artefact": "artifact",
}


def normalize_kind(kind) -> str:
    """Models sometimes put a tool name or a synonym in 'kind'; map it to a question type (else 'other')."""
    k = str(kind or "").strip().lower().replace(" ", "_")
    if k in {"presence", "function", "output", "upstream", "relation", "disease_link", "specificity", "artifact"}:
        return k
    return KIND_SYNONYMS.get(k, "other")


def normalize_id(x: str) -> str:
    """'F4' / 'F004' -> 'F0004' (zero padding only; anything else is returned unchanged)."""
    m = ID_RE.match(str(x).strip())
    return f"{m.group(1)}{int(m.group(2)):04d}" if m else str(x).strip()


def cited_id(x, pool) -> str:
    """The id in pool that x names, as written or zero-padded ('R2' or 'R0002'); "" when it names none."""
    x = str(x or "").strip()
    return x if x and x in pool else normalize_id(x) if x and normalize_id(x) in pool else ""


OUTPUT_TEXT = ("What do {cell} cells make that acts on other cells or on the tissue (secreted proteins, antibodies, cytokines, "
               "chemokines, proteases, ligands), compared with the comparators, and which "
               "cells carry the receptor or are affected?")


FUNCTION_TEXT = "What are the {cell} cells doing there (state, effector program)?"


def requirements(hyps: list[Hypothesis], expanded: list[str] | None = None) -> list[Requirement]:
    """Questions the investigation must ask. expanded: cell types expanded in the disease (composition findings);
    each, like every cell type in a hypothesis, must have its output examined (what it makes, who receives it)."""
    reqs: list[Requirement] = []
    seen: set[tuple] = set()

    index: dict[tuple, Requirement] = {}

    def add(kind, text, cell=None, gene=None, hid=None, cells=(), priority=3):
        key = (kind, cell_family(cell) if cell else None, gene.upper() if gene else None, hid)
        if key in index:  # the same question raised again by a more important hypothesis keeps the higher priority
            index[key].priority = min(index[key].priority, priority)
            return
        seen.add(key)
        index[key] = Requirement(kind=kind, cell=cell, gene=gene, hypothesis_id=hid, cells=list(cells), text=text,
                                 priority=priority)
        reqs.append(index[key])

    mech = [h for h in hyps if not h.non_mechanistic and not h.withdrawn]
    for h in mech:
        starting = not h.id.startswith("L")  # literature-scout leads rank below the starting hypotheses
        hc = sorted({c for s in h.steps for c in (s.source_cell, s.target_cell) if c})
        key_step = next((s for s in h.steps if s.genes), h.steps[0] if h.steps else None)
        for s in h.steps:
            gene = s.genes[0] if s.genes else None
            target = s.target_cell or s.source_cell
            pr = (1 if starting else 2) if s is key_step else 3
            add("presence", f"Why are {target} cells present/expanded?", cell=target, priority=pr)
            add("function", FUNCTION_TEXT.format(cell=target), cell=target, priority=pr)
            for c in {s.source_cell, s.target_cell} - {None, ""}:
                add("output", OUTPUT_TEXT.format(cell=c), cell=c, priority=1)
            if gene:
                add("upstream", f"Why do {s.source_cell} cells make {gene}? What induces it, and who sends that "
                    f"signal?", cell=s.source_cell, gene=gene, priority=pr)
        for ro in h.roles:  # a proposed role makes what that cell is doing a key question
            add("presence", f"Why are {ro.cell} cells present/expanded?", cell=ro.cell, priority=1 if starting else 2)
            add("function", FUNCTION_TEXT.format(cell=ro.cell), cell=ro.cell, priority=1 if starting else 2)
            hc = sorted({*hc, ro.cell})
        hp = 2 if starting else 3
        if len(h.steps) >= 2:
            add("relation", f"{h.id}: are its steps one program (same cells/samples) or separate?", hid=h.id, cells=hc,
                priority=hp)
        add("disease_link", f"{h.id}: how does this explain the disease phenotype?", hid=h.id, cells=hc, priority=hp)
        add("specificity", f"{h.id}: is this specific to {h.disease}, or shared with the other disease?", hid=h.id,
            cells=hc, priority=hp)
        add("artifact", f"{h.id}: could few cells, one dominant sample, contamination or cross-study controls explain "
            f"it?", hid=h.id, cells=hc, priority=hp)
    for c in expanded or []:
        add("output", OUTPUT_TEXT.format(cell=c), cell=c, priority=1)
    if len(mech) >= 2:
        add("relation", "Are the hypotheses connected (shared cells, programs, feed-forward loops) or independent?",
            hid="*", priority=2)
    return sorted(reqs, key=lambda r: r.priority)


def satisfies(q: Question, r: Requirement) -> bool:
    if q.kind != r.kind:
        return False
    if r.cell and not any(cell_family(c) == cell_family(r.cell) for c in q.cells):
        return False
    if r.gene and r.gene.upper() not in {g.upper() for g in q.genes} and r.gene.upper() not in q.text.upper():
        return False
    if r.hypothesis_id == "*":
        return len(set(q.hypothesis_ids)) >= 2 or "*" in q.hypothesis_ids
    if not r.hypothesis_id or r.hypothesis_id in q.hypothesis_ids or r.hypothesis_id in q.text:
        return True
    # a hypothesis-level question about the hypothesis's own cells counts too
    fams = {cell_family(c) for c in r.cells}
    return bool(fams) and any(cell_family(c) in fams for c in q.cells)


def _subtree(q: Question, qs: list[Question]) -> list[Question]:
    kids: dict[str, list[Question]] = {}
    for x in qs:
        if x.parent_id:
            kids.setdefault(x.parent_id, []).append(x)
    out, todo, seen = [], [q], set()
    while todo:
        x = todo.pop()
        if x.id in seen:
            continue
        seen.add(x.id)
        out.append(x)
        todo += kids.get(x.id, [])
    return out


def inducer_tested(q: Question, qs: list[Question], results: dict[str, ToolResult], mediator: str | None) -> bool:
    """An upstream question only counts once a candidate inducer (a gene other than the mediator) was profiled across
    all lineages (gene_profile without a lineage), in this question or a follow-up of it."""
    med = (mediator or "").upper()
    for x in _subtree(q, qs):
        for rid in x.result_ids:
            r = results.get(rid)
            if r is None or not r.ok or r.tool != "gene_profile" or r.args.get("lineage"):
                continue
            genes = r.args.get("gene")
            genes = genes if isinstance(genes, list) else [genes]
            if any(str(g).upper() != med for g in genes if g):
                return True
    return False


def _genes(arg) -> list[str]:
    vals = arg if isinstance(arg, list) else [arg]
    return [str(v).upper() for v in vals if v]


def _profiles(r: ToolResult) -> list[tuple[str, str, dict]]:
    """(gene, lineage, {sample: % expressing}) from a gene_profile result, single gene or list."""
    genes = _genes(r.args.get("gene"))
    data = r.data or {}
    per_gene = data if isinstance(r.args.get("gene"), list) else {genes[0] if genes else "": data}
    out = []
    for g, lins in per_gene.items():
        if not isinstance(lins, dict):
            continue
        for lin, vals in lins.items():
            if isinstance(vals, dict) and any(isinstance(v, (int, float)) for v in vals.values()):
                out.append((str(g).upper(), str(lin), {k: v for k, v in vals.items() if isinstance(v, (int, float))}))
    return out


def _vals(per_sample: dict, samples: list[str]) -> list[float]:
    return [per_sample[s] for s in samples if per_sample.get(s) is not None]


def receptor_ok(per_sample: dict, groups: dict[str, list[str]] | None, case: str | None, reference: str | None,
                min_pct: float) -> bool:
    """A receptor counts on a cell if every disease sample expresses it (>= min_pct) and, given groups, the disease
    average is above the reference-group average. (Full separation would be too strict for receptors: LTBR is on
    46-58% of PG fibroblasts and 15-49% of control fibroblasts.)"""
    if not groups or not case:
        return max(per_sample.values(), default=0) >= min_pct
    cv = _vals(per_sample, groups.get(case, []))
    if len(cv) < 2 or min(cv) < min_pct:
        return False
    rv = _vals(per_sample, groups.get(reference or "", []))
    return not rv or sum(cv) / len(cv) > sum(rv) / len(rv)


# Samples a group needs before "every sample of one group beyond every sample of another" is said. A cohort needs two,
# so the claim is a consistency; an index-patient study is one patient against single reference samples by design, so
# one is enough and every such claim is per sample. The runner sets it from the study design.
MIN_N = 2


def ligand_differs(per_sample: dict, groups: dict[str, list[str]] | None, case: str | None) -> bool:
    """A ligand counts if, in some lineage, every disease sample is above every sample of at least one other group."""
    if not groups or not case:
        return True
    cv = _vals(per_sample, groups.get(case, []))
    if len(cv) < MIN_N:
        return False
    return any(len(rv := _vals(per_sample, ss)) >= MIN_N and min(cv) > max(rv) for g, ss in groups.items() if g != case)


# What counts as a TEST of a candidate inducer: evidence that can discriminate between candidates, in the cell that
# is supposed to respond. Descriptive calls (who makes the ligand, which state) are useful but test nothing.
FOOTPRINT_TOOLS = {"pathway_footprint", "program_score"}
VERDICTS = {"supported", "weakened", "not_distinguished", "rejected"}  # judged (tested), as opposed to untested
LITERATURE_TOOLS = ("literature_search",)  # results that are papers
NULL_MAX = 0.25  # a correlation matched by >= 25% of disease-up genes does not discriminate


def valid_control(control, pool, lab: str = "") -> tuple[dict, str]:
    """A positive control for ONE claim (agents.EVIDENCE_POLICY): {"id": the result in which the same measurement
    detects the response, "shows": what it detects and where, "known_by": how we know the signal acts there,
    independently of that result: another result or a paper's search id from the same pool, or "bench" when the
    researcher gave bench results}. A control that vouches for itself (known_by = id) is circular. Returns the control
    as checked, or ({}, why it does not count)."""
    if not control:
        return {}, "no positive control"
    if not isinstance(control, dict):
        return {}, "a positive control names id, shows and known_by"
    pool = set(pool)
    cid = cited_id(control.get("id"), pool)
    if not cid:
        return {}, "its positive control is not among its own results"
    shows = re.sub(r"\s+", " ", str(control.get("shows") or "")).strip()
    if len(shows) < 10:
        return {}, "its positive control does not say what it detects and where"
    by = str(control.get("known_by") or "").strip()
    if by.lower() == "bench":
        if not (lab or "").strip():
            return {}, "its positive control rests on bench results, but the researcher gave none"
        known = "bench"
    else:
        known = cited_id(by, pool)
        if not known or known == cid:
            return {}, ("its positive control is circular: nothing independent of that result says the signal acts "
                        "there" if known == cid else "its positive control does not say how we know the signal acts there")
    return {"id": cid, "shows": shows[:300], "known_by": known}, ""


QUOTE_WORDS = 4  # fewer words than this are a term, not a passage
_GREEK = dict(zip("αβγδεζηθικλμνξοπρστυφχψω", [
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mu", "nu", "xi",
    "omicron", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega"], strict=True))
_REF = r"(?:R\d{2,}|PMID:?\s*\d+)"  # a result id or a PMID a model puts beside its quote


def _fold(text) -> str:
    """Text as compared for a quoted passage: entities decoded, accents dropped, Greek letters spelled out, lower case."""
    t = unicodedata.normalize("NFKD", html.unescape(str(text or ""))).lower().replace("ς", "σ")
    return "".join(_GREEK.get(c, c) for c in t if not unicodedata.combining(c))


def _words(text) -> list[str]:
    return re.findall(r"[a-z0-9]+", _fold(text))


def _squash(text) -> str:
    """Letters and digits only, so "anti-CD20" is "antiCD20" and "1,250" is "1250"."""
    return "".join(_words(text))


def _quote_parts(quote) -> list[str]:
    """The passages a quote holds. What stands inside quote marks is the quote (a lead-in outside them is the model's
    own words); else the text without the ids or PMID a model puts before or after it. Parts joined by "..." are
    separate passages."""
    text = " ".join(str(x) for x in quote) if isinstance(quote, list | tuple) else str(quote or "")
    marked = [m for m in re.findall(r'["\u201c]([^"\u201c\u201d]+)["\u201d]', text) if len(_words(m)) >= QUOTE_WORDS]
    if marked:
        text = " ... ".join(marked)
    else:
        text = re.sub(rf"^(?:\s*[\[(]?{_REF}[\])]?\s*(?:\(\d{{4}}\))?\s*[:,.;]?\s*)+", "", text, flags=re.IGNORECASE)
        text = re.sub(rf"(?:\s*[\[(]{_REF}(?:,?\s*\d{{4}})?[\])]\s*\.?\s*)+$", "", text, flags=re.IGNORECASE)
    return [x.strip() for x in re.split(r"\.{3,}|\u2026|\[\.\.\.\]", text) if _words(x)]


def quoted_passage(quote, cap: int = 800) -> str:
    """The passage a verdict quoted, as it is stored with the verdict once code has found it."""
    return " ... ".join(_quote_parts(quote))[:cap]


def found_passages(quote, text, cap: int = 800) -> list[str]:
    """The passages a quote holds (`_quote_parts`), each in the words of the TEXT it is found in: the text's own
    words from the first the passage touches to the last, without the quote marks around them or the punctuation
    that closes them. A model copies a passage in its own case and spelling ("TNF-alpha" for "TNF-α") and the
    matcher reads past punctuation ("25-fold" is found in "2.5-fold"), so what is printed as the source's words is
    taken from the source. The parts are looked for in order, as `basis_quote` does; [] when one is not there. A
    passage longer than `cap` characters is cut at a word."""
    src = html.unescape(str(text or ""))
    at_src = [i for i, c in enumerate(src) for _ in _squash(c)]  # for each character compared, where it stands in src
    body = "".join(_squash(c) for c in src)
    if body != _squash(src):  # the text does not fold character by character: no position can be trusted
        return []
    out, at = [], 0
    for part in _quote_parts(quote):
        want = _squash(part)
        at = body.find(want, at) if want else -1
        if at < 0:
            return []
        a, b = at_src[at], at_src[at + len(want) - 1]
        at += len(want)
        while a > 0 and not src[a - 1].isspace():
            a -= 1
        while b + 1 < len(src) and not src[b + 1].isspace():
            b += 1
        s = " ".join(src[a:b + 1].split()).strip("\"'“”‘’").rstrip(".,;:").rstrip("\"'”’")
        head = s[:cap + 1]
        out.append(s if len(s) <= cap else head.rsplit(" ", 1)[0] if " " in head else head[:cap])
    return out


def _paper_bodies(result_ids, results: dict) -> list[str]:
    """The abstract sentences of each paper the literature results hold, one text per paper. The search's own text is
    not used: its header carries the model's query and the hit count, and a title is not a finding."""
    out = []
    for i in result_ids:
        r = results.get(i)
        if r is None or not r.ok or r.tool not in LITERATURE_TOOLS:
            continue
        for paper in (getattr(r, "data", None) or {}).get("papers") or []:
            body = " ".join(str(q) for q in paper.get("quotes") or [])
            if _words(body):
                out.append(body)
    return out


def basis_quote(basis: str, quote, result_ids, results: dict, lab: str = "") -> tuple[bool, str]:
    """Does a verdict on bench results or a paper rest on a passage that exists (SPEC E3)? The quote must be found,
    word for word (case, spacing, punctuation, accents and Greek spelling aside), in the researcher's bench note
    (basis bench) or in the abstract sentences of ONE paper among the literature results given (basis literature).
    Parts joined by "..." must each be a passage (QUOTE_WORDS words) and follow each other in that text. A search
    that found no paper holds no passage. Returns (ok, why not)."""
    if basis == "bench":
        if not (lab or "").strip():
            return False, "its basis is bench results, but the researcher gave none"
        where, miss, source = [lab], "the quoted passage is not in the bench note", "the bench note"
    elif basis == "literature":
        where = _paper_bodies(result_ids, results)
        if not where:
            return False, "it cites literature, but its searches hold no paper (no retrieved paper to quote)"
        miss, source = "the quoted passage is not in a paper its thread retrieved", "a retrieved paper"
    else:
        return False, "it rests on this data alone"
    parts = _quote_parts(quote)
    if not parts:
        return False, f"it quotes no passage from {source}"
    if min(len(_words(x)) for x in parts) < QUOTE_WORDS:
        return False, f"its quote is a few words, not a passage of {source} (each part needs {QUOTE_WORDS} words)"
    want = [_squash(x) for x in parts]
    for body in where:
        text, at = _squash(body), 0
        for x in want:
            at = text.find(x, at)
            if at < 0:
                break
            at += len(x)
        else:
            return True, ""
    return False, miss


def standing_quote(basis: str, quote, result_ids, results: dict, lab: str = "") -> tuple[bool, str, str]:
    """basis_quote for a verdict that names bench or literature: the passage may be in either source, whatever the
    label says (a paper called "bench" is still a paper). Returns (ok, why not, the source it stands on)."""
    order = ("bench", "literature") if basis == "bench" else ("literature", "bench")
    why = ""
    for b in order:
        if b == "bench" and not (lab or "").strip() and b != basis:
            continue
        ok, w = basis_quote(b, quote, result_ids, results, lab)
        if ok:
            return True, "", b
        why = why or w
    return False, why, ""


def evidence_verdict(verdict, basis, control, result_ids, results: dict, lab: str = "", quote: str = ""
                     ) -> tuple[str, str, dict, str]:
    """An investigator's verdict under the evidence policy (agents.EVIDENCE_POLICY). "rejected" stands only on bench
    results or a retrieved paper, and only when the passage it quotes is found there (basis_quote); "weakened" only
    with a valid positive control for this claim (valid_control), or on such a passage. A rejection that does not
    stand is read as a test in this data: weakened with a control, without one not_distinguished. Returns (verdict,
    basis, control, note: "" or why it changed)."""
    v = str(verdict or "untested").strip().lower().replace(" ", "_")
    v = v if v in VERDICTS | {"untested"} else "untested"
    basis = str(basis or "").strip().lower()
    mine = [i for i in result_ids if i in results and results[i].ok]
    ctl, why = valid_control(control, mine, lab) if v in ("weakened", "rejected") else ({}, "")
    stands, on = False, "it rests on this data alone"
    if v in ("weakened", "rejected") and basis in ("bench", "literature"):
        stands, on, found = standing_quote(basis, quote, mine, results, lab)
        basis = found or basis
    if v == "rejected" and not stands:
        new = "weakened" if ctl else "not_distinguished"
        return new, "data", ctl, f"rejected, but {on}: read as {new.replace('_', ' ')}" + (
            f" ({why})" if not ctl else "")
    if v == "weakened" and not ctl and not stands:
        return "not_distinguished", "data", {}, (
            f"weakened, but {why}" + (f" and {on}" if basis in ("bench", "literature") else "")
            + ": read as not distinguished")
    if v == "weakened" and not stands:  # a controlled negative in this data, whatever basis was named
        return v, "data", ctl, ""
    return v, basis if v in ("weakened", "rejected") else "", ctl, ""


def _thread(q: Question, qs: list[Question]) -> list[Question]:
    """The question, its ancestors and its follow-ups: where a candidate's test may have been run."""
    by_id = {x.id: x for x in qs}
    up, x = [], q
    while x.parent_id and x.parent_id in by_id and by_id[x.parent_id] not in up:
        x = by_id[x.parent_id]
        up.append(x)
    return [*up, *_subtree(q, qs)]


def _mentions(q: Question, gene: str, cell: str | None) -> bool:
    g = gene.upper()
    if g not in {x.upper() for x in q.genes} and not re.search(rf"\b{re.escape(g)}\b", q.text.upper()):
        return False
    return cell is None or not q.cells or any(cell_family(c) == cell_family(cell) for c in q.cells)


def test_validity(r: ToolResult, keys: set[str], gene: str, cell: str | None) -> tuple[bool, str]:
    """Does this tool result test a candidate (keys = ligand + receptors) for `gene` in `cell`? (ok, why not)."""
    named = set(re.findall(r"[A-Z0-9][A-Z0-9-]*", json.dumps(r.args).upper()))
    in_cell = cell is None or cell_family(str(r.args.get("lineage", ""))) == cell_family(cell)
    if r.tool in FOOTPRINT_TOOLS:
        return (True, "") if in_cell else (False, f"{r.tool} in {r.args.get('lineage')}, not in the receiving cell")
    if r.tool == "coexpression":
        if not keys & named:
            return False, "coexpression does not include the candidate's receptor or ligand"
        where = f"coexpression in {r.args.get('lineage')}, not in the receiving cell {cell}"
        return (True, "") if in_cell else (False, where)
    if r.tool == "covary":
        if not (keys & named and gene.upper() in named):
            return False, "covary does not pair the candidate with the induced gene"
        null = (r.data or {}).get("null") or {}
        if null and null.get("frac", 0) >= NULL_MAX:
            return False, f"covary does not discriminate ({null['frac']:.0%} of disease-up genes correlate as well)"
        within = [v for v in ((r.data or {}).get("rho_within") or {}).values() if isinstance(v, (int, float)) and not math.isnan(v)]
        if within and max(within) <= 0:
            return False, "covary is driven by group differences only (no positive within-group correlation)"
        return True, ""
    return False, f"{r.tool} is descriptive, not a test of induction"


def judged_candidates(qs: list[Question], results: dict[str, ToolResult], candidates: set[str],
                      rec_ligands: dict[str, set[str]], gene: str | None = None,
                      cell: str | None = None) -> tuple[list[dict], list[dict]]:
    """Verdicts on candidate inducers OF THIS GENE IN THIS CELL that rest on a valid test (test_validity) in the
    verdict question's thread. Returns (judged, unbacked): unbacked verdicts carry the reasons their tests failed."""
    judged, unbacked = [], []
    own = [q for q in qs if gene is None or _mentions(q, gene, cell)]
    for q in own:
        for c in q.candidates:
            parts = {p for p in re.split(r"[_/\s,+]+", c.ligand.upper()) if p}
            if c.verdict not in VERDICTS or not parts & candidates:
                continue
            keys = parts | {r for r, ligs in rec_ligands.items() if parts & ligs} | ({c.receptor.upper()} - {""})
            keys |= {p for p in re.split(r"[_/\s,+()]+", c.receptor.upper()) if p}
            tests, why = [], []
            for x in _thread(q, qs):
                for rid in x.result_ids:
                    r = results.get(rid)
                    if r is None or not r.ok or r.tool == "upstream_screen":
                        continue
                    ok, reason = test_validity(r, keys, gene or "", cell)
                    (tests.append(r.id) if ok else why.append(f"{r.id}: {reason}"))
            row = {"ligand": c.ligand, "sender": c.sender, "receptor": c.receptor, "verdict": c.verdict,
                   "reason": c.reason, "question": q.id, "tests": tests}
            if tests:
                judged.append(row)
            else:
                unbacked.append({**row, "invalid_tests": why[:4]})
    return judged, unbacked


def tissue_view(results: list[ToolResult], tissue: str) -> list[ToolResult]:
    """SPEC I4: the results one tissue's checks may read. A call run in every tissue (data {"by_tissue": ...}) gives
    that tissue's part, tagged tissue=...; a call that named another tissue is left out; a call with no tissue (the
    knowledge tools, or a one-tissue run) is kept as it is."""
    out = []
    for r in results:
        data = r.data or {}
        named = str(r.args.get("tissue") or "").strip().lower()
        if isinstance(data.get("by_tissue"), dict):
            if tissue in data["by_tissue"]:
                out.append(r.model_copy(update={"data": data["by_tissue"][tissue] or {},
                                                "args": {**r.args, "tissue": tissue}}))
        elif not named or named == tissue.lower():
            out.append(r)
    return out


def chain_status(gene: str | None, results: list[ToolResult], cell: str | None = None,
                 min_pct: float = 5.0, groups: dict[str, list[str]] | None = None, case: str | None = None,
                 reference: str | None = None, qs: list[Question] | None = None,
                 tissues: dict[str, dict] | None = None) -> dict:
    """chain_status, with several tissues (SPEC I4): the chain must close inside one tissue, against that tissue's
    own groups and reference ({tissue: {"groups", "reference"}}). Returns the first tissue whose chain is complete,
    else the one furthest along, with its name under "tissue"."""
    if not tissues:
        return _chain_one(gene, results, cell, min_pct, groups, case, reference, qs)
    best = None
    for t, c in tissues.items():
        st = {**_chain_one(gene, tissue_view(results, t), cell, min_pct, c.get("groups"), case, c.get("reference"),
                           qs), "tissue": t}
        if st["complete"]:
            return st
        if best is None or sum(st["steps"].values()) > sum(best["steps"].values()):
            best = st
    return best


def _chain_one(gene: str | None, results: list[ToolResult], cell: str | None = None,
               min_pct: float = 5.0, groups: dict[str, list[str]] | None = None, case: str | None = None,
               reference: str | None = None, qs: list[Question] | None = None) -> dict:
    """The upstream chain for a mediator gene made by `cell`, from the whole investigation's tool results:
    1) known_regulators(gene) -> activating TFs;
    2) receptor_paths(one of those TFs) -> receptors and their ligands;
    3) one of those receptors shown on `cell` (receptor_ok: in every disease sample, above the reference average);
    4) a ligand OF THAT RECEPTOR profiled across ALL lineages that differs in the disease (ligand_differs: all
       disease samples above every sample of another group, in some lineage) -> who sends the signal;
    5) (given qs) a candidate judged: a verdict on one such ligand, backed by a test beyond the screen.
    upstream_screen(gene, cell) performs steps 1-4 at once. Steps 1-4 find what is possible; step 5 is the thinking.
    Returns which steps are done and what to do next."""
    g = (gene or "").upper()
    ok = [r for r in results if r.ok]
    fam = cell_family(cell) if cell else None
    screens = [r for r in ok if r.tool == "upstream_screen" and str(r.args.get("gene", "")).upper() == g
               and (fam is None or cell_family(str(r.args.get("cell", ""))) == fam)]
    if any(r.data.get("premise") is False for r in screens):
        # the gene is not elevated in this cell: the question is answered by refuting its premise
        return {"complete": True, "premise_failed": True, "steps": {"premise": False}, "tfs": [], "routed_tfs": [],
                "receptors_on_cell": [], "ligands_profiled": [], "ligands_without_difference": [], "judged": [],
                "unbacked": [], "next": ""}
    tfs: set[str] = set()
    for r in ok:
        if r.tool == "known_regulators" and str(r.args.get("gene", "")).upper() == g:
            tfs |= {t.upper() for t in r.data.get("activating_tfs", [])}
    rec_ligands: dict[str, set[str]] = {}
    routed: list[str] = []
    for r in ok:
        if r.tool == "receptor_paths" and str(r.args.get("tf", "")).upper() in tfs:
            routed.append(str(r.args.get("tf")).upper())
            for route in r.data.get("routes", []):
                rec = str(route.get("receptor", "")).upper()
                for lig in route.get("ligands", []):
                    rec_ligands.setdefault(rec, set()).update(str(lig).upper().split("_"))
    screened: dict[str, dict] = {}
    screen_on: set[str] = set()
    screen_flat: set[str] = set()
    for r in screens:
        tfs |= {t.upper() for t in r.data.get("tfs", [])}
        routed.append(f"screen:{r.id}")
        for route in r.data.get("routes", []):
            rec_ligands.setdefault(str(route["receptor"]).upper(), set()).update(x.upper() for x in route["ligands"])
        screen_on |= {x.upper() for x in r.data.get("receptors_on_cell", [])}
        for d in r.data.get("candidates", []):
            screened.setdefault(d["ligand"].upper(), d)
        screen_flat |= {x.upper() for x in r.data.get("ligands_without_difference", [])}
    profiles = [p for r in ok if r.tool == "gene_profile" for p in _profiles(r)]
    on_cell = sorted({gname for gname, lin, vals in profiles if gname in rec_ligands
                      and (fam is None or cell_family(lin) == fam)
                      and receptor_ok(vals, groups, case, reference, min_pct)} | screen_on)
    ligands = set().union(*(rec_ligands[x] for x in on_cell)) if on_cell else set()
    everywhere = [r for r in ok if r.tool == "gene_profile" and not r.args.get("lineage")]
    looked = sorted(({x for r in everywhere for x in _genes(r.args.get("gene"))} | screen_flat) & ligands)
    profiled = sorted({gname for r in everywhere for gname, _lin, vals in _profiles(r)
                       if gname in ligands and ligand_differs(vals, groups, case)} | set(screened))
    steps = {"regulators": bool(tfs), "routes": bool(routed), "receptor_on_cell": bool(on_cell),
             "ligand_profiled": bool(profiled)}
    judged: list[dict] = []
    unbacked: list[dict] = []
    if qs is not None:
        # any ligand shown to differ in the disease may be judged, including one the investigator brought from
        # knowledge outside the curated routes
        differing = set(profiled) | {gname for r in everywhere for gname, _lin, vals in _profiles(r)
                                     if ligand_differs(vals, groups, case)}
        judged, unbacked = judged_candidates(qs, {r.id: r for r in ok}, differing, rec_ligands, gene, cell)
        steps["candidate_judged"] = bool(judged)
    where = f"{cell} cells" if cell else "the producing cells"
    top = [f"{d['ligand']}@{d['sender']}" for d in sorted(screened.values(), key=lambda d: (
        d.get("kind") != "paracrine", not d.get("receptor_on_cell", True), -len(d.get("separates_from", []))))][:5]
    if not tfs:
        nxt = (f"call upstream_screen(gene='{gene}', cell='{cell or ''}') to screen curated inducers against the data "
               f"(or known_regulators -> receptor_paths step by step)")
    elif not routed:
        nxt = (f"call receptor_paths on an activating TF of {gene} ({', '.join(sorted(tfs)[:8])}) to find which "
               f"receptor signals reach it")
    elif not on_cell:
        nxt = (f"check which of the route receptors {where} express (gene_profile on the receptors with "
               f"lineage='{cell or ''}'): {', '.join(sorted(rec_ligands)[:10])}")
    elif not profiled:
        nxt = (f"profile across ALL lineages (gene_profile without a lineage) the ligands of the receptors {where} "
               f"express — " + "; ".join(f"{x}: {', '.join(sorted(rec_ligands[x])[:6])}" for x in on_cell[:4])
               + " — to find which cells send a signal that differs in the disease"
               + (f" (already profiled without a disease difference: {', '.join(looked)})" if looked else ""))
    elif qs is not None and not judged:
        nxt = (("verdicts so far rest on no valid test: " + "; ".join(
                   f"{u['ligand']} ({u['question']}): {', '.join(u['invalid_tests']) or 'no test run'}"
                   for u in unbacked[:3]) + ". ") if unbacked else "") + (f"JUDGE the candidates (do not sweep): pick the 2-4 most plausible inducers of {gene} in {where}"
               + (f" (screen leaders: {', '.join(top)})" if top else f" ({', '.join(profiled[:6])})")
               + f", say why each is plausible or not, and TEST them in a way that can tell them apart: "
                 f"pathway_footprint in {cell or 'the producing cell'} for each candidate's pathway, coexpression in "
                 f"{cell or 'the producing cell'} of the receptor with {gene}, covary only if its null is low; record "
                 f"a verdict for each in 'candidates' (supported / weakened / rejected)")
    else:
        nxt = ""
    return {"complete": all(steps.values()), "steps": steps, "tfs": sorted(tfs), "routed_tfs": routed,
            "receptors_on_cell": on_cell, "ligands_profiled": profiled, "ligands_without_difference":
            sorted(set(looked) - set(profiled)), "judged": judged, "unbacked": unbacked, "next": nxt}


def _upstream_done(q: Question, qs: list[Question], by_id: dict[str, ToolResult], gene: str | None,
                   results: list[ToolResult], strict: bool, cell: str | None = None, ctx: dict | None = None) -> bool:
    return (chain_status(gene, results, cell, **(ctx or {}), qs=qs)["complete"] if strict
            else inducer_tested(q, qs, by_id, gene))


def coverage(reqs: list[Requirement], qs: list[Question], results: list[ToolResult] | None = None,
             strict_chain: bool = False, chain_ctx: dict | None = None, strict_function: bool = False) -> list[dict]:
    """Which required questions were asked and resolved. An upstream requirement is resolved only when its chain is
    complete (strict_chain, used when the curated knowledge tools are available) or, without those tools, when a
    candidate inducer was profiled across lineages. A function requirement, with strict_function (used when the
    single-cell tools are available), only when its function chain is complete: states, changes against the
    comparators, the program read, and competing roles judged."""
    res = results or []
    by_id = {r.id: r for r in res}
    out = []
    for r in reqs:
        asked = [q.id for q in qs if satisfies(q, r)]
        fchain = function_chain(r.cell, res, qs) if r.kind == "function" and strict_function and results is not None \
            else None
        resolved = [q.id for q in qs if satisfies(q, r) and q.status in RESOLVED
                    and (r.kind != "upstream" or results is None
                         or _upstream_done(q, qs, by_id, r.gene, res, strict_chain, r.cell, chain_ctx))
                    and (fchain is None or fchain["complete"])]
        row = {"requirement": r.model_dump(), "asked_by": asked, "resolved_by": resolved}
        if r.kind == "upstream" and results is not None and strict_chain:
            row["chain"] = chain_status(r.gene, res, r.cell, **(chain_ctx or {}), qs=qs)
        if fchain is not None:
            row["function_chain"] = fchain
        out.append(row)
    return out


def untested_upstream(reqs: list[Requirement], qs: list[Question], results: list[ToolResult],
                      strict_chain: bool = False, chain_ctx: dict | None = None) -> list[tuple[Requirement, str]]:
    """Upstream requirements that were asked but whose chain is not complete, with the next step to take."""
    by_id = {r.id: r for r in results}
    out = []
    for r in reqs:
        if r.kind != "upstream" or not any(satisfies(q, r) for q in qs):
            continue
        if strict_chain:
            st = chain_status(r.gene, results, r.cell, **(chain_ctx or {}), qs=qs)
            if not st["complete"]:
                out.append((r, st["next"]))
        elif not any(satisfies(q, r) and inducer_tested(q, qs, by_id, r.gene) for q in qs):
            out.append((r, "check a candidate inducer across all lineages (gene_profile without a lineage)"))
    return out


# The function chain: what a cell population is doing, asked as strictly as why it makes a mediator.
STATE_TOOLS = {"state_composition", "gene_by_state", "substates"}  # which states the lineage holds, per sample
CHANGE_TOOLS = {"lineage_changes"}  # genome-wide: what changed in those cells against each comparator
PROGRAM_TOOLS = {"state_markers", "pathway_footprint", "program_score", "subset_contrast", "annotation_contrast",
                 "role_panel"}  # what program the changed cells run
ROLE_TESTS = PROGRAM_TOOLS | {"gene_profile", "coexpression", "gene_by_state", "covary", "compute"}
MIN_ROLES = 2  # competing roles judged: one role alone is a description, not a test


def _lineage_of(r: ToolResult) -> str:
    """The lineage a tool result is about: its lineage/cell argument, or the '@lineage' of a state_markers group."""
    for key in ("lineage", "cell"):
        v = r.args.get(key)
        v = v[0] if isinstance(v, (list, tuple)) and v else v
        if v:
            return str(v)
    st = str(r.args.get("state") or "")
    return st.split("@", 1)[1].strip() if "@" in st else ""


def _in_cell(r: ToolResult, cell: str | None) -> bool:
    fam = cell_family(cell) if cell else None
    if fam is None:
        return True
    lin = _lineage_of(r)
    if lin:
        return cell_family(lin) == fam
    return r.tool == "compute" and any(k in json.dumps(r.args).lower() for k in CELL_FAMILIES.get(fam, (fam,)))


def judged_roles(qs: list[Question], results: dict[str, ToolResult], cell: str | None) -> tuple[list[dict], list[dict]]:
    """Verdicts on candidate roles OF THIS CELL that rest on a test run on that cell in the verdict question's thread.
    Returns (judged, unbacked)."""
    fam = cell_family(cell) if cell else None
    judged, unbacked = [], []
    for q in qs:
        for v in q.roles:
            if v.verdict not in VERDICTS or (fam and cell_family(v.cell) != fam):
                continue
            tests = [rid for x in _thread(q, qs) for rid in x.result_ids
                     if (r := results.get(rid)) is not None and r.ok and r.tool in ROLE_TESTS and _in_cell(r, cell)]
            row = {"role": v.role, "state": v.state, "verdict": v.verdict, "reason": v.reason, "question": q.id,
                   "tests": list(dict.fromkeys(tests))}
            (judged if tests else unbacked).append(row)
    return judged, unbacked


def function_chain(cell: str | None, results: list[ToolResult], qs: list[Question] | None = None) -> dict:
    """The function chain for a cell population, from the whole investigation's tool results:
    1) states: the lineage split into its states with their per-sample shares (state_composition, gene_by_state,
       substates) — what the cells are, at a finer grain than the lineage label;
    2) changes: lineage_changes(lineage) — genome-wide, what changed in those cells against each comparator group;
    3) program: the program of the changed cells read (state_markers, pathway_footprint, program_score, ...);
    4) (given qs) roles judged: at least MIN_ROLES competing roles of the cell, each with a verdict backed by a test on
       that cell in its own thread. A role rejected is half an answer: what the cells do instead must be judged too.
    Steps 1-3 describe; step 4 is the thinking. Returns which steps are done and what to do next."""
    ok = [r for r in results if r.ok and _in_cell(r, cell)]
    steps = {"states": any(r.tool in STATE_TOOLS for r in ok), "changes": any(r.tool in CHANGE_TOOLS for r in ok),
             "program": any(r.tool in PROGRAM_TOOLS for r in ok)}
    judged, unbacked = [], []
    if qs is not None:
        judged, unbacked = judged_roles(qs, {r.id: r for r in results}, cell)
        roles = {j["role"] for j in judged}
        steps["roles_judged"] = len(roles) >= MIN_ROLES and any(j["verdict"] == "supported" for j in judged)
    where = cell or "the cells"
    if not steps["states"]:
        nxt = (f"split {where} into states: state_composition(lineage='{cell or ''}') for the per-sample shares of "
               f"each state, or gene_by_state for a defining gene")
    elif not steps["changes"]:
        nxt = (f"call lineage_changes(lineage='{cell or ''}') to see, genome-wide, what changed in {where} against "
               f"each comparator group")
    elif not steps["program"]:
        nxt = (f"read the program of the changed {where}: state_markers on the state that shifts, or pathway_footprint"
               f"/program_score(lineage='{cell or ''}') on the changed genes")
    elif qs is not None and not steps["roles_judged"]:
        have = ", ".join(f"{j['role']} {j['verdict']}" for j in judged) or "none"
        nxt = (f"JUDGE competing roles of {where} (antigen presentation, antibody, cytokine source, regulatory, "
               f"organizer, niche support, effector, matrix, bystander): pick the {MIN_ROLES}-4 the changes point to, "
               f"TEST each on {where} (program_score of its genes, state_markers, coexpression) and record a verdict "
               f"for each in 'roles'; at least one must be supported (judged so far: {have})"
               + (f"; verdicts without a test on {where}: "
                  + ", ".join(f"{u['role']} ({u['question']})" for u in unbacked[:3]) if unbacked else ""))
    else:
        nxt = ""
    return {"complete": all(steps.values()), "steps": steps, "judged": judged, "unbacked": unbacked, "next": nxt}


def untested_function(reqs: list[Requirement], qs: list[Question], results: list[ToolResult]
                      ) -> list[tuple[Requirement, str]]:
    """Function requirements that were asked but whose chain is not complete, with the next step to take."""
    out = []
    for r in reqs:
        if r.kind == "function" and any(satisfies(q, r) for q in qs):
            st = function_chain(r.cell, results, qs)
            if not st["complete"]:
                out.append((r, st["next"]))
    return out


_DASHES = str.maketrans({"\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2212": "-", "\u2010": "-"})
_IDS = re.compile(r"\b[FRQ]\d+\b")
_CLAIMED = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?=\s*%)|(?<![\w.])-?\d+\.\d+(?![\w.])")


def untraceable_numbers(text: str, sources: list[str]) -> list[str]:
    """Percentages and decimal numbers in an answer that do not appear (to the stated precision) in the data it
    cites. Catches values the model made up, e.g. when its tool calls failed."""
    src = _IDS.sub(" ", " ".join(sources).translate(_DASHES))
    values = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", src)]
    out = []
    for tok in _CLAIMED.findall(_IDS.sub(" ", text.translate(_DASHES))):
        v = abs(float(tok))
        d = len(tok.split(".")[1]) if "." in tok else 0
        tol = 0.5 * 10 ** -d + 1e-9
        if not any(abs(x - v) <= tol for x in values):
            out.append(tok)
    return list(dict.fromkeys(out))


def missing(reqs: list[Requirement], qs: list[Question]) -> list[Requirement]:
    return [r for r in reqs if not any(satisfies(q, r) for q in qs)]


def answer_matches(q: Question, answer_ids: list[str], text: str, ok_results: set[str]) -> bool:
    """Does an answer belong to this question? If the question's own tool calls returned data, the answer must cite
    at least one of those results; otherwise it must mention one of the question's genes or cell types. Catches
    answers the model filed under the wrong question id."""
    own = [r for r in q.result_ids if r in ok_results]
    if own:
        return bool(set(own) & {normalize_id(i) for i in answer_ids})
    low = text.lower()
    if any(g.lower() in low for g in q.genes):
        return True
    for c in q.cells:
        keys = CELL_FAMILIES.get(cell_family(c) or "", (c.lower(),))
        if any(k in low for k in keys):
            return True
    return not q.genes and not q.cells


def check_answers(qs: list[Question], known: set[str]) -> list[Objection]:
    """Answers may only rest on findings/results that exist and on tool calls that succeeded."""
    out = []
    for q in qs:
        q.answer_ids = [normalize_id(i) for i in q.answer_ids]
        bad = [i for i in q.answer_ids if i not in known]
        if bad:
            out.append(Objection(target=q.id, kind="invalid_citation", source="verifier",
                                 text=f"Answer cites evidence that does not exist: {', '.join(bad)}."))
            q.answer_ids = [i for i in q.answer_ids if i in known]
        if q.conclusion == "observed" and not q.answer_ids:
            out.append(Objection(target=q.id, kind="unsupported_step", source="verifier",
                                 text="Answer is labelled observed but cites no valid finding or result; "
                                      "downgraded to inferred."))
            q.conclusion = "inferred"
    return out


def check_steps(link, known: set[str], lit_ids: set[str], where: str) -> list[Objection]:
    """A step claimed as tested needs a valid non-literature id; one claimed as literature needs the id of a search
    that returned papers. Otherwise it is speculative, and says so."""
    out = []
    for st in link.steps:
        st.ids = [normalize_id(x) for x in st.ids]
        valid = [x for x in st.ids if x in known]
        if st.kind == "tested" and not [x for x in valid if x not in lit_ids]:
            out.append(Objection(target=where, kind="unsupported_step", source="verifier",
                                 text=f"step '{st.claim[:80]}' claimed as tested without a valid result id; "
                                      f"relabelled speculative."))
            st.kind = "speculative"
        elif st.kind == "literature" and not [x for x in valid if x in lit_ids]:
            out.append(Objection(target=where, kind="invalid_citation", source="verifier",
                                 text=f"step '{st.claim[:80]}' claimed as literature-supported without a search "
                                      f"that returned it; relabelled speculative."))
            st.kind = "speculative"
        st.ids = valid
    return out


def check_synthesis(syn: Synthesis, known: set[str], question_ids: set[str] | None = None,
                    lit_ids: set[str] | None = None) -> list[Objection]:
    """Clean citations, refuse 'observed' without evidence, derive each link's status from its two observable ends,
    check each chain step's kind, and flag links the investigation never examined. Alternatives get the same checks."""
    out = []
    every = [(f"link {i}", lk) for i, lk in enumerate(syn.links, 1)]
    every += [(f"alternative {a.rank} link {i}", lk) for a in syn.alternatives for i, lk in enumerate(a.links, 1)]
    for where, link in every:
        out += check_steps(link, known, lit_ids or set(), where)
    for i, link in [(w, lk) for w, lk in every]:
        name = f"{link.source} → {link.target}"
        qids = [str(x).strip().upper() for x in link.ids if re.match(r"^\s*Q\d+\s*$", str(x))]
        if qids:  # models often put question ids among the evidence ids
            link.question_ids = list(dict.fromkeys([*link.question_ids, *[f"Q{int(q[1:]):02d}" for q in qids]]))
            link.ids = [x for x in link.ids if not re.match(r"^\s*Q\d+\s*$", str(x))]
        link.ids = [normalize_id(x) for x in link.ids]
        bad = [x for x in link.ids if x not in known]
        if bad:
            out.append(Objection(target=i, kind="invalid_citation", source="verifier",
                                 text=f"{name}: cites evidence that does not exist: {', '.join(bad)}."))
            link.ids = [x for x in link.ids if x in known]
        if not link.ids and "observed" in (link.mediator_in_source, link.receptor_in_target):
            out.append(Objection(target=i, kind="unsupported_step", source="verifier",
                                 text=f"{name}: expression labelled observed without valid evidence; set to not "
                                      f"checked."))
            link.mediator_in_source = "not_checked" if link.mediator_in_source == "observed" else link.mediator_in_source
            link.receptor_in_target = "not_checked" if link.receptor_in_target == "observed" else link.receptor_in_target
        ends = (link.mediator_in_source, link.receptor_in_target)
        link.evidence = ("contradicted" if "absent" in ends else "expression_observed" if ends == ("observed", "observed")
                         else "partly_observed" if "observed" in ends else "not_observed")
        if question_ids is not None:
            link.question_ids = [q for q in link.question_ids if q in question_ids]
            if not link.question_ids:
                out.append(Objection(target=i, kind="missing_evidence", source="verifier",
                                     text=f"{name}: not examined by any question of the investigation (a lead, not "
                                          f"a finding)."))
    return out


def depth(qs: list[Question]) -> int:
    parent = {q.id: q.parent_id for q in qs}

    def d(qid, seen=()):
        p = parent.get(qid)
        return 1 if not p or p not in parent or p in seen else 1 + d(p, (*seen, qid))
    return max((d(q.id) for q in qs), default=0)


def known_ids(findings_ids: set[str], results: list[ToolResult]) -> set[str]:
    return findings_ids | {r.id for r in results if r.ok}


# ---- causal steps: every question names the step it works on, so a step the data cannot settle is seen as such ------

_STEP_ID = re.compile(r"^S\d+$")
EXHAUSTED_TRIES = 3  # questions on one step that all ended without an answer, or with inferences only


def _label_key(label: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9+]+", " ", label.lower()).split())


def assign_step(raw, qs: list[Question]) -> tuple[str, str]:
    """(step id, label) for a new question: an existing id, an existing label written again, or a new step."""
    s = str(raw or "").strip()
    if not s:
        return "", ""
    labels = {q.step: q.step_label for q in qs if q.step}
    if _STEP_ID.match(s.upper()) and s.upper() in labels:
        return s.upper(), labels[s.upper()]
    lead = re.match(r"^(S\d+)\b", s.upper())
    if lead and lead.group(1) in labels:  # "S06 fibroblast output ..." is step S06 written with its label
        return lead.group(1), labels[lead.group(1)]
    label = re.sub(r"^new\s*:\s*", "", s, flags=re.IGNORECASE).strip()
    if not label or _STEP_ID.match(label.upper()):
        return "", ""
    for sid, lab in labels.items():
        if _label_key(lab) == _label_key(label):
            return sid, lab
    n = max([int(x[1:]) for x in labels if x[1:].isdigit()] + [0]) + 1
    return f"S{n:02d}", label[:160]


def step_registry(qs: list[Question]) -> list[dict]:
    """Each causal step with its questions, the tests tried, and whether the data have run out on it."""
    steps: dict[str, dict] = {}
    for q in qs:
        if not q.step:
            continue
        st = steps.setdefault(q.step, {"id": q.step, "label": q.step_label, "questions": [], "tools": set(),
                                       "decisive": [], "observable": set()})
        st["questions"].append((q.id, q.status))
        st.setdefault("conclusions", []).append(q.conclusion if q.status == "answered" else "")
        st["tools"] |= {c.tool for c in q.calls}
        if q.decisive_observation:
            st["decisive"].append(q.decisive_observation)
            st["observable"].add(q.observable_here or "")
    for st in steps.values():
        done = [s for _, s in st["questions"] if s != "open"]
        # settled: an answer that rests on data or literature; answers that are only inferences do not settle a step
        st["settled"] = settled = any(c in ("observed", "literature") for c in st.get("conclusions", []))
        named = any(s == "unanswerable_with_data" for s in done) and st["decisive"]
        inferred_only = sum(c == "inferred" for c in st.get("conclusions", [])) >= EXHAUSTED_TRIES
        st["exhausted"] = bool(not settled and (named or len(done) >= EXHAUSTED_TRIES or inferred_only))
        st["tools"] = sorted(st["tools"])
        st.pop("conclusions", None)
    return sorted(steps.values(), key=lambda x: x["id"])


def step_progress(before: list[dict], after: list[dict]) -> bool:
    """Did a round move the causal steps: a step newly settled on data or literature (an old one, or one opened this
    round)? Opening a step is new work, not progress: a PI that opens a step every round would otherwise never stop."""
    b = {st["id"]: st for st in before}
    return any(st["settled"] and not (b.get(st["id"]) or {}).get("settled") for st in after)


def reading_key(title: str, pairs) -> tuple:
    """What a ranked reading is, for telling whether a ranking changed: its cell-to-cell pairs, or, with none, the
    words of its title. Rewording a title or a note is not a new reading."""
    pairs = frozenset((str(a or "").strip().lower(), str(b or "").strip().lower()) for a, b in pairs or [])
    if pairs:
        return ("pairs", tuple(sorted(pairs)))
    return ("title", tuple(sorted(set(re.findall(r"[a-z0-9]+", str(title or "").lower())))))


def circuits_ranking(circuits) -> tuple:
    """The circuits' readings in rank order (circuit records or dicts)."""
    def get(c, k):
        return c.get(k) if isinstance(c, dict) else getattr(c, k, None)

    def pair(e):
        return (get(e, "source"), get(e, "target"))
    cs = sorted(circuits or [], key=lambda c: int(get(c, "rank") or 99))
    return tuple(reading_key(get(c, "title"), [pair(e) for e in get(c, "edges") or []]) for c in cs)


def synthesis_ranking(syn) -> tuple:
    """The integrated model and its ranked alternatives, as readings in rank order (a Synthesis)."""
    if syn is None:
        return ()
    lead = reading_key(syn.title, [(lk.source, lk.target) for lk in syn.links])
    alts = sorted(syn.alternatives, key=lambda a: a.rank)
    return (lead,) + tuple(reading_key(a.title, [(lk.source, lk.target) for lk in a.links]) for a in alts)


def splitting_tests(readout: list[dict]) -> set[str]:
    """Dry-lab tests that split circuits: they bear on two or more circuits with different outcomes."""
    return {a["test"] for a in readout or [] if len(set(_ranked_outcomes(a).values())) > 1}


UPSTREAM_WORDS = re.compile(r"\b(induc\w*|drives?|why do|why does|what makes|upstream|source of)\b", re.IGNORECASE)


def asks_upstream(q: Question) -> bool:
    """A question about what causes something (what induces a gene, why a cell makes it)."""
    return q.kind == "upstream" or bool(UPSTREAM_WORDS.search(q.text or ""))


def is_exhausted(step: str, qs: list[Question]) -> bool:
    return any(st["id"] == step and st["exhausted"] for st in step_registry(qs))


def steps_text(qs: list[Question]) -> str:
    """CAUSAL STEPS block for the planner, the PI and the synthesizer."""
    lines = []
    for st in step_registry(qs):
        qtxt = ", ".join(f"{i} {s}" for i, s in st["questions"])
        line = f"- {st['id']}{' [EXHAUSTED]' if st['exhausted'] else ''} {st['label']} — {qtxt}"
        if st["tools"]:
            line += f"; tests tried: {', '.join(st['tools'])}"
        if st["decisive"]:
            line += f"; would be settled by: {st['decisive'][-1]}"
            obs = st["observable"] - {""}
            if obs:
                line += f" (observable in this dataset: {'/'.join(sorted(obs))})"
        lines.append(line)
    return "\n".join(lines)


def repeated_demands(now: list[dict], before: list[dict], threshold: float = 0.6, share: float = 0.8) -> bool:
    """True when most of this review's demands restate the previous review's (word overlap), i.e. no new ask."""
    def words(d):
        return {w for w in re.findall(r"[a-z0-9]+", str(d.get("text", "") if isinstance(d, dict) else d).lower())
                if len(w) > 2}
    if not now or not before:
        return False
    prev = [words(d) for d in before]
    hits = 0
    for d in now:
        w = words(d)
        if w and any(len(w & p) / len(w | p) >= threshold for p in prev if p):
            hits += 1
    return hits / len(now) >= share


ARTEFACT_RE = re.compile(r"\b(batch|artefacts?|artifacts?|dissociation|ambient|doublets?|technical|mislabel\w*|"
                         r"label(?:ling|ing)? (?:error|artefact|artifact)s?)\b", re.IGNORECASE)


def artefact_circuits(circuits) -> tuple[list, list[Objection]]:
    """The hypothesizer takes the data as real: a circuit whose title or root is an artefact explanation is removed."""
    keep, out = [], []
    for c in circuits:
        if ARTEFACT_RE.search(f"{c.title} {c.root}"):
            out.append(Objection(target=f"circuit {c.rank}", kind="confound", source="verifier",
                                 text=f"Circuit {c.rank} ({c.title[:70]}) explains the data as an artefact; the "
                                      f"circuits take the data as real (the study's caveats already list what could "
                                      f"be technical), so it was removed."))
        else:
            keep.append(c)
    return keep, out


def assemble_consensus(plan: dict, attempts: list[dict]) -> list[dict]:
    """The merged circuits, built by code from the merge plan: each group shows its first member as that attempt wrote
    it, with its support ("n of K", counted here from the members) and the other members named. Every attempt circuit
    the plan left out is kept as its own alternative ("1 of K"), so nothing an attempt proposed is lost."""
    k_all = len(attempts)
    by = {(a.get("attempt", i), int(c.get("rank") or j)): c for i, a in enumerate(attempts, 1)
          for j, c in enumerate(a.get("circuits") or [], 1) if isinstance(c, dict)}
    used, groups = set(), []
    for g in plan.get("groups") or []:
        if not isinstance(g, dict):
            continue
        mem = []
        for m in g.get("members") or []:
            try:
                key = (int(m.get("attempt")), int(m.get("circuit")))
            except (TypeError, ValueError, AttributeError):
                continue
            if key in by and key not in used and key not in mem:
                mem.append(key)
        if mem:
            used.update(mem)
            groups.append((mem, str(g.get("title") or ""), str(g.get("note") or "")))
    groups += [([key], "", "") for key in by if key not in used]
    out = []
    for mem, title, note in groups:
        c = json.loads(json.dumps(by[mem[0]]))
        n = len({a for a, _ in mem})
        others = [f"attempt {a}, circuit {r}" for a, r in mem[1:]]
        c.update(rank=len(out) + 1, title=title or c.get("title", ""), support=f"{n} of {k_all}",
                 merged_from=[f"attempt {a}, circuit {r}" for a, r in mem])
        extra = ((f" Also proposed, in other words, by {'; '.join(others)}." if others else "")
                 + (f" {note}" if note else ""))
        c["summary"] = (str(c.get("summary") or "") + extra).strip()
        out.append(c)
    return out


def check_circuits(circuits, known: set[str], lit_ids: set[str]) -> list[Objection]:
    """Edge tags must be honest: 'observed' needs a real result or finding id, 'analogy' a literature search that ran.
    A tag without its evidence is downgraded (observed -> likely, analogy -> speculative) and said so."""
    out = []
    for c in circuits:
        for e in c.edges:
            e.ids = [normalize_id(i) for i in e.ids]
            good = [i for i in e.ids if i in known]
            if e.status == "observed" and not good:
                e.status = "likely"
                out.append(Objection(target=f"circuit {c.rank}", kind="unsupported_step", source="verifier",
                                     text=f"Edge {e.source} -> {e.target} was tagged observed without a valid id; "
                                          f"relabelled likely."))
            elif e.status == "analogy" and not [i for i in e.ids if i in lit_ids]:
                e.status = "speculative"
                out.append(Objection(target=f"circuit {c.rank}", kind="unsupported_step", source="verifier",
                                     text=f"Edge {e.source} -> {e.target} was tagged analogy without a literature "
                                          f"search that ran; relabelled speculative."))
            e.ids = good if e.status == "observed" else e.ids
        if not c.predictions:
            out.append(Objection(target=f"circuit {c.rank}", kind="missing_evidence", source="verifier",
                                 text=f"Circuit {c.rank} ({c.title[:60]}) makes no prediction that would tell it apart."))
    return out


MAX_STEPS = 12  # longer, a circuit reads as several mechanisms drawn as one (p044 S3's lead had 17, 2026-10-20)
MAX_PLAYERS = 9  # separate cells and signals in its drawing; more and the ring becomes a tangle


def circuit_parts(edges) -> list[list[int]]:
    """The circuit's steps grouped into chains (1-based step numbers): two steps are in one chain when what one step
    reaches (its target: cell families and molecules named) is what another step starts from or acts through. A
    well-formed circuit is one chain; several chains are separate mechanisms drawn together."""
    from mechanist import cellfig

    def get(e, k):
        return str((e.get(k) if isinstance(e, dict) else getattr(e, k, "")) or "")

    def toks(text: str) -> set[str]:
        return set(cellfig.cells_in(text)) | {cellfig.norm(g) for g in cellfig.genes_in(text, limit=8)}
    es = list(edges or [])
    src = [toks(get(e, "source")) | toks(get(e, "via")) for e in es]
    tgt = [toks(get(e, "target")) for e in es]
    parent = list(range(len(es)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(es)):
        for j in range(len(es)):
            if i != j and (tgt[i] & src[j]):
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(es)):
        groups.setdefault(find(i), []).append(i + 1)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


def check_coherence(circuits) -> list[Objection]:
    """Each circuit must read as one mechanism: at most MAX_STEPS steps, no second chain of three or more steps standing
    apart from the first (two mechanisms drawn as one), and at most MAX_PLAYERS cells and signals in its drawing.
    Otherwise the PI hears it, so the circuit is split (each chain its own circuit), trimmed to its core chain, or the
    missing link named. Calibrated on every published run on 2026-10-20: only p044 S3's lead circuit broke all three."""
    from mechanist import cellfig
    out = []
    for c in circuits:
        es = list(getattr(c, "edges", None) or (c.get("edges") if isinstance(c, dict) else []) or [])
        rank = getattr(c, "rank", None) if not isinstance(c, dict) else c.get("rank")
        plain = [e if isinstance(e, dict) else (e.model_dump() if hasattr(e, "model_dump") else vars(e)) for e in es]
        parts = circuit_parts(plain)
        if len(parts) > 1 and len(parts[1]) >= 3:
            out.append(Objection(target=f"circuit {rank}", kind="missing_evidence", source="verifier",
                                 text=f"Circuit {rank} holds separate mechanisms: steps "
                                      + " | ".join(", ".join(map(str, g)) for g in parts if len(g) >= 2)
                                      + " form chains that do not connect. Split it, one circuit per chain, or add the "
                                        "step that links them."))
        if len(es) > MAX_STEPS:
            out.append(Objection(target=f"circuit {rank}", kind="missing_evidence", source="verifier",
                                 text=f"Circuit {rank} has {len(es)} steps (at most {MAX_STEPS}): it reads as several "
                                      f"mechanisms at once. Keep its core chain; move the rest into their own circuits "
                                      f"or into 'unused'."))
        g = cellfig.build_graph(plain)
        players = len(g["ring"]) + len(g["centre"])
        if players > MAX_PLAYERS:
            out.append(Objection(target=f"circuit {rank}", kind="missing_evidence", source="verifier",
                                 text=f"Circuit {rank} has {players} separate cells and signals (at most {MAX_PLAYERS}), "
                                      f"so its drawing becomes a tangle. Name the same cell the same way at both ends of "
                                      f"steps, and move side branches into their own circuits."))
    return out


def check_bench(circuits, items: list[dict], parent: list[dict] | None = None) -> list[Objection]:
    """A version's grades: 'bench' needs a submitted result whose outcome fits (positive or mixed), 'refuted' one that
    argues against (negative or mixed); otherwise the step falls back to 'likely'. A circuit that keeps or improves its
    rank with a refuted step must say why in its summary, or the PI hears of it."""
    outcome = {x["id"]: x.get("outcome") for x in items if x["kind"] == "result"}
    fits = {"bench": ("positive", "mixed"), "refuted": ("negative", "mixed")}
    was = {c.get("title"): c.get("rank") for c in parent or []}
    out = []
    for c in circuits:
        for e in c.edges:
            if e.status in fits and not any(outcome.get(i) in fits[e.status] for i in e.ids):
                out.append(Objection(target=f"circuit {c.rank}", kind="unsupported_step", source="verifier",
                                     text=f"Edge {e.source} -> {e.target} was graded {e.status} without a submitted "
                                          f"result that fits; relabelled likely."))
                e.status = "likely"
        if any(e.status == "refuted" for e in c.edges) and c.rank <= was.get(c.title, 0) \
                and "refut" not in c.summary.lower():
            out.append(Objection(target=f"circuit {c.rank}", kind="missing_evidence", source="verifier",
                                 text=f"Circuit {c.rank} ({c.title[:60]}) has a refuted step but keeps its rank; "
                                      f"lower it, or say in its summary why the refutation does not break it."))
    return out


def check_items(accounting: list[dict], items: list[dict]) -> list[Objection]:
    """Every submitted item must be accounted for: which steps it bears on and how, with a reason."""
    got = {str(a.get("item", "")).upper().strip(): a for a in accounting if isinstance(a, dict)}
    out = [Objection(target="refine", kind="missing_evidence", source="verifier",
                     text=f"{x['id']} ({x['kind']}) is not accounted for: say which steps it bears on and how.")
           for x in items if x["id"] not in got]
    out += [Objection(target="refine", kind="missing_evidence", source="verifier",
                      text=f"{a.get('item')}: give the reason for '{a.get('verdict')}'.")
            for a in got.values() if not str(a.get("reason") or "").strip()]
    return out


def check_accounting(accounting: list[dict], link_ids: list[str], known: set[str], lit_ids: set[str] | None = None,
                     lab: str = "", results: dict | None = None) -> list[Objection]:
    """Every ledger link must be accounted for by the circuits: used (in a circuit), set aside (with a reason) or
    contradicted (with a data id that exists). A link left out, or a verdict without what it needs, is an objection.
    Under the evidence policy (agents.EVIDENCE_POLICY), given lit_ids (the run's literature results):
    - "contradicted" stands only on a cited paper or on bench results the researcher gave, and only when the passage
      it quotes is found there (standing_quote; results are the run's results by id, and without them no paper
      counts); otherwise it is read as set aside on data, and the entry is changed in place so later stages see the
      same verdict. A link set aside on bench results or the literature needs the passage as well;
    - a link set aside on data (basis "data", or citing data results) needs a valid positive control (valid_control):
      an uncontrolled negative is no reason to leave a link out, and the objection asks the circuits to use it or give
      the editorial reason (it belongs to another process, it has no route to these cells). Leaving a link out is
      exclusion whatever the label, so the check is on the reason, not the word."""
    out, seen = [], {}
    results = results or {}  # without the results no passage can be found, so no paper contradicts
    if lit_ids is not None:
        for a in accounting:
            v = str(a.get("verdict", ""))
            basis = str(a.get("basis", "")).strip().lower()
            ids = [str(x) for x in a.get("ids") or []]
            papers = [i for i in (cited_id(x, lit_ids) for x in ids) if i]
            outside = basis in ("bench", "literature") or bool(papers)  # it names evidence from outside this data
            ok, why_not, found = standing_quote(basis if basis == "bench" else "literature", a.get("quote"), papers,
                                                results, lab) if outside else (False, "", "")
            if v == "contradicted":
                if ok:
                    a["basis"] = found
                    continue
                a["verdict"], a["given"], a["basis"] = "set_aside", "contradicted", "data"
                a["reason"] = f"Argued against in this data only (not contradicted: that needs a paper or bench " \
                              f"results): {a.get('reason', '')}"
                out.append(Objection(target="circuits", kind="overreach_level", source="verifier",
                                     text=f"Ledger link {a.get('link')} is called contradicted "
                                          f"{'but ' + why_not if outside else 'on this data alone'}; "
                                          f"read as set aside (agents.EVIDENCE_POLICY)."))
                v, basis = "set_aside", "data"
            elif v == "set_aside" and basis in ("bench", "literature"):
                # leaving a link out on a paper or the bench is the same exclusion: the passage must be there too
                if ok:
                    a["basis"] = found
                    continue
                on = "bench results" if basis == "bench" else "the literature"
                out.append(Objection(target="circuits", kind="overreach_level", source="verifier",
                                     text=f"Ledger link {a.get('link')} is set aside on {on}, but {why_not}: that is "
                                          f"no reason to leave it out. Use it in a circuit, quote the passage, or give "
                                          f"the editorial reason (agents.EVIDENCE_POLICY)."))
                continue
            data_ids = [x for x in ids if cited_id(x, known) and not cited_id(x, lit_ids)]
            if v == "set_aside" and (basis == "data" or (basis in ("", "data") and data_ids)):
                ctl, why = valid_control(a.get("control"), known, lab)
                if ctl:
                    a["control"] = ctl
                else:
                    a["control"] = {}
                    out.append(Objection(target="circuits", kind="overreach_level", source="verifier",
                                         text=f"Ledger link {a.get('link')} is set aside on this data, but {why}: an "
                                              f"uncontrolled negative is no reason to leave it out. Use it in a "
                                              f"circuit, or give the editorial reason (agents.EVIDENCE_POLICY)."))
    for a in accounting:
        seen[str(a.get("link", "")).upper().strip()] = a
    missing = [i for i in link_ids if i not in seen]
    if missing:
        out.append(Objection(target="circuits", kind="missing_evidence", source="verifier",
                             text=f"{len(missing)} of {len(link_ids)} ledger links are not accounted for: "
                                  f"{', '.join(missing)}. Say for each which circuit uses it, why it is set aside, "
                                  f"or which paper or bench result contradicts it (with the passage)."))
    for i in link_ids:
        a = seen.get(i)
        if not a:
            continue
        v = str(a.get("verdict", ""))
        if (v == "contradicted" and not (lit_ids is not None and a.get("basis") == "bench")  # the bench has no R id
                and not [x for x in a.get("ids") or [] if normalize_id(str(x)) in known]):
            out.append(Objection(target="circuits", kind="unsupported_step", source="verifier",
                                 text=f"Ledger link {i} is called contradicted without a result id that exists."))
        elif v == "set_aside" and len(str(a.get("reason", "")).strip()) < 10:
            out.append(Objection(target="circuits", kind="missing_evidence", source="verifier",
                                 text=f"Ledger link {i} is set aside without a reason."))
        elif v not in ("used", "set_aside", "contradicted"):
            out.append(Objection(target="circuits", kind="missing_evidence", source="verifier",
                                 text=f"Ledger link {i} has no verdict (used, set_aside or contradicted)."))
    return out


def check_phenotype(syn: Synthesis, item_ids: list[str]) -> list[Objection]:
    """Every dossier item must be accounted for, and an 'explained' item must name a link of the model."""
    if not item_ids:
        return []
    out = []
    got = {f.item.strip().upper(): f for f in syn.phenotype_fit}
    missing = [i for i in item_ids if i not in got]
    if missing:
        out.append(Objection(target="phenotype accounting", kind="missing_evidence", source="verifier",
                             text=f"{len(missing)} of {len(item_ids)} disease items are not accounted for: "
                                  f"{', '.join(missing[:20])}. Classify every item."))
    ends = {f"{lk.source} {lk.target}".lower() for lk in syn.links}
    bare = [f.item for f in syn.phenotype_fit if f.verdict == "explained" and not any(
        any(w in e for e in ends) for ln in f.links for w in re.findall(r"[a-z0-9+]{4,}", ln.lower()))]
    if bare:
        out.append(Objection(target="phenotype accounting", kind="unsupported_step", source="verifier",
                             text=f"Marked explained without naming a link of the model: {', '.join(bare[:20])}."))
    extra = [f.item for f in syn.phenotype_fit if f.item.strip().upper() not in set(item_ids)]
    if extra:
        out.append(Objection(target="phenotype accounting", kind="invalid_citation", source="verifier",
                             text=f"Items that are not in the dossier: {', '.join(extra[:10])}."))
    return out


# ---- experiments and therapeutic hypotheses (stages 8-9): the agenda, checks and ranking, all deterministic ----------

# the agent names its own kinds and settings; code only checks ids, citations, predictions and controls
OUTCOMES = ("up", "down", "no change", "not addressed")
QUESTIONS = ("presence", "rule_out", "mechanism", "in_vivo")  # what an experiment asks, in the order a lab would ask
TIERS = ("in_data", "archived_tissue", "spatial", "ex_vivo", "in_vitro", "in_vivo", "cohort")
LEVELS = ("in use for this disease", "approved for another disease", "in trials", "preclinical")
# an index patient has no settled disease: the first level means reported in one of the candidate diagnoses
INDEX_LEVELS = ("reported in a candidate disease",) + LEVELS[1:]
_STOP = {"the", "and", "with", "from", "that", "this", "their", "they", "have", "has", "was", "were", "for", "into",
         "over", "under", "patient", "patients", "skin", "lesion", "lesions", "which", "when", "after", "before"}


def said_in(text: str, source: str, share: float = 0.6) -> bool:
    """A paraphrase of the source rather than something new: most of its content words appear in the source."""
    words = [w for w in re.findall(r"[a-z][a-z0-9-]{2,}", str(text).lower()) if w not in _STOP]
    src = str(source).lower()
    return bool(words) and sum(w in src for w in words) / len(words) >= share
BLOCKING = re.compile(r"inhibitor|antagonist|blocker|negative|degrader|antibody|neutraliz|inverse agonist|suppressor",
                      re.IGNORECASE)


def support_n(c: dict) -> tuple[int, int]:
    """'2 of 3' -> (2, 3); a single attempt counts as (1, 1)."""
    m = re.match(r"\s*(\d+)\s*of\s*(\d+)", str(c.get("support") or ""))
    return (int(m.group(1)), int(m.group(2))) if m else (1, 1)


def missing_links(circuits: list[dict], exhausted: list[dict], leads: list[dict]) -> list[dict]:
    """The agenda of experiments and therapy: untested edges of circuits at least two attempts proposed (every circuit
    when there was one attempt), the exhausted causal steps, and the leads one attempt alone found. Ids M1, M2, ..."""
    out: list[dict] = []
    seen: dict[str, dict] = {}
    for c in circuits:
        n, k = support_n(c)
        if k > 1 and n < 2:
            continue
        for i, e in enumerate(c.get("edges") or [], 1):
            if not isinstance(e, dict) or e.get("status") == "observed":
                continue
            key = f"{str(e.get('source', '')).lower()[:60]}>{str(e.get('target', '')).lower()[:60]}"
            if key in seen:
                seen[key]["circuits"].append(int(c.get("rank") or 0))
                continue
            m = {"kind": "edge", "circuits": [int(c.get("rank") or 0)], "edge": i, "status": e.get("status", ""),
                 "text": f"{e.get('source', '')} → {e.get('target', '')}" + (f" ({e.get('via')})" if e.get("via") else "")}
            seen[key] = m
            out.append(m)
    for st in exhausted:
        out.append({"kind": "step", "circuits": [], "step": st.get("id", ""), "status": "exhausted",
                    "text": str(st.get("label", "")) + (f"; would be settled by {st['decisive'][-1]}"
                                                        if st.get("decisive") else "")})
    for x in leads:
        out.append({"kind": "lead", "circuits": [], "status": "lead", "text": str(x.get("text", ""))[:400],
                    "ids": list(x.get("ids") or [])})
    for i, m in enumerate(out, 1):
        m["id"] = f"M{i}"
    return out


def missing_links_text(ms: list[dict]) -> str:
    return "\n".join(f"- {m['id']} [{m['kind']}, {m['status']}"
                     + (f", circuits {', '.join(map(str, sorted(set(m['circuits']))))}" if m["circuits"] else "")
                     + f"] {m['text']}" for m in ms) or "(none)"


def check_answered(items: list, ran: set[str], mids: set[str], ranks: set[int]) -> tuple[list[dict], list[Objection]]:
    """The questions the experimentalist answered with this dataset: kept only when they cite a result it ran in the
    stage; M ids and circuit ranks kept only when known."""
    out, objs = [], []
    for x in items:
        if not isinstance(x, dict):
            continue
        ids = [i for i in (str(v).strip() for v in x.get("ids") or []) if i in ran]
        q = str(x.get("question") or "").strip()
        if not ids or not q:
            objs.append(Objection(target="experiment", kind="unsupported_step", source="verifier",
                                  text=f"Answered-in-data {q[:60]!r} cites no result run in this stage; dropped."))
            continue
        bears = []
        for b in x.get("bears_on") or []:
            try:
                r = int(b.get("circuit"))
            except (TypeError, ValueError, AttributeError):
                continue
            o = str(b.get("outcome") or "").strip().lower()
            if r in ranks and o in ("supports", "against", "neutral"):
                bears.append({"circuit": r, "outcome": o, "why": str(b.get("why") or "")})
        out.append({"question": q, "ids": ids, "finding": str(x.get("finding") or ""),
                    "tests": [m for m in (str(v).strip() for v in x.get("tests") or []) if m in mids], "bears_on": bears})
    return out, objs


def check_experiments(exps: list[dict], circuits: list[dict], ms: list[dict], lit_ok: set[str],
                      papers: dict[str, dict] | None = None) -> tuple[list[dict], list[Objection], list[str]]:
    """Keep only known circuit ranks, M ids, outcomes and tiers; precedent only when its search ran, and PMIDs only
    when a search that ran returned them (papers: PMID -> its record). Returns the cleaned experiments, objections, and
    the M ids no experiment covers."""
    papers = papers or {}
    ranks, mids = {int(c.get("rank") or 0) for c in circuits}, {m["id"] for m in ms}
    out, objs = [], []
    for e in exps:
        if not isinstance(e, dict) or not (e.get("perturbation") or e.get("readout")):
            continue
        if str(e.get("tier") or "") == "in_data":  # a question for this dataset: answered in the stage, not planned
            objs.append(Objection(target="experiment", kind="unsupported_step", source="verifier",
                                  text=f"Experiment {str(e.get('title') or '')[:60]!r} is an analysis of this dataset: "
                                       "answer it with the data tools (answered_in_data) instead of planning it; dropped."))
            continue
        preds = {}
        for p in e.get("predictions") or []:
            if not isinstance(p, dict):
                continue
            try:
                r = int(p.get("circuit"))
            except (TypeError, ValueError):
                continue
            o = str(p.get("outcome") or "").strip().lower()
            if r in ranks and o in OUTCOMES:
                preds[r] = {"circuit": r, "outcome": o, "why": str(p.get("why") or "")}
        tests = [m for m in (str(x).strip() for x in e.get("tests") or []) if m in mids]
        bad = [str(x) for x in e.get("tests") or [] if str(x).strip() not in mids]
        if bad:
            objs.append(Objection(target="experiment", kind="unsupported_step", source="verifier",
                                  text=f"Experiment {str(e.get('title') or '')[:60]!r} names unknown links {bad}; dropped."))
        prec = []
        for p in e.get("precedent") or []:
            if not isinstance(p, dict):
                continue
            pm = [x for x in (re.sub(r"\D", "", str(y)) for y in p.get("pmids") or []) if x in papers]
            ids = [i for i in (normalize_id(str(y)) for y in p.get("ids") or []) if i in lit_ok]
            ids += [papers[x]["rid"] for x in pm if papers[x]["rid"] not in ids]
            prec.append({"what": str(p.get("what", "")), "ids": ids,
                         "papers": [{k: papers[x][k] for k in ("pmid", "year", "title")} for x in pm]})
        title = str(e.get("title") or "")[:60]
        if not str(e.get("controls") or "").strip():
            objs.append(Objection(target="experiment", kind="missing_evidence", source="verifier",
                                  text=f"Experiment {title!r} names no controls."))
        if not str(e.get("refutes_if") or "").strip():
            objs.append(Objection(target="experiment", kind="missing_evidence", source="verifier",
                                  text=f"Experiment {title!r} does not say which result would count against the circuit."))
        q = str(e.get("question") or "").strip().lower().replace(" ", "_").replace("-", "_")
        tier = str(e.get("tier") or e.get("setting") or "").strip().lower().replace(" ", "_").replace("-", "_")
        done = []
        for d in e.get("done_before") or []:
            pm = re.sub(r"\D", "", str(d.get("pmid") if isinstance(d, dict) else d))
            if pm in papers:
                done.append({"pmid": pm, "what": str(d.get("what", "") if isinstance(d, dict) else ""),
                             "title": papers[pm].get("title", ""), "year": papers[pm].get("year", "")})
            elif pm:
                objs.append(Objection(target="experiment", kind="unsupported_step", source="verifier",
                                      text=f"Experiment {title!r} says PMID {pm} did it before, but no search returned "
                                           f"that paper; dropped."))
        out.append({**{k: e.get(k) for k in ("title", "model", "perturbation", "readout", "controls", "feasibility")},
                    "id": str(e.get("id") or "").strip().upper(),
                    "shows": str(e.get("shows") or ""), "adds": str(e.get("adds") or ""),
                    "question": q if q in QUESTIONS else "",
                    "kind": str(e.get("kind") or "").strip()[:40],
                    "tier": tier if tier in TIERS else "",
                    "rna_vs_protein": str(e.get("rna_vs_protein") or ""),
                    "perturbation_kind": [str(x) for x in e.get("perturbation_kind") or [] if str(x).strip()][:6],
                    "done_before": done,
                    "setting": str(e.get("setting") or e.get("tier") or "").strip()[:60],
                    "refutes_if": str(e.get("refutes_if") or ""), "caveat": str(e.get("caveat") or ""),
                    "beyond_data": str(e.get("beyond_data") or ""),
                    "priority": e.get("priority"), "tests": tests,
                    "confirms": [str(g).upper() for g in e.get("confirms") or [] if str(g).strip()],
                    "predictions": [preds[r] for r in sorted(preds)], "precedent": [p for p in prec if p["ids"]]})
    seen = set()  # every experiment gets a unique id; programmes refer to it
    for i, e in enumerate(out, 1):
        if not re.fullmatch(r"E\d+", e["id"]) or e["id"] in seen:
            e["id"] = f"E{i}"
            while e["id"] in seen:
                e["id"] += "b"
        seen.add(e["id"])
    covered = {m for e in out for m in e["tests"]}
    uncovered = [m["id"] for m in ms if m["id"] not in covered]
    return out, objs, uncovered


def check_programmes(progs: list[dict], exps: list[dict], circuits: list[dict]) -> tuple[list[dict], list[Objection]]:
    """Each hypothesis's sequence of experiments. Keeps known circuits and experiment ids in the agent's order; objects
    when a circuit at least two attempts proposed has no sequence, when a sequence has no experiment that tests its
    central claim directly, when presence is checked after the mechanism is built on it, and when an experiment sits
    in no sequence. Marks experiments used by several sequences as shared."""
    ranks = {int(c.get("rank") or 0): c for c in circuits}
    by_id = {e["id"]: e for e in exps}
    out, objs = [], []
    for pr in progs or []:
        if not isinstance(pr, dict):
            continue
        try:
            r = int(pr.get("circuit"))
        except (TypeError, ValueError):
            continue
        if r not in ranks or any(x["circuit"] == r for x in out):
            continue
        seq, used = [], set()
        for st in pr.get("sequence") or []:
            if not isinstance(st, dict):
                continue
            eid = str(st.get("id") or "").strip().upper()
            if eid in by_id and eid not in used:
                used.add(eid)
                seq.append({"id": eid, **{k: str(st.get(k) or "") for k in ("why_now", "if_yes", "if_no", "adapt")}})
        if not seq:
            continue
        out.append({"circuit": r, "claim": str(pr.get("claim") or ""), "sequence": seq})
        qs = [by_id[x["id"]]["question"] for x in seq]
        if "mechanism" not in qs and "in_vivo" not in qs:
            objs.append(Objection(target="experiment", kind="missing_evidence", source="verifier",
                                  text=f"Circuit {r}'s sequence has no experiment that tests its central claim directly "
                                       f"(by giving or blocking the proposed signal)."))
        if "presence" in qs and "mechanism" in qs and qs.index("presence") > qs.index("mechanism"):
            objs.append(Objection(target="experiment", kind="missing_evidence", source="verifier",
                                  text=f"Circuit {r}'s sequence checks presence in tissue only after a mechanism "
                                       f"experiment that relies on it."))
    have = {x["circuit"] for x in out}
    for r, c in ranks.items():
        n, k = support_n(c)
        if (n >= 2 or k == 1) and r not in have:
            objs.append(Objection(target="experiment", kind="missing_evidence", source="verifier",
                                  text=f"Circuit {r} (proposed by {n} of {k} attempts) has no sequence of experiments."))
    use: dict[str, list[int]] = {}
    for x in out:
        for st in x["sequence"]:
            use.setdefault(st["id"], []).append(x["circuit"])
    for e in exps:
        e["in_programmes"] = use.get(e["id"], [])
    loose = [e["id"] for e in exps if not e["in_programmes"]]
    if loose:
        objs.append(Objection(target="experiment", kind="missing_evidence", source="verifier",
                              text=f"Experiments {', '.join(loose)} sit in no hypothesis's sequence: place each, or drop it."))
    return out, objs


def crucial_molecules(circuits: list[dict], ms: list[dict], limit: int = 25, exclude=()) -> list[dict]:
    """The molecules the circuits rest on, to confirm in tissue: genes on the edges of circuits at least two attempts
    proposed (every circuit when there was one attempt), most-supported first."""
    keep = [c for c in circuits if support_n(c)[1] == 1 or support_n(c)[0] >= 2]
    return therapy_targets(keep, ms, limit, exclude)


def uncovered_molecules(exps: list[dict], molecules: list[dict]) -> list[str]:
    done = {g for e in exps for g in e.get("confirms") or []}
    return [m["gene"] for m in molecules if m["gene"] not in done]


def rank_experiments(exps: list[dict], circuits: list[dict]) -> list[dict]:
    """Discrimination: how many distinct outcomes the addressed circuits predict, each outcome weighted by the summed
    support of the circuits predicting it beyond the most common one. Ranked by discrimination, then tier, then the
    agent's priority."""
    sup = {int(c.get("rank") or 0): support_n(c)[0] / max(1, support_n(c)[1]) for c in circuits}
    for e in exps:
        by: dict[str, float] = {}
        for p in e["predictions"]:
            if p["outcome"] != "not addressed":
                by[p["outcome"]] = by.get(p["outcome"], 0.0) + sup.get(p["circuit"], 0.0)
        w = sorted(by.values(), reverse=True)
        e["discrimination"] = round(sum(w[1:]), 3) if len(w) > 1 else 0.0
        e["outcomes"] = len(by)
    exps.sort(key=lambda e: (-e["discrimination"], int(e["priority"]) if str(e.get("priority") or "").isdigit() else 99))
    for i, e in enumerate(exps, 1):
        e["rank"] = i
    return exps


MARKER = re.compile(r"^(?:CD\d+[A-Z]?|HLA-?\w*|MHC-?\w*|MKI67|PTPRC)$")
GENE_TOKEN = re.compile(r"(?<![\w-])(?:IL-?\d+[A-F]?|[A-Z][A-Z0-9]{1,}(?:-[A-Z0-9]+)*)(?![\w])")
NOT_TARGET = {"PG", "DE", "UP", "DOWN", "AND", "OR", "NOT", "TLS", "IBD", "DAMP", "RNA", "DNA", "II", "JAK", "STAT", "ECM",
              "ROS", "NET", "NETS", "FC", "NK", "DC", "UMI", "QC", "HIF", "NF", "TNF-SUPERFAMILY"}


def _target_genes(text: str, exclude=()) -> list[str]:
    """Gene-like tokens in an edge's text; `exclude` holds the dataset's sample and donor ids, which look like genes."""
    out = []
    skip = {str(x).upper() for x in exclude}
    for g in GENE_TOKEN.findall(text.replace("α", "A").replace("β", "B").replace("γ", "G")):
        g = g.replace("-", "") if re.fullmatch(r"IL-\d+[A-F]?", g) else g
        if g in NOT_TARGET or g in skip or MARKER.match(g) or re.fullmatch(r"[A-Z]\d+|[RFQSLMD]\d{2,}", g) or len(g) < 3:
            continue
        if g not in out:
            out.append(g)
    return out


def therapy_targets(circuits: list[dict], ms: list[dict], limit: int = 30, exclude=()) -> list[dict]:
    """Genes on the circuits' edges (mediators, receptors and the genes an edge names; cell markers left out), each with
    the circuits and edges that carry it, their summed support, and the untested M ids among those edges."""
    by: dict[str, dict] = {}
    edge_m = {(c, m["edge"]): m["id"] for m in ms if m["kind"] == "edge" for c in m["circuits"]}
    for c in circuits:
        rank = int(c.get("rank") or 0)
        n, k = support_n(c)
        for i, e in enumerate(c.get("edges") or [], 1):
            if not isinstance(e, dict):
                continue
            genes = _target_genes(f"{e.get('via', '')} {e.get('source', '')} {e.get('target', '')}", exclude)
            for g in genes:
                t = by.setdefault(g, {"gene": g, "circuits": [], "support": 0.0, "edges": [], "untested": []})
                if rank not in t["circuits"]:
                    t["circuits"].append(rank)
                    t["support"] += n / max(1, k)
                t["edges"].append({"circuit": rank, "edge": i, "status": e.get("status", ""),
                                   "text": f"{e.get('source', '')} → {e.get('target', '')}"})
                mid = edge_m.get((rank, i))
                if mid and mid not in t["untested"]:
                    t["untested"].append(mid)
    out = sorted(by.values(), key=lambda t: (-t["support"], -sum(x["status"] == "observed" for x in t["edges"]), t["gene"]))
    for t in out:
        t["support"] = round(t["support"], 3)
    return out[:limit]


def expand_target(name: str, symbols: set[str], receptors_of: Callable[[str], list[str]], members: int = 30,
                  per_ligand: int = 20) -> list[dict]:
    """The genes a therapy target stands for, each with how it was reached: the gene itself; for a family name (no
    gene of that exact symbol, e.g. a ligand family) its members among the known symbols; and for each ligand, its
    receptors' subunits, since many drugs block the receptor rather than the ligand. Order: named, members, receptors.
    No ranking among receptors: the resource has none, so all are looked up (cached) and the pharmacologist judges."""
    g = name.upper()
    if symbols and g not in symbols and "-" in g:  # "IFN-G" is IFNG; "IL-18R" is the IL18R family
        g = g.replace("-", "")
    out = [{"gene": g, "via": "named", "known": True}] if g in symbols or not symbols else []
    if not out:  # "known": a gene symbol here, so an Open Targets name for it is the same gene under another name
        fam = sorted(x for x in symbols if re.fullmatch(re.escape(g) + r"[A-Z0-9]{1,3}", x))[:members]
        out = ([{"gene": x, "via": f"member of {g}", "known": True} for x in fam]
               or [{"gene": g, "via": "named", "known": False}])
    seen = {x["gene"] for x in out}
    of: dict[str, list[str]] = {}  # receptor subunit -> every ligand here it binds, so the label names them all
    for lig in [x["gene"] for x in out]:
        try:
            recs = receptors_of(lig)
        except Exception:  # noqa: BLE001 - not a ligand in the resource
            recs = []
        for r in list(dict.fromkeys(u.upper() for r in recs for u in str(r).split("_") if u))[:per_ligand]:
            if r not in seen:
                of.setdefault(r, []).append(lig)
    out += [{"gene": r, "via": "receptor of " + ", ".join(ligs), "known": True} for r, ligs in of.items()]
    # the kinases a cytokine receptor signals through (mechanist.signalling): a JAK inhibitor acts downstream of the
    # receptor, and the circuit's links name the receptor, never the JAK, so it would otherwise never be looked up
    from mechanist.signalling import RECEPTORS
    via: dict[str, list[str]] = {}
    for x in out:
        for j in RECEPTORS.get(x["gene"], ((), ()))[0]:
            if j not in seen and j not in of:
                via.setdefault(j, []).append(x["gene"])
    return out + [{"gene": j, "via": "signals through " + ", ".join(dict.fromkeys(rs)), "known": True}
                  for j, rs in via.items()]


def considered_drugs(targets: list[dict], lookups: dict[str, dict], hyps: list[dict], objs: list,
                     passed: list[dict]) -> list[dict]:
    """Every drug the lookups found for each target, and what became of it: listed (a hypothesis), dropped (by the
    checks), passed over (with the pharmacologist's reason) or not chosen (no reason given). Lookups that found nothing,
    or matched a different gene than asked, are kept so a reader sees why a drug is absent."""
    listed = {(h["drug"].upper(), h["target"].upper()) for h in hyps}
    dropped = {str(o.text).split(" on ")[0].upper() for o in objs if "not in any drug lookup" in str(o.text)}
    why = {str(x.get("drug", "")).upper(): str(x.get("why") or "") for x in passed if isinstance(x, dict)}
    out = []
    for t in targets:
        rows = []
        for lk in t.get("lookups") or [{"gene": t["gene"], "via": "named"}]:
            d = lookups.get(lk["gene"].upper())
            if d is None:
                rows.append({**lk, "matched_as": "", "drugs": [], "note": "lookup failed or not run"})
                continue
            sym = str(d.get("symbol") or lk["gene"]).upper()
            renamed = sym != lk["gene"].upper()
            wrong = renamed and not lk.get("known", True)  # not a gene symbol: Open Targets' top hit may be another gene
            note = (f"Open Targets matched {lk['gene']} as {sym}: check it is the gene meant" if wrong
                    else f"listed in Open Targets as {sym}" if renamed else "")
            drugs = []
            for x in d.get("drugs") or []:
                n = str(x.get("drug", "")).upper()
                st = ("listed" if (n, lk["gene"].upper()) in listed else "dropped" if n in dropped
                      else "passed over" if why.get(n) else "not chosen")
                drugs.append({"drug": x.get("drug"), "stage": x.get("stage", ""),
                              "actions": sorted({a["action"] for a in x.get("actions") or [] if a.get("action")}),
                              "status": st, "why": why.get(n, "")})
            rows.append({**lk, "matched_as": sym if wrong else "", "drugs": drugs,
                         "note": note + ("; no drugs" if note and not drugs else "") if note else
                         ("" if drugs else "no drugs or clinical candidates")})
        out.append({"target": t["gene"], "circuits": t["circuits"], "lookups": rows})
    return out


NUM = re.compile(r"(?<![\w.])(?<![A-Za-z]-)\d+(?:\.\d+)?(?![\w])")  # "IL-20" is a name, not a number
STEP_REF = re.compile(r"\b(?:steps?|circuits?)\s+\d+(?:\s*(?:,|and|or|to|-|–)\s*\d+)*", re.I)


def _numbers(text: str) -> list[str]:
    """The numbers a card states as data: not step or circuit references, not molecule names."""
    return NUM.findall(STEP_REF.sub(" ", text or ""))
CARD_TEXT = ("sender", "signal", "receiver", "receptor", "effect", "follows", "leads_to", "must_hold")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip().lower().replace("\u2019", "'")


def check_cards(cards: list[dict], edges: list[dict], results: dict) -> tuple[list[dict], list[dict]]:
    """Keep what each mechanism card can show from its sources: numbers only as the cited results give them, quotes
    only as a cited literature result holds them, with that result's PMID. Anything else is dropped and said so."""
    out, dropped = [], []
    for c in cards:
        try:
            k = int(c.get("step"))
        except (TypeError, ValueError):
            continue
        if not 1 <= k <= len(edges) or any(x["step"] == k for x in out):
            continue
        e = edges[k - 1]
        own = [i for i in e.get("ids") or [] if i in results]
        seen = c.get("seen_here") if isinstance(c.get("seen_here"), dict) else {}
        sids = [i for i in seen.get("ids") or [] if i in results]
        hay = " ".join(str(getattr(results[i], "summary", "")) for i in dict.fromkeys(own + sids))
        card = {"step": k}
        for f in CARD_TEXT:
            v = str(c.get(f) or "").strip()
            bad = [n for n in _numbers(v) if n not in hay]
            if bad:
                dropped.append({"step": k, "field": f, "why": f"numbers not in the cited results: {', '.join(bad[:4])}"})
                v = ""
            card[f] = v
        st = str(seen.get("text") or "").strip()
        if st and not sids:
            dropped.append({"step": k, "field": "seen_here", "why": "no cited result"})
            st = ""
        elif st:  # a sentence with a number the cited results do not hold goes; the rest stays
            src, kept = " ".join(str(results[i].summary) for i in sids), []
            for sent in re.split(r"(?<=[.;])\s+(?=[A-Z])", st):
                bad = [n for n in _numbers(sent) if n not in src]
                if bad:
                    dropped.append({"step": k, "field": "seen_here",
                                    "why": f"numbers not in the cited results: {', '.join(bad[:4])}", "sentence": sent[:300]})
                else:
                    kept.append(sent)
            st = " ".join(kept)
        if not st:
            sids = []
        card["seen_here"] = {"text": st, "ids": sids}
        lit = []
        for x in c.get("literature") or []:
            if not isinstance(x, dict):
                continue
            r = results.get(str(x.get("id") or ""))
            q, pmid = str(x.get("quote") or "").strip().strip('"'), re.sub(r"\D", "", str(x.get("pmid") or ""))
            pm = {str(p.get("pmid")) for p in ((getattr(r, "data", None) or {}).get("papers") or [])} if r else set()
            why = ("no such literature result" if r is None or r.tool != "literature_search"
                   else "quote not in that result" if not q or _norm(q) not in _norm(r.summary)
                   else "PMID not in that result" if pmid not in pm else "")
            if why:
                dropped.append({"step": k, "field": "literature", "why": why, "quote": q[:200]})
                continue
            lit.append({"claim": str(x.get("claim") or ""), "quote": q, "pmid": pmid, "id": r.id,
                        "context": str(x.get("context") or "")})
        card["literature"] = lit
        out.append(card)
    out.sort(key=lambda x: x["step"])
    return out, dropped


def drug_level(drug: dict, therapy_texts: str, disease: str) -> str:
    """Evidence level, by code: named in the dossier's therapy items, or an indication matching the disease -> in use;
    approved (or phase 4) elsewhere -> repurposing; any phase -> in trials; otherwise preclinical."""
    name = str(drug.get("drug") or "")
    root = re.sub(r"\s+(SODIUM|PHOSPHATE|HYDROCHLORIDE|DIHYDROCHLORIDE|CITRATE|MALEATE|MESYLATE|SULFATE|"
                  r"MONOHYDRATE|TOSYLATE)\b.*$", "", name.upper()).strip()
    if root and re.search(r"\b" + re.escape(root.lower()) + r"\b", therapy_texts.lower()):
        return LEVELS[0]
    if disease and any(disease.lower() in str(i).lower() for i in drug.get("indications") or []):
        return LEVELS[0]
    st = str(drug.get("stage") or "")
    if st in ("APPROVAL", "PHASE_4"):
        return LEVELS[1]
    if st.startswith(("PHASE", "EARLY_PHASE")):
        return LEVELS[2]
    return LEVELS[3]


def cell_targets(circuits: list[dict], markers: dict[str, list[str]], cells_of) -> list[dict]:
    """Cell-type targets: each lineage the circuits name, with the data's own markers for it, and the circuits that use
    that cell type. cells_of(text) -> the cell families a text names (the figure's reader, shared)."""
    out = []
    for lin, genes in markers.items():
        fam = set(cells_of(lin))
        if not fam or not genes:
            continue
        circs = sorted({int(c.get("rank") or 0) for c in circuits for e in c.get("edges") or [] if isinstance(e, dict)
                        if fam & set(cells_of(f"{e.get('source', '')} {e.get('target', '')}"))})
        if circs:
            out.append({"lineage": lin, "genes": list(genes), "circuits": circs})
    return out


EVIDENCE_SECTIONS = ("therapy response", "difference from comparators")


def is_evidence(section: str) -> bool:
    """An item section (possibly "Sweet: therapy response") that is literature behind a drug, not a feature."""
    return section.split(":")[-1].strip() in EVIDENCE_SECTIONS


def check_therapies(hyps: list[dict], lookups: dict[str, dict], circuits: list[dict], ms: list[dict], items: set[str],
                    therapy_texts: str, disease: str, cell_tg: list[dict] | None = None, design: str = "cohort",
                    reported: dict[str, tuple[str, str]] | None = None,
                    sections: dict[str, str] | None = None) -> tuple[list[dict], list[Objection]]:
    """A therapeutic hypothesis stands only on a lookup that ran: the drug must be listed for that target. Its stage,
    action and evidence level come from the lookup and code, never from the model. A drug that does not block (an
    agonist, an activator) is flagged, since the circuits' steps are activating."""
    ranks, mids = {int(c.get("rank") or 0) for c in circuits}, {m["id"] for m in ms}
    sup = {int(c.get("rank") or 0): support_n(c)[0] / max(1, support_n(c)[1]) for c in circuits}
    total = sum(sup.values()) or 1.0
    marker_of = {g.upper(): t for t in cell_tg or [] for g in t["genes"]}
    out, objs = [], []
    for h in hyps:
        if not isinstance(h, dict):
            continue
        g, name = str(h.get("target") or "").upper().strip(), str(h.get("drug") or "").upper().strip()
        d = next((x for x in (lookups.get(g) or {}).get("drugs") or [] if str(x.get("drug", "")).upper() == name), None)
        if d is None:
            objs.append(Objection(target="therapy", kind="unsupported_step", source="verifier",
                                  text=f"{name or '?'} on {g or '?'} is not in any drug lookup that ran; dropped."))
            continue
        acts = sorted({a["action"] for a in d.get("actions") or [] if a.get("action")})
        cell = marker_of.get(g) or marker_of.get(str((lookups.get(g) or {}).get("symbol") or "").upper())
        blocks = any(BLOCKING.search(a["action"] + " " + a.get("mechanism", "")) for a in d.get("actions") or [])
        blocks = blocks or (cell is not None and any("binding" in a["action"] for a in d.get("actions") or []))
        cs = [r for r in (int(x) for x in h.get("circuits") or [] if str(x).isdigit()) if r in ranks]
        if cell is not None:  # a depleting drug acts in every circuit that uses its cell type
            cs = sorted(set(cs) | set(cell["circuits"]))
        strategy = "cell type" if cell is not None else "step"
        warn = [w for w in d.get("warnings") or [] if w.get("type")]
        level = drug_level(d, therapy_texts, disease)
        root = re.sub(r"\s+(SODIUM|PHOSPHATE|HYDROCHLORIDE|CITRATE|MESYLATE|SULFATE)\b.*$", "", d["drug"].upper()).lower()
        seen_in = sorted({sec.split(":")[0].strip() for sec, t in (reported or {}).values()
                          if root and re.search(r"\b" + re.escape(root) + r"\b", t.lower())})
        improves = [i for i in h.get("improves") or [] if i in items]
        # a treatment response or a comparison of the candidates is literature behind the choice, not a feature the
        # drug improves: sorted out by the item's section (agents.PHENOTYPE_SECTIONS)
        evidence = [i for i in improves if is_evidence((sections or {}).get(i, ""))]
        improves = [i for i in improves if i not in evidence]
        if design == "index_patient":  # the patient's own features; a candidate disease's items are similarities
            similar = [i for i in improves if not i.startswith("P")]
            improves = [i for i in improves if i.startswith("P")]
            if level == LEVELS[0]:
                level = INDEX_LEVELS[0]
        else:
            similar = []
        out.append({"drug": d["drug"], "target": g, "stage": d.get("stage", ""), "actions": acts,
                    "mechanism": "; ".join(a.get("mechanism", "") for a in (d.get("actions") or [])[:2]),
                    "indications": (d.get("indications") or [])[:5], "level": level, "reported_in": seen_in,
                    "similar": similar, "evidence": evidence,
                    "blocks": blocks, "circuits": cs, "support": round(sum(sup.get(r, 0) for r in cs), 3),
                    "breaks": str(h.get("breaks") or ""), "improves": improves,
                    "fails_under": [r for r in (int(x) for x in h.get("fails_under") or [] if str(x).isdigit())
                                    if r in ranks],
                    "depends_on": [m for m in (str(x) for x in h.get("depends_on") or []) if m in mids],
                    "rationale": str(h.get("rationale") or ""), "strategy": strategy,
                    "depletes": cell["lineage"] if cell is not None else "",
                    "robustness": round(sum(sup.get(r, 0) for r in cs) / total, 3),
                    "warnings": warn, "boxed": any("black box" in w["type"].lower() for w in warn),
                    "withdrawn": any(w["type"].lower().startswith("withdrawn") and "least one" not in w["type"].lower()
                                     for w in warn)})
        if design == "index_patient" and not improves and any(i.startswith("P") for i in items):
            objs.append(Objection(target="therapy", kind="unsupported_step", source="verifier",
                                  text=f"{d['drug']} names none of this patient's own features (P items) it should "
                                       f"improve. Name the P items it acts on through the circuit, or say why none."))
        if not blocks:
            objs.append(Objection(target="therapy", kind="unsupported_step", source="verifier",
                                  text=f"{d['drug']} acts on {g} as {', '.join(acts) or 'an unknown action'}, not as a "
                                       f"blocker: check the direction against the circuit step."))
    lv = {x: i for i, x in enumerate(LEVELS)} | {x: i for i, x in enumerate(INDEX_LEVELS)}
    # the drugs are there to break the hypothesised circuits: the circuits' support they act on first, then how few
    # untested steps they depend on; use in this disease (or a candidate one) is supporting evidence and breaks ties
    out.sort(key=lambda h: (-h["support"], len(h["depends_on"]), lv.get(h["level"], 9), not h["blocks"]))
    for i, h in enumerate(out, 1):
        h["rank"] = i
    return out, objs


def pathway_weights(pathways: list[dict], targets: list[dict], hyps: list[dict], circuits: list[dict]) -> list[dict]:
    """Each pathway the agent named: its genes kept when they are therapy targets, its weight the summed support of the
    circuits whose edges carry those genes, and the checked drugs acting on them."""
    by = {t["gene"]: t for t in targets}
    sup = {int(c.get("rank") or 0): support_n(c)[0] / max(1, support_n(c)[1]) for c in circuits}
    out = []
    for p in pathways:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        genes = [g for g in (str(x).upper() for x in p.get("genes") or []) if g in by]
        if not genes:
            continue
        circ = sorted({r for g in genes for r in by[g]["circuits"]})
        out.append({"name": str(p["name"]), "genes": genes, "circuits": circ,
                    "weight": round(sum(sup.get(r, 0.0) for r in circ), 3),
                    "drugs": sorted({h["drug"] for h in hyps if h["target"] in genes}),
                    "note": str(p.get("note") or "")})
    out.sort(key=lambda p: -p["weight"])
    return out


PERTURB = re.compile(r"block|inhibit|antagon|knock|deplet|neutraliz|antibod|explant|organoid|mice|murine|model|trial|"
                     r"treat|therap|blockade|deletion|deficien|ex vivo|in vitro|primary cell|silenc|agonist",
                     re.IGNORECASE)


def retrieved_papers(results: list, terms: set[str], limit: int = 120) -> list[dict]:
    """The papers the run already retrieved (every literature search that ran), once each: PMID, year, title, a quote
    and the search that returned it. Ranked for experiment design: papers describing a perturbation or a model first,
    then by how many of the circuits' genes and cell words they mention."""
    seen: dict[str, dict] = {}
    for r in results:
        r = r.model_dump() if hasattr(r, "model_dump") else r
        if r.get("tool") != "literature_search" or not r.get("ok"):
            continue
        for p in (r.get("data") or {}).get("papers") or []:
            pm = str(p.get("pmid") or "").strip()
            if pm and pm not in seen:
                seen[pm] = {"pmid": pm, "year": str(p.get("year") or ""), "title": str(p.get("title") or ""),
                            "quote": str((p.get("quotes") or [""])[0])[:240], "rid": r["id"]}
    genes = {t for t in terms if len(t) > 2 and t != t.lower()}  # gene symbols, matched as words
    words = {t for t in terms if len(t) > 2 and t == t.lower()}  # cell and tissue words
    for p in seen.values():
        text = f"{p['title']} {p['quote']}"
        g = sum(1 for t in genes if re.search(r"(?<![\w-])" + re.escape(t) + r"(?![\w])", text))
        w = sum(1 for t in words if t in text.lower())
        p["score"] = round(3 * bool(PERTURB.search(text)) + 2 * g + 0.5 * w
                           - (1 if re.search(r"\breview\b", p["title"], re.IGNORECASE) else 0), 2)
    return sorted(seen.values(), key=lambda p: (-p["score"], -int(p["year"] or 0)))[:limit]


def papers_text(papers: list[dict]) -> str:
    return "\n".join(f"- PMID {p['pmid']} ({p['year']}; search {p['rid']}) {p['title']}"
                     + (f' "{p["quote"]}"' if p["quote"] else "") for p in papers) or "(none retrieved)"


# ---- stage 10: novelty and publishability ----------------------------------------------------------------------
NOVELTY_STATUS = ("known_in_disease", "known_elsewhere", "partly_known", "not_found")
CIRCUIT_VERDICTS = ("known", "incremental", "new_combination", "new")
CLAIM_NOVELTY = ("new", "new_in_disease", "new_combination", "confirms")
PUB_VERDICTS = ("ready", "needs_validation", "not_yet")
ARROW = re.compile(r"\s*(?:→|->|⟶|=>)\s*")


def _cell_word(name: str) -> str:
    """'Pericyte/Mural' -> 'pericyte'; 'T cell' -> 'T'... a plain search word for a cell type, or ''."""
    w = re.split(r"[\s/()]+", str(name or "").strip())
    w = [x for x in w if x and x.lower() not in STOP_CELL]
    return w[0].lower() if w and len(w[0]) > 2 else ""


STOP_CELL = {"cell", "cells", "other", "unknown", "and", "the", "like", "state"}


def novelty_pieces(circuits: list[dict], disease_term: str, limit: int = 40, exclude=()) -> list[dict]:
    """The pieces of the circuits whose novelty can be searched, each with the literature query code will run.

    - circuit_disease / circuit_elsewhere: each circuit's core genes (effector and driver genes first, then the genes
      its edges name most), three together, with and without the disease: is the assembled circuit reported?
    - link_disease / link_elsewhere: each step of an edge's signalling chain (ligand -> receptor, receptor -> response
      gene) with the disease, and without it but with the receiving cell type: is the link known here, or elsewhere?
    - gene_disease: each gene on the edges with the disease: is the gene itself known in this disease?
    Ordered whole circuits first, then links, then genes; ties by how much circuit support carries the piece."""
    dz = str(disease_term or "").strip()
    by: dict[tuple, dict] = {}

    def add(kind, genes, rank, weight, cells=(), edge=""):
        genes = list(dict.fromkeys(genes))
        key = (kind, tuple(sorted(genes)))
        p = by.setdefault(key, {"kind": kind, "genes": genes, "cells": [], "circuits": [], "edges": [], "weight": 0.0})
        if rank not in p["circuits"]:
            p["circuits"].append(rank)
            p["weight"] += weight
        for c in cells:
            if c and c not in p["cells"]:
                p["cells"].append(c)
        if edge and edge not in p["edges"]:
            p["edges"].append(edge)

    for c in circuits:
        rank = int(c.get("rank") or 0)
        n, k = support_n(c)
        w = n / max(1, k)
        counts: dict[str, int] = {}
        for e in c.get("edges") or []:
            if not isinstance(e, dict):
                continue
            src, tgt = str(e.get("source") or ""), str(e.get("target") or "")
            label = f"{src} → {tgt}"
            for chain in re.split(r"[;\n]", str(e.get("via") or "")):
                parts = [_target_genes(x, exclude) for x in ARROW.split(chain) if x.strip()]
                heads = [p[0] for p in parts if p]
                for g in {g for p in parts for g in p}:
                    counts[g] = counts.get(g, 0) + 1
                    add("gene_disease", [g], rank, w, edge=label)
                for a, b in itertools.pairwise(heads):
                    if a != b:
                        add("link_disease", [a, b], rank, w, cells=[_cell_word(src), _cell_word(tgt)], edge=label)
                        add("link_elsewhere", [a, b], rank, w, cells=[_cell_word(tgt)], edge=label)
        core = [g for g in _target_genes(" ".join(str(x) for x in ((c.get("effector") or {}).get("genes") or [])), exclude)]
        core += _target_genes(str((c.get("driver") or {}).get("what") or ""), exclude)[:2]
        core += [g for g, _n in sorted(counts.items(), key=lambda x: -x[1])]
        core = [g for g in dict.fromkeys(core) if g in counts or g in core[:4]][:3]
        if len(core) >= 2:
            add("circuit_disease", core, rank, w + 10)
            add("circuit_elsewhere", core, rank, w + 9)
    order = {"circuit_disease": 0, "circuit_elsewhere": 1, "link_disease": 2, "link_elsewhere": 3, "gene_disease": 4}
    out = sorted(by.values(), key=lambda p: (order[p["kind"]], -p["weight"], p["genes"]))
    for p in out:  # links and genes before whole circuits would starve the circuits; keep every circuit piece
        words = list(p["genes"])
        if p["kind"].endswith("_disease") and dz:
            words.append(dz)
        elif p["kind"] == "link_elsewhere" and p["cells"]:
            words.append(p["cells"][0])
        p["query"] = " ".join(words)
        p["weight"] = round(p["weight"], 3)
    circ = [p for p in out if p["kind"].startswith("circuit")]
    rest = [p for p in out if not p["kind"].startswith("circuit")]
    # interleave links and genes so a small limit still reaches some of each
    links = [p for p in rest if p["kind"] != "gene_disease"]
    genes = [p for p in rest if p["kind"] == "gene_disease"]
    mixed: list[dict] = []
    while links or genes:
        mixed += links[:2]
        links = links[2:]
        mixed += genes[:1]
        genes = genes[1:]
    picked = (circ + mixed)[:max(limit, len(circ))]
    for i, p in enumerate(picked, 1):
        p["id"] = f"N{i:02d}"
    return picked


def _names(text: str, word: str) -> bool:
    w = str(word or "").strip()
    if not w:
        return False
    if w.isupper() or any(ch.isdigit() for ch in w):  # a gene symbol: a whole word, case as written
        return re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w])", text) is not None
    return w.lower() in text.lower()


def sweep_status(piece: dict, result, disease_terms: list[str]) -> dict:
    """What code reads from the piece's own search: how many abstracts match, and how many of the papers shown name
    every gene (and, for a disease piece, the disease) in their title or quoted sentences."""
    data = (getattr(result, "data", None) or {}) if result is not None else {}
    ok = bool(result is not None and getattr(result, "ok", False))
    papers = data.get("papers") or []
    need_dz = piece["kind"].endswith("_disease")
    naming = []
    for p in papers:
        text = f"{p.get('title', '')} {' '.join(p.get('quotes') or [])}"
        if all(_names(text, g) for g in piece["genes"]) and (not need_dz or any(_names(text, d) for d in disease_terms)):
            naming.append(str(p.get("pmid")))
    hits = int(data.get("hits") or 0)
    status = ("search failed" if not ok else "none" if hits == 0 else "reported" if naming else "co-mentioned")
    return {"hits": hits, "shown": len(papers), "naming": naming, "code_status": status}


def novelty_matrix_text(pieces: list[dict]) -> str:
    lines = []
    for p in pieces:
        s = p.get("sweep") or {}
        lines.append(f"- {p['id']} {p['kind']} | {' + '.join(p['genes'])}"
                     + (f" | cells: {', '.join(c for c in p['cells'] if c)}" if any(p["cells"]) else "")
                     + f" | circuits {', '.join(map(str, p['circuits']))} | query '{p['query']}' ({p.get('rid', '-')}): "
                     + f"{s.get('hits', '?')} abstracts; {len(s.get('naming') or [])} of {s.get('shown', 0)} shown name "
                     + f"all of it [{s.get('code_status', '?')}]"
                     + (f" | edges: {'; '.join(p['edges'][:3])}" if p.get("edges") else ""))
    return "\n".join(lines) or "(no pieces)"


def _cite(x: dict, results: dict, since: int = 0) -> tuple[dict | None, str]:
    """A prior-work citation is kept only if its quote is verbatim in a literature result that ran, and that result
    returned its PMID; with since (a year), the paper must be published that year or later, whichever search found it."""
    r = results.get(str(x.get("id") or ""))
    q = str(x.get("quote") or "").strip().strip('"')
    pmid = re.sub(r"\D", "", str(x.get("pmid") or ""))
    papers = ((getattr(r, "data", None) or {}).get("papers") or []) if r is not None else []
    pm = {str(p.get("pmid")): p for p in papers}
    why = ("no such literature result" if r is None or r.tool != "literature_search" or not r.ok
           else "quote not in that result" if not q or _norm(q) not in _norm(r.summary)
           else "PMID not in that result" if pmid not in pm
           else f"published before {since}" if since and str(pm[pmid].get("year") or "0")[:4].isdigit()
           and int(str(pm[pmid].get("year"))[:4]) < since else "")
    if why:
        return None, why
    p = pm[pmid]
    return {"pmid": pmid, "quote": q, "id": r.id, "year": str(p.get("year") or ""), "title": str(p.get("title") or ""),
            "context": str(x.get("context") or x.get("why") or "")}, ""


def check_novelty(ans: dict, pieces: list[dict], results: dict, experiment_ids: set[str], known_ids: set[str],
                  ranks: set[int], disease_terms: list[str], since: int = 0) -> tuple[dict, list[str], list[dict]]:
    """Code checks on the senior author's novelty answer. Returns (checked answer, objections, dropped items).

    - every prior-work citation: verbatim quote and PMID from a literature search that ran (else dropped);
    - known_in_disease needs a kept citation whose paper names the disease (else it becomes known_elsewhere, or
      partly_known without any citation);
    - not_found needs a search that ran for the piece (its own sweep counts); when the sweep's shown papers name every
      gene of the piece (and the disease), the verdict is contested, not accepted;
    - pieces the answer skips keep the code's reading of the sweep, marked as such;
    - claims cite existing pieces, experiments and evidence ids only; unknown ones are removed and noted."""
    by_id = {p["id"]: p for p in pieces}
    objections: list[str] = []
    dropped: list[dict] = []

    def cites(items, where, recent=False):
        kept = []
        for x in items or []:
            if not isinstance(x, dict):
                continue
            c, why = _cite(x, results, since if recent else 0)
            if c is None:
                dropped.append({"where": where, "why": why, "pmid": str(x.get("pmid") or ""), "quote": str(x.get("quote") or "")[:200]})
            else:
                kept.append(c)
        return kept

    assessed: dict[str, dict] = {}
    for x in ans.get("pieces") or []:
        if not isinstance(x, dict) or str(x.get("id")) not in by_id:
            if isinstance(x, dict):
                dropped.append({"where": "pieces", "why": "no such piece", "pmid": "", "quote": str(x.get("id"))})
            continue
        p = by_id[str(x["id"])]
        status = str(x.get("status") or "")
        if status not in NOVELTY_STATUS:
            status = "partly_known"
        prior = cites(x.get("prior"), p["id"])
        note = str(x.get("note") or "")
        searches = [str(s) for s in x.get("searches") or [] if str(s) in results]
        if p.get("rid"):
            searches = list(dict.fromkeys([p["rid"], *searches]))
        flag = ""
        if status == "known_in_disease":
            in_dz = [c for c in prior if any(_names(f"{c['title']} {c['quote']}", d) for d in disease_terms)]
            if not in_dz:
                status = "known_elsewhere" if prior else "partly_known"
                flag = "no kept citation names the disease"
        elif status == "not_found":
            ran = [s for s in searches if results[s].tool == "literature_search" and results[s].ok]
            sw = p.get("sweep") or {}
            if not ran:
                status, flag = "partly_known", "no search that ran backs 'not found'"
            elif sw.get("code_status") == "reported":
                status = "contested"
                flag = (f"the sweep's papers name all of it: PMID {', '.join(sw['naming'][:4])}")
                objections.append(f"{p['id']} ({' + '.join(p['genes'])}) is called not found, but {flag}.")
        elif status in ("known_elsewhere", "partly_known") and not prior and not searches:
            flag = "no citation and no search"
        assessed[p["id"]] = {**{k: p[k] for k in ("id", "kind", "genes", "circuits", "query")},
                             "sweep": p.get("sweep") or {}, "status": status, "prior": prior, "searches": searches,
                             "note": note, "flag": flag, "by": "senior author"}
    for p in pieces:  # pieces the answer skipped keep the code's reading
        if p["id"] not in assessed:
            sw = p.get("sweep") or {}
            code = {"reported": "known_in_disease" if p["kind"].endswith("_disease") else "known_elsewhere",
                    "co-mentioned": "partly_known", "none": "not_found"}.get(sw.get("code_status"), "partly_known")
            assessed[p["id"]] = {**{k: p[k] for k in ("id", "kind", "genes", "circuits", "query")}, "sweep": sw,
                                 "status": code, "prior": [], "searches": [p["rid"]] if p.get("rid") else [],
                                 "note": "", "flag": "", "by": "code (sweep only)"}

    circs = []
    for x in ans.get("circuits") or []:
        if not isinstance(x, dict):
            continue
        try:
            rank = int(x.get("rank"))
        except (TypeError, ValueError):
            continue
        if rank not in ranks:
            dropped.append({"where": "circuits", "why": "no such circuit", "pmid": "", "quote": str(rank)})
            continue
        v = str(x.get("verdict") or "")
        circs.append({"rank": rank, "verdict": v if v in CIRCUIT_VERDICTS else "incremental",
                      "closest_prior": cites(x.get("closest_prior"), f"circuit {rank}"),
                      "new_in_whole": str(x.get("new_in_whole") or ""),
                      "pieces": [s for s in map(str, x.get("pieces") or []) if s in by_id]})
    for c in circs:  # a circuit called new whose own circuit-level piece the sweep found reported is contested
        own = [p for p in pieces if p["kind"] == "circuit_disease" and c["rank"] in p["circuits"]]
        if c["verdict"] == "new" and any((p.get("sweep") or {}).get("code_status") == "reported" for p in own):
            objections.append(f"Circuit {c['rank']} is called new, but its core genes with the disease are named "
                              f"together in papers the sweep found.")
    claims = []
    for i, x in enumerate(ans.get("claims") or [], 1):
        if not isinstance(x, dict) or not str(x.get("claim") or "").strip():
            continue
        nv = str(x.get("novelty") or "")
        exps = [str(e) for e in x.get("experiments") or []]
        ev = [str(e) for e in x.get("evidence_ids") or []]
        bad_e = [e for e in exps if e not in experiment_ids]
        bad_ev = [e for e in ev if e not in known_ids]
        ps = [s for s in map(str, x.get("pieces") or []) if s in by_id]
        if bad_e:
            objections.append(f"Claim {i} names experiments that do not exist: {', '.join(bad_e)}.")
        if bad_ev:
            objections.append(f"Claim {i} cites evidence ids that do not exist: {', '.join(bad_ev[:6])}.")
        if not ps:
            objections.append(f"Claim {i} rests on no assessed piece.")
        if nv in ("new", "new_combination") and any(assessed[s]["status"] == "known_in_disease" for s in ps):
            objections.append(f"Claim {i} is called {nv}, but its pieces "
                              f"{', '.join(s for s in ps if assessed[s]['status'] == 'known_in_disease')} are known in "
                              f"this disease.")
        claims.append({"rank": i, "claim": str(x["claim"]), "novelty": nv if nv in CLAIM_NOVELTY else "new_combination",
                       "pieces": ps, "evidence": str(x.get("evidence") or ""), "evidence_ids": [e for e in ev if e in known_ids],
                       "reviewers_will_ask": [str(q) for q in x.get("reviewers_will_ask") or []][:5],
                       "experiments": [e for e in exps if e in experiment_ids], "risk": str(x.get("risk") or "")})
    recent = cites(ans.get("recent"), "recent", recent=True)
    pub = ans.get("publishability") if isinstance(ans.get("publishability"), dict) else {}
    verdict = str(pub.get("verdict") or "")
    package = [str(e) for e in pub.get("minimal_package") or []]
    out = {"pieces": [assessed[p["id"]] for p in pieces], "circuits": circs, "claims": claims, "recent": recent,
           "publishability": {"verdict": verdict if verdict in PUB_VERDICTS else "not_yet",
                              "story": str(pub.get("story") or ""), "why": str(pub.get("why") or ""),
                              "venue": str(pub.get("venue") or ""),
                              "minimal_package": [e for e in package if e in experiment_ids],
                              "gaps": [str(g) for g in pub.get("gaps") or []][:8]}}
    if [e for e in package if e not in experiment_ids]:
        objections.append("The minimal package names experiments that do not exist: "
                          + ", ".join(e for e in package if e not in experiment_ids) + ".")
    if not claims:
        objections.append("No publishable claim was stated.")
    return out, objections, dropped


# ---- stage 7a: dry-lab completion --------------------------------------------------------------------------------
# a sentence that says an analysis of this dataset was named but not done
UNRUN = re.compile(r"\b(?:unrun|not (?:yet )?(?:been )?(?:run|tested|shown|checked|done)|untested|decisive (?:unrun )?test"
                   r"|has not been (?:shown|tested|run)|remains? (?:open|untested)|not excluded|would decide|"
                   r"could be tested here|testable (?:here|in (?:this|these) data))\b", re.IGNORECASE)


def _sentences_of(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-Z(])", str(text or "")) if s.strip()]


# Q7. Where one sentence may end and the next begin: after ".", "!" or "?", before a capital, a bracket, a quote or a
# list number ("2. The beta loop").
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"\[]|\d{1,2}[.)]\s)")
# A piece that ends like this is not a finished sentence: an abbreviation ("Dr.", "Fig.", "et al."), a single
# letter (an initial "J.", and so also "group B.") or a list number (a piece that is only "2.", or "...: 1."; a
# number inside a sentence, "Table 2." or "3 of 5.", does end it).
_NOT_AN_END = re.compile(r"(?:(?:^|[\s(\[\"'/-])(?:[A-Za-z]|Dr|Prof|Mr|Mrs|Ms|St|Figs?|Suppl?|Refs?|Eqs?|Nos?|Tab|"
                         r"Ext|vs|cf|ca|approx|spp?|e\.g|i\.e|et al)|(?:^|[:;(\[]\s?)\d{1,2})\.$")


def as_text(x) -> str:
    """Q7. A text as the model meant it. A model sometimes writes a text as a list of its sentences
    ("why_first": ["...", "..."]): that reads as the sentences joined in order, never as a printed list. A number
    among them is read as written; an item that is no text (a record, a list, true or false) is not shown."""
    if isinstance(x, list | tuple):
        return " ".join(str(i).strip() for i in x
                        if isinstance(i, str | int | float) and not isinstance(i, bool) and str(i).strip())
    return str(x or "")


def sentences(text) -> list[str]:
    """Q7. A text as whole sentences. A piece that ends in an abbreviation, an initial or a list number stays with
    what follows it: two sentences kept as one is the safe mistake, nothing is ever cut inside one."""
    out: list[str] = []
    for piece in _SENTENCE_BREAK.split(" ".join(as_text(text).split())):
        if out and _NOT_AN_END.search(out[-1]):
            out[-1] += " " + piece
        elif piece:
            out.append(piece)
    return out


def whole(text, limit: int) -> str:
    """Q7. Text within a length limit, never cut inside a sentence: whole sentences while they fit, and always the
    first, so the text kept can be longer than the limit by that one sentence. One sentence longer than twice the
    limit is cut at a word and ends in an ellipsis."""
    t = " ".join(as_text(text).split())
    if len(t) <= limit:
        return t
    parts = sentences(t)
    out = parts[0]
    for s in parts[1:]:
        if len(out) + 1 + len(s) > limit:
            break
        out += " " + s
    if len(out) > 2 * limit:
        out = out[: 2 * limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return out


def fit(text, limit: int) -> tuple[str, int, bool]:
    """Q7. A text within its limit, and what the limit cost: (the text kept, how many sentences were left out,
    whether the one sentence kept was cut at a word)."""
    full = " ".join(as_text(text).split())
    kept = whole(full, limit)
    return kept, len(sentences(full)) - len(sentences(kept)), kept.endswith("…") and not full.startswith(kept)


def fit_said(text, limit: int, what: str) -> str:
    """C5, Q7. A text for a prompt: as it was written when it fits; otherwise whole sentences within the limit, and
    after them how many sentences are not shown, so a reader of the prompt does not take the part for the whole."""
    full = as_text(text)
    if len(full) <= limit:
        return full
    kept, n, cut = fit(full, limit)
    more = (f"{n} more sentence{'' if n == 1 else 's'} of {what} {'is' if n == 1 else 'are'} not shown here "
            "for want of room")
    said = ([more] if n else []) + ([f"the last sentence shown of {what} is cut at a word"] if cut else [])
    return kept + (f" [{'; '.join(said)}]" if said else "")


def fitter() -> tuple:
    """Q7. For the texts of one item: fit(label, text, limit) returns the text kept, and `lost` collects what each
    text lost ("5 of what argues against it"), for one objection."""
    lost: list[str] = []

    def keep(label: str, text, limit: int) -> str:
        kept, n, cut = fit(text, limit)
        lost.extend(([f"{n} of {label}"] if n else []) + ([f"{label} cut at a word"] if cut else []))
        return kept
    return keep, lost


def unrun_candidates(circuits: list[dict], ms: list[dict], questions: list[Question], gate_reviews: dict[str, list],
                     cards: list[dict], limit: int = 120) -> list[dict]:
    """Every place the run named an analysis it did not do, as candidates C01, ... for the triage. Sources, in order:
    missing links (M ids), questions whose decisive observation this dataset can make but which were not settled,
    sentences in the circuits and step cards that say a test is unrun or untested, and the PI's demands at every gate.
    Code does not judge which are analyses of this dataset; the triage does, and code checks it accounts for each."""
    out: list[dict] = []
    seen: set[str] = set()

    def add(source, text, circuits_=(), m=""):
        t = " ".join(str(text or "").split())
        key = re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()[:160]
        if len(t) < 12 or key in seen:
            return
        seen.add(key)
        out.append({"source": source, "text": t[:600], "circuits": sorted({int(c) for c in circuits_ if c}), "m": m})

    for m in ms:
        add(f"missing link {m['id']}", m.get("text", ""), m.get("circuits") or [], m["id"])
    for q in questions:
        if q.observable_here == "yes" and q.decisive_observation and q.conclusion != "observed":
            add(f"question {q.id} (decisive observation, possible here)", q.decisive_observation)
    for c in circuits:
        rank = int(c.get("rank") or 0)
        texts = [c.get("summary"), c.get("root"), c.get("distinguishing")]
        texts += [e.get("note") for e in c.get("edges") or [] if isinstance(e, dict)]
        for t in texts:
            for s in _sentences_of(t):
                if UNRUN.search(s):
                    add(f"circuit {rank}", s, [rank])
    for cc in cards:
        rank = int(cc.get("rank") or 0)
        for k in cc.get("cards") or []:
            for s in _sentences_of(k.get("must_hold")):
                if UNRUN.search(s):
                    add(f"circuit {rank}, step card {k.get('step')}", s, [rank])
    for stage, revs in gate_reviews.items():
        for r in reversed(revs or []):  # the latest demands first: earlier ones were often met in later rounds
            for d in r.get("demands") if isinstance(r.get("demands"), list) else []:
                add(f"PI demand at {stage}", d.get("text") if isinstance(d, dict) else d)
    for i, x in enumerate(out[:limit], 1):
        x["id"] = f"C{i:02d}"
    return out[:limit]


def candidates_text(cands: list[dict]) -> str:
    return "\n".join(f"- {c['id']} [{c['source']}]" + (f" circuits {', '.join(map(str, c['circuits']))}" if c["circuits"]
                                                         else "") + f": {c['text']}" for c in cands) or "(none)"


def check_triage(ans: dict, cands: list[dict], known: set[str], mids: set[str], ranks: set[int]
                 ) -> tuple[dict, list[str]]:
    """Code checks on the triage. Every candidate must be accounted for: a test to run now, already answered (with
    result ids that exist), or not answerable in this dataset (with what is missing). A candidate from a question the
    investigator marked observable here cannot be waved off as not in the data without an objection. Candidates left
    out are listed, so the PI sees them."""
    by = {c["id"]: c for c in cands}
    objs: list[str] = []
    tests, answered, not_here = [], [], []
    covered: set[str] = set()
    for i, t in enumerate(ans.get("tests") or [], 1):
        if not isinstance(t, dict) or not str(t.get("text") or "").strip():
            continue
        cov = [c for c in map(str, t.get("covers") or []) if c in by]
        ms_ = sorted({str(m) for m in t.get("m_ids") or [] if str(m) in mids} | {by[c]["m"] for c in cov if by[c]["m"]})
        circs = sorted({int(r) for r in t.get("circuits") or [] if str(r).isdigit() and int(r) in ranks}
                       | {r for c in cov for r in by[c]["circuits"]})
        tests.append({"id": f"T{len(tests) + 1:02d}", "text": str(t["text"]).strip(), "kind": str(t.get("kind") or "relation"),
                      "cells": [str(x) for x in t.get("cells") or []], "how": str(t.get("how") or ""),
                      "covers": cov, "m_ids": ms_, "circuits": circs})
        covered |= set(cov)
    for x in ans.get("answered") or []:
        if not isinstance(x, dict) or str(x.get("id")) not in by:
            continue
        ids = [i for i in map(str, x.get("ids") or []) if i in known]
        if not ids:
            objs.append(f"{x.get('id')} is called already answered but cites no result that exists; it must be run.")
            continue
        answered.append({"id": str(x["id"]), "ids": ids, "finding": str(x.get("finding") or "")})
        covered.add(str(x["id"]))
    for x in ans.get("not_in_data") or []:
        if not isinstance(x, dict) or str(x.get("id")) not in by:
            continue
        why = str(x.get("why") or "").strip()
        if not why:
            objs.append(f"{x.get('id')} is called not answerable in this data without saying what is missing.")
            continue
        if by[str(x["id"])]["source"].startswith("question") and "possible here" in by[str(x["id"])]["source"]:
            objs.append(f"{x['id']} was marked observable in this dataset by the investigator, but the triage says it "
                        f"is not: {why[:160]}")
        not_here.append({"id": str(x["id"]), "why": why})
        covered.add(str(x["id"]))
    left = [c["id"] for c in cands if c["id"] not in covered]
    if left:
        objs.append(f"Candidates not accounted for (run, answered or not in the data): {', '.join(left)}.")
    return {"tests": tests, "answered": answered, "not_in_data": not_here, "unaccounted": left}, objs


def check_drylab_summary(items: list, tests: list[dict], questions: dict, results: dict, ranks: set[int],
                         lab: str = "") -> tuple[list[dict], list[str]]:
    """The read-out of the tests that ran, in the experiment stage's answered-in-data shape. A finding keeps only the
    sentences whose numbers appear in the results its question ran; a verdict on a circuit needs a known rank; "against"
    needs a positive control (an R id among the question's results), else it reads "neutral"."""
    by = {t["id"]: t for t in tests}
    out, objs = [], []
    for x in items or []:
        if not isinstance(x, dict) or str(x.get("test")) not in by:
            continue
        t = by[str(x["test"])]
        q = questions.get(t.get("question_id") or "")
        rids = [i for i in (q.result_ids if q is not None else []) if i in results and results[i].ok]
        src = " ".join(results[i].summary for i in rids) + " " + (q.answer if q is not None else "")
        kept, dropped = [], []
        for s in _sentences_of(x.get("finding")):
            bad = [n for n in _numbers(s) if n not in src]
            (dropped if bad else kept).append(s)
        if dropped:
            objs.append(f"{t['id']}: {len(dropped)} sentence(s) dropped from the finding, numbers not in its results.")
        control, why = valid_control(x.get("control"), rids, lab)
        bears = []
        for b in x.get("bears_on") or []:
            try:
                r = int(b.get("circuit"))
            except (TypeError, ValueError, AttributeError):
                continue
            o = str(b.get("outcome") or "").strip().lower()
            uncontrolled = o == "against" and not control
            if r in ranks and uncontrolled:  # no positive control: the test could not decide
                objs.append(f"{t['id']}: 'against' circuit {r}, but {why}; read as neutral (agents.EVIDENCE_POLICY).")
                o = "neutral"
            if r in ranks and o in ("supports", "against", "neutral"):
                bears.append({"circuit": r, "outcome": o, "why": str(b.get("why") or "")})
                if uncontrolled:
                    bears[-1]["uncontrolled"] = True  # display as neutral, but it cannot decide a comparison
        verdict = str(x.get("verdict") or "").strip().lower()
        strength = str(x.get("strength") or "").strip().lower()
        weak = str(x.get("weak_because") or "").strip().lower().replace(" ", "_")
        out.append({"test": t["id"], "question": t["text"], "question_id": t.get("question_id", ""), "ids": rids,
                    "finding": " ".join(kept), "tests": t["m_ids"], "bears_on": bears,
                    "verdict": verdict if verdict in ("settled", "partly settled", "not settled") else "not settled",
                    # a test counts as direct only when the analyst says so, has results and names no weakness
                    "strength": "direct" if strength == "direct" and rids and weak in ("", "none") else "weak",
                    "weak_because": weak if weak in WEAK_TESTS else ("" if strength == "direct" else "indirect"),
                    "control": control, "source": "dry-lab completion"})
    missing = [t["id"] for t in tests if t["id"] not in {o["test"] for o in out}]
    if missing:
        objs.append(f"No read-out for tests {', '.join(missing)}.")
    return out, objs


def settled_links(drylab: dict) -> dict[str, str]:
    """M ids the dry-lab stage settled or partly settled in this dataset -> the test that did."""
    out: dict[str, str] = {}
    for a in drylab.get("readout") or []:
        if a.get("verdict") in ("settled", "partly settled"):
            for m in a.get("tests") or []:
                out.setdefault(m, a["test"])
    return out


def strip_settled(exps: list[dict], settled: dict[str, str]) -> tuple[list[dict], list[Objection]]:
    """Mark the links of each wet experiment that this dataset already answered (`in_data`: the dry-lab tests). An
    answer in transcripts or correlations never settles causation, so no experiment loses a link for it; one that
    does not say what the bench adds (`beyond_data`) is noted, and kept."""
    out, objs = [], []
    for e in exps:
        hit = [m for m in e.get("tests") or [] if m in settled]
        if hit:
            e = {**e, "in_data": sorted({settled[m] for m in hit})}
            if not str(e.get("beyond_data") or "").strip():
                objs.append(Objection(target="experiment", kind="unsupported_step", source="verifier",
                                      text=f"Experiment {str(e.get('title') or '')[:60]!r} tests {', '.join(hit)}, "
                                           f"which this dataset already addressed ({', '.join(e['in_data'])}); it "
                                           f"does not say what the bench adds (beyond_data). It is kept."))
        out.append(e)
    return out, objs


EDGE_STATUSES = ("observed", "likely", "analogy", "speculative")
_RANK = {"refuted": -1, "speculative": 0, "analogy": 1, "likely": 2, "observed": 3, "bench": 4}  # bench: shown at the bench


def check_regrade(ans: dict, circuits: list[dict], readout: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    """Apply the analyst's regrade of the circuits after the dry-lab tests, under code's rules:
    - only edges of known circuits change, and only their status and note (no edge or title is added or removed);
    - every change cites tests that bear on that circuit;
    - 'observed' needs a cited test that settled the step (settled or partly settled), supports this circuit and
      has results; otherwise the edge becomes 'likely' at most;
    - a test that went against the circuit cannot raise an edge;
    - no edge is lowered: every dry-lab test is a test in this data, and with one or two disease samples only bench
      results or the literature lower an edge; a test against it is noted, and the edge stays;
    - an edge raised on weak tests only carries what they were (e.g. correlational) in its note and record ("basis");
    - a test against it with a positive control is recorded ("against_controlled") and noted: it counts against the
      circuit's rank, not the edge's grade;
    - a rewritten summary keeps only sentences whose numbers are in the old summary or the cited tests' findings;
    - a new order of the circuits stands only where the tests justify every swap (regrade_order); the circuits are
      then renumbered, each keeping rank_before_drylab, and edge changes keep the number they were made under.
    Returns (regraded circuits, the list of changes, objections)."""
    import copy
    tests = {a["test"]: a for a in readout}
    out = copy.deepcopy(circuits)
    by_rank = {int(c.get("rank") or 0): c for c in out}
    changes, objs = [], []
    for x in ans.get("circuits") or []:
        if not isinstance(x, dict):
            continue
        try:
            rank = int(x.get("rank"))
        except (TypeError, ValueError):
            continue
        c = by_rank.get(rank)
        if c is None:
            objs.append(f"No circuit {rank}; its changes were dropped.")
            continue
        edges = [e for e in c.get("edges") or [] if isinstance(e, dict)]
        for ch in x.get("edges") or []:
            if not isinstance(ch, dict):
                continue
            try:
                i = int(ch.get("index"))
            except (TypeError, ValueError):
                continue
            if not 1 <= i <= len(edges):
                objs.append(f"Circuit {rank} has no edge {i}.")
                continue
            e = edges[i - 1]
            cited = [tests[t] for t in map(str, ch.get("tests") or []) if t in tests
                     and any(b["circuit"] == rank for b in tests[t]["bears_on"])]
            if not cited:
                objs.append(f"Circuit {rank} edge {i}: the change cites no test that bears on this circuit; dropped.")
                continue
            old = str(e.get("status") or "speculative")
            new = str(ch.get("status") or old).strip().lower()
            new = new if new in EDGE_STATUSES else old
            outcomes = {b["outcome"] for t in cited for b in t["bears_on"] if b["circuit"] == rank}
            if new == "observed" and not any(t["verdict"] in ("settled", "partly settled") and t["ids"] and any(
                    b["circuit"] == rank and b["outcome"] == "supports" for b in t["bears_on"]) for t in cited):
                new = "likely" if _RANK.get(old, 0) <= _RANK["likely"] else old
                objs.append(f"Circuit {rank} edge {i}: 'observed' needs a test that settled it in its favour; "
                            f"kept at {new}.")
            if "against" in outcomes and "supports" not in outcomes and _RANK.get(new, 0) > _RANK.get(old, 0):
                new = old
                objs.append(f"Circuit {rank} edge {i}: a test against the circuit cannot raise the edge; kept at {old}.")
            if _RANK.get(new, 0) < _RANK.get(old, 0):
                objs.append(f"Circuit {rank} edge {i}: a test in this data does not lower an edge (only bench results "
                            f"or the literature do); kept at {old}.")
                new = old
            against = [t for t in cited if t.get("control") and any(b["circuit"] == rank and b["outcome"] == "against"
                                                                     for b in t["bears_on"])]
            basis = ""
            if _RANK.get(new, 0) > _RANK.get(old, 0):
                sup = [t for t in cited if any(b["circuit"] == rank and b["outcome"] == "supports" for b in t["bears_on"])]
                if sup and all(t.get("strength") != "direct" for t in sup):
                    basis = "/".join(sorted({t.get("weak_because") or "indirect" for t in sup}))
            note = str(ch.get("note") or "").strip()
            if basis and note:
                note = f"{note} (raised on {basis.replace('_', ' ')} evidence only)"
            if against and note:
                note = (f"{note} (a controlled test argues against it: {', '.join(t['test'] for t in against)}; it counts "
                        f"against the circuit, not the edge's grade)")
            ids = sorted({r for t in cited for r in t["ids"]})
            rec = {"circuit": rank, "edge": i, "from": old, "to": new, "tests": [t["test"] for t in cited],
                   "outcome": sorted(outcomes), "note": note, "ids": ids, "basis": basis,
                   "against_controlled": [t["test"] for t in against],
                   "step": f"{e.get('source', '')} → {e.get('target', '')} ({e.get('via', '')})"}
            e["drylab"] = rec
            if note:
                e["note_before_drylab"] = e.get("note", "")
                e["note"] = f"Dry-lab {', '.join(rec['tests'])}: {note}" + (f" [{', '.join(ids[:6])}]" if ids else "")
            e["status"] = new
            changes.append(rec)
        summ = str(x.get("summary") or "").strip()
        if summ:
            src = str(c.get("summary") or "") + " " + " ".join(t["finding"] for t in readout)
            kept, bad = [], 0
            for s in _sentences_of(summ):
                if [n for n in _numbers(s) if n not in src]:
                    bad += 1
                else:
                    kept.append(s)
            if bad:
                objs.append(f"Circuit {rank}: {bad} sentence(s) of the new summary dropped, numbers not in the tests.")
            if kept:
                c["summary_before_drylab"] = c.get("summary", "")
                c["summary"] = " ".join(kept)
                changes.append({"circuit": rank, "edge": 0, "from": "", "to": "", "tests": [],
                                "outcome": [], "note": "summary rewritten after the dry-lab tests", "ids": [], "step": ""})
        c["regraded_by"] = "dry-lab completion"
    mapping, moves, oobjs = regrade_order(ans.get("order"), out, readout)
    objs += oobjs
    if mapping:
        for c in out:
            c["rank_before_drylab"] = int(c.get("rank") or 0)
            c["rank"] = mapping[c["rank_before_drylab"]]
        out.sort(key=lambda c: int(c.get("rank") or 0))
        for ch in changes:
            ch["rank_now"] = mapping.get(ch["circuit"], ch["circuit"])
        changes += moves
    return out, changes, objs


def _ranked_outcomes(test: dict) -> dict[int, int]:
    """Score only explicit, consistent readings of this test. Absence is not a neutral result."""
    scores = {"supports": 1, "neutral": 0}
    if test.get("control"):
        scores["against"] = -1
    calls: dict[int, set[int | None]] = {}
    for b in test.get("bears_on") or []:
        rank = b.get("circuit")
        if isinstance(rank, int):
            score = None if b.get("uncontrolled") else scores.get(b.get("outcome"))
            calls.setdefault(rank, set()).add(score)
    ranked = {}
    for rank, values in calls.items():
        if len(values) == 1 and None not in values:
            ranked[rank] = next(iter(values))
    return ranked


def regrade_order(order, circuits: list[dict], readout: list[dict]) -> tuple[dict[int, int], list[dict], list[str]]:
    """The analyst's new order of the circuits (old ranks, best first), accepted only where the tests justify every
    swap: the same test must have assessed both circuits and favored the one that moves up.
    A negative needs a positive control. This is how a controlled negative, or a test that splits two
    circuits, changes the ranking that the experiments, treatments, novelty and the answer read. Returns ({old rank:
    new rank} or {} when the order stands, the moves as change records, objections)."""
    ranks = [int(c.get("rank") or 0) for c in circuits]
    try:
        order = [int(x) for x in order or []]
    except (TypeError, ValueError):
        return {}, [], ["The new order of the circuits is not a list of ranks; the order stands."]
    if not order or order == sorted(ranks):
        return {}, [], []
    if sorted(order) != sorted(ranks):
        return {}, [], [f"The new order {order} does not list every circuit once; the order stands."]
    pos = {r: i for i, r in enumerate(order)}
    why: dict[int, set[str]] = {}
    comparisons = [(t["test"], _ranked_outcomes(t)) for t in readout]
    for a in ranks:
        for b in ranks:
            if not (a > b and pos[a] < pos[b]):  # a was below b and now sits above it
                continue
            ok = [name for name, scores in comparisons if a in scores and b in scores and scores[a] > scores[b]]
            if not ok:
                return {}, [], [(f"Circuit {a} cannot move above circuit {b}: no test supports {a} and not {b}, and no "
                                 f"controlled test went against {b} and not {a}; the order stands.")]
            why.setdefault(a, set()).update(ok)
            why.setdefault(b, set()).update(ok)
    mapping = {r: pos[r] + 1 for r in ranks}
    moves = [{"circuit": r, "edge": 0, "from": "", "to": "", "rank_from": r, "rank_to": mapping[r],
              "tests": sorted(why.get(r, set())), "outcome": [], "ids": [], "step": "",
              "note": f"ranked {mapping[r]} (was {r}) after the dry-lab tests"} for r in ranks if mapping[r] != r]
    return mapping, moves, []


def renumber_readout(readout: list[dict], circuits: list[dict]) -> list[dict]:
    """The read-out's circuit numbers as the regraded circuits now rank them (each keeps the number it was judged
    under), so the stages after the dry lab read one numbering."""
    m = {int(c["rank_before_drylab"]): int(c["rank"]) for c in circuits or [] if c.get("rank_before_drylab")}
    if not m:
        return readout
    return [{**a, "bears_on": [{**b, "circuit": m.get(b["circuit"], b["circuit"]), "circuit_before_drylab": b["circuit"]}
                               for b in a.get("bears_on") or []]} for a in readout]


def apply_regrade(ctx: dict) -> dict:
    """Downstream stages, the report and the site read the circuits as the dry-lab stage left them."""
    dl = ctx.get("drylab") or {}
    if dl.get("circuits") and isinstance(ctx.get("circuits"), dict) and not ctx["circuits"].get("regraded_by"):
        ctx["circuits"] = {**ctx["circuits"], "circuits_before_drylab": ctx["circuits"].get("circuits"),
                           "circuits": dl["circuits"], "regraded_by": "dry-lab completion"}
    return ctx


# ---- Ruled out, and why (stage 7b) -------------------------------------------------------------------------------
NEGATIVE_VERDICTS = ("ruled_out", "weakened", "not_shown", "reinstated")
# how strong a test in this data is (agents.NEGATIVE_EVIDENCE): "direct" or why it is weak. Either way it is a test in
# this data, and with one or two disease samples no test in this data lowers a link or rules one out.
WEAK_TESTS = ("correlational", "underpowered", "over_controlled", "specificity_only", "absent_transcript", "indirect")
IN_DATA_TESTS = ("direct",) + WEAK_TESTS
# what can change a link's standing: the researcher's bench results, or a paper the run retrieved
STANDING_BASES = ("bench", "literature")
STANDINGS = ("candidate", "set_aside")
_RID = re.compile(r"\b[RF]\d{3,}\b")


def negatives(ctx: dict, cap: int = 24) -> list[dict]:
    """Every explanation the run argued against, with where it did so and on what: starting hypotheses the findings
    rejected, cell roles judged rejected or weakened, ledger links the circuits set aside or contradicted, the ranked
    alternatives to the model, dry-lab tests that went against a circuit, and candidate inducers judged rejected. One item per
    claim (first source wins), most direct first, at most cap. Each: id (N01...), kind, claim, recorded (the verdict
    as the run left it), source, reason, ids (the results and findings the rejection rests on), cell."""
    items: list[dict] = []
    seen: set[str] = set()

    def add(kind, claim, recorded, source, reason="", ids=(), cell=""):
        claim = re.sub(r"\s+", " ", str(claim or "")).strip()
        key = re.sub(r"[^a-z0-9]+", " ", (claim.split(" as the signal behind:")[0] if kind == "inducer" else claim)
                     .lower()).strip()[:120]
        if not key or key in seen:
            return
        seen.add(key)
        items.append({"kind": kind, "claim": claim[:400], "recorded": recorded, "source": source,
                      "reason": re.sub(r"\s+", " ", str(reason or "")).strip()[:700],
                      "ids": list(dict.fromkeys(i for i in ids if i))[:8], "cell": cell})

    hyps = {h.get("id"): h for h in ((ctx.get("candidates") or {}).get("hypotheses") or ctx.get("generate") or [])
            if isinstance(h, dict)}
    for v in ctx.get("verify_r0") or []:
        ver = (v or {}).get("verification") or {}
        h = hyps.get(v.get("hypothesis_id")) or {}
        if ver.get("status") == "rejected" and h and not h.get("non_mechanistic"):
            bad = [i for s in ver.get("steps") or [] for i in s.get("contradicting_finding_ids") or []]
            add("hypothesis", h.get("title"), "rejected against the findings", f"starting hypothesis {h.get('id')}",
                h.get("summary"), bad)

    qs = [Question.model_validate(q) for q in ((ctx.get("chase") or {}).get("questions")
                                               or (ctx.get("investigate") or {}).get("questions") or [])]
    qs += [Question.model_validate(q) for q in (ctx.get("drylab") or {}).get("questions") or []]
    for q in qs:
        for r in q.roles:
            if r.verdict in ("rejected", "weakened"):
                add("role", f"{r.cell} cells act as {r.role.replace('_', ' ')}" + (f" ({r.state})" if r.state else ""),
                    r.verdict, f"question {q.id}", r.reason, q.result_ids, r.cell)

    syn = ((ctx.get("revise") or {}).get("synthesis") or (ctx.get("synthesize") or {}).get("synthesis") or {})
    links = [x for x in syn.get("links") or [] if isinstance(x, dict)]
    acc: dict[str, dict] = {}
    for at in (ctx.get("circuits") or {}).get("attempts") or [{"accounting": (ctx.get("circuits") or {}).get("accounting")}]:
        for a in (at or {}).get("accounting") or []:
            if isinstance(a, dict) and a.get("verdict") in ("set_aside", "contradicted"):
                k = str(a.get("link"))
                if k not in acc or a["verdict"] == "contradicted":
                    acc[k] = a
    for k, a in sorted(acc.items(), key=lambda kv: (kv[1]["verdict"] != "contradicted", kv[0])):
        m = re.fullmatch(r"L(\d+)", k)
        lk = links[int(m.group(1)) - 1] if m and 0 < int(m.group(1)) <= len(links) else {}
        claim = (f"{lk.get('source')} → {lk.get('mediator')} → {lk.get('target')}" if lk
                 else str(a.get("reason") or "").split(":")[0])
        add("link", claim, a["verdict"].replace("_", " ") + " by the circuits", f"ledger link {k}", a.get("reason"),
            a.get("ids") or [], str(lk.get("target") or ""))

    for alt in syn.get("alternatives") or []:
        if isinstance(alt, dict) and alt.get("evidence_against"):
            against = "; ".join(str(x) for x in alt.get("evidence_against") or [])
            add("alternative", alt.get("title"), f"ranked {alt.get('rank')} below the model ({alt.get('confidence', '')})",
                "the evidence ledger", against, _RID.findall(against))

    for r in (ctx.get("drylab") or {}).get("readout") or []:
        for b in r.get("bears_on") or []:
            if b.get("outcome") == "against":
                add("test", r.get("question"), f"against circuit {b.get('circuit')} (dry lab)", f"dry-lab test {r.get('test')}",
                    f"{r.get('finding', '')} {b.get('why', '')}", r.get("ids") or [])
                break

    for q in qs:  # rejected inducers only: 'weakened' ones are many and soft; the question names what was induced
        for c in q.candidates:
            if c.verdict == "rejected":
                topic = re.sub(r"\s+", " ", q.text).strip()
                add("inducer", f"{c.ligand}" + (f" from {c.sender}" if c.sender else "")
                    + (f" (via {c.receptor})" if c.receptor else "")
                    + f" as the signal behind: {topic[:140]}{'…' if len(topic) > 140 else ''}",
                    "rejected", f"question {q.id}", c.reason, q.result_ids, q.cells[0] if q.cells else "")

    for i, it in enumerate(items[:cap], 1):
        it["id"] = f"N{i:02d}"
    return items[:cap]


def check_ruled_out(entries: list, items: list[dict], questions: dict, results: dict, lab: str = ""
                    ) -> tuple[list[dict], list[str]]:
    """The read-out of the stress tests. Each entry keeps only sentences whose numbers appear in the results its thread
    ran (or the rejection's own results); a test row needs a result id that exists. A test in this data never rules a
    link out, however direct: "ruled out" needs a basis outside this data, the researcher's bench results (lab given)
    or a retrieved paper (a test row citing a literature result), and the passage it quotes must be found there
    (standing_quote), else it reads "not shown"; "weakened" stands on such a passage as well. An unknown result id in
    a sentence drops the sentence. A test in this data that argues against it with a positive control (an R id among
    its results: a test that ran here, never a retrieved paper, E2) reads "weakened": lower rank, still a candidate;
    without one, "not shown". Each entry keeps its
    standing: a candidate still worth testing, or set aside (only when ruled out on bench or literature). An item with
    no entry is reported, never dropped."""
    by = {it["id"]: it for it in items}
    out, objs = [], []

    def keep(text, src, where):
        kept, dropped = [], []
        for s in sentences(text):  # Q7: whole sentences, so one that is dropped leaves no piece of itself
            (dropped if [n for n in _numbers(s) if n not in src] or unknown_ids(s, results) else kept).append(s)
        if dropped:
            objs.append(f"{where}: {len(dropped)} sentence(s) dropped, numbers or ids not in its results.")
        return " ".join(kept)

    for x in entries or []:
        if not isinstance(x, dict) or str(x.get("id")) not in by or str(x["id"]) in {o["id"] for o in out}:
            continue
        it = by[str(x["id"])]
        q = questions.get(it.get("question_id") or "")
        thread = [i for i in (q.result_ids if q is not None else [])] + it["ids"]
        valid = [i for i in dict.fromkeys(thread) if i in results and results[i].ok]
        src = " ".join(results[i].summary for i in valid) + " " + (q.answer if q is not None else "") + " " + it["reason"]
        fits, short = fitter()  # Q7: a text that loses sentences to its limit says so
        tests = []
        for t in x.get("tests") or []:
            if not isinstance(t, dict):
                continue
            ids = [i for i in t.get("ids") or [] if i in results and results[i].ok]
            res = keep(t.get("result"), src, f"{it['id']} test")
            if ids and res:
                tests.append({"what": fits("a test's description", t.get("what"), 300), "result": res, "ids": ids})
        v = str(x.get("verdict") or "").strip().lower().replace(" ", "_")
        v = v if v in NEGATIVE_VERDICTS else "not_shown"
        if v == "ruled_out" and not tests:
            objs.append(f"{it['id']}: 'ruled out' rests on no test with a result in the data; it reads 'not shown'.")
            v = "not_shown"
        tk = str(x.get("test_kind") or "").strip().lower().replace(" ", "_")
        tk = tk if tk in IN_DATA_TESTS + STANDING_BASES else "indirect"
        quote = ""
        if tk in STANDING_BASES:  # bench or literature: the passage it quotes must be there (standing_quote)
            ok, why_not, found = standing_quote(tk, x.get("quote"), [i for t in tests for i in t["ids"]], results, lab)
            if ok:
                tk, quote = found, quoted_passage(x.get("quote"))
            else:
                objs.append(f"{it['id']}: rests on {'bench results' if tk == 'bench' else 'the literature'}, but "
                            f"{why_not}; read as a test in the data.")
                tk = "indirect"
        control, why = valid_control(x.get("control"), set(valid) | {i for t in tests for i in t["ids"]}, lab)
        if control and results[control["id"]].tool in LITERATURE_TOOLS:  # E2: a paper measured nothing here
            control, why = {}, f"its positive control {control['id']} is a paper, not a test run in these data"
        if v == "ruled_out" and tk not in STANDING_BASES:
            v = "weakened" if control else "not_shown"
            objs.append(f"{it['id']}: 'ruled out' rests on a test in this data ({tk}); with this few samples only bench "
                        f"results or the literature rule a link out, so it reads '{v.replace('_', ' ')}'.")
        elif v == "weakened" and not control and tk not in STANDING_BASES:  # a quoted passage weakens too
            objs.append(f"{it['id']}: 'weakened', but {why}; it reads 'not shown'.")
            v = "not_shown"
        st = str(x.get("standing") or "").strip().lower().replace(" ", "_")
        st = "set_aside" if st == "set_aside" and v == "ruled_out" else "candidate"
        out.append({"id": it["id"], "kind": it["kind"], "claim": it["claim"], "recorded": it["recorded"],
                    "source": it["source"], "question_id": it.get("question_id", ""), "verdict": v,
                    "test_kind": tk, "control": control if v == "weakened" else {}, "standing": st,
                    "quote": quote if v in ("ruled_out", "weakened") else "",
                    "because": keep(x.get("because"), src, it["id"]), "tests": tests,
                    "power": keep(x.get("power"), src, f"{it['id']} power"),
                    "instead": fits("what is supported instead", x.get("instead"), 600),
                    "would_revive": fits("what would bring it back", x.get("would_revive"), 600)})
        if short:
            objs.append(f"{it['id']}: sentences left out to fit: {', '.join(short)}.")
    missing = [it["id"] for it in items if it["id"] not in {o["id"] for o in out}]
    if missing:
        objs.append(f"No read-out for {', '.join(missing)}; they stand as the run recorded them.")
    return out, objs


_CITED = re.compile(r"\b[FR]\d+\b")


def unknown_ids(text, known) -> list[str]:
    """Result or finding ids named in a sentence that the run does not have (a citation to nothing)."""
    return [m for m in _CITED.findall(str(text or "")) if m not in known and normalize_id(m) not in known]


HEDGE = re.compile(r"\b(cannot (?:say|tell|determine|be determined)|unclear|undetermined|insufficient|not (?:possible|able) "
                   r"to (?:say|tell|determine)|remains? (?:open|unknown))\b", re.IGNORECASE)
# A7. "First place remains open" is what the decision asks the answer to say where it left first place unsettled
# (decide.first_unsettled). There, and only there, these words report the decision and are no hedge.
_FIRST_OPEN = re.compile(r"\bfirst place remains? open\b", re.IGNORECASE)
# Q9. "This run cannot say whether one is reported" is what the writer is told to say where the decision's lines on
# what was found in papers say that this run cannot say (decide.unreported). There, and only there, it is no hedge.
# Only those words: with free text between "whether" and "reported", a hedge on the mechanism in the same sentence
# ("... whether the loop drives the lesion or whether a response is reported") passed as the told sentence.
_UNREPORTED = re.compile(r"\bthis run cannot say whether (?:one|a response(?: to (?:a|the|any) treatment)?) "
                         r"(?:is|was|has been) reported\b", re.IGNORECASE)


def _contrast(rows, src: str, known: set[str], where: str, objs: list[str]) -> list[dict]:
    """Contrast rows (a measure in the disease, the comparator and normal skin): a row whose numbers the material does
    not carry is dropped; a row without the comparator is objected to (normal skin may read "not measured")."""
    out = []
    for r in rows or []:
        if not isinstance(r, dict) or not as_text(r.get("measure")).strip():
            continue
        cells = {k: re.sub(r"\s+", " ", as_text(r.get(k))).strip()
                 for k in ("measure", "disease", "comparator", "normal", "plain")}
        bad = [n for k in ("disease", "comparator", "normal") for n in _numbers(cells[k]) if n not in src]
        if bad:
            objs.append(f"{where}: contrast row '{cells['measure'][:60]}' dropped, numbers not in the material: "
                        f"{', '.join(bad[:4])}.")
            continue
        if [n for n in _numbers(cells["plain"]) if n not in src]:
            cells["plain"] = ""  # a plain reading with a number the material lacks is dropped; the row stays
        if not cells["comparator"]:
            objs.append(f"{where}: contrast row '{cells['measure'][:60]}' has no comparator value.")
        out.append({**cells, "normal": cells["normal"] or "not measured",
                    "ids": [x for x in (normalize_id(y) for y in r.get("ids") or []) if x in known]})
    if not out:
        objs.append(f"{where}: no contrast with the comparator and normal skin.")
    return out


def _plain(text, src: str) -> str:
    """Prose kept sentence by sentence (Q7: whole ones): a sentence with a number the material lacks is dropped."""
    return " ".join(t for t in sentences(text) if not [n for n in _numbers(t) if n not in src])


def _checked(rows, src: str, known: set[str]) -> list[dict]:
    """What the named in-data checks showed: a result needs a known result id and numbers the results carry."""
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        ids = [x for x in (normalize_id(y) for y in r.get("ids") or []) if x in known]
        res = _plain(r.get("result"), src)
        if ids and res:
            out.append({"what": whole(r.get("what"), 300), "result": res, "ids": ids})
    return out


KINDS = ("positive", "negative", "exploratory")


# A qualification beside a call is useful. Only exclude standalone non-answers here.
_BARE_HEDGE = re.compile(
    r"(?:(?:the |these |our |this )?(?:data|evidence|study|run|results?|we|i|it) (?:are |is )?)?"
    r"(?:(?:cannot|can't|can not) (?:say|tell|determine|be determined)|"
    r"(?:(?:it is |it's )?(?:unclear|undetermined|unknown|inconclusive|impossible to tell))|"
    r"insufficient(?: data| evidence)?(?: to (?:say|tell|decide|determine))?|no conclusion(?: can be drawn)?)"
    r"[.!?]*", re.IGNORECASE)


def _bare_hedge(answer: dict) -> bool:
    return bool(_BARE_HEDGE.fullmatch(" ".join(as_text(answer.get("answer")).split())))


def usable_answers(reply) -> list[dict]:
    """The answers of a reply that can be shown: each a record with an answer that is not blank."""
    reply = reply if isinstance(reply, dict) else {"answers": reply or []}
    return [a for a in reply.get("answers") or [] if isinstance(a, dict) and as_text(a.get("answer")).strip()]


def _new_claims(reply) -> list[dict]:
    return [w for w in (reply.get("whats_new") if isinstance(reply, dict) else None) or []
            if isinstance(w, dict) and as_text(w.get("claim")).strip()]


def _said(x: dict, field: str) -> str:
    """The text of one field as it is compared: case and spacing aside."""
    return " ".join(as_text(x.get(field)).lower().split())


def _left_out(was: list[dict], now: list[dict], field: str) -> list[dict]:
    """A7. The first-pass items a revision no longer holds. Those with the same text (case and spacing aside) are
    matched first. Each other revised item is then taken for the first-pass item it shares most words with, out of
    all the words of the two (a reworded one), and for that one only when the two share at least half of the words
    of the shorter: a revised item that shares less with every one left is read as new and takes no first-pass
    item's place. What is left over is what the revision left out, so a reworded item is not counted as missing in
    place of the one that is, and a new item does not hide one that was dropped. An item rewritten past half its
    words is read as new, and the first-pass one is then named as left out: said, where the other mistake is
    silent (SPEC A7 has the counts on saved runs). The match is one for one: a revised item takes one first-pass
    item, the earliest left with its text, so of two first-pass items with one text (or with none) a single revised
    item takes one. A revised item that repeats a text already taken is a repeat and no rewording: it takes nothing."""
    def words(x):
        return set(re.findall(r"[a-z0-9]+", _said(x, field)))
    old, rest, other = {_said(x, field) for x in was}, list(was), []
    for x in now:
        i = next((i for i, y in enumerate(rest) if _said(y, field) == _said(x, field)), None)
        if i is not None:
            del rest[i]
        elif _said(x, field) not in old:
            other.append(x)
    for x in other:
        w = words(x)
        best = max(rest, key=lambda y: len(w & words(y)) / (len(w | words(y)) or 1), default=None)
        if best is not None and 2 * len(w & words(best)) >= min(len(w), len(words(best))) > 0:
            rest = [y for y in rest if y is not best]
    return rest


def revised_reply(first, revised, checked: list[str]) -> tuple[dict, list[str]]:
    """A7. What stands after the answer's revision, and what the reader is told. The revision replaces the first
    answer only where it holds an answer that can be shown: with none, the first answer stands; a question it left
    out keeps its first answer (a reworded question is matched to its first answer, so it is not the one counted as
    left out); a new finding it no longer lists is not shown. Each of these is an objection that names the checks
    (their results are not in a first-pass answer)."""
    ids = ", ".join(checked)
    was = [a for a in usable_answers(first) if not _bare_hedge(a)]
    now = [a for a in usable_answers(revised) if not _bare_hedge(a)]
    if not now:  # said, not silent: the answer shown was written before these results existed
        return first, [("The answer was not revised: the revision after its checks held no answer that can be shown. "
                        f"The answer shown was written before the checks ran, and their results are not in it ({ids}).")]

    left, objs = _left_out(was, now, "question"), []
    held = {_said(x, "question") for x in now}
    for a in left:
        q = _said(a, "question")
        if q and q not in held:
            objs.append(f'The revision after the checks did not answer "{whole(a.get("question"), 300)}": the answer '
                        f"shown for it was written before the checks ran, and their results are not in it ({ids}).")
        else:  # the revision holds that question, or the answers name none: it gave fewer answers than the first pass
            which = f'to "{whole(a.get("question"), 300)}"' if q else "that name no question"
            objs.append(f"The revision after the checks gave fewer answers than the first pass {which}: the first-pass "
                        f'answer that begins "{whole(a.get("answer"), 120)}" is shown as well. It was written before '
                        f"the checks ran, and their results are not in it ({ids}).")
    listed = {_said(w, "claim") for w in _new_claims(revised)}  # a claim listed twice before and once now is not gone
    gone = [w for w in _left_out(_new_claims(first), _new_claims(revised), "claim") if _said(w, "claim") not in listed]
    objs += [f'A new finding of the first pass is not in the revision after the checks and is not shown: '
             f'"{whole(w["claim"], 300)}"' for w in gone]
    return {**revised, "answers": now + left}, objs


def _reason(w, known: set[str], src: str, sources: dict[str, str] | None) -> tuple[str, list[str], str]:
    """Keep sentences with resolvable citations and numbers from those sources, including on revision."""
    w = w if isinstance(w, dict) else {"text": str(w)}
    refs = w.get("ids") or []
    if isinstance(refs, str):
        refs = re.split(r"[\s,;]+", refs)
    structured = refs if isinstance(refs, list) else []
    kept, ids, error = [], [], ""
    for sentence in sentences(w.get("text")):
        if unknown_ids(sentence, known):
            error = "an inline citation cannot be resolved"
            continue
        named = [*structured, *_CITED.findall(sentence)]
        resolved = [i for name in named if (i := cited_id(name, known)) and (sources is None or i in sources)]
        if not resolved:
            error = "no cited source can be verified"
            continue
        material = src if sources is None else " ".join(sources[i] for i in resolved)
        if set(_numbers(sentence)) - set(_numbers(material)):
            error = "its numbers are not in the material"
            continue
        ids.extend(resolved)
        kept.append(sentence)
    return " ".join(kept), list(dict.fromkeys(ids)), error


def check_question_answers(reply, src: str, known: set[str], first_open: bool = False, unreported: bool = False,
                           sources: dict[str, str] | None = None) -> tuple[list[dict], list[dict], list[str]]:
    """The submitter's question answered, and what is new: each answer keeps its top-ranked bet, why it ranks first,
    the runners-up (live hypotheses, each with the test that splits it from the top), reasons whose numbers the
    material carries and whose ids exist, the evidence against, what would prove it wrong, the cheapest test and a
    contrast with the comparator and normal skin. A hedge ("the data cannot say") in place of a bet, and an answer with
    no runner-up, are objected to. Standalone non-answers are withheld. With `first_open` (the decision left first place unsettled, A7) the words "first
    place remains open" report the decision and are no hedge; with `unreported` (the decision's lines say that this
    run cannot say whether a response to a treatment is reported, Q9) neither are the words that say so. Sentences
    citing ids the run lacks are dropped.
    Returns (answers, whats_new, objections)."""
    reply = reply if isinstance(reply, dict) else {"answers": reply or []}
    out, objs = [], []
    for i, a in enumerate(usable_answers(reply), 1):
        why = []
        for w in a.get("why") or []:
            text, ids, error = _reason(w, known, src, sources)
            if text:
                why.append({"text": text, "ids": ids})
            if error:
                part = "part of a reason" if text else "a reason"
                objs.append(f"A{i}: {part} dropped, {error}.")
        full = re.sub(r"\s+", " ", as_text(a["answer"])).strip()
        ans, lost, cut = fit(full, 1000)  # Q7: whole sentences only (a cut at 600 characters ended answers mid-sentence)
        if lost or cut:
            objs.append(f"A{i}: the answer ran long; " + " and ".join(
                (["its first sentence is cut at a word"] if cut else [])
                + ([f"its last {lost} sentence{'s are' if lost > 1 else ' is'} not shown"] if lost else [])) + ".")
        # the answer as it was written: a hedge in a sentence left out is still a hedge
        told = _UNREPORTED.sub("", full) if unreported else full
        bare = _bare_hedge(a)
        if bare or HEDGE.search(_FIRST_OPEN.sub("", told) if first_open else told):
            objs.append(f"A{i} hedges instead of betting on the top-ranked answer.")
        keep, short = fitter()
        question, why_first = keep("the question", a.get("question"), 300), keep(
            "why it comes first", _plain(a.get("why_first"), src), 700)
        runners = [{"answer": keep(f"runner-up {n}", r.get("answer"), 500),
                    "why_lower": keep(f"why runner-up {n} ranks lower", _plain(r.get("why_lower"), src), 500),
                    "splits": keep(f"what splits runner-up {n}", r.get("splits"), 500)}
                   for n, r in enumerate((r for r in a.get("runners_up") or []
                                          if isinstance(r, dict) and as_text(r.get("answer")).strip()), 1) if n <= 2]
        if not runners:
            objs.append(f"A{i} names no runner-up: rank the alternatives and the test that splits them.")
        if bare:
            continue
        out.append({"id": f"A{i}", "question": question, "answer": ans, "why_first": why_first, "runners_up": runners,
                    "why": why[:3], "against": keep("what argues against it", _plain(a.get("against"), src), 1200),
                    "kill": keep("what would overturn it", a.get("kill"), 500),
                    "cheapest_test": keep("the cheapest test", a.get("cheapest_test"), 500),
                    "contrast": _contrast(a.get("contrast"), src, known, f"A{i}", objs),
                    "checked": _checked(a.get("checked"), src, known)})
        if short:  # Q7: said for every part, not only the answer
            objs.append(f"A{i}: sentences left out to fit: {', '.join(short)}.")
    if not out:
        objs.append("The submitter's question was not answered.")
    new = []
    for i, w in enumerate(reply.get("whats_new") or [], 1):
        if not isinstance(w, dict) or not as_text(w.get("claim")).strip():
            continue
        claim = re.sub(r"\s+", " ", as_text(w["claim"])).strip()
        if [n for n in _numbers(claim) if n not in src]:
            objs.append(f"W{i}: claim dropped, its numbers are not in the material.")
            continue
        nov = str(w.get("novelty") or "").strip().lower().replace(" ", "_")
        kind = str(w.get("kind") or "").strip().lower()
        if kind not in KINDS:
            objs.append(f"W{i}: no kind (positive, negative or exploratory); shown as exploratory.")
        keep, short = fitter()
        new.append({"id": f"W{i}", "claim": keep("the claim", claim, 500),
                    "novelty": nov if nov in ("new", "new_in_disease", "new_combination") else "new_combination",
                    "kind": kind if kind in KINDS else "exploratory",
                    "why_new": keep("why it is new", w.get("why_new"), 600),
                    "expected": _plain(w.get("expected"), src), "observed": _plain(w.get("observed"), src),
                    "so": _plain(w.get("so"), src), "checked": _checked(w.get("checked"), src, known),
                    "kill": keep("what would overturn it", w.get("kill"), 500),
                    "cheapest_test": keep("the cheapest test", w.get("cheapest_test"), 500),
                    "contrast": _contrast(w.get("contrast"), src, known, f"W{i}", objs),
                    "ids": [x for x in (normalize_id(y) for y in w.get("ids") or []) if x in known]})
        if short:
            objs.append(f"W{i}: sentences left out to fit: {', '.join(short)}.")
    if not new:
        objs.append("Nothing new was named.")
    return out, new[:4], objs

STATUS_RANK = {"observed": 0, "likely": 1, "analogy": 2, "speculative": 3}
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9-]+")
_COMMON = {"the", "and", "cell", "cells", "via", "into", "from", "with", "that", "not", "are", "for", "its", "but",
           "of", "by", "to", "in", "on", "an", "or", "is", "as", "at"}


def _circuit_words(c: dict) -> set[str]:
    text = " ".join([str(c.get("title") or ""), str(c.get("root") or "")]
                    + [f"{e.get('source', '')} {e.get('via', '')} {e.get('target', '')}"
                       for e in c.get("edges") or [] if isinstance(e, dict)])
    return {w.lower() for w in _WORD.findall(text)} - _COMMON


def _likeness(a: dict, b: dict) -> int:
    """How much two circuits say the same thing: shared title words (the claim) count three times, then shared
    words of the root and the edges."""
    ta = {w.lower() for w in _WORD.findall(str(a.get("title") or ""))} - _COMMON
    tb = {w.lower() for w in _WORD.findall(str(b.get("title") or ""))} - _COMMON
    return 3 * len(ta & tb) + len(_circuit_words(a) & _circuit_words(b))


def voted_roles(circuit: dict, attempts: list[dict], min_votes: int = 2, cap: int = 8) -> list[dict]:
    """The roles a merged circuit carries when it is rebuilt from voted arms (which have no slot for them): for each
    cell of the circuit, the roles the attempts proposed for it, kept when at least min_votes attempts did (all of
    them with a single attempt). Of each kept role, the most widely held tag and the fullest wording; support says
    how many attempts proposed it."""
    cells = {cell_family(x) for e in circuit.get("edges") or [] if isinstance(e, dict)
             for x in (e.get("source"), e.get("target")) if x}
    cells.discard(None)
    n = len(attempts)
    seen: dict[tuple, dict] = {}
    for i, a in enumerate(attempts):
        # only the attempt's circuit that most resembles this one (shared genes and title words): a role from a
        # rival reading of the same cells would contradict the circuit it is shown on
        scored = [(_likeness(circuit, c), -j, c) for j, c in enumerate(a.get("circuits") or [])]
        scored = [x for x in scored if x[0] > 0]
        for _score, _j, c in sorted(scored, key=lambda x: x[:2], reverse=True)[:1]:
            for r in c.get("roles") or []:
                fam = cell_family(r.get("cell"))
                if not isinstance(r, dict) or fam not in cells:
                    continue
                from mechanist.records import _role_kind
                k = (fam, _role_kind(r.get("role")))
                d = seen.setdefault(k, {"attempts": set(), "statuses": [], "best": r})
                d["attempts"].add(i)
                d["statuses"].append(str(r.get("status") or "speculative"))
                if len(str(r.get("does") or "")) > len(str(d["best"].get("does") or "")):
                    d["best"] = r
    need = 1 if n <= 1 else min_votes
    out = []
    for (_fam, role), d in sorted(seen.items(), key=lambda kv: (-len(kv[1]["attempts"]), kv[0])):
        if len(d["attempts"]) < need:
            continue
        st = min(d["statuses"], key=lambda s: (-d["statuses"].count(s), STATUS_RANK.get(s, 9)))
        b = d["best"]
        out.append({"cell": b.get("cell"), "state": b.get("state") or "", "role": role, "does": b.get("does") or "",
                    "status": st if st in STATUS_RANK else "speculative", "ids": list(b.get("ids") or []),
                    "support": f"{len(d['attempts'])} of {n}"})
    return out[:cap]
