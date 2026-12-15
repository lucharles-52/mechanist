"""The decision before the answer (docs/SPEC.md, section A). Roles write; this module decides what their replies may
rest on. Who sits (contenders), what an advocate's brief, a reader's reading and the challenger's result count for
(check_brief, check_readings, check_challenge), whether a pair's winner has a basis that counts (check_pair) and the
order the pairs give (tally). No model calls and no study knowledge: passages are found by the E3 matcher and a
reading against a mechanism needs E2's positive control (both in investigate.py)."""

from __future__ import annotations

import hashlib
import json
import re

from mechanist import investigate as inv

BASES = ("bench", "literature", "clinical", "data_for", "data_against", "timing", "story")
KNOWN = ("bench", "literature", "clinical")  # a step known this way needs its passage found
RESTS = ("bench", "question", "literature", "other")  # seating order among the read-out's mechanisms
FINDING = "finding"  # the tool name a finding of the findings stage carries in a role's pool (A3)
# A3: curated lookups measured nothing in this study. Like a retrieved paper, one is not data of this run.
CURATED = ("known_regulators", "known_pairs", "receptor_paths", "gene_diseases")
FINDINGS = (FINDING, "find_findings")  # A3: findings of this run, by their own id or as a search returned them
ARTIFACT = "artifact"  # not biology (site, batch, depth, capture): the checks own such an explanation, it does not sit
ARTIFACT_WORDS = ("artifact", "artefact")
READINGS = ("for", "against", "silent")
ASPECTS = {"comparator": ("involved", "specific"), "timeline": ("starts", "maintains"), "clinician": ("clinical",)}
CHALLENGE = ("for_leader", "for_rival", "against_leader", "not_run")
MECHANISM_KINDS = ("hypothesis", "alternative")
SEAT = "SEAT"  # Q8: a seat label is SEAT1, SEAT2, ...; no gene, protein or cell state is written that way (K1 is a keratin)
DESIGNS = {  # E12: the three designs of a bench result, and what each shows, as the decision and the report write it
    "removed": "the step was taken away or blocked and the effect went, so it is needed in that system",
    "added": "the step was supplied and the effect came, so it is enough in that system",
    "seen_together": "two things were observed together, which shows neither that the step is needed nor that it is enough",
}
NOT_STATED = "not_stated"  # E12: the bench note does not state it (never filled in, E10)
_UNSTATED = re.compile(r"\W*not[ _-]stated(?:\s+(?:in|by)\s+(?:the\s+)?(?:lab results|bench note|note))?\W*", re.IGNORECASE)
SCOPE_PARTS = ("system", "design", "not_shown")
SCOPE_WORDS = {"system": "system", "design": "design", "not_shown": "sentence on what it does not show"}  # in an objection
NOT_KEPT = {"number": "it gives a number the lab results do not state",  # E12: why a statement a reader gave was not kept
            "result": "it names a result this run does not have", "design": "it is none of the three designs",
            "form": "it is not written as the form asks"}
_AGAINST_UNIT = re.compile(r"(?<![\w.])(?<![A-Za-z]-)(\d+(?:\.\d+)?)(?=[A-Za-zµ])")  # "24h", "8wk": not the 8 of "CD8"
PROSE = 200  # Q7: a limit from here up is prose and keeps whole sentences; below it a word or a label is cut at the limit


def _prose(x):
    """Q7. A text a role wrote as a list of its sentences, joined in order as every such text is (`inv.as_text`: what
    is no text among them is not shown, and the sentences beside it are kept); anything else as it came."""
    return inv.as_text(x) if isinstance(x, list | tuple) else x


def _s(x, cap: int = 600) -> str:
    """A role's text, cleaned and kept within a length: a word or a label is cut at the cap, prose keeps whole
    sentences (Q7)."""
    x = _prose(x)
    if not isinstance(x, str | int | float) or isinstance(x, bool):
        return ""
    t = " ".join(str(x).split())
    return t[:cap] if cap < PROSE else inv.whole(t, cap)


def _summary(x) -> str:
    """C5, Q7. A mechanism's summary as every role of the decision is shown it: whole sentences within 1,500
    characters, and, where that leaves sentences out, how many are not shown (`inv.fit_said`), so that no role takes
    the part for the whole."""
    return inv.fit_said(_s(x, 10 ** 9), 1500, "this summary")


def short(x, cap: int = 80) -> str:
    """Q7. A text named by its beginning, within `cap` characters: whole when it fits, otherwise cut at a word (at
    the `cap`th character when the beginning holds no space: one long word was given whole) and ending in an
    ellipsis."""
    t = " ".join(str(x or "").split())
    if len(t) <= cap:
        return t
    head = t[: cap + 1]
    return (head.rsplit(" ", 1)[0] if " " in head else head[:cap]).rstrip(" ,;:") + "…"


def _word(x) -> str:
    return _s(x, 60).lower().strip(" .,;:!\"'").replace(" ", "_").replace("-", "_")


def _list(x) -> list:
    return x if isinstance(x, list) else []


def _in_text(passage, text: str) -> bool:
    """Is the passage in this text, by the E3 matcher (a passage, word for word; not a term)?"""
    return bool((text or "").strip()) and inv.basis_quote("bench", passage, [], {}, text)[0]


_AN_ID = re.compile(r"[FR]\d+", re.IGNORECASE)
_BETWEEN_IDS = re.compile(r"(?:[\s,;&]|\band\b)+", re.IGNORECASE)


def _ids_in(text: str) -> list[str]:
    """The ids written in one string, when ids are all it holds: "R0001, R0006", "r1 and r2", "[R1]; [R2]". Nothing
    for a string that holds anything else: "R2 = 0.4" is a statistic, "F4/80+ macrophages" a marker, "see R1" a
    sentence, and "R0001-R0006" a range whose two ends are not what it cites."""
    toks = [x for x in (p.strip("[](){}\"'.") for p in _BETWEEN_IDS.split(text)) if x]
    return [x.upper() for x in toks] if toks and all(_AN_ID.fullmatch(x) for x in toks) else []


def and_words(xs) -> str:
    """A list in a sentence: "a", "a and b", "a, b and c"."""
    xs = [str(x) for x in xs or []]
    return " and ".join(x for x in (", ".join(xs[:-1]), xs[-1] if xs else "") if x)


def _known_ids(ids, results: dict) -> list[str]:
    """The results and findings of this run that a role cited and that ran, in the order given. The form asks for a
    list of ids; ids written in one string ("R0001, R0006") or in lower case ("r0001") are still the ids cited
    (`_ids_in`: a string is read so only when ids are all it holds). For every role that cites: an advocate's brief
    (A3), a reader's row (A4), the challenger's result (A5)."""
    out = []
    for i in ids if isinstance(ids, list | tuple) else [ids] if isinstance(ids, str) else []:
        named = [i] if inv.cited_id(i, results) else _ids_in(i) if isinstance(i, str) else []
        for c in (inv.cited_id(x, results) for x in named):
            if c and results[c].ok and c not in out:
                out.append(c)
    return out


def _data_ids(ids, results: dict) -> list[str]:
    """Result ids that are data of this run: a retrieved paper is a source, not a test in these data, and a curated
    lookup measured nothing in this study (A3). A search of this run's findings (`find_findings`) is data."""
    return [i for i in _known_ids(ids, results) if results[i].tool not in inv.LITERATURE_TOOLS + CURATED]


def _no_data_words(what: str, ids, results: dict) -> str:
    """A3. Why a reading or a test cites no data of this run, with the curated lookups it cited named: an id was
    given, so the bare sentence would read as if none had been."""
    cur = [i for i in _known_ids(ids, results) if results[i].tool in CURATED]
    return what + (f": {and_words(cur)} {'is a curated lookup' if len(cur) == 1 else 'are curated lookups'}, which "
                   f"measured nothing in this study" if cur else "")


def _passage(by: str, passage, ids: list[str], pool, results: dict, lab: str) -> tuple[bool, str, str, str]:
    """A passage said to come from the bench note, a paper or a clinical report: (found, why not, as stored, the
    ground it gives). The ground is the source it was found in, whatever the label said: the bench note gives
    "bench"; a paper gives "literature", or "clinical" when the role reports it as a clinical response."""
    where = list(dict.fromkeys(list(ids) + [i for i in pool if i in results]))
    ok, why, on = inv.standing_quote("bench" if by == "bench" else "literature", passage, where, results, lab)
    if not ok:
        return False, why, "", ""
    return True, "", inv.quoted_passage(passage), "bench" if on == "bench" else "clinical" if by == "clinical" else "literature"


def _hay(ids, results: dict, lab: str = "") -> str:
    """What a role had in front of it: the results it could read and the bench note."""
    return " ".join(str(results[i].summary) for i in dict.fromkeys(ids) if i in results) + " " + (lab or "")


def _said(text, hay: str, known, cap: int = 600) -> str:
    """Free text kept sentence by sentence (E10): a sentence with a number the role's material does not hold, or with
    a result id the run lacks, is dropped. A sentence is a whole one as Q7 defines it ("Smith et al. (2020) showed a
    rise of 40 percent." goes as one)."""
    text = _prose(text)
    return _s(" ".join(s for s in inv.sentences(text if isinstance(text, str) else "")
                       if not [n for n in inv._numbers(s) if n not in hay] and not inv.unknown_ids(s, known)), cap)


def eligible(entries: list[dict]) -> list[dict]:
    """The read-out's mechanisms that still stand: whole explanations (not a cell's role, not a single test)."""
    return [e for e in entries or [] if e.get("kind") in MECHANISM_KINDS and e.get("standing") == "candidate"]


_SAME = re.compile(r"(?:(?:circuit|rank)\s*)?#?\s*(\d+)(?:\.0*)?", re.IGNORECASE)
_NO_SAME = ("", "0", "0.0", "none", "no", "null", "n/a", "na", "-", "false")  # "the same as no circuit", as written


def _circuit(x) -> int | None:
    """A2. The circuit a number names: 2, 2.0, "2", "circuit 2", "rank 2" (the seating prompt's word), "#2". None
    for anything else: a sentence is not a number ("not the same as circuit 2", "1 or 2", "-1")."""
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, float):
        return int(x) if x.is_integer() else None
    m = _SAME.fullmatch(x.strip()) if isinstance(x, str) else None
    return int(m.group(1)) if m else None


def _id(x) -> str:
    return str(x).strip().upper()


def _seating(seating) -> dict:
    """A2. The seating reply by entry id, whatever case or spacing the id was written in ("n03" is N03). A row that
    is no row is not there."""
    return {_id(k): v for k, v in (seating.items() if isinstance(seating, dict) else []) if isinstance(v, dict)}


def seating_gaps(entries: list[dict], seating) -> list[str]:
    """A2. The standing mechanisms the seating reply says nothing about (all of them when there is no reply)."""
    got = _seating(seating)
    return [e["id"] for e in eligible(entries) if _id(e["id"]) not in got]


def seating_repeats(later: list[dict]) -> list[str]:
    """A2. One objection for each entry the seating reply gave in more than one row. The first row is the one read
    (`agents.seat`), as a reader's is (A4); `later` holds the rows after it, and what each gave is said."""
    def wrote(v):  # as written: a "same as" of 0 is "0", not nothing
        return short("" if v is None else str(v), 60)
    by: dict[str, list[dict]] = {}
    for x in later:
        by.setdefault(_id(x.get("id")), []).append(x)
    return [(f"The seating reply has {len(rows) + 1} rows for {eid}: the first is the one read, and "
             f"{'the one after it was' if len(rows) == 1 else f'the {len(rows)} after it were'} not (given there: "
             + "; ".join(f'same as "{wrote(x.get("same_as"))}", rests on "{wrote(x.get("rests_on"))}"'
                         for x in rows) + ").") for eid, rows in by.items()]


def seating_unread(entries: list[dict], seating, circs: list[dict]) -> list[tuple[str, str]]:
    """A2. The standing mechanisms whose "same as" is given and names no seated circuit ("2 (T cell loop)", or 7
    with two circuits), each with what was written. Such a mechanism is merged into nothing and sits as one of its
    own (`contenders`); this is what lets the stage say so. Not given: nothing, 0, "none"."""
    got = _seating(seating)
    ranks = {_circuit(c.get("rank")) for c in circs or []} - {None}
    out = []
    for e in eligible(entries):
        v = (got.get(_id(e["id"])) or {}).get("same_as")
        if not _none(v) and _circuit(v) not in ranks:
            out.append((e["id"], short(v, 60)))
    return out


def _none(v) -> bool:
    """A2. "No circuit" or "no mechanism" as a reply writes it: nothing, 0, false, "none", "n/a"."""
    if v is None or v is False or (isinstance(v, int | float) and not isinstance(v, bool) and v == 0):
        return True
    return isinstance(v, str) and v.strip().lower() in _NO_SAME


def _bare(passage) -> str:
    """A sentence as it is written between quote marks: without the full stop that ends it."""
    return str(passage or "").strip().rstrip(".").rstrip()


def _once(passages) -> list[str]:
    """Each passage once, by its words (`_plain`), in the order given; one with no word is left out."""
    seen, out = set(), []
    for x in passages:
        k = _plain(x)
        if k and k not in seen:
            seen.add(k)
            out.append(x)
    return out


_NO_TIE = re.compile(r"(?:none|neither|no\s+(?:mechanism|circuit))\b", re.IGNORECASE)
_MARKS = "\"'\u201c\u201d\u2018\u2019"


def _supports(v):
    """E11. The mechanism a tie names, as loosely as a reply spells it: a list of one is its item, quote marks and
    a closing full stop are dropped, and so is "mechanism" or "entry" before an id. None for "none" as a reply
    writes it, also in a sentence ("none of them", "neither", "no mechanism") and as an empty list. Anything else
    is given back as written, for `bench_ties` to read as a rank or an id or to refuse."""
    if isinstance(v, list) and len(v) <= 1:
        v = v[0] if v else None
    if not isinstance(v, str):
        return None if _none(v) else v
    t = re.sub(r"^(?:mechanism|entry)\s+", "", v.strip().strip(_MARKS).rstrip(".,;:!").strip(_MARKS).strip(),
               flags=re.IGNORECASE)
    return None if _none(t) or _NO_TIE.match(t) else t


def bench_ties(said, seating, circs: list[dict], entries: list[dict], lab: str = "") -> tuple[dict, list[str]]:
    """E11, A2. The bench note tied to its mechanism once, at seating, before any role argues. `said` is the seating
    reply's own list: for each result of the note the sentence that reports it and the ONE mechanism it shows a step
    of (a circuit by its rank, a standing mechanism by its id, or none; `_supports` reads what was written). Code
    makes a tie when the sentence is found in the note (E3) and the mechanism is a circuit of the run or a standing
    mechanism the seating did not set aside as an artefact. The sentence kept is the note's own words
    (`inv.found_passages`), each part of a quote joined by "..." as a sentence of its own. One result is tied to one
    mechanism, and the first tie stands: a sentence that is one already tied to another mechanism, a part of it, or
    a longer passage that holds it (`_rests_on_one`) is that result again, and its tie is not made (a circuit and a
    mechanism the seating merged into it are one mechanism here). For the same mechanism a part of a sentence it
    holds adds nothing. A reply in the earlier form, where a standing mechanism's own row says that it rests on
    "bench" with a passage found in the note, is read as a tie of that passage to that mechanism, after the reply's
    own list (so the list decides where the two disagree). Returns (the sentences tied, by circuit rank or entry
    id; one sentence for each tie that was given and not made, with why). "None" is no tie, and nothing is said of
    it; a result given with no "supports" at all is said."""
    ranks = {_circuit(c.get("rank")) for c in circs or []} - {None}
    stand = {_id(e["id"]): e["id"] for e in eligible(entries)}
    rows = _seating(seating)
    given = [x for x in (said if isinstance(said, list) else []) if isinstance(x, dict)]
    given += [{"sentence": rows[i].get("passage"), "supports": i} for i in stand
              if i in rows and _word(rows[i].get("rests_on")) == "bench" and _in_text(rows[i].get("passage"), lab)]
    ties, notes, taken = {}, [], []  # taken: each sentence tied, with the mechanism that holds it

    def label(target):
        return f"circuit {target}" if isinstance(target, int) else target

    def home(target):  # the circuit a standing mechanism was merged into (as `contenders` merges it), else itself
        n = None if isinstance(target, int) else _circuit((rows.get(_id(target)) or {}).get("same_as"))
        return n if n in ranks else target
    for x in given:
        quote = f' ("{short(x.get("sentence"))}")'
        if "supports" not in x:
            if _plain(x.get("sentence")):
                notes.append(f"The seating reply gave a result of the lab results{quote} without saying which mechanism "
                             "it supports, so it was tied to none.")
            continue
        to = _supports(x["supports"])
        if to is None:
            continue
        n = _circuit(to)
        target = n if n in ranks else stand.get(_id(to))
        if target is None:
            notes.append(f'The seating tied a result of the lab results{quote} to "{short(to, 60)}", and that tie was '
                         "not made: it names no circuit of the run and no mechanism that still stands.")
            continue
        head = f"The seating tied a result of the lab results to {label(target)}, and that tie was not made: "
        ok, why = inv.basis_quote("bench", x.get("sentence"), [], {}, lab)
        if not ok:
            notes.append(f"{head}{why if (lab or '').strip() else 'the researcher gave no lab results'}{quote}.")
            continue
        if isinstance(target, str) and _word((rows.get(_id(target)) or {}).get("rests_on")) in ARTIFACT_WORDS:
            notes.append(f"{head}the same reply has {target} set aside as an artefact{quote}.")
            continue
        for s in inv.found_passages(x.get("sentence"), lab) or [_bare(inv.quoted_passage(x.get("sentence")))]:
            other = next((h for t, h in taken if h != home(target) and _rests_on_one(s, [t])), None)
            if other is not None:
                notes.append(f"{head}that result is already tied to {label(other)}, and one result is tied to one "
                             f'mechanism ("{short(s)}").')
            elif not any(h == home(target) and _plain(t) != _plain(s) and f" {_plain(s)} " in f" {_plain(t)} "
                         for t, h in taken):  # a part of a sentence this mechanism already holds adds nothing
                taken.append((s, home(target)))
                ties[target] = _once(ties.get(target, []) + [s])
    return ties, notes


def contenders(circs: list[dict], entries: list[dict], seating: dict, cap: int, lab: str = "", question: str = "",
               ties: dict | None = None) -> tuple[list[dict], list[dict]]:
    """A2. Every circuit sits, in rank order; then the standing mechanisms that are not one of the circuits, those
    resting on the bench results first, then those the question proposed, then the literature's, then the rest, in
    the seats left up to `cap`; a mechanism resting on the bench results sits even past it. The seating reply says
    which circuit a mechanism repeats (a number, or "circuit 2"; nothing else is read as one) and what it rests on;
    "question" counts only with a passage found in the question. A mechanism rests on the bench results when the
    seating tied a result of the bench note to it (`ties`, from `bench_ties`; E11), whatever else its row says, and
    also when the reply gave it no row. A mechanism the reply leaves out sits as "other" otherwise. An explanation
    that is not biology ("artifact") does not sit. Every seated mechanism keeps the sentences tied to it ("tied"; a
    circuit also those of the mechanisms merged into it). Called without `ties`, the seating rows are read for them
    (a reply in the earlier form). Returns (seated, not seated)."""
    if ties is None:
        ties = bench_ties([], seating, circs, entries, lab)[0]
    seated = [{"key": "", "source": "circuit", "rank": c.get("rank"), "entry": "", "title": _s(c.get("title"), 300),
               "summary": _summary(c.get("summary")), "rests_on": "", "entries": [],
               "tied": list(ties.get(_circuit(c.get("rank"))) or [])} for c in circs or []]
    by_rank = {_circuit(c["rank"]): c for c in seated}
    by_id, extra, out = _seating(seating), [], []
    for e in eligible(entries):
        s = by_id.get(_id(e["id"])) or {}
        n = _circuit(s.get("same_as"))
        same = by_rank.get(n) if n is not None else None
        rests = _word(s.get("rests_on"))
        rests = ARTIFACT if rests in ARTIFACT_WORDS else rests
        if rests == "question" and not _in_text(s.get("passage"), question):
            rests = "other"
        # "bench" is no word of the form: a tie gives that standing, and a row that says it without one gives none
        rests = rests if rests in RESTS[1:] or rests == ARTIFACT else "other"
        if rests == ARTIFACT:
            out.append({"entry": e["id"], "claim": _s(e.get("claim"), 300), "rests_on": ARTIFACT})
            continue
        mine = list(ties.get(e["id"]) or [])
        if same is not None:
            same["entries"].append(e["id"])
            same["tied"] = _once(same["tied"] + mine)  # a merged mechanism passes its tie to its circuit
            continue
        extra.append({"key": "", "source": "readout", "rank": None, "entry": e["id"], "title": _s(e.get("claim"), 300),
                      "summary": _summary(e.get("because")), "rests_on": "bench" if mine else rests,
                      "entries": [e["id"]], "tied": mine})
    extra.sort(key=lambda c: RESTS.index(c["rests_on"]))
    room = max(0, cap - len(seated))
    sit = [c for n, c in enumerate(extra) if n < room or c["rests_on"] == "bench"]
    seated += sit
    for k, c in enumerate(seated, 1):
        c["key"] = f"{SEAT}{k}"
    return seated, out + [{"entry": c["entry"], "claim": c["title"], "rests_on": c["rests_on"]}
                          for c in extra if c not in sit]


def _tests(pool, results: dict) -> list[str]:
    """E2. What may serve in a positive control: results a role had (tests that were run, papers, curated lookups). A
    finding of the findings stage is data for a reading and never its control, and neither is a search of the
    findings (`find_findings`, A3)."""
    return [i for i in pool if i in results and results[i].tool not in FINDINGS]


def _control(control, pool, results: dict, lab: str) -> tuple[dict, str]:
    """E2, A3. The positive control behind a role's negative. The control itself is a test that ran in these data: a
    call that failed detected nothing, and a retrieved paper measured nothing here. What says the signal acts there
    is the bench note, a paper, or another result that ran. Returns the control as checked, or ({}, why not)."""
    got, why = inv.valid_control(control, _tests(pool, results), lab)
    if not got:  # `pool` is the material the role was shown (A3), which is wider than its own thread's results
        named = inv.cited_id(control.get("id"), [i for i in pool if i in results]) if isinstance(control, dict) else ""
        if named and results[named].tool in FINDINGS:  # it was shown them, so "not among the results" would be untrue
            return {}, f"its positive control {named} is findings of this run: data for a reading, never its control"
        return {}, why.replace("is not among its own results", "is not among the results it was shown")
    cid, known = got["id"], got["known_by"]
    if not results[cid].ok:
        return {}, f"its positive control {cid} did not run (the call failed), so it detected nothing"
    if results[cid].tool in inv.LITERATURE_TOOLS:
        return {}, f"its positive control {cid} is a paper, not a test run in these data"
    if results[cid].tool in CURATED:  # A3: it may still be what the control rests on (`known`)
        return {}, f"its positive control {cid} is a curated lookup, which measured nothing in this study"
    if known != "bench" and not results[known].ok:
        return {}, f"what its positive control rests on, {known}, did not run (the call failed)"
    return got, ""


NO_STEP = "(a step worded with a number its sources lack)"  # stands where a step's own wording was dropped (E10)


def heard(brief) -> bool:
    """A7. An advocate was heard when its write-up says anything: a version, a step or data. A step whose wording
    was dropped says something only through a passage that was found for it (A3)."""
    b = brief if isinstance(brief, dict) else {}
    steps = [s for s in _list(b.get("steps")) if isinstance(s, dict) and (
        str(s.get("step") or "").strip() not in ("", NO_STEP) or str(s.get("passage") or "").strip())]
    return bool(str(b.get("version") or "").strip() or steps or b.get("data_for"))


def not_heard_words(key: str, asked: int) -> str:
    """A7. The objection for an advocate that was not heard, after `asked` write-ups (0: its thread is missing, so
    none was asked for and nothing was "unreadable")."""
    how = ("it left no thread to write up" if not asked else
           ("its write-up could not be used" if asked == 1 else f"none of its {asked} write-ups could be used")
           + " (unreadable, or nothing left once checked)")
    return f"The advocate of {key} was not heard: {how}. {key} is not ranked and stays a candidate."


SAID_KNOWN = "said to be known ({}), but "  # A3: how the note of a step begins whose passage was not found
NO_PASSAGE = "no passage found: "  # A4: how the note of a reading begins whose passage was not found


def check_brief(raw, key: str, pool, results: dict, lab: str = "") -> dict:
    """A3. The advocate's brief as it may be used: a step known from the bench, a paper or a clinical report keeps
    that standing only when its passage is found, and takes the ground of the source it was found in; otherwise it
    is "argued". Data for the mechanism must cite a result of this run that is not a paper. "grounds" lists what the
    brief can carry in a decision."""
    raw = raw if isinstance(raw, dict) else {}
    rows = [s for s in _list(raw.get("steps")) if isinstance(s, dict) and _s(s.get("step"))]
    drows = [d for d in _list(raw.get("data_for")) if isinstance(d, dict)]
    hay = _hay(list(pool) + [i for x in rows + drows for i in _known_ids(x.get("ids"), results)], results, lab)
    steps, grounds = [], set()
    for s in rows:
        by, ids, note, passage = _word(s.get("known_by")), _known_ids(s.get("ids"), results), "", ""
        if by in KNOWN:
            ok, why, passage, ground = _passage(by, s.get("passage"), ids, pool, results, lab)
            if ok:
                by = ground
                grounds.add(by)
            else:
                by, note = "argued", f"{SAID_KNOWN.format(_word(s.get('known_by')))}{why or 'no passage was found'}"
        else:
            by = "argued"
        steps.append({"step": _said(s.get("step"), hay, results, 400) or NO_STEP,
                      "known_by": by, "passage": passage, "ids": ids, "note": note})
    data = [{"what": _said(d.get("what"), hay, results, 400), "ids": _data_ids(d.get("ids"), results)} for d in drows]
    data = [d for d in data if d["what"] and d["ids"]]
    if data:
        grounds.add("data_for")
    return {"key": key, "version": _said(raw.get("version"), hay, results, 1500), "steps": steps, "data_for": data,
            "bridge": _said(raw.get("bridge"), hay, results, 800),
            "prediction": _said(raw.get("prediction"), hay, results, 800),
            "test": _said(raw.get("test"), hay, results, 800), "grounds": sorted(grounds)}


def outside_words(role: str, rows: list[dict], had) -> str:
    """A3. The objection for the results and findings of this run that a role's write-up cited from outside the
    role's material (`had`): each counts as before, and it is said, because the write-up was not shown its text.
    `rows` are a checked brief's steps and data, or a reader's checked rows of every write-up (with the ids of a
    passage quoted beside a reading). "" when everything cited was in the material."""
    had = set(had or [])
    ids = [i for i in dict.fromkeys(i for x in rows or [] for i in list(x.get("ids") or [])
                                    + list((x.get("aside") or {}).get("ids") or [])) if i not in had]
    if not ids:
        return ""
    one = len(ids) == 1
    return (f"{role} cited {and_words(ids)}, which {'lies' if one else 'lie'} outside its material (its write-up was "
            f"not shown {'its' if one else 'their'} text); {'it counts' if one else 'they count'} as before.")


def _label(text) -> str:
    """A seat label as it is looked up: "seat-2" and "SEAT 2" are SEAT2."""
    return re.sub(r"[\s-]", "", str(text or "")).upper()


def _seat(x, keys: list[str]) -> str:
    """The seat a role named, whatever case or spacing it wrote the label in; "" when it is no seat of this table."""
    return next((k for k in keys if _label(k) == _label(x)), "") if isinstance(x, str) else ""


def stated(text) -> set[str]:
    """E12, Q10. The numbers a bench note or a statement about it states, as `inv._numbers` reads them (whole numbers:
    "CD8" states no 8 and "IL-17A" no 17), with a number written against its unit read as well: "24h" states 24 and
    "8wk" 8, so "after 24 hours" restates a note that says "24h". Number words are not read ("three" states no 3)."""
    return set(inv._numbers(_AGAINST_UNIT.sub(r"\1 ", str(text or ""))))


def _scope(raw, lab: str, known) -> dict:
    """E12. What a reader said a bench result leaves open, as it gave it: {"system": the species; the tissue or cell;
    the model, "design": "removed" | "added" | "seen_together", "not_shown": what the result does not show in this
    disease}. The form's keys are read in any case and however their words are joined; a statement written as a list
    of sentences is the sentences, and a system written part by part (a record of texts) is its parts in the order
    given. The system or the design that the reader gave as not stated ("not stated", "not stated in the lab
    results") is "not_stated"; of its own sentence on what is not shown, "not stated" says nothing, and it is not
    given. A statement is "" when it was not given, and when it was given and is not kept: one that is not written
    as the form asks (no text; or the whole scope is no record), a design that is none of the three, and a system or
    a sentence with a number the bench note does not state or a result id that neither the run has nor the note
    writes (E10; "F4/80" and "R848" of the note are its words). The note is the source of both: the decision prints
    them (`rests_on`), and the note's numbers are what the answer's number check then has for them (Q10, `stated`).
    What was given and not kept is recorded with why ("dropped": {statement: why}), so that the decision does not
    write it as a statement the reader left out. {} when nothing was given."""
    out, dropped = dict.fromkeys(SCOPE_PARTS, ""), {}
    if not isinstance(raw, dict):
        return {**out, "dropped": dict.fromkeys(SCOPE_PARTS, NOT_KEPT["form"])} if raw else {}
    raw = {_word(k).replace("_", ""): v for k, v in raw.items()}
    numbers, ids = stated(lab), set(known) | set(inv._CITED.findall(lab or ""))
    for part, cap in (("system", 300), ("design", 60), ("not_shown", 400)):
        v = raw.get(part.replace("_", ""))
        if part == "system" and isinstance(v, dict) and all(isinstance(x, str) for x in v.values()):
            v = "; ".join(x.strip() for x in v.values() if x.strip())
        text = _s(v, cap) if isinstance(_prose(v), str) else ""
        if not text:
            if v and not isinstance(v, str):  # given, and no text
                dropped[part] = NOT_KEPT["form"]
        elif _UNSTATED.fullmatch(text):
            out[part] = "" if part == "not_shown" else NOT_STATED
        elif part == "design":
            if _word(text) in DESIGNS:
                out[part] = _word(text)
            else:
                dropped[part] = NOT_KEPT["design"]
        elif stated(text) - numbers:
            dropped[part] = NOT_KEPT["number"]
        elif inv.unknown_ids(text, ids):
            dropped[part] = NOT_KEPT["result"]
        else:
            out[part] = text
    return {**out, **({"dropped": dropped} if dropped else {})} if any(out.values()) or dropped else {}


def says(scope) -> bool:
    """E12. Whether a saved scope keeps any of the three statements: one that only records what was not kept says
    none, and neither does anything that is no record."""
    return isinstance(scope, dict) and any(scope.get(k) for k in SCOPE_PARTS)


def check_readings(raw, reader: str, keys: list[str], pool, results: dict, lab: str = "") -> list[dict]:
    """A4. A reader's readings, one per mechanism and aspect: the first is kept, and it carries the reading each later
    row for the same mechanism and aspect gave ("unread"), so that the stage can say they were not read
    (`later_rows_words`). A reading counts in a decision when it rests on a found passage (bench, literature,
    clinical) or on results of this run; a reading AGAINST from these data counts only with a valid positive control
    (E2). A reading that does not count is kept, with why. A reading word the form does not have is kept as "silent",
    and the row keeps the word ("wrote") so that the stage can say it (`off_form_words`).
    A passage quoted beside a reading that does not rest on it (a reading of "silent", or a reading on these data;
    whatever ground the row names or leaves out; one text or a list) is looked up as well and kept beside the
    reading ("aside": the passage as found, the ground it gives, or why it was not found, and the results the row
    cited): it moves nothing and the PI is not shown it; it is for the answer's writer (Q9, `quotes`).
    E12. A reading for or against whose passage is found in the bench note keeps what the reader said the bench
    result leaves open ("scope", `_scope`: with what it gave and code did not keep). It moves nothing either: a
    reading without it counts all the same, and the PI is not shown it; the decision writes it out for first place
    (`rests_on`)."""
    out, seen = [], {}
    for r in _list(raw):
        key = _seat(r.get("key"), keys) if isinstance(r, dict) else ""
        if not key or _word(r.get("aspect")) not in ASPECTS[reader]:
            continue
        if (key, _word(r.get("aspect"))) in seen:  # the first row is the reading; a later one is not read, and is said
            seen[(key, _word(r.get("aspect")))].setdefault("unread", []).append(_wrote(r.get("reading")) or "none")
            continue
        wrote = _wrote(r.get("reading"))
        reading = wrote if wrote in READINGS else "silent"
        by, note, passage, control, aside, scope = _word(r.get("by")), "", "", {}, {}, {}
        ids = _known_ids(r.get("ids"), results)
        counts = reading != "silent"
        if by in KNOWN and counts:
            counts, why, passage, ground = _passage(by, r.get("passage"), ids, pool, results, lab)
            by, note = (ground, "") if counts else (by, f"{NO_PASSAGE}{why}")
            if counts and by == "bench":  # E12: only where the passage is in the note
                scope = _scope(r.get("scope"), lab, results)
        elif isinstance(r.get("passage"), str | list) and inv.quoted_passage(r["passage"]):
            said = by if by in KNOWN else "literature"  # a passage beside a reading on these data is from a paper
            ok, why, stored, ground = _passage(said, r["passage"], ids, pool, results, lab)
            aside = {"passage": stored, "by": ground if ok else said, "why": "" if ok else f"no passage found: {why}",
                     "ids": list(ids)}
        if by not in KNOWN:
            by, ids = "data", _data_ids(ids, results)
            if counts and not ids:
                counts, note = False, _no_data_words("it cites no result of this run", r.get("ids"), results)
            elif counts and reading == "against":
                control, why = _control(r.get("control"), pool, results, lab)
                counts = bool(control)
                note = "" if counts else f"a reading against from these data needs a positive control: {why}"
        out.append({"reader": reader, "key": key, "aspect": _word(r.get("aspect")), "reading": reading,
                    "text": _said(r.get("text"), _hay(list(pool) + ids, results, lab), results, 800), "by": by,
                    "passage": passage, "ids": ids, "control": control, "counts": counts, "note": note,
                    **({"aside": aside} if aside else {}), **({"scope": scope} if scope else {}),
                    **({"wrote": wrote} if wrote and wrote not in READINGS else {})})
        seen[(key, out[-1]["aspect"])] = out[-1]
    return out


def _wrote(v) -> str:
    """A4. A reading as it was written: its word; for what is written and is no word (a record, true or false), the
    value itself, so that the stage can say it. "" where nothing was written (no value, an empty text, list or
    record)."""
    w = _word(v)
    if w or v is None or isinstance(v, str) or (not v and not isinstance(v, bool)):
        return w
    return short(json.dumps(v, ensure_ascii=False, default=str), 60)


def later_rows_words(x: dict) -> str:
    """A4. The objection for the rows of one write-up that came after the first for one mechanism and aspect: how
    many were not read and which reading each gave. `x` is the row kept (`check_readings`)."""
    n = len(x["unread"])
    given = ", ".join(f'"{w}"' for w in x["unread"])
    return (f"{x['key']} {x['reader']} {x['aspect']}: {n} later row{'' if n == 1 else 's'} for this mechanism and "
            f"aspect in the same write-up {'was' if n == 1 else 'were'} not read (reading given: {given}); the first "
            f"row, \"{x['reading']}\", is the one kept.")


def off_form_words(x: dict) -> str:
    """A4. The objection for a row whose reading word the form does not have. `x` is the row as kept."""
    return (f"{x['key']} {x['reader']} {x['aspect']}: the reading was written as \"{x['wrote']}\", which the form does "
            f"not have (for, against, silent); it is kept as silent and does not count.")


def quotes(draws: list[list[dict]]) -> list[dict]:
    """Q9, A4. What a reader gave as known in its write-ups, each already checked (`check_readings`), kept for the
    answer's writer before the readings are pooled for the PI (`pool_readings` keeps one reading per mechanism,
    aspect and direction, and a silent reading keeps no passage). One record for: a reading for or against given as
    known (bench, literature, clinical), with the passage where code found it; a passage quoted beside a reading
    that does not rest on it ("aside"), likewise, with the results the row cited; a reading for or against on these
    data that cites no result of this run. A row can give two (a reading on these data that cites nothing, and the
    passage beside it). "passage" is "" and "why" says why where nothing was found. The same record from several
    write-ups is kept once, with the write-up it first came from ("draw", counted from 1) and every aspect it was
    given under ("aspects": a reader's question of the mechanism, which `rests_on` needs, E12)."""
    out, seen = [], {}
    for n, rows in enumerate(draws or [], 1):
        for r in rows or []:
            aimed, a, recs = r.get("reading") in ("for", "against"), r.get("aside") or {}, []
            if aimed and r.get("by") in KNOWN:
                found = (r.get("passage") or "") if r.get("counts") else ""
                recs.append((r["by"], found, r.get("note") or "", r.get("ids")))
            elif aimed and r.get("by") == "data" and not r.get("counts") and not r.get("ids"):
                recs.append(("data", "", r.get("note") or "", []))
            if a:
                recs.append((a["by"], a["passage"], a["why"], a.get("ids", r.get("ids"))))
            for by, passage, why, ids in recs:
                k = (r.get("reader"), r.get("key"), r.get("reading"), by, passage, why)
                if k not in seen:
                    seen[k] = {"reader": r.get("reader"), "key": r.get("key"), "reading": r.get("reading"), "by": by,
                               "passage": passage, "why": why, "text": r.get("text") or "", "ids": list(ids or []),
                               "draw": n, "aspects": []}
                    out.append(seen[k])
                if r.get("aspect") and r["aspect"] not in seen[k]["aspects"]:
                    seen[k]["aspects"].append(r["aspect"])
    return out


def pool_readings(draws: list[list[dict]]) -> list[dict]:
    """A4. One reader's thread written up several times, each write-up already checked (`check_readings`). Per
    mechanism and aspect the readings that count are kept, one for each direction (for, against), the first found;
    when none counts, the first reading given is kept, with why it does not count. So a "silent" in one write-up
    does not displace evidence another write-up found and code checked. Each kept reading says which write-up it is
    from ("draw", counted from 1). In the order the mechanism and aspect first came up.
    E12. A kept reading that rests on the bench note and keeps none of the three statements on what the bench result
    leaves open takes them ("scope") from the first write-up whose reading of the same mechanism, aspect and
    direction counts, rests on the same passage of the bench note and keeps one, and names that write-up
    ("scope_draw"). The same passage, because the statements describe the experiment that passage reports: a
    write-up that quoted another sentence of the note describes another experiment. It is the same passage whatever
    its case, spacing and punctuation (`_plain`, as the matcher that found it reads it): each write-up copies the
    sentence for itself. The reading itself stays the first found: the PI is shown the reading and not the scope."""
    first, counted, said = {}, {}, {}
    for n, rows in enumerate(draws or [], 1):
        for r in rows or []:
            k = (r.get("key"), r.get("aspect"))
            first.setdefault(k, {**r, "draw": n})
            if r.get("counts"):
                counted.setdefault(k, {}).setdefault(r.get("reading"), {**r, "draw": n})
                if says(r.get("scope")):  # kept only on a reading that rests on the bench note (`check_readings`)
                    said.setdefault((*k, r.get("reading"), _plain(r.get("passage"))), (r["scope"], n))

    def whole(k, r):
        s = said.get((*k, r.get("reading"), _plain(r.get("passage"))))
        return {**r, "scope": s[0], "scope_draw": s[1]} if s and r.get("by") == "bench" and not says(r.get("scope")) else r
    return [r for k in first for r in ([whole(k, x) for x in sorted(counted[k].values(), key=lambda r: r["draw"])]
                                       if k in counted else [first[k]])]


def missing_readings(readings: list[dict], reader: str, keys: list[str]) -> list[str]:
    """The mechanisms and aspects this reader was to read and did not ("SEAT2 specific")."""
    got = {(r["key"], r["aspect"]) for r in readings or [] if r.get("reader") == reader}
    return [f"{k} {a}" for k in keys for a in ASPECTS[reader] if (k, a) not in got]


def check_challenge(raw, leader: str, keys: list[str], pool, results: dict, lab: str = "", had=None,
                    level=None) -> dict:
    """A5, E11. The challenger's test of the leader. A result needs a result of its own thread (`pool`: a test run
    now, in these data; a paper is not one) and a positive control (E2), whichever way it went: the test sets two
    mechanisms against each other, so a result for one of them lowers the other. Without both it is kept and moves
    nothing. The control, and the numbers its sentences may give, are checked against the material its write-up was
    shown (`had`, A3: its thread's results and the earlier ones its answer cites), as an advocate's and a reader's
    are; when no material is given, against its thread's results. `level` is the level group at the top of the order
    when there is one (A5, A7): then no mechanism leads, `leader` is the first-listed of that group (the form's word
    stays), the record keeps who was level with it, and no note calls it the leader."""
    had = list(pool) if had is None else list(had)
    level = [k for k in level or [] if k != leader]
    whom = "the mechanism tested" if level else "the leader"
    unread = not isinstance(raw, dict)
    raw = {} if unread else raw
    rival = _seat(raw.get("rival"), [k for k in keys if k != leader])
    given = _word(raw.get("result"))
    result = given if given in CHALLENGE else "not_run"
    ids, control, note = [i for i in _data_ids(raw.get("ids"), results) if i in pool], {}, ""
    counts = bool(rival) and result != "not_run"
    if rival and not counts:  # said as what it was: "the test was not run" is false of a result written off the form
        note = "the test was not run" if given in ("", "not_run") else "the write-up does not say which way the result went"
    if counts and not ids:
        counts, note = False, _no_data_words("it cites no result of its own thread",
                                             [i for i in _known_ids(raw.get("ids"), results) if i in pool], results)
    elif counts:
        control, why = _control(raw.get("control"), had, results, lab)
        counts = bool(control)
        if not counts:
            note = (f"a result against {whom} needs a positive control: {why}" if result == "against_leader" else
                    f"a result in favour of one mechanism lowers the other, so it needs a positive control: {why}")
    elif not rival:  # L4: an unreadable write-up named nobody because it said nothing; that is said as what it was
        note = "the challenger's write-up could not be read" if unread else "it names no rival among the mechanisms heard"
    hay = _hay(had, results, lab)
    return {"leader": leader, "rival": rival, "observation": _said(raw.get("observation"), hay, results, 600),
            "test": _said(raw.get("test"), hay, results, 600), "result": result,
            "text": _said(raw.get("text"), hay, results, 1000), "ids": ids, "control": control, "counts": counts,
            "note": note, "level": level}


def _has(basis: str, winner: str, loser: str, briefs: dict, readings: list[dict], challenge: dict | None,
         tied: dict | None = None) -> str:
    """"" when the winner may rest on this basis, else why not. "bench" holds also for a winner the seating tied a
    result of the bench note to (`tied`, E11): the PI is told that such a mechanism is bench-backed."""
    won = set((briefs.get(winner) or {}).get("grounds") or [])
    live = [r for r in readings or [] if r.get("counts")]
    ch = challenge if challenge and challenge.get("counts") else {}
    if basis == "story":
        return ""
    if basis in KNOWN:  # a found passage of that kind: for the winner, or against the loser's involvement (E3);
        # "shared with the comparator" (against, on "specific") is not against it, whatever the reading rests on (E6)
        if basis in won or (basis == "bench" and (tied or {}).get(winner)) or any(
                r.get("by") == basis and ((r["key"] == winner and r["reading"] == "for")
                                          or (r["key"] == loser and r["reading"] == "against"
                                              and r.get("aspect") != "specific"))
                for r in live):
            return ""
        return f"no found passage of that kind for {winner} or against {loser} (shared with the comparator is not against it)"
    if basis == "data_for":
        fav = {"for_leader": ch.get("leader"), "for_rival": ch.get("rival")}.get(ch.get("result"))
        if "data_for" in won or fav == winner or any(
                r["key"] == winner and r["reading"] == "for" and r.get("by") == "data" for r in live):
            return ""
        return f"no result of this run cited for {winner}"
    if basis == "data_against":
        # against the loser's involvement: "not above the comparator" (specific) is never a negative (E2, E6), and
        # timing has its own basis
        if any(r["key"] == loser and r["reading"] == "against" and r.get("by") == "data"
               and r.get("aspect") != "specific" and r.get("reader") != "timeline" for r in live) or (
                ch.get("result") == "against_leader" and ch.get("leader") == loser):
            return ""
        return f"no test against {loser}'s involvement with a positive control"
    if basis == "timing":
        if any(r.get("reader") == "timeline" and ((r["key"] == winner and r["reading"] == "for")
                                                  or (r["key"] == loser and r["reading"] == "against")) for r in live):
            return ""
        return "no timing reading that counts"
    return "not a basis"


RULED = "E11"  # the mark of a reply whose asking the bench rule decided; a rule's id is never shown to a model or a reader


def tied(contenders) -> dict[str, list[str]]:
    """E11. The sentences of the bench note that the seating tied to each seated mechanism, by seat: those with one.
    Empty for a decision saved before the seating tied the note."""
    return {c["key"]: list(c["tied"]) for c in contenders or [] if isinstance(c, dict) and c.get("key") and c.get("tied")}


def backing(key: str, readings, tied: dict | None = None) -> list[dict]:
    """E11. What makes the researcher's bench result support this mechanism, in order: each sentence of the note the
    seating tied to it ("by": "seating"), then each reading in its favour by a reader (A4) that counts and rests on
    a passage found in the note ("by": the reader), with that passage. Either is enough. Its advocate's own quote of
    the note is neither: an advocate argues one side and weighs nothing (A3)."""
    out = [{"sentence": _bare(s), "by": "seating"} for s in (tied or {}).get(key) or []]
    return out + [{"sentence": _bare(r.get("passage")), "by": r.get("reader") or ""} for r in readings or []
                  if r.get("counts") and r.get("key") == key and r.get("reading") == "for" and r.get("by") == "bench"]


def bench_backed(key: str, readings, tied: dict | None = None) -> bool:
    """E11. Whether the researcher's bench result supports this mechanism (`backing`): the seating tied a result of
    the bench note to it, or a reader gave a reading in its favour that counts and rests on the note."""
    return bool(backing(key, readings, tied))


def _against(key: str, readings, challenge: dict | None) -> set[str]:
    """E11. The bases that carry evidence AGAINST a mechanism: a found passage against it (the basis of its kind), a
    test against its involvement with a positive control ("data_against"; the challenger's too, when it was aimed at
    this mechanism), a timeline reading against it ("timing", and the kind of its passage when it rests on one). Each
    in a reading that counts. "Shared with the comparator" (against, on "specific") is not against it (A4, E6)."""
    out = set()
    for r in readings or []:
        if not (r.get("counts") and r.get("key") == key and r.get("reading") == "against" and r.get("aspect") != "specific"):
            continue
        if r.get("reader") == "timeline":
            out.add("timing")
        if r.get("by") in KNOWN:
            out.add(r["by"])
        elif r.get("by") == "data" and r.get("reader") != "timeline":
            out.add("data_against")
    ch = challenge if challenge and challenge.get("counts") else {}
    if ch.get("result") == "against_leader" and ch.get("leader") == key:
        out.add("data_against")
    return out


_CHOICE = re.compile(r"(?:mechanism\s*)?([12])(?:\.0*)?", re.IGNORECASE)


def choice(x) -> str:
    """A7. The seat a PI's "winner" names: "1" or "2", also given as a number (1.0), with a full stop, or after the
    word the prompt heads the seats with ("Mechanism 1"). "" for anything else: the reply names neither."""
    if isinstance(x, bool) or not isinstance(x, str | int | float):
        return ""
    m = _CHOICE.fullmatch(str(x).strip())
    return m.group(1) if m else ""


OFF_FORM = "not written as the form asks (a list of names)"  # A6: a basis given as a record or a list within the list
_NAMES = re.compile(r"[,;/+&|\n]|\band\b", re.IGNORECASE)


def _bases(x) -> list[str]:
    """A6, A7. The bases a PI named, as written: the form asks for a list of names, and names written in one string
    ("data_for, story", "timing and story", or the list itself written as a string) are still the names (a choice
    written off the form is still a choice).
    A record or a list in place of a name is not read for names, since which of its parts names the basis would be a
    guess: it is returned as its text, which begins with a bracket and is no basis."""
    out = []
    for v in x if isinstance(x, list) else [x]:
        if isinstance(v, dict | list | tuple):
            out.append(short(json.dumps(v, ensure_ascii=False, default=str), 60))
        elif v and isinstance(v, str):
            out += [w for w in (_word(part.strip(" []\"'")) for part in _NAMES.split(v)) if w]  # '["bench", "story"]'
        elif v and not isinstance(v, bool):
            out.append(_word(v))
    return out


def check_pair(raw, a: str, b: str, briefs: dict, readings: list[dict], challenge: dict | None = None,
               src: str | None = None, known=(), tied: dict | None = None) -> dict:
    """A6. One pair as the PI decided it, a in the first seat: the winner, and the bases that hold. A reply with no
    winner, or with no basis left, decides nothing. With `src` (what the PI was shown), the PI's own sentences keep
    only numbers found there and result ids the run has (E10).

    E11. When the bench result supports one of the two and not the other (`bench_backed`; `tied` holds the seating's
    ties by seat), a choice of the other
    stands only when one of its bases that hold carries evidence against the bench-backed one (`_against`). Otherwise
    the asking goes to the bench-backed mechanism on "bench", marked "rule", and "chose" keeps what the PI chose and
    the bases that held; its "why", "flip" and dropped bases stay as the PI gave them, so they argue for the
    mechanism in "chose". A reply that chose nobody goes to nobody, and a choice OF the bench-backed mechanism is
    the PI's own: with no basis left it decides nothing, as before."""
    raw = raw if isinstance(raw, dict) else {}

    def said(x, cap):
        return _s(x, cap) if src is None else _said(x, src, known, cap)
    winner = {"1": a, "2": b}.get(choice(raw.get("winner")), "")
    loser = b if winner == a else a
    kept, dropped = [], []
    for x in dict.fromkeys(_bases(raw.get("basis"))) if winner else ():
        if x not in BASES:  # said in the record: a name off the list, or a basis that is no name
            dropped.append({"basis": x, "why": OFF_FORM if x.startswith(("{", "[")) else "not a basis"})
            continue
        why = _has(x, winner, loser, briefs, readings, challenge, tied)
        if why:
            dropped.append({"basis": x, "why": why})
        else:
            kept.append(x)
    out = {"a": a, "b": b, "winner": winner, "basis": kept, "dropped": dropped, "why": said(raw.get("why"), 800),
           "flip": said(raw.get("flip"), 600), "counts": bool(winner and kept), "story_alone": kept == ["story"]}
    if (winner and bench_backed(loser, readings, tied) and not bench_backed(winner, readings, tied)
            and not set(kept) & _against(loser, readings, challenge)):
        out.update(winner=loser, basis=["bench"], counts=True, story_alone=False, rule=RULED,
                   chose={"winner": winner, "basis": kept, "story_alone": kept == ["story"]})
    given = [" ".join(str(raw.get(k) or "").split()) for k in ("winner", "why", "flip")]
    if any(given):  # A7: the reply as the PI gave it, before any sentence was dropped: what a repeat is judged on
        out["given"] = hashlib.sha256("\x1f".join(given).encode()).hexdigest()[:16]
    return out


def _stays(old: dict, new: dict) -> bool:
    """E11 (d). Whether the reply that stands keeps its place against a later reply the bench rule decided: when the
    PI's choice in the later one kept no basis (before the rule such a reply decided nothing and replaced nothing),
    or when the standing reply is that same choice of the PI, standing on evidence against the bench-backed
    mechanism (what now speaks for its choice does not turn the pair over)."""
    chose = new.get("chose") or {}
    return bool(new.get("rule") and old.get("counts")
                and (not chose.get("basis") or (not old.get("rule") and old.get("winner") == chose.get("winner"))))


def latest_replies(decisions: list[dict]) -> dict:
    """(first seat, second seat) -> the reply that stands for that asking: the latest one that decides, else the
    first one given. A reply the bench rule decided decides, with two exceptions (`_stays`, E11)."""
    out = {}
    for d in decisions or []:
        k = (d["a"], d["b"])
        if k not in out or (d.get("counts") and not _stays(out[k], d)):
            out[k] = d
    return out


def pair_list(keys: list[str]) -> list[tuple[str, str]]:
    """Every pair, in both orders (the first seat is not an advantage a win may rest on)."""
    return [p for i, x in enumerate(keys) for y in keys[i + 1:] for p in ((x, y), (y, x))]


def _rank(group: list[str], beat: dict[str, list[str]]) -> list[list[str]]:
    """A7. A group in order: split by the pairs won inside it, most first, and each part split again the same way
    until the pairs inside a part order it no further. Such a part is level: the pairs among its members are
    undecided or split, or won in a circle."""
    inside = {k: sum(1 for o in beat[k] if o in group) for k in group}
    if len(set(inside.values())) < 2:
        return [list(group)]
    return [part for n in sorted(set(inside.values()), reverse=True)
            for part in _rank([k for k in group if inside[k] == n], beat)]


def tally(keys: list[str], decisions: list[dict]) -> dict:
    """A7. The order: pairs won; among those level on that, the pairs won against each other (the one that won their
    own pair is ahead), and so on until the pairs order no further (`_rank`). What is then still level is listed in
    the earlier order and named in "level" (each group of two or more): that order decides nothing between them. A
    pair is won when both of its orders name the same winner on a basis
    that counts; two different winners split it; anything less leaves it undecided. A pair asked again is read from
    its latest reply that decides; a later reply that decides nothing leaves the earlier one standing. Nobody leaves
    the list. With no pair won the "order" is the earlier order and decides nothing (the caller says so)."""
    latest = latest_replies(decisions)
    wins, pairs, beat = dict.fromkeys(keys, 0), [], {k: [] for k in keys}
    for i, x in enumerate(keys):
        for y in keys[i + 1:]:
            one, two = latest.get((x, y)), latest.get((y, x))
            if not (one and two and one.get("counts") and two.get("counts")):
                result = "undecided"
            elif one["winner"] == two["winner"]:
                result = one["winner"]
                wins[result] += 1
                beat[result].append(y if result == x else x)
            else:
                result = "split"
            pairs.append({"a": x, "b": y, "result": result})
    groups = _rank(keys, beat)
    return {"order": [k for g in groups for k in g], "wins": wins, "pairs": pairs,
            "level": [g for g in groups if len(g) > 1]}


def level_of(decision: dict) -> dict[str, list[str]]:
    """A7. For each mechanism the pairs did not order: the group it is level in, as listed. The two at the top are
    left out when the askings of first place were about exactly them: what those askings say (every one for the
    first, or not separated) marks them. A decision saved before level groups were named has none."""
    d = decision or {}
    pair = set((d.get("first") or {}).get("pair") or [])
    return {k: g for g in d.get("level") or [] if set(g) != pair for k in g}


def first_unsettled(decision: dict) -> bool:
    """A7. Whether the decision left first place unsettled: no order was decided, a seated mechanism was not heard,
    the askings of the top two did not separate them, or the mechanisms at the top are level. Only then does an
    answer that says "first place remains open" report the decision (the hedge check). False when every asking of
    the top pair named the first, when the decision says nothing of a leader the pairs did name, and when no
    decision was made."""
    d = decision or {}
    if not d:
        return False
    order, f = d.get("order") or [], d.get("first") or {}
    return bool(not order or d.get("unheard") or (f.get("pair") and not f.get("firm")) or order[0] in level_of(d))


def top_askings(order: list[str], decisions: list[dict], confirm: list[dict]) -> dict:
    """A7. The replies of the pair at the top of the order that are askings of first place: the two that stand, then
    the confirming ones. Two kinds of reply are no asking and are counted apart: one that gave no choice (stopped
    by the safety filter, unusable after its retry, or naming neither of the two: the form has no field in which to
    abstain, A1), and a confirming reply that repeats an earlier reply of its seat word for word (the same choice, "why" and "flip" as
    the PI gave them, `given`; for a reply saved without it, as they were kept: the backend gave no fresh draw,
    L4). {"rows": the askings, "asked": the confirming replies there were, "fresh": those among the rows,
    "unread", "repeats": the replies left out}. {} when fewer than two are in the order."""
    if len(order or []) < 2:
        return {}
    x, y = order[0], order[1]

    def words(d):
        return (d.get("a"), d.get("given") or (d.get("winner"), d.get("why") or "", d.get("flip") or ""))

    def read(d):
        return bool(d.get("winner"))
    latest = latest_replies(decisions)
    stand = [latest[p] for p in ((x, y), (y, x)) if p in latest]
    seen = [words(d) for d in decisions or [] if {d.get("a"), d.get("b")} == {x, y}]
    rows, fresh, repeats = [d for d in stand if read(d)], 0, 0
    unread = len(stand) - len(rows)
    again = [d for d in confirm or [] if {d.get("a"), d.get("b")} == {x, y}]
    for d in again:
        w = words(d)
        if not read(d):
            unread += 1
        elif w in seen:
            repeats += 1
        else:
            rows.append(d)
            fresh += 1
        seen.append(w)
    return {"rows": rows, "asked": len(again), "fresh": fresh, "unread": unread, "repeats": repeats}


def first_place(order: list[str], decisions: list[dict], confirm: list[dict]) -> dict:
    """A7. Whether first place holds when the pair at the top of the order is asked again, from its askings
    (`top_askings`). {"pair": [first, second], "askings": how many, "won": {each: the askings that named it on a
    basis that counts}, "firm": every asking named the first, "story_alone": the askings won on argument alone (A6),
    "ruled": the askings the bench rule decided against the PI's choice (E11; they are counted for the mechanism
    they went to), "unread", "repeats": the replies left out of the count}. A reply that chose on nothing that counts is an asking
    nobody won, so "firm" is then false. "firm" means only that every asking named the first: it is a count of
    how the comparison came out, never a statement that the mechanism is right, and no text calls first place firm
    (E12). {} when there is nothing to say:
    fewer than two in the order, or no confirming reply that counts as an asking while the replies that stand all
    name the first (nothing was confirmed). Replies that stand and do not all name the first are "not separated"
    with or without a confirming reply. "firm" is about this pair: with a seated mechanism not heard, first place is
    open whatever it says (`decision["unheard"]`)."""
    top = top_askings(order, decisions, confirm)
    if not top or not top["rows"]:
        return {}
    x, y = order[0], order[1]
    rows = top["rows"]
    won = {k: sum(1 for d in rows if d.get("counts") and d.get("winner") == k) for k in (x, y)}
    if won[x] == len(rows) and not top["fresh"]:
        return {}
    return {"pair": [x, y], "askings": len(rows), "won": won, "firm": won[x] == len(rows),
            "story_alone": sum(1 for d in rows if d.get("counts") and d.get("story_alone")),
            "ruled": sum(1 for d in rows if d.get("rule")), "unread": top["unread"], "repeats": top["repeats"]}


def named_first(t: dict, decisions: list[dict], confirm: list[dict]) -> dict:
    """A7. Of two level at the top, the one named in every asking of first place is first, whichever was listed
    first. The order (`tally`) with the two changed over when they are a level pair, first place was asked again (a
    confirming reply counts as an asking) and every asking names the second-listed on a basis that counts; else the
    order as it was. Pairs and pairs won stay as the first askings gave them, and `first_place` of the new order
    then records that it was named in every asking. Three or more level at the top are not asked again (the caller)."""
    order = t.get("order") or []
    if order[:2] not in (t.get("level") or []):  # a level group holds two or more (`tally`)
        return t
    x, y = order[:2]
    top = top_askings(order, decisions, confirm)
    if not top["fresh"] or any(not (d.get("counts") and d.get("winner") == y) for d in top["rows"]):
        return t
    return {**t, "order": [y, x] + order[2:], "level": [[y, x] if g == [x, y] else g for g in t["level"]]}


ORDER_WORDS = "pairs won, then the pairs won among those level; what is still level keeps the earlier order"  # A7


def left_out_words(f: dict) -> str:
    """A7. The replies of the top pair that were not counted as askings, in one sentence; "" when all were."""
    u, r = f.get("unread") or 0, f.get("repeats") or 0
    parts = [f"{u} repl{'y' if u == 1 else 'ies'} that gave no choice (unreadable, or naming neither of the two)"] if u else []
    if r:
        parts.append(f"{r} " + ("" if u else f"repl{'y' if r == 1 else 'ies'} ") + "that repeated an earlier reply word for word")
    return "Left out of this count: " + ", ".join(parts) + "." if parts else ""


def lead_words(first: dict, order: list[str], nm=str) -> str:
    """A7. Who leads among the mechanisms that were compared, as the askings of the top pair went: two "lead" when
    they are not separated, one "is first" when every asking named it, and one "is listed first" when the decision
    makes no statement about that pair (the order put it there; nothing confirmed it)."""
    f = first or {}
    if f.get("pair") and not f.get("firm"):
        return f"{nm(f['pair'][0])} and {nm(f['pair'][1])} lead"
    return f"{nm(order[0])} is first" if f.get("firm") else f"{nm(order[0])} is listed first"


def first_rows(decision: dict) -> list[dict]:
    """A7. The askings of first place of a decision that states one (`top_askings` of its top pair), else none."""
    f = (decision or {}).get("first") or {}
    if len(f.get("pair") or []) < 2:
        return []
    return (top_askings(f["pair"], decision.get("decisions"), decision.get("confirm")) or {}).get("rows") or []


def first_place_flips(decision: dict) -> dict[str, dict]:
    """For each of the top two: the first asking in which the PI chose it, which carries what the PI said would make
    it choose the other (seats are named in words by the caller). An asking the bench rule decided (E11) is listed
    under the mechanism the PI chose there, not the one it went to: the "flip" is the PI's, about its own choice."""
    out = {}
    for d in first_rows(decision):
        who = (d.get("chose") or {}).get("winner") or d.get("winner")
        if d.get("counts") and d.get("flip") and who not in out:
            out[who] = d
    return out


def ruled_choice(rows: list[dict], nm, on=str) -> str:
    """E11. What the PI chose in the askings of one pair that the bench rule decided, as a clause: whom, on which
    bases that held (`on` words a basis; of several askings, the bases between them), and that it named no evidence
    against the bench-backed mechanism. "" when the rule decided none of them."""
    rows = [d for d in rows or [] if d.get("rule")]
    if not rows:
        return ""
    bases = list(dict.fromkeys(g for d in rows for g in (d.get("chose") or {}).get("basis") or []))
    bare = sum(1 for d in rows if not (d.get("chose") or {}).get("basis"))  # of several askings, those with none
    how = (("on " if len(rows) == 1 else "between them on ") + "; ".join(on(g) for g in bases)
           + (f"; in {bare} of them on no basis the material carries" if bare else "") if bases
           else "on no basis the material carries")
    return (f"the PI chose {nm((rows[0].get('chose') or {}).get('winner'))} ({how}) and named no evidence against "
            f"{nm(rows[0].get('winner'))} that the material carries")


def ruled_split(one: dict | None, two: dict | None, nm, on=str, again: bool = False) -> str:
    """E11, A6. A pair left split or undecided in which the bench rule decided an asking, one sentence per asking:
    where it went and what the PI chose there. In such a split pair the PI chose the same mechanism twice, so "the
    two askings named different winners" would be untrue. For the pair at the top once first place counted a
    further asking of it (`asked_again`), the two are "the first two askings of this pair". "" when the rule decided
    neither asking: the pair's line then reads as before."""
    rows = [one or {}, two or {}]
    if not any(d.get("rule") for d in rows):
        return ""

    def went(d):
        if d.get("rule"):
            return f"went to {nm(d.get('winner'))} by the bench rule: in that asking {ruled_choice([d], nm, on)}"
        if d.get("counts"):  # the PI's own choice beside an asking of the rule's: it stands on evidence, never on
            # argument alone (a choice against the bench-backed mechanism on argument alone is the rule's)
            return f"stands as the PI chose it: {nm(d.get('winner'))}, on " + "; ".join(on(g) for g in d.get("basis") or [])
        return "decided nothing: no choice on a basis that counts"
    one_of, other = "One asking", "The other"
    if again:
        one_of, other = "One of the first two askings of this pair", "The other of the two"
    return f"{one_of} {went(rows[0])}. {other} {went(rows[1])}."


def ruled_words(first: dict, rows: list[dict], nm, on=str) -> str:
    """E11, Q2. The askings of first place the bench rule decided, in two sentences: what the PI chose there and on
    what, and why those askings went to the other mechanism, with the PI's choice named as its rival. "" when the
    rule decided none."""
    ruled = [d for d in rows or [] if d.get("rule")]
    if not ruled:
        return ""
    w, lost = nm(ruled[0].get("winner")), nm((ruled[0].get("chose") or {}).get("winner"))
    return (f"In {len(ruled)} of the {(first or {}).get('askings', 0)} askings {ruled_choice(ruled, nm, on)}. The "
            f"researcher's bench result supports {w} and not {lost}, and what speaks for another mechanism does not put "
            f"it ahead of the one the bench result supports, so {'that asking' if len(ruled) == 1 else 'those askings'} "
            f"went to {w}, and {lost} is its rival.")


READER_WORDS = {"comparator": "the comparator reader", "timeline": "the timeline keeper", "clinician": "the clinician"}
COUNT_SAYS = ("The count of askings says that the comparison came out the same each time it was asked, not that the "
              "mechanism is right.")  # E12


def backed_words(decision: dict, nm=str) -> list[str]:
    """E11. One sentence for each seated mechanism the researcher's bench result supports (`backing`): which
    mechanism, on which sentence of the note, whether the result was tied to it at seating, and which readers gave a
    reading of the note for it that counts, or that none did. For the decision's text (the answer's material) and
    for the report, so in the reader's words: nobody outside the build knows what "the seating" is. [] for a
    decision saved before the note was tied at seating (no contender keeps a "tied"): what was not recorded is not
    said."""
    d = decision if isinstance(decision, dict) else {}
    cs = [c for c in d.get("contenders") or [] if isinstance(c, dict)]
    if not any("tied" in c for c in cs):
        return []
    held, out = tied(cs), []

    def quoted(sentences):
        return "; ".join(f'"{s}"' for s in _once(sentences))
    for c in cs:
        rows = backing(c.get("key"), d.get("readings"), held)
        if not rows:
            continue
        seat, read = [r["sentence"] for r in rows if r["by"] == "seating"], [r for r in rows if r["by"] != "seating"]
        who = list(dict.fromkeys(READER_WORDS.get(r["by"], r["by"] or "a reader") for r in read))
        who = " and ".join(x for x in (", ".join(who[:-1]), who[-1] if who else "") if x)
        head = f"The researcher's bench result supports {nm(c.get('key'))}: "
        if seat:
            out.append(f"{head}it was tied to that mechanism when the mechanisms were seated, before any role argued, "
                       f"on {quoted(seat)}"
                       + (f"; {who} read the lab results for it too." if read else
                          "; no reader gave a reading of the lab results for it that counts." if "readings" in d else "."))
        else:
            on = quoted(r["sentence"] for r in read)
            out.append(f"{head}{who} read the lab results for it" + (f", on {on}" if on else "")
                       + "; no result was tied to it when the mechanisms were seated.")
    return out


def _rests_on_one(passage, sentences) -> bool:
    """E12. Whether a passage rests on one of these sentences: the same words, a part of it, or a longer passage
    that holds it (whole words in a row, by `_plain`)."""
    p = _plain(passage)
    return bool(p) and any(t and (f" {p} " in f" {t} " or f" {t} " in f" {p} ") for t in (_plain(s) for s in sentences))


def left_open(scope, say=str) -> str:
    """E12. A reader's three statements about a bench result, written out: the system it was seen in, its design
    with what that design shows (`DESIGNS`), and what it does not show in this disease. A statement the reader left
    out is "not given"; one it gave and code did not keep is "not kept", with why (`_scope`); the system or the
    design it gave as not stated is "not stated in the lab results". From the saved record, whatever it holds: a
    value that is no text, and a design that is none of the three words, is written as not given."""
    s = scope if isinstance(scope, dict) else {}
    lost = s.get("dropped") if isinstance(s.get("dropped"), dict) else {}

    def part(k):
        v = s.get(k) if isinstance(s.get(k), str) else ""
        if v == NOT_STATED:
            return "not stated in the lab results"
        v = (f"{v.replace('_', ' ')} ({DESIGNS[v]})" if v in DESIGNS else "") if k == "design" else say(v).strip().rstrip(".;, ")
        return v or (f"not kept ({lost[k]})" if lost.get(k) else "not given")
    return f"seen in: {part('system')}. Design: {part('design')}. Not shown in this disease: {part('not_shown')}."


def first_named(decision: dict) -> tuple[list[dict], list[dict]]:
    """E12, A7. The askings of a stated first place that went to the first mechanism, in two lists: those in which the
    PI named it, and those the bench rule gave it (E11: the PI chose the other there, so such an asking is never
    counted or written as the PI naming the first). Two empty lists where the decision states no first place."""
    d = decision or {}
    f = d.get("first") or {}
    if not f.get("firm") or len(f.get("pair") or []) < 2:
        return [], []
    rows = [r for r in first_rows(d) if r.get("counts") and r.get("winner") == f["pair"][0]]
    return [r for r in rows if not r.get("rule")], [r for r in rows if r.get("rule")]


def rests_on(decision: dict, nm=str, on=str, say=str) -> list[str]:
    """E12. What a stated first place rests on, as sentences the decision's text and the report both print (`nm`
    names a mechanism, `on` words a basis, `say` puts a role's sentence in words). First: the bases kept in the
    askings in which the PI named the first mechanism, each with the number of askings it was kept in, and how many
    askings the bench rule gave it (`first_named`). Then what that count is: the comparison came out the same each
    time it was asked, which is not the mechanism being right. Then, where the bench note is among the bases (the PI
    kept it, or the bench rule decided an asking): for each reader with a reading that counts and rests on the note,
    for the first mechanism or against the second's involvement (the two readings the bench basis holds on, `_has`),
    what it said the bench result leaves open (`left_open`), with the passage the statements describe; or that it
    did not say. Then (E11) a reading that rests on a sentence tied to the first mechanism at seating, on a part of
    it or on a longer passage that holds it, whichever mechanism and aspect the reader wrote it under: its statements
    describe the same experiment, so they are given, with that mechanism named and how the reader read the passage
    there ("against" on what is specific to the disease is written as shared with the comparator, which it is, and
    not as against the mechanism: A4, E6). Per reader one reading: one for the first before one against the second
    before one of the third kind, and of several the first that keeps a statement (`says`), else the first with a
    statement that was not kept. And that no reader read the note so, when the basis came from the tie at seating or
    from the first's advocate's brief alone; or, where a reader did and its passage was not found, that its reading
    does not count. A decision saved without its readings says nothing of the readers. [] where the decision states
    no first place: no order, nothing confirmed, or the top two not separated."""
    d = decision or {}
    own, ruled = first_named(d)
    if not own and not ruled:
        return []
    x, y = d["first"]["pair"][:2]
    n = len(own) + len(ruled)
    kept = {g: sum(1 for r in own if g in (r.get("basis") or [])) for g in BASES}
    bases = ", ".join(f"{on(g)} (in {c})" for g, c in kept.items() if c)
    by_rule = "by the bench rule, on the researcher's bench result."
    if not ruled:
        out = [f"In the {n} askings that named {nm(x)}, the bases kept were {bases}."]
    elif own:
        out = [f"In the {len(own)} of {n} askings in which the PI named {nm(x)}, the bases kept were {bases}; the other"
               + ("" if len(ruled) == 1 else f" {len(ruled)}") + f" went to it {by_rule}"]
    else:
        out = [f"The PI named {nm(x)} in none of the {n} askings: all went to it {by_rule}"]
    out.append(COUNT_SAYS)
    if not (kept["bench"] or ruled) or "readings" not in d:
        return out
    read: dict[str, list[dict]] = {}
    live = [r for r in d.get("readings") or [] if r.get("counts") and r.get("by") == "bench"]
    two = ([r for r in live if r.get("key") == x and r.get("reading") == "for"]
           + [r for r in live if r.get("key") == y and r.get("reading") == "against" and r.get("aspect") != "specific"])
    held = tied(d.get("contenders")).get(x) or []  # E11: the sentences tied to the first mechanism at seating
    seated = f"the result tied to {nm(x)} when the mechanisms were seated"
    other = [r for r in live if not any(r is q for q in two) and _rests_on_one(r.get("passage"), held)]
    for r in two + other:
        read.setdefault(r.get("reader") or "", []).append(r)
    for who, rows in read.items():
        r = next((r for r in rows if says(r.get("scope"))), None) or next(
            (r for r in rows if isinstance(r.get("scope"), dict) and r["scope"].get("dropped")), rows[0])
        reader = READER_WORDS.get(who, who or "a reader")
        against = r.get("reading") == "against"
        if any(r is q for q in other):  # written under another mechanism or aspect: said, with how it was read there
            # a reading that counts is for or against; "against" on "specific" is shared with the comparator
            how = (f"under {nm(r.get('key'))} as shared with the comparator, not against its involvement"
                   if against and r.get("aspect") == "specific" else
                   f"{'against' if against else 'for'} {nm(r.get('key'))}")
            if isinstance(r.get("scope"), dict) and (says(r["scope"]) or r["scope"].get("dropped")):
                out.append(f"What the bench result leaves open, as {reader} gave it"
                           + (f" of the passage \"{r['passage']}\"" if r.get("passage") else "")
                           + f", from {seated}, which it read {how}: {left_open(r['scope'], say)}")
            else:
                out.append(f"{reader[0].upper()}{reader[1:]} read the bench result {how}, on a passage from {seated}, "
                           "and did not say what it leaves open.")
            continue
        if isinstance(r.get("scope"), dict) and (says(r["scope"]) or r["scope"].get("dropped")):
            out.append(f"What the bench result leaves open, as {reader} gave it"
                       + (f" of the passage \"{r['passage']}\"" if r.get("passage") else "")
                       + (f", which it read against {nm(y)}" if against else "") + f": {left_open(r['scope'], say)}")
        else:
            out.append(f"{reader[0].upper()}{reader[1:]} read the bench result "
                       + (f"against {nm(y)}" if against else "for it") + " and did not say what it leaves open.")
    if not read:
        # a reader that read the note so, with a passage that was not found or with none, gave a reading, which does
        # not count. In any write-up: the pooled readings keep the first row where none counts, which can be another
        # write-up's "silent", so what the reader gave as known in each is read as well (`quotes`, with the aspects)
        def aimed(key, reading, aspects):  # for the first, or against the second other than as shared ("specific")
            return (key == x and reading == "for") or (
                key == y and reading == "against" and set(aspects) - {"specific"})
        gave = [(r.get("reader"), r.get("key"), r.get("reading"), [r.get("aspect")]) for r in d.get("readings") or []
                if r.get("by") == "bench" and not r.get("counts") and str(r.get("note") or "").startswith(NO_PASSAGE)]
        gave += [(q.get("reader"), q.get("key"), q.get("reading"), q.get("aspects") or [])
                 for q in d.get("quoted") or []
                 if q.get("by") == "bench" and not q.get("passage") and str(q.get("why") or "").startswith(NO_PASSAGE)]
        lost = list(dict.fromkeys(READER_WORDS.get(who or "", who or "a reader") for who, key, reading, aspects in gave
                                  if aimed(key, reading, aspects)))
        if lost:
            out.append(f"No reading of the bench result for it or against {nm(y)} counts: {' and '.join(lost)} gave "
                       "one, with no passage that is found in the lab results. None said what the result leaves open.")
        else:
            out.append(f"No reader read the bench result for it or against {nm(y)}, so none said what it leaves open.")
    return out


def ruled_objections(decisions: list[dict], confirm: list[dict] | None = None, order: list[str] | None = None
                     ) -> list[str]:
    """E11. For the run's log, one line per pair of mechanisms: how many askings the bench rule decided, for which
    mechanism and against which choice of the PI (by key, as every objection names a mechanism). It counts what the
    decision counts: the replies that stand (`latest_replies`) and, for the pair at the top of `order`, the
    confirming replies that are askings (`top_askings`). A reply that a later asking replaced, or a repeat, is none;
    neither is a reply of the rule's that left the standing reply in its place (`_stays`): the pair is then decided
    by the PI's own choice, and that reply stays in the record with its mark."""
    stand = list(latest_replies(decisions).values())
    rows = (top_askings(order, decisions, confirm) or {}).get("rows") or []
    n: dict[tuple, int] = {}
    for d in stand + [x for x in rows if all(x is not y for y in stand)]:
        if d.get("rule"):
            k = (d.get("winner"), (d.get("chose") or {}).get("winner"))
            n[k] = n.get(k, 0) + 1
    return [f"The bench rule decided {c} asking{'' if c == 1 else 's'} of {w} against {lost}: the PI chose {lost} there "
            f"and named no evidence against {w} that the material carries, and the bench result supports {w} and not "
            f"{lost}, so {'that asking' if c == 1 else 'those askings'} went to {w}." for (w, lost), c in n.items()]


FOUND = "What was found in papers"  # Q9: the heading claims no response; the writer reads the passage
CANNOT_SAY = "this run cannot say whether a response to a treatment is reported"
NO_REASON = "none is left (it gave none, or the checks kept none of its sentences)."  # E11: of the PI's reason, its "flip"
_PAPER = ("literature", "clinical")  # a passage found in a paper; the bench note is a dish or a mouse, no patient


def _plain(passage) -> str:
    """A passage as it is compared with another: its words, whatever the case, the spacing and the punctuation."""
    return " ".join(re.sub(r"[\W_]+", " ", str(passage or "").lower()).split())


def reported_lines(decision: dict, nm=str, say=str) -> list[str]:
    """Q9. What the roles quoted from papers, for the answer's writer. A treatment "reported to work" can come from
    nowhere else, and the writer is shown no passage otherwise. Listed: every passage the clinician quoted in any of
    its write-ups and code found in a paper (`quotes`), with the mechanism it was quoted under and how the clinician
    read it for that mechanism, its readings for or against before its silent ones; then each step that an advocate
    gave as a clinical response and whose passage was found in a paper. A passage is listed once: where one holds
    another (the same sentence cut differently) the longer is listed, of two that are the same the first; the line
    listed then names every other mechanism the passage was quoted under and how it was read there ("also quoted as
    against ...; as silent on ...; as a step of ..."), with the clinician's sentence where the reading was for or
    against, so that one line for a passage loses no reading of it. Whether a
    passage reports patients responding to a treatment is the writer's to read: a reading or a step is about a
    mechanism, not about a drug, and a report that patients respond seldom tells two mechanisms apart, so the
    clinician reads it as silent on the mechanism. Not listed: a passage found in the bench note, a step given as
    literature, another reader's passage.
    A gap is said, because "none quoted" and "cannot tell" are different statements: the decision names no seated
    mechanism; no reading of the clinician could be used; a seated mechanism has none; in any write-up the clinician
    gave something as known and its passage was not found or none was quoted, or gave a reading for or against on
    these data that cites no result of this run; an advocate gave a step as a clinical response and its passage was
    not found. With lines listed, a gap is one more line; with none, the one line says that the run cannot say, and
    why. With no lines and no gap the line says that no passage found in a paper was quoted (whether the clinician
    searched is not checked). Nothing for a decision saved without its readings or without what its readers quoted,
    which cannot know."""
    d = decision or {}
    if "readings" not in d or "quoted" not in d:
        return []
    own = [r for r in d.get("readings") or [] if r.get("reader") == "clinician"]
    said = [q for q in d.get("quoted") or [] if q.get("reader") == "clinician"]
    steps = [(k, st) for k, b in (d.get("briefs") or {}).items() for st in (b or {}).get("steps") or []]

    def cited(x):
        return f" ({', '.join(x['ids'])})" if x.get("ids") else ""

    def keys(ks):
        return ", ".join(nm(k) for k in dict.fromkeys(ks))
    found = [q for q in said if q.get("passage") and q.get("by") in _PAPER]
    # a row: the passage, what it stands under (how it was read, the mechanism), that in words, the words after it
    aimed = [q for q in found if q.get("reading") in ("for", "against")]
    rows = [(q["passage"], (q["reading"], q.get("key")), f"{q['reading']} {nm(q.get('key'))}", say(q.get("text")),
             cited(q)) for q in aimed]
    rows += [(q["passage"], ("silent", q.get("key")), f"silent on {nm(q.get('key'))}", say(q.get("text")), cited(q))
             for q in found if q not in aimed]
    rows += [(st["passage"], ("step", k), f"a step of {nm(k)} that its advocate gave as a clinical response",
              say(st.get("step")), cited(st))
             for k, st in steps if st.get("known_by") == "clinical" and st.get("passage")]
    plain = [f" {_plain(row[0])} " for row in rows]
    keep = [i for i in range(len(rows))  # one passage, one line: the longer cut, else the first
            if not any(j != i and plain[i] in plain[j] and (plain[i] != plain[j] or j < i) for j in range(len(rows)))]
    also = {i: {} for i in keep}  # what else a listed passage was quoted under: said on its line, each once
    for j, (_, under, head, text, _) in enumerate(rows):
        i = next((i for i in keep if plain[j] in plain[i]), j)
        if i != j and under != rows[i][1]:
            sentence = text.rstrip(". ") if under[0] in ("for", "against") else ""  # a silent reading says nothing (A1)
            also[i].setdefault(under, f"as {head}" + (f": {sentence}" if sentence else ""))
    lines = [(f"- {rows[i][2]}: {rows[i][3]} \"{rows[i][0]}\"{rows[i][4]}"
              + (f"; also quoted {'; '.join(also[i].values())}" if also[i] else "")) for i in keep]
    seats = [c.get("key") for c in d.get("contenders") or []]
    unread = [k for k in seats if all(r.get("key") != k for r in own)]
    unfound = [q.get("key") for q in said if q.get("by") in KNOWN and not q.get("passage")]
    bare = [q.get("key") for q in said if q.get("by") == "data"]
    lost = [k for k, st in steps if str(st.get("note") or "").startswith(SAID_KNOWN.format("clinical"))]
    why = ((["the decision names no seated mechanism"] if not seats else [])
           + (["no reading of the clinician could be used"] if not own else [])
           + ([f"the clinician gave no reading for {keys(unread)}"] if own and unread else [])
           + ([(f"what the clinician gave as known on {keys(unfound)} could not be found (a quoted passage was not found, "
                "or none was quoted)")] if unfound else [])
           + ([f"a reading of the clinician for or against {keys(bare)} cites no result of this run"] if bare else [])
           + ([f"the passage of a step that the advocate of {keys(lost)} gave as a clinical response was not found"]
              if lost else []))
    if lines:
        return ([(f"{FOUND} (the passages the clinician quoted from a paper in any of its write-ups, each with the mechanism "
                  "it was quoted under and how the clinician read it for that mechanism, and the steps an advocate gave as a "
                  "clinical response, each with the passage found; a passage is listed once, and \"also quoted as\" "
                  "then names every other mechanism it was quoted under and how it was read there; whether a passage "
                  "reports patients with this disease responding to a treatment is read from the passage):")] + lines
                + ([f"This list may be incomplete: {'; '.join(why)}."] if why else []))
    if why:
        return [f"{FOUND}: {CANNOT_SAY}: {'; '.join(why)}."]
    return [(f"{FOUND}: the clinician gave a reading for every mechanism seated and quoted no passage found in a paper, and "
             "no advocate gave a passage found in a paper as a clinical response.")]


def unreported(decision: dict) -> bool:
    """Q9. Whether the decision's lines on what was found in papers say that this run cannot say whether a response
    to a treatment is reported. The answer's writer is then told to say so, and only then are those words no hedge
    (`inv.check_question_answers`). False when no decision was made: the writer is shown no such line."""
    return bool(decision) and any(CANNOT_SAY in line for line in reported_lines(decision))


def asked_again(decision: dict, a: str, b: str) -> bool:
    """E11. Is this the pair at the top, and did first place count a further asking of it (A7)? Its own line then
    speaks of "the first two askings": first place counts every asking of the pair (the two that stand, then the
    confirming ones), the pair's line only those two. Confirming replies that were no asking (unread, or a repeat
    word for word) leave the pair's two askings the only ones, and the line says "one asking", "the other"."""
    d = decision or {}
    if set((d.get("first") or {}).get("pair") or []) != {a, b}:
        return False
    return bool((top_askings(d.get("order"), d.get("decisions"), d.get("confirm")) or {}).get("fresh"))


def asking_words(again: bool) -> tuple[str, str, str, str]:
    """E11. How a pair's line names its two askings: (both, one of them, the other, the other asking)."""
    if again:
        return ("both of the first two askings of this pair", "one of the first two askings of this pair",
                "the other of the two", "the other of the first two askings of this pair")
    return "both askings of this pair", "one asking of this pair", "the other", "the other asking of this pair"


def cited_ids(decision: dict) -> set[str]:
    """Every result id the decision's roles cite: the briefs' steps and data, the readings and their controls, the
    challenge, and what a write-up cited with something it quoted that the decision keeps for the answer's writer
    (Q9: the writer is shown that passage, and its figures are then a source for the answer's number check, A7)."""
    ch = decision.get("challenge") or {}
    briefs = (decision.get("briefs") or {}).values()
    rows = [x for b in briefs for x in (b.get("steps") or []) + (b.get("data_for") or [])]
    rows += list(decision.get("readings") or []) + list(decision.get("quoted") or []) + [ch]
    return ({i for x in rows for i in x.get("ids") or []}
            | {str(x["control"]["id"]) for x in rows if (x.get("control") or {}).get("id")})


def own_counts(decision: dict) -> str:
    """A7. The decision's own counts, as a source for the answer's number check: how many mechanisms were seated,
    compared, not heard and not seated, each place, the pairs put to the PI and won, and how the askings of first
    place went (with those the bench rule decided, and those it did not: E11; of a stated first place these two are
    the askings the rule gave the first mechanism and those in which the PI named it, and the askings each basis was
    kept in are counted too: E12, `rests_on`). The roles' sentences are no part of it."""
    d = decision or {}
    if not (d.get("order") or d.get("unheard") or d.get("pairs")):
        return ""
    f, order, out = d.get("first") or {}, d.get("order") or [], d.get("unheard") or []
    won = list((f.get("won") or {}).values())
    ns = [len(d.get("contenders") or []), len(order), len(out), len(order) + len(out), len(d.get("unseated") or []),
          len(d.get("pairs") or []), *range(1, len(order) + 1), *(d.get("wins") or {}).values(), f.get("askings") or 0,
          *won, (f.get("askings") or 0) - sum(won), f.get("story_alone") or 0, f.get("unread") or 0, f.get("repeats") or 0,
          f.get("ruled") or 0, (f.get("askings") or 0) - (f.get("ruled") or 0)]
    own, ruled = first_named(d)
    if own or ruled:  # E12: the askings in which the PI named the first, and those each basis was kept in
        ns += [sum(1 for r in own if g in (r.get("basis") or [])) for g in BASES]
    return " ".join(str(n) for n in sorted({n for n in ns if n >= 0}))


def mechanism_text(c: dict, brief: dict, readings: list[dict]) -> str:
    """One mechanism as the PI sees it in a pair: whether the bench result supports it (a line that begins
    "Bench-backed:", E11), its advocate's brief (each step FOUND or argued) and the readers' readings (each COUNTS or
    not, with why not)."""
    brief = brief or {}
    # E11: code says which mechanism the bench result supports, so that the PI does not have to work it out from the
    # readers' rows: the sentences the seating tied to it and those a reader read for it, each once
    backed = backing(c.get("key"), readings, {c.get("key"): c.get("tied") or []})
    on = "; ".join(f'"{s}"' for s in _once(r["sentence"] for r in backed))
    L = [f"{c.get('title', '')}", c.get("summary") or "",
         ("Bench-backed: the researcher's bench result supports this mechanism" + (f", on {on}" if on else "") + ".")
         if backed else "",
         f"Strongest version: {brief.get('version') or '(no brief)'}"]
    for s in brief.get("steps") or []:
        tag = (f"FOUND, {s['known_by']}: \"{s['passage']}\"" if s["known_by"] in KNOWN else
               "argued" + (f" ({s['note']})" if s.get("note") else ""))
        L.append(f"- step: {s['step']} [{tag}]" + (f" ({', '.join(s['ids'])})" if s.get("ids") else ""))
    L += [f"- data for it: {d['what']} ({', '.join(d['ids'])})" for d in brief.get("data_for") or []]
    L += [f"{k}: {brief[f]}" for k, f in (("Bridge", "bridge"), ("Prediction", "prediction"), ("Test", "test"))
          if brief.get(f)]
    for r in readings or []:
        if r.get("key") != c.get("key"):
            continue
        mark = "does not count" + (f": {r['note']}" if r.get("note") else "")
        if r.get("counts"):
            mark = ("COUNTS as shared with the comparator, not against its involvement"
                    if r.get("aspect") == "specific" and r.get("reading") == "against" else "COUNTS")
        L.append(f"- {r['reader']}, {r['aspect']}: {r['reading']} [{mark}; by {r.get('by')}] {r.get('text', '')}"
                 + (f" \"{r['passage']}\"" if r.get("passage") else "")
                 + (f" ({', '.join(r['ids'])})" if r.get("ids") else ""))
    return "\n".join(x for x in L if x)


def names(decision: dict) -> dict[str, str]:
    """Q8. What each contender is called in text a reader sees: its circuit ("circuit 2"), or its title in quotes
    (shortened at a word). Two that would read the same are told apart: a read-out mechanism by its entry id, a
    circuit by its title. Never the seat label, and never an empty or missing value: a circuit without a rank goes by
    its title, a mechanism without a title by its entry."""
    seats = {c["key"]: c for c in (decision or {}).get("contenders") or []}
    out, quoted = {}, {}
    for k, c in seats.items():
        t = re.sub(r"^Rank \d+[.:]\s*", "", _s(c.get("title"), 300)).rstrip(" .")  # an earlier stage's rank is no name
        quoted[k] = '"' + (t if len(t) <= 70 else t[:71].rsplit(" ", 1)[0].rstrip(" ,;:") + "…") + '"' if t else ""
        if c.get("source") == "circuit" and c.get("rank") is not None:
            out[k] = f"circuit {c['rank']}"
        elif t:
            out[k] = quoted[k]
        else:
            out[k] = f"the mechanism of entry {c['entry']}" if c.get("entry") else "an unnamed mechanism"
    same = [n for n in out.values() if list(out.values()).count(n) > 1]

    def apart(k, n):
        if n not in same:
            return n
        if seats[k].get("entry"):
            return f"{n} ({seats[k]['entry']})"
        return f"{n} ({quoted[k]})" if quoted[k] and quoted[k] != n else n
    return {k: apart(k, n) for k, n in out.items()}


def _labels(named: dict[str, str]) -> str:
    """The seat labels of one decision as a pattern: whole labels only, in any case, with a space or a hyphen
    allowed between the letters and the number."""
    alts = []
    for k in sorted(named, key=len, reverse=True):
        m = re.fullmatch(r"([A-Za-z]+)(\d+)", k)
        alts.append(f"{re.escape(m.group(1))}[ -]?{m.group(2)}" if m else re.escape(k))
    return "(?<![A-Za-z0-9])(?:" + "|".join(alts) + ")(?![A-Za-z0-9])"


# How the PI names the two seats of one asking: "mechanism 1", "mechanisms 1 and 2", "the first mechanism".
_PAIR = (r"\bmechanisms (?P<m1>[12]) (?P<join>and|or) (?P<m2>[12])\b|\bmechanism (?P<one>[12])\b"
         r"|\bthe (?P<nth>first|second) mechanism\b")


def _in_words(text, named: dict[str, str], pair: dict | None = None) -> str:
    """One pass over a role's sentence: a name that was put in is never read again, so a title that itself holds a
    label or "mechanism 1" stays as it was written."""
    by = {_label(k): v for k, v in named.items()}
    seat = {"1": (pair or {}).get("a"), "2": (pair or {}).get("b"), "first": (pair or {}).get("a"),
            "second": (pair or {}).get("b")}
    parts = ([f"(?P<seat>{_labels(named)})"] if named else []) + ([_PAIR] if pair else [])
    if not parts:
        return str(text or "")

    def put(m):
        g = m.groupdict()
        if g.get("seat"):
            return by.get(_label(g["seat"]), m.group())
        if g.get("m1"):
            a, b = named.get(seat[g["m1"]]), named.get(seat[g["m2"]])
            return f"{a} {g['join']} {b}" if a and b else m.group()
        return named.get(seat[g.get("one") or g["nth"].lower()], m.group())
    return re.sub("|".join(parts), put, str(text or ""), flags=re.IGNORECASE)


def in_words(text, named: dict[str, str]) -> str:
    """Q8. A role's sentence with every seat label of this decision replaced by the contender's name, also in a
    range ("SEAT1-SEAT3") and a compound ("SEAT2-specific"). Nothing else is touched: K5, M1 and C3 are biology."""
    return _in_words(text, named)


def pair_in_words(text, reply: dict, named: dict[str, str]) -> str:
    """Q8. A pair's reason as a reader can follow it: the PI saw the two as "mechanism 1" and "mechanism 2" (the
    seats of that asking); here each is named, together with any seat label, in one pass."""
    return _in_words(text, named, {"a": reply.get("a"), "b": reply.get("b")})


def as_seen(named: dict[str, str], a: str, b: str) -> dict[str, str]:
    """A6, Q8. The names one asking of a pair is written in, a in the first seat: the two are "mechanism 1" and
    "mechanism 2" (the PI is not told which is a circuit, or which was seated first); any other goes by its name."""
    return {**named, a: "mechanism 1", b: "mechanism 2"}


_WENT = {"for_leader": ("for", "leader"), "for_rival": ("for", "rival"), "against_leader": ("against", "leader")}


def challenge_as_seen(challenge: dict, a: str, b: str, named: dict[str, str]) -> str:
    """A6, Q8. The challenger's test that counts, as the PI is shown it when a pair is asked again (a in the first
    seat): in sentences, the mechanisms named as in that asking, no seat label and no word of the form."""
    ch, seen = challenge or {}, as_seen(named, a, b)

    def nm(k):
        return seen.get(k) or "another mechanism"

    def say(x):
        return in_words(x, seen)
    way, whom = _WENT.get(ch.get("result"), ("", ""))
    ids = f" ({', '.join(ch['ids'])})" if ch.get("ids") else ""
    c = ch.get("control") or {}
    lines = [f"It was aimed at {nm(ch.get('leader'))}, the mechanism then listed first, and was made for {nm(ch.get('rival'))}.",
             level_then_words(ch, nm),
             f"What the challenger noticed: {say(ch.get('observation'))}" if ch.get("observation") else "",
             f"The test: {say(ch.get('test'))}" if ch.get("test") else "",
             (f"The result went {way} {nm(ch.get(whom))}" if way else "The result")
             + (f": {say(ch['text'])}" if ch.get("text") else ".") + ids,
             (f"Its positive control: {c['id']}, {say(c.get('shows'))} (known by {c.get('known_by')})." if c.get("id") else "")]
    return "\n".join(x for x in lines if x)


def level_then_words(challenge: dict, nm=str) -> str:
    """A5. Said wherever the challenger's test is reported, when the top of the order was level as the challenger
    ran: no mechanism led, and the one it was aimed at was the first-listed of those level. "" when one led (and
    for a challenge saved before 9 Dec 2026, which does not say)."""
    ch = challenge or {}
    others = [nm(k) for k in ch.get("level") or []]
    if not others:
        return ""
    return (f"No mechanism led at the time: {nm(ch.get('leader'))} was level with {and_words(others)} (the pairs had not ordered "
            f"them), and the challenger was aimed at {nm(ch.get('leader'))} because it was listed first among them.")


def challenge_went(challenge: dict, nm) -> str:
    """A5, Q8. Which way the challenger's test went, for the answer's writer and the reader: in words, the mechanism
    by the name `nm` gives it, never the word of the challenger's form. "" when the test was not run or the write-up
    does not say."""
    ch = challenge or {}
    way, whom = _WENT.get(ch.get("result"), ("", ""))
    return f"the result went {way} {nm(ch.get(whom))}" if way else ""


def lost_again_words(decision: dict) -> str:
    """A7. Said with the challenger's test when it counted and no order was left. Only the leader's pair with the
    challenger's rival is asked again, so when no pair is won afterwards, that pair was the one that had been won."""
    d = decision or {}
    if d.get("order") or not (d.get("challenge") or {}).get("counts"):
        return ""
    return ("The pair of these two was then put to the PI again with this test in front of it and was not won; it had "
            "been the only pair won, so no order was left.")


def fit_lines(text: str, cap: int, what: str = "the decision") -> tuple[str, int]:
    """A7, Q7. A text of lines within a length, never cut inside a line and never in silence: whole when it fits;
    otherwise the lines that fit, the first always (also when it alone is longer than the length), and a last line
    that says how many are missing. A text of one line has no place to be cut and is given whole. Returns (the
    text, the lines left out)."""
    if len(text) <= cap:
        return text, 0
    lines = text.split("\n")

    def cut(k):
        n = len(lines) - k
        return "\n".join(lines[:k] + [(f"[{n} more line{'' if n == 1 else 's'} of {what} {'is' if n == 1 else 'are'} "
                                       f"not shown here for want of room]")])
    if len(lines) < 2:
        return text, 0
    keep = next((k for k in range(len(lines) - 1, 1, -1) if len(cut(k)) <= cap), 1)
    return cut(keep), len(lines) - keep


def no_order_words(decision: dict) -> str:
    """A7. Why a decision has no order, in one sentence: the mechanisms were compared and no pair was won, or fewer
    than two advocates could be heard (so no pair was asked)."""
    n = len((decision or {}).get("pairs") or [])
    if n == 1:
        return ("No order was decided: the mechanisms were compared, and the one pair put to the PI was not won (it "
                "came out undecided or split).")
    if n:
        return (f"No order was decided: the mechanisms were compared, and none of the {n} pairs put to the PI was won "
                f"(every pair came out undecided or split).")
    return "No order was decided: fewer than two advocates could be heard."


def place_entries(entries: list[dict], decision: dict) -> list[dict]:
    """A8. Each entry whose mechanism was seated gets its place in the order: {"place": n, "of": how many heard};
    place None when it was seated and not heard; place None with "heard" when it was heard and no order was decided
    (fewer than two heard, or no pair won). When first place is not separated (A7) the places of both mechanisms of that pair carry
    "tied". Mechanisms the pairs did not order (`level_of`) carry the one place they hold between them and "level":
    [its first place, its last]. A place the entries carry from an earlier decision is removed first, so an entry never
    shows the place of a decision it is not shown with. The entry's own text is kept as the read-out wrote it (the
    report leaves "supported instead" out for first place). Returns new entries."""
    entries = [{k: v for k, v in e.items() if k != "place"} for e in entries]
    d = decision or {}
    order, unheard = list(d.get("order") or []), list(d.get("unheard") or [])
    f = d.get("first") or {}
    tied = set(f.get("pair") or []) if f and not f.get("firm") else set()
    level = level_of(d)
    seat: dict[str, str] = {}
    for c in d.get("contenders") or []:
        for e in list(c.get("entries") or []) + ([c["entry"]] if c.get("entry") else []):
            seat.setdefault(e, c["key"])
    out = []
    for e in entries:
        k = seat.get(e["id"])
        if k is None:
            out.append(e)
        elif k in level:
            span = [order.index(level[k][0]) + 1, order.index(level[k][-1]) + 1]
            out.append({**e, "place": {"place": span[0], "of": len(order), "level": span}})
        elif k in order:
            out.append({**e, "place": {"place": order.index(k) + 1, "of": len(order), **({"tied": True} if k in tied else {})}})
        elif k in unheard:
            out.append({**e, "place": {"place": None, "of": len(order)}})
        else:
            out.append({**e, "place": {"place": None, "of": len(order), "heard": True}})
    return out


def decision_text(decision: dict) -> str:
    """The decision as the answer's writer reads it: the order, and for each pair who won, on what, and what would
    flip it. Contenders are named in words (Q8): the writer sees no seat label, also not inside the roles' sentences."""
    if not decision or not (decision.get("order") or decision.get("unheard") or decision.get("pairs")):
        return ""
    by_key = {c["key"]: c for c in decision.get("contenders") or []}
    named = names(decision)

    def nm(k):
        return named.get(k, k)

    def say(t):
        return in_words(t, named)

    def full(k):  # the name, and the title where the name does not already carry it
        c = by_key.get(k) or {}
        if c.get("source") == "circuit":
            return nm(k) if '("' in nm(k) else f"{nm(k)}: {c.get('title', '')}"
        title = _s(c.get("title"), 300)
        entry = f" (entry {c['entry']})" if c.get("entry") and c["entry"] not in nm(k) else ""  # where it is from, no more
        return f"{nm(k)}{entry}" + ("" if "…" not in nm(k) else f": {title}")
    wins = decision.get("wins") or {}
    lines = [] if decision.get("order") else [no_order_words(decision) + " Rank these mechanisms yourself, from the "
                                              "material you were given."]
    order, out = decision.get("order") or [], decision.get("unheard") or []
    level = level_of(decision)
    for n, k in enumerate(order, 1):
        b = (decision.get("briefs") or {}).get(k) or {}
        g = level.get(k)  # A7: level mechanisms hold one place, and the line says with whom
        lines.append(f"{f'{order.index(g[0]) + 1}=' if g else n}. {full(k)} | pairs won: {wins.get(k, 0)}"
                     + (f" | level with {', '.join(nm(o) for o in g if o != k)} (the pairs did not order them)" if g else "")
                     + (f" | rests on: {', '.join(b['grounds'])}" if b.get("grounds") else "")
                     + (f" | prediction: {say(b['prediction'])}" if b.get("prediction") else ""))
    lines += backed_words(decision, nm)  # E11: which mechanism the bench result supports, and who tied it to it
    f = decision.get("first") or {}
    if order and out:  # A7: a seated mechanism was compared with nothing; who leads is said as the top pair's askings went
        lines.append(f"FIRST PLACE IS OPEN: {len(order)} of the {len(order) + len(out)} seated mechanisms were compared. "
                     f"Not compared, because no write-up of its advocate could be used: {'; '.join(nm(k) for k in out)}. "
                     f"{lead_words(f, order, nm)} only among the {len(order)} compared; a mechanism that was not compared "
                     f"holds no place, high or low.")
    if f.get("pair"):  # A7: the askings of the top pair
        x, y = f["pair"]
        n, won = f.get("askings", 0), f.get("won") or {}
        alone, left = f.get("story_alone") or 0, left_out_words(f)  # A6, and the replies that were no asking
        # E11: an asking the bench rule decided is not a choice of the PI, and is not written as one
        r, rule = f.get("ruled") or 0, ruled_words(f, first_rows(decision), nm)
        flips = first_place_flips(decision)
        settle = "; ".join(f"when it chose {nm(k)}: {pair_in_words(flips[k]['flip'], flips[k], named)}"
                           for k in (x, y) if k in flips)
        settle = f" What the PI said would make it choose the other: {settle}" if settle else ""
        if f.get("firm") and r:
            lines.append((f"Among the {len(order)} compared, " if out else "First place: ")
                         + f"{nm(x)} is ahead of {nm(y)} in all {n} askings of that pair, {n - r or 'none'} by the PI's "
                         f"choice" + (f" ({alone} of them on argument alone: no evidence basis was carried)" if alone else "")
                         + f" and {r} by the bench rule." + (f" {left}" if left else "") + f" {rule}" + settle)
        elif f.get("firm"):
            lines.append((f"Among the {len(order)} compared, " if out else "First place: ")
                         + f"{nm(x)} was named ahead of {nm(y)} in all {n} askings of that pair"
                         + (f" ({alone} of the {n} on argument alone: no evidence basis was carried)" if alone else "")
                         + "." + (f" {left}" if left else ""))
        else:
            none = n - won.get(x, 0) - won.get(y, 0)
            lines.append(f"FIRST PLACE IS NOT SEPARATED between {nm(x)} and {nm(y)}: of {n} askings of that pair (which "
                         f"of the two goes to the bench first), "
                         + (f"{nm(x)} came first in {won.get(x, 0)} of {n} and {nm(y)} in " if r else
                            f"the PI named {nm(x)} in {won.get(x, 0)} of {n} and {nm(y)} in ")
                         + f"{won.get(y, 0)} of {n}" + (f" ({none} decided nothing)" if none else "") + "."
                         + (f" {alone} of the {n} askings rested on argument alone." if alone else "")
                         + ((f" In the pair itself no asking went to {nm(x)} on a basis that counts: it is listed first by the order above "
                             f"({ORDER_WORDS})." if r else
                             f" In the pair itself the PI never named {nm(x)} on a basis that counts: it is listed first by the order above "
                             f"({ORDER_WORDS}).") if not won.get(x) and won.get(y) else "")
                         + (f" {left}" if left else "") + (f" {rule}" if rule else "") + settle)
    rests = rests_on(decision, nm, say=say)  # E12: what that first place rests on, and what a bench result leaves open
    if rests:
        lines.append(f"What first place {'among those compared ' if out else ''}rests on: {rests[0][0].lower()}{rests[0][1:]} "
                     + " ".join(rests[1:]))
    lines += reported_lines(decision, nm, say)  # Q9: before the pairs, so that a decision cut for room keeps it
    latest = latest_replies(decision.get("decisions"))
    for p in decision.get("pairs") or []:
        d = latest.get((p["a"], p["b"])) or {}
        if p["result"] in by_key:
            w, lost = p["result"], p["b"] if p["result"] == p["a"] else p["a"]
            why, flip = pair_in_words(d.get("why"), d, named), pair_in_words(d.get("flip"), d, named)
            o = latest.get((p["b"], p["a"])) or {}  # E11: the pair's other asking
            too = o.get("rule")
            both, one, other, other_asking = asking_words(asked_again(decision, p["a"], p["b"]))
            if d.get("rule"):  # the PI's reason and its "flip" are about the mechanism it chose, and are headed so
                own = ("argument alone (no evidence basis was carried)" if o.get("story_alone")
                       else ", ".join(o.get("basis") or []) or "-")  # the other asking: the PI's own choice of the winner
                lines.append(f"- {nm(p['a'])} against {nm(p['b'])}: {nm(w)} first, by the bench rule"
                             + (f" in {both}" if too else
                                f" in {one} (in {other} the PI itself chose {nm(w)}, on {own})")
                             + f": {ruled_choice([d], nm)}. "
                             f"The PI's reason for {nm(lost)}: {why or NO_REASON} What it said would make it "
                             f"choose {nm(w)}: {flip or NO_REASON}")
                continue
            flip = flip or "-"
            on = "argument alone (no evidence basis was carried)" if d.get("story_alone") else ", ".join(d.get("basis") or []) or "-"
            on += f"; in {other_asking} by the bench rule (the PI chose {nm(lost)} there)" if too else ""
            lines.append(f"- {nm(p['a'])} against {nm(p['b'])}: {nm(w)} first, on {on}. {why} Would flip it: {flip}")
        else:  # E11: a split or undecided pair in which the rule decided an asking says so
            rule = ruled_split(d, latest.get((p["b"], p["a"])), nm, again=asked_again(decision, p["a"], p["b"]))
            lines.append(f"- {nm(p['a'])} against {nm(p['b'])}: {p['result']}" + (f". {rule}" if rule else ""))
    ch = decision.get("challenge") or {}
    if ch.get("rival"):
        went, said = challenge_went(ch, nm), say(ch.get("text"))  # in words: the form's word is no text (Q8)
        lines.append(" ".join(x for x in (
            f"Challenge to {nm(ch['leader'])} from {nm(ch['rival'])}: {say(ch.get('observation', ''))}",
            (f"{went[0].upper()}{went[1:]}" + (f": {said}" if said else ".")) if went else said,
            "" if ch.get("counts") else f"It does not count: {say(ch.get('note')) or 'the test was not run'}.",
            level_then_words(ch, nm), lost_again_words(decision)) if x))
    elif ch.get("leader"):  # L4: said, so its absence is not read as a leader that was tested
        lines.append(" ".join(x for x in (
            f"No challenge to {nm(ch['leader'])} was made: {say(ch.get('note')) or 'no rival was named'}.",
            level_then_words(ch, nm)) if x))
    for k in decision.get("unheard") or []:
        lines.append(f"Not heard (its advocate's write-up could not be used; not ranked, still a candidate, and its "
                     f"absence from the order says nothing against it): {full(k)}")
    for u in decision.get("unseated") or []:
        lines.append(f"Not seated ({'an artefact explanation, for the checks' if u.get('rests_on') == ARTIFACT else 'still a candidate'}): "
                     f"{u.get('entry')} {u.get('claim')}")
    return "\n".join(lines)
