"""The charles-humanizer skill's checkable rules, applied to Mechanist prose (9 Dec 2026).

Source: ~/.claude/skills/charles-humanizer (v3.1.0), SKILL.md rules 1-37 and references/research-patterns.md.
The skill is a rewriting procedure for a model; this module is the part a regex can check, so a page build can
say whether its prose passes. Severity follows the skill's tiers in a mixed pass on scientific prose:

  strong  Tier 1 (rules 1, 4, 7, 20, 21, 22, 25, 35) and the Tier 2 rules a pattern catches reliably
          (3/30 interpretive -ing riders, 8 copula avoidance, 9 negative parallelism, 23 filler,
          27 authority tropes, 28 signposting, 33 extraposed "it is X that"). A passage with one fails.
  weak    other participial riders (rule 30), "X and Y" stacks (rule 32), heavy nominalization (rule 31).
          Reported, not gated: in a results section they are often the right sentence.

Rule 14 (dashes) and hidden characters are left to mechanist.tells, which already fails them. Rules 13 and 34
(passives) are not checked: results prose keeps its agentless passives.
check_document() adds the skill's structure audit (rule 36, repeated sentence skeletons) for a whole page.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

# rule -> (regex, hint). Case-insensitive, word-bounded where it matters.
_STRONG: list[tuple[str, str, str]] = [
    # Tier 1
    ("1 significance", r"\b(?:stands? as|is a (?:testament|reminder)|a (?:vital|significant|crucial|pivotal|key) "
     r"(?:role|moment)|underscor\w* (?:its|the) (?:importance|significance)|highlight\w* (?:its|the) "
     r"(?:importance|significance)|reflects? (?:a )?broader|setting the stage for|marks? a shift|represents? a shift|"
     r"key turning point|evolving landscape|focal point|indelible mark|deeply rooted)\b",
     "say what happens; drop the claim of importance"),
    ("4 promotional", r"\b(?:groundbreaking|nestled|breathtaking|stunning|must-visit|renowned|exemplif\w+|"
     r"boasts? an?|in the heart of)\b", "plain description"),
    ("7 AI vocabulary", r"\b(?:additionally|align(?:s|ed)? with|crucial(?:ly)?|delv\w+|enduring|enhanc\w+|"
     r"foster\w*|garner\w*|interplay|intricac\w+|intricate|pivotal|showcas\w+|tapestry|testament|underscor\w+|"
     r"valuable|vibrant|landscape|notably|highlights?|highlighted|highlighting)\b",
     "use the plain word, or cut it"),
    ("20 chatbot residue", r"\b(?:I hope this helps|let me know if|certainly!|of course!|great question|"
     r"would you like (?:me|to)|here is an? (?:summary|overview|breakdown))\b", "cut it"),
    ("21 cutoff disclaimer", r"\b(?:as of my (?:last|knowledge)|up to my last|while specific details are "
     r"(?:limited|scarce)|based on (?:the )?available information)\b", "cut it or name the source"),
    ("22 sycophancy", r"\b(?:you'?re absolutely right|excellent point|what a (?:thoughtful|great) question)\b", "cut it"),
    ("25 upbeat ending", r"\b(?:the future looks bright|exciting times|a (?:major )?step in the right direction|"
     r"paves? the way|paving the way|opens? (?:new )?avenues)\b", "end on the last concrete fact"),
    ("35 overwrought word", r"\b(?:camaraderie|unspoken|amidst|palpable|solace|fleeting|unravel\w*|grappl\w+|"
     r"ignite\w*|cacophony|unease|multifaceted|nuanced|realm|holistic|seamless\w*|paramount|harness\w*|"
     r"leverag\w+)\b", "use the plain word"),
    # Tier 2, the reliable patterns
    ("3 -ing rider", r",\s+(?:thereby\s+|thus\s+)?(?:highlighting|underscoring|emphasizing|ensuring|reflecting|"
     r"symbolizing|contributing to|cultivating|fostering|encompassing|showcasing|reinforcing|cementing)\b",
     "make it its own sentence with a subject, or cut it"),
    ("30 interpretive rider", r",\s+(?:thereby\s+|thus\s+)?(?:suggesting|indicating|implying|revealing|"
     r"pointing to|consistent with a role)\b",
     "split it: a new sentence that says who concludes what and why"),
    ("8 copula avoidance", r"\b(?:serves? as|serving as|stands? as|functions? as|acts? as) (?:an?|the)\b",
     "use is/are"),
    ("9 negative parallelism", r"\b(?:not (?:just|only|merely|simply)\b[^.;]{1,80}?\bbut\b|"
     r"(?:it|this|that)(?:'s| is) not (?:just |merely |simply )?(?:about )?[^.;]{1,60}?[;,] (?:it|this|that)(?:'s| is)\b|"
     r"this (?:does not|doesn't) mean\b[^.]{1,120}\. (?:it|this) means\b)",
     "state the positive claim; keep a contrast only when a reader holds the belief"),
    ("23 filler", r"\b(?:in order to|due to the fact that|at this point in time|in the event that|"
     r"has the ability to|it is important to note|it should be noted|it is worth noting|worth noting that|"
     r"it is worth (?:emphasizing|mentioning))\b", "shorter form, or cut"),
    ("27 authority trope", r"\b(?:at its core|the real question is|in reality,|what really matters|fundamentally,|"
     r"the deeper issue|the heart of the matter|the key (?:point|insight|takeaway) (?:is|here))\b", "state the claim"),
    ("28 signposting", r"\b(?:let'?s (?:dive|explore|break|look)|here'?s what you need|now let'?s|without further ado)|"
     r"(?:^|(?<=[.!?:]\s))(?:in summary|in conclusion|taken together|overall),", "cut the announcement"),
    ("33 extraposed frame", r"\bit (?:is|was|seems|appears|remains) (?:\w+ ){0,2}?(?:important|clear|evident|"
     r"notable|noteworthy|interesting|likely|plausible|possible|striking|remarkable|apparent) that\b",
     "drop the frame; state the claim and attach the reason"),
]
_WEAK: list[tuple[str, str, str]] = [
    ("30 participial clause", r",\s+(?:\w+ly\s+)?([a-z]+ing)\b(?! (?:to|on|from)\b)",
     "a second idea after a comma; consider its own sentence"),
    ("32 paired phrase", r"\b(\w{4,}) and (\w{4,})\b[^.]{0,60}\b(\w{4,}) and (\w{4,})\b", "keep the half that informs"),
]
_ING_OK = {"including", "according", "during", "regarding", "concerning", "following", "using", "excluding",
           "comparing", "matching", "pooling", "sequencing", "staining", "signaling", "signalling", "binding",
           "something", "nothing", "anything", "everything", "being", "having", "missing", "remaining",
           "expressing", "lacking", "carrying", "making"}
_NOMINAL = re.compile(r"\b[a-z]{3,}(?:tions?|sions?|ments?|ness|ity|ities|ances?|ences?)\b")
_NOMINAL_OK = {"evidence", "difference", "differences", "reference", "references", "expression", "infection",
               "inflammation", "population", "populations", "condition", "conditions", "sequence", "sequences",
               "presence", "absence", "abundance", "region", "regions", "fraction", "fractions", "function",
               "functions", "treatment", "treatments", "experiment", "experiments", "prediction", "predictions",
               "question", "questions", "section", "mutation", "mutations", "activity", "identity", "density",
               "lesion", "lesions", "patient", "patients", "comparison", "comparisons", "correlation", "replication",
               "variation", "proportion", "proportions"}

_C = re.IGNORECASE
_STRONG_RE = [(r, re.compile(p, _C), h) for r, p, h in _STRONG]
_WEAK_RE = [(r, re.compile(p, _C), h) for r, p, h in _WEAK]
_CODE = re.compile(r"`[^`]*`|https?://\S+")


def check_text(text: str) -> list[dict]:
    """Findings for one passage: [{rule, severity, match, hint}]."""
    t = _CODE.sub(" ", text or "")
    out = []
    for sev, table in (("strong", _STRONG_RE), ("weak", _WEAK_RE)):
        for rule, rx, hint in table:
            for m in rx.finditer(t):
                if rule == "30 participial clause" and m.group(1).lower() in _ING_OK:
                    continue
                if rule == "7 AI vocabulary" and m.group(0).lower().startswith("enhanc") and \
                        re.search(r"\b(?:suppress\w*|inhibit\w*|reduc\w*|dampen\w*|block\w*)\s+or\s+$",
                                  t[max(0, m.start() - 40):m.start()], _C):
                    continue  # "suppresses or enhances": a direction, not puffery
                if rule == "7 AI vocabulary" and m.group(0).lower().startswith("highlight") and \
                        re.match(r"highlight\w*\s+(?:in|on)\s", t[m.start():m.start() + 30], _C):
                    continue  # a figure's highlight colour
                out.append({"rule": rule, "severity": sev, "match": m.group(0).strip(), "hint": hint})
    words = re.findall(r"[A-Za-z]+", t)
    if len(words) >= 40:
        nom = [w for w in _NOMINAL.findall(t.lower()) if w not in _NOMINAL_OK]
        if len(nom) / len(words) > 0.06:
            out.append({"rule": "31 nominalization", "severity": "weak", "match": ", ".join(nom[:4]),
                        "hint": "recover the verb and its actor"})
    return out


def strong(text: str) -> list[dict]:
    return [h for h in check_text(text) if h["severity"] == "strong"]


# ---- rule 36: repeated sentence skeletons across a page (after the skill's scripts/structure_audit.py) ----------

_FUNCTION = set("""a an the this that these those of in on at for to from by with without into over under between
among through across about against within and or but nor so yet as than we i you he she it they our their its his
her is are was were be been being has have had do does did can could may might must should would will not no which
who whom whose what when where while whereas because although though if unless whether both either each every all
some any more most less such""".split())


def _shape(tok: str) -> str:
    lo = tok.lower()
    if lo in _FUNCTION:
        return lo
    if re.fullmatch(r"\d+(?:\.\d+)?%?", tok):
        return "NUM"
    if tok[0].isupper():
        return "CAP"
    for suf, tag in (("ing", "VING"), ("ed", "VED"), ("ly", "ADV")):
        if lo.endswith(suf):
            return tag
    if re.search(r"(tion|sion|ment|ness|ity|ance|ence)s?$", lo):
        return "NOM"
    return "W"


def repeated_skeletons(texts: list[str], n: int = 7, min_count: int = 4) -> list[dict]:
    """Opening skeletons (first n word shapes) shared by min_count or more sentences across the page."""
    seen: dict[tuple, list[str]] = defaultdict(list)
    for text in texts:
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", _CODE.sub(" ", text or "")):
            toks = re.findall(r"[A-Za-z][A-Za-z'\-]*|\d+(?:\.\d+)?%?", s)
            if len(toks) >= n + 3:
                seen[tuple(_shape(x) for x in toks[:n])].append(s.strip()[:120])
    rep = [{"skeleton": " ".join(k), "count": len(v), "examples": v[:3]} for k, v in seen.items()
           if len(v) >= min_count and sum(x not in _FUNCTION for x in k) >= 3]
    return sorted(rep, key=lambda r: -r["count"])


def check_document(texts: list[str]) -> dict:
    """Page-level verdict: strong findings per rule, weak counts, repeated skeletons, and pass (no strong finding)."""
    strong_by, weak_by, failing = Counter(), Counter(), []
    for t in texts:
        hits = check_text(t)
        for h in hits:
            (strong_by if h["severity"] == "strong" else weak_by)[h["rule"]] += 1
        if any(h["severity"] == "strong" for h in hits):
            failing.append({"text": t[:200], "findings": [f"{h['rule']}: {h['match']}" for h in hits
                                                         if h["severity"] == "strong"]})
    return {"passes": not strong_by, "passages": len(texts), "failing_passages": len(failing),
            "strong": dict(strong_by.most_common()), "weak": dict(weak_by.most_common()),
            "skeletons": repeated_skeletons(texts)[:5], "examples": failing[:20]}


# ---- shared by every page builder ---------------------------------------------------------------------------------

def strong_all(text: str) -> list[dict]:
    """Strong findings from both checkers: mechanist.tells (dashes, hidden characters, everwrite rules) and the
    charles-humanizer rules above, as {category, match, hint}."""
    from mechanist import tells
    hits = [h for h in tells.check_text(text)[0] if h["severity"] == "strong"]
    seen = {h["match"].lower() for h in hits}
    return hits + [{"category": f"humanizer rule {h['rule']}", "match": h["match"], "hint": h["hint"]}
                   for h in strong(text) if h["match"].lower() not in seen]


def hygiene(text: str) -> str:
    """The skill's last, mechanical pass on display text. It swaps characters only, so no name or number can change:
    an en dash in a range becomes " to ", one in a compound a hyphen; an em dash standing for a missing value
    becomes "n/a", one between clauses a colon."""
    if not isinstance(text, str) or ("–" not in text and "—" not in text):
        return text
    t = re.sub(r"(?<=\d)\s*–\s*(?=[A-Za-z]?\d)", " to ", text)
    t = re.sub(r"(?<=\S)–(?=\S)", "-", t)
    t = re.sub(r"\s–\s", ": ", t)
    t = re.sub(r"(^|(?<=[\s:(|,]))—(?=\s*(?:[,;|)\n]|$))", "n/a", t)
    t = re.sub(r"\s*—\s*", ": ", t)
    return t


def fix_pass(pairs: list[tuple[str, str]], llm, system: str, accept) -> dict[str, str]:
    """One model round on the passages that still fail: [(original, current)] -> {original: fixed}, keeping a fix
    only when accept(original, fixed) holds and it has fewer strong findings than the current text."""
    from concurrent.futures import ThreadPoolExecutor

    from mechanist.llm import parse_json
    todo = [(o, c, strong_all(c)) for o, c in pairs]
    todo = [x for x in todo if x[2]]
    out: dict[str, str] = {}

    def one(batch):
        body = "\n\n".join(f"### n={i}\nFindings: " + "; ".join(f"{h['category']}: {h['match']}: {h['hint']}" for h in hits)
                           + f"\n{c}" for i, (_o, c, hits) in enumerate(batch))
        try:
            items = {int(x.get("n", -1)): str(x.get("text", "")).strip() for x in
                     (parse_json(llm.complete("humanize_fix", system, body)) or {}).get("items") or [] if isinstance(x, dict)}
        except Exception:  # noqa: BLE001 - a failed batch keeps the current text
            return []
        return [(o, items[i]) for i, (o, c, hits) in enumerate(batch)
                if items.get(i) and accept(o, items[i]) and len(strong_all(items[i])) < len(hits)]
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(one, [todo[i:i + 12] for i in range(0, len(todo), 12)]):
            out.update(res)
    return out


def hygiene_data(o, _key: str = ""):
    """hygiene() on every string of a page's data, leaving verbatim text alone: the full run record ("trace"),
    literature results (quoted abstracts) and paper records (anything with a pmid, doi or journal)."""
    if isinstance(o, str):
        return hygiene(o)
    if isinstance(o, list):
        return [hygiene_data(x, _key) for x in o]
    if isinstance(o, dict):
        if o.get("tool") == "literature_search" or {"pmid", "doi", "journal"} & set(o):
            return o
        return {k: (v if k in ("trace", "quote", "quotes") else hygiene_data(v, k)) for k, v in o.items()}
    return o


_VERBATIM_TAGS = ("script", "style", "code", "pre", "blockquote", "q", "cite")


_LABEL_ATTR = re.compile(r'(\b(?:aria-label|title|alt)=")([^"]*)(")')


def hygiene_html(page: str) -> str:
    """hygiene() on the text between tags of a built HTML page, outside script, style, code, quotes. SVG labels (title, text) are cleaned too."""
    out, depth, pos = [], 0, 0
    for m in re.finditer(r"<(/?)([a-zA-Z][\w-]*)[^>]*>", page):
        text = page[pos:m.start()]
        out.append(text if depth else hygiene(text))
        out.append(m.group(0) if depth else _LABEL_ATTR.sub(lambda a: a.group(1) + hygiene(a.group(2)) + a.group(3), m.group(0)))
        if m.group(2).lower() in _VERBATIM_TAGS and not m.group(0).endswith("/>"):
            depth = max(0, depth + (-1 if m.group(1) else 1))
        pos = m.end()
    tail = page[pos:]
    out.append(tail if depth else hygiene(tail))
    return "".join(out)


def authored_strings(o, out=None) -> list[str]:
    """Every string of page data that Mechanist wrote (the same exclusions as hygiene_data), 25 characters or more."""
    out = [] if out is None else out
    if isinstance(o, str):
        if len(o.strip()) >= 25 and " " in o:
            out.append(o.strip())
    elif isinstance(o, list):
        for x in o:
            authored_strings(x, out)
    elif isinstance(o, dict):
        if not (o.get("tool") == "literature_search" or {"pmid", "doi", "journal"} & set(o)):
            for k, v in o.items():
                if k not in ("trace", "quote", "quotes"):
                    authored_strings(v, out)
    return out


def page_verdict(data) -> dict:
    """Pass when no authored string has a strong finding from either checker."""
    texts = list(dict.fromkeys(authored_strings(data)))
    fails = [(t, strong_all(t)) for t in texts]
    fails = [(t, h) for t, h in fails if h]
    by = Counter(h["category"] for _t, hs in fails for h in hs)
    return {"passes": not fails, "strings": len(texts), "failing": len(fails), "by_category": dict(by.most_common()),
            "examples": [{"text": t[:200], "findings": [f"{h['category']}: {h['match']}" for h in hs]} for t, hs in fails[:25]]}
