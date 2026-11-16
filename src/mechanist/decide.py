"""The decision before the answer (docs/SPEC.md, section A). Roles write; this module decides what their replies may
rest on. Who sits (contenders), what an advocate's brief, a reader's reading and the challenger's result count for
(check_brief, check_readings, check_challenge), whether a pair's winner has a basis that counts (check_pair) and the
order the pairs give (tally). No model calls and no study knowledge: passages are found by the E3 matcher and a
reading against a mechanism needs E2's positive control (both in investigate.py)."""

from __future__ import annotations

import re

from mechanist import investigate as inv

BASES = ("bench", "literature", "clinical", "data_for", "data_against", "timing", "story")
KNOWN = ("bench", "literature", "clinical")  # a step known this way needs its passage found
RESTS = ("bench", "question", "literature", "other")  # seating order among the read-out's mechanisms
FINDING = "finding"  # the tool name a finding of the findings stage carries in a role's pool (A3)
ARTIFACT = "artifact"  # an explanation that is not biology (site, batch, capture): the checks own it, it does not sit
ARTIFACT_WORDS = ("artifact", "artefact")
READINGS = ("for", "against", "silent")
ASPECTS = {"comparator": ("involved", "specific"), "timeline": ("starts", "maintains"), "clinician": ("clinical",)}
CHALLENGE = ("for_leader", "for_rival", "against_leader", "not_run")
MECHANISM_KINDS = ("hypothesis", "alternative")


def _s(x, cap: int = 600) -> str:
    """A role's text, cleaned and kept within a length: a word or a label is cut at the cap, prose keeps whole
    sentences (Q7)."""
    if not isinstance(x, str | int | float) or isinstance(x, bool):
        return ""
    t = " ".join(str(x).split())
    return t[:cap] if cap < 200 else inv.whole(t, cap)


def _word(x) -> str:
    return _s(x, 60).lower().strip(" .,;:!\"'").replace(" ", "_").replace("-", "_")


def _list(x) -> list:
    return x if isinstance(x, list) else []


def _in_text(passage, text: str) -> bool:
    """Is the passage in this text, by the E3 matcher (a passage, word for word; not a term)?"""
    return bool((text or "").strip()) and inv.basis_quote("bench", passage, [], {}, text)[0]


def _known_ids(ids, results: dict) -> list[str]:
    out = []
    for i in ids if isinstance(ids, list | tuple) else []:
        c = inv.cited_id(i, results)
        if c and results[c].ok and c not in out:
            out.append(c)
    return out


def _data_ids(ids, results: dict) -> list[str]:
    """Result ids that are data of this run: a retrieved paper is a source, not a test in these data."""
    return [i for i in _known_ids(ids, results) if results[i].tool not in inv.LITERATURE_TOOLS]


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
    a result id the run lacks, is dropped."""
    return _s(" ".join(s for s in inv._sentences_of(text if isinstance(text, str) else "")
                       if not [n for n in inv._numbers(s) if n not in hay] and not inv.unknown_ids(s, known)), cap)


def eligible(entries: list[dict]) -> list[dict]:
    """The read-out's mechanisms that still stand: whole explanations (not a cell's role, not a single test)."""
    return [e for e in entries or [] if e.get("kind") in MECHANISM_KINDS and e.get("standing") == "candidate"]


def contenders(circs: list[dict], entries: list[dict], seating: dict, cap: int, lab: str = "", question: str = ""
               ) -> tuple[list[dict], list[dict]]:
    """A2. Every circuit sits, in rank order; then the standing mechanisms that are not one of the circuits, those
    resting on the bench results first, then those the question proposed, then the literature's, then the rest, in
    the seats left up to `cap`; a mechanism resting on the bench results sits even past it. The seating reply says
    which circuit a mechanism repeats and what it rests on; "bench" and "question" count only with a passage found
    in that text. An explanation that is not biology ("artifact") does not sit. Returns (seated, not seated)."""
    seated = [{"key": "", "source": "circuit", "rank": c.get("rank"), "entry": "", "title": _s(c.get("title"), 300),
               "summary": _s(c.get("summary"), 1500), "rests_on": "", "entries": []} for c in circs or []]
    by_rank = {_s(c["rank"], 40): c for c in seated}
    extra, out = [], []
    for e in eligible(entries):
        s = (seating or {}).get(e["id"]) or {}
        m = re.search(r"\d+", _s(s.get("same_as"), 40))  # "2", 2.0 and "circuit 2" all name circuit 2
        same = by_rank.get(str(int(m.group()))) if m else None
        rests = _word(s.get("rests_on"))
        rests = ARTIFACT if rests in ARTIFACT_WORDS else rests
        if rests == "bench" and not _in_text(s.get("passage"), lab):
            rests = "other"
        if rests == "question" and not _in_text(s.get("passage"), question):
            rests = "other"
        rests = rests if rests in RESTS or rests == ARTIFACT else "other"
        if rests == ARTIFACT:
            out.append({"entry": e["id"], "claim": _s(e.get("claim"), 300), "rests_on": ARTIFACT})
            continue
        if same is not None:
            same["entries"].append(e["id"])
            continue
        extra.append({"key": "", "source": "readout", "rank": None, "entry": e["id"], "title": _s(e.get("claim"), 300),
                      "summary": _s(e.get("because"), 1500), "rests_on": rests, "entries": [e["id"]]})
    extra.sort(key=lambda c: RESTS.index(c["rests_on"]))
    room = max(0, cap - len(seated))
    sit = [c for n, c in enumerate(extra) if n < room or c["rests_on"] == "bench"]
    seated += sit
    for k, c in enumerate(seated, 1):
        c["key"] = f"K{k}"
    return seated, out + [{"entry": c["entry"], "claim": c["title"], "rests_on": c["rests_on"]}
                          for c in extra if c not in sit]


def _tests(pool, results: dict) -> list[str]:
    """E2. What may serve in a positive control: results a role had (tests that were run, papers). A finding of the
    findings stage is data for a reading and never its control."""
    return [i for i in pool if i in results and results[i].tool != FINDING]


def heard(brief) -> bool:
    """A7. An advocate was heard when its write-up says anything: a version, a step or data."""
    b = brief if isinstance(brief, dict) else {}
    return bool(str(b.get("version") or "").strip() or b.get("steps") or b.get("data_for"))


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
                by, note = "argued", f"said to be known ({_word(s.get('known_by'))}), but {why or 'no passage was found'}"
        else:
            by = "argued"
        steps.append({"step": _said(s.get("step"), hay, results, 400) or "(a step worded with a number its sources lack)",
                      "known_by": by, "passage": passage, "ids": ids, "note": note})
    data = [{"what": _said(d.get("what"), hay, results, 400), "ids": _data_ids(d.get("ids"), results)} for d in drows]
    data = [d for d in data if d["what"] and d["ids"]]
    if data:
        grounds.add("data_for")
    return {"key": key, "version": _said(raw.get("version"), hay, results, 1500), "steps": steps, "data_for": data,
            "bridge": _said(raw.get("bridge"), hay, results, 800),
            "prediction": _said(raw.get("prediction"), hay, results, 800),
            "test": _said(raw.get("test"), hay, results, 800), "grounds": sorted(grounds)}


def check_readings(raw, reader: str, keys: list[str], pool, results: dict, lab: str = "") -> list[dict]:
    """A4. A reader's readings, one per mechanism and aspect (the first is kept). A reading counts in a decision
    when it rests on a found passage (bench, literature, clinical) or on results of this run; a reading AGAINST from
    these data counts only with a valid positive control (E2). A reading that does not count is kept, with why."""
    out, seen = [], set()
    for r in _list(raw):
        if not isinstance(r, dict) or r.get("key") not in keys or _word(r.get("aspect")) not in ASPECTS[reader]:
            continue
        if (r["key"], _word(r.get("aspect"))) in seen:
            continue
        seen.add((r["key"], _word(r.get("aspect"))))
        reading = _word(r.get("reading"))
        reading = reading if reading in READINGS else "silent"
        by, note, passage, control = _word(r.get("by")), "", "", {}
        ids = _known_ids(r.get("ids"), results)
        counts = reading != "silent"
        if by in KNOWN:
            if counts:
                counts, why, passage, ground = _passage(by, r.get("passage"), ids, pool, results, lab)
                by, note = (ground, "") if counts else (by, f"no passage found: {why}")
        else:
            by, ids = "data", _data_ids(ids, results)
            if counts and not ids:
                counts, note = False, "it cites no result of this run"
            elif counts and reading == "against":
                control, why = inv.valid_control(r.get("control"), _tests(pool, results), lab)
                counts = bool(control)
                note = "" if counts else f"a reading against from these data needs a positive control: {why}"
        out.append({"reader": reader, "key": r["key"], "aspect": _word(r.get("aspect")), "reading": reading,
                    "text": _said(r.get("text"), _hay(list(pool) + ids, results, lab), results, 800), "by": by,
                    "passage": passage, "ids": ids, "control": control, "counts": counts, "note": note})
    return out


def missing_readings(readings: list[dict], reader: str, keys: list[str]) -> list[str]:
    """The mechanisms and aspects this reader was to read and did not ("K2 specific")."""
    got = {(r["key"], r["aspect"]) for r in readings or [] if r.get("reader") == reader}
    return [f"{k} {a}" for k in keys for a in ASPECTS[reader] if (k, a) not in got]


def check_challenge(raw, leader: str, keys: list[str], pool, results: dict, lab: str = "") -> dict:
    """A5. The challenger's test of the leader. A result for either side needs a result of its own thread (a test
    run now, in these data; a paper is not one); a result against the leader also needs a positive control (E2), or
    it moves nothing."""
    raw = raw if isinstance(raw, dict) else {}
    rival = raw.get("rival") if raw.get("rival") in keys and raw.get("rival") != leader else ""
    result = _word(raw.get("result"))
    result = result if result in CHALLENGE else "not_run"
    ids, control, note = [i for i in _data_ids(raw.get("ids"), results) if i in pool], {}, ""
    counts = bool(rival) and result != "not_run"
    if counts and not ids:
        counts, note = False, "it cites no result of its own thread"
    elif counts and result == "against_leader":
        control, why = inv.valid_control(raw.get("control"), _tests(pool, results), lab)
        counts = bool(control)
        note = "" if counts else f"a result against the leader needs a positive control: {why}"
    elif not rival:
        note = "it names no rival among the mechanisms heard"
    hay = _hay(list(pool), results, lab)
    return {"leader": leader, "rival": rival, "observation": _said(raw.get("observation"), hay, results, 600),
            "test": _said(raw.get("test"), hay, results, 600), "result": result,
            "text": _said(raw.get("text"), hay, results, 1000), "ids": ids, "control": control, "counts": counts,
            "note": note}


def _has(basis: str, winner: str, loser: str, briefs: dict, readings: list[dict], challenge: dict | None) -> str:
    """"" when the winner may rest on this basis, else why not."""
    won = set((briefs.get(winner) or {}).get("grounds") or [])
    live = [r for r in readings or [] if r.get("counts")]
    ch = challenge if challenge and challenge.get("counts") else {}
    if basis == "story":
        return ""
    if basis in KNOWN:  # a found passage of that kind: for the winner, or against the loser (E3)
        if basis in won or any(r.get("by") == basis and ((r["key"] == winner and r["reading"] == "for")
                                                         or (r["key"] == loser and r["reading"] == "against"))
                               for r in live):
            return ""
        return f"no found passage of that kind for {winner} or against {loser}"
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


def check_pair(raw, a: str, b: str, briefs: dict, readings: list[dict], challenge: dict | None = None,
               src: str | None = None, known=()) -> dict:
    """A6. One pair as the PI decided it, a in the first seat: the winner, and the bases that hold. A reply with no
    winner, or with no basis left, decides nothing. With `src` (what the PI was shown), the PI's own sentences keep
    only numbers found there and result ids the run has (E10)."""
    raw = raw if isinstance(raw, dict) else {}

    def said(x, cap):
        return _s(x, cap) if src is None else _said(x, src, known, cap)
    winner = {"1": a, "2": b}.get(_s(raw.get("winner"), 10), "")
    loser = b if winner == a else a
    kept, dropped = [], []
    named = raw.get("basis") if isinstance(raw.get("basis"), list) else [raw.get("basis")]
    for x in dict.fromkeys(_word(x) for x in named if x):
        if x not in BASES or not winner:
            continue
        why = _has(x, winner, loser, briefs, readings, challenge)
        if why:
            dropped.append({"basis": x, "why": why})
        else:
            kept.append(x)
    return {"a": a, "b": b, "winner": winner, "basis": kept, "dropped": dropped, "why": said(raw.get("why"), 800),
            "flip": said(raw.get("flip"), 600), "counts": bool(winner and kept), "story_alone": kept == ["story"]}


def latest_replies(decisions: list[dict]) -> dict:
    """(first seat, second seat) -> the reply that stands for that asking: the latest one that decides, else the
    first one given."""
    out = {}
    for d in decisions or []:
        if d.get("counts") or (d["a"], d["b"]) not in out:
            out[(d["a"], d["b"])] = d
    return out


def pair_list(keys: list[str]) -> list[tuple[str, str]]:
    """Every pair, in both orders (the first seat is not an advantage a win may rest on)."""
    return [p for i, x in enumerate(keys) for y in keys[i + 1:] for p in ((x, y), (y, x))]


def tally(keys: list[str], decisions: list[dict]) -> dict:
    """A7. The order: pairs won, ties keeping the earlier order. A pair is won when both of its orders name the
    same winner on a basis that counts; two different winners split it; anything less leaves it undecided. A pair
    asked again is read from its latest reply that decides; a later reply that decides nothing leaves the earlier
    one standing. Nobody leaves the list."""
    latest = latest_replies(decisions)
    wins, pairs = dict.fromkeys(keys, 0), []
    for i, x in enumerate(keys):
        for y in keys[i + 1:]:
            one, two = latest.get((x, y)), latest.get((y, x))
            if not (one and two and one.get("counts") and two.get("counts")):
                result = "undecided"
            elif one["winner"] == two["winner"]:
                result = one["winner"]
                wins[result] += 1
            else:
                result = "split"
            pairs.append({"a": x, "b": y, "result": result})
    return {"order": sorted(keys, key=lambda k: (-wins[k], keys.index(k))), "wins": wins, "pairs": pairs}


def cited_ids(decision: dict) -> set[str]:
    """Every result id the decision's roles cite: the briefs' steps and data, the readings and their controls, the
    challenge."""
    ch = decision.get("challenge") or {}
    rows = [x for b in (decision.get("briefs") or {}).values() for x in b["steps"] + b["data_for"]]
    rows += list(decision.get("readings") or []) + [ch]
    return ({i for x in rows for i in x.get("ids") or []}
            | {str(x["control"]["id"]) for x in rows if (x.get("control") or {}).get("id")})


def mechanism_text(c: dict, brief: dict, readings: list[dict]) -> str:
    """One mechanism as the PI sees it in a pair: its advocate's brief (each step FOUND or argued) and the readers'
    readings (each COUNTS or not, with why not)."""
    brief = brief or {}
    L = [f"{c.get('title', '')}", c.get("summary") or "", f"Strongest version: {brief.get('version') or '(no brief)'}"]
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
    (shortened at a word; with its entry id when two would read the same). Never the seat label."""
    seats = {c["key"]: c for c in (decision or {}).get("contenders") or []}
    out = {}
    for k, c in seats.items():
        if c.get("source") == "circuit":
            out[k] = f"circuit {c.get('rank')}"
            continue
        t = re.sub(r"^Rank \d+[.:]\s*", "", _s(c.get("title"), 300)).rstrip(" .")  # an earlier stage's rank is no name
        out[k] = '"' + (t if len(t) <= 70 else t[:71].rsplit(" ", 1)[0].rstrip(" ,;:") + "…") + '"'
    same = [n for n in out.values() if list(out.values()).count(n) > 1]
    return {k: f"{n} ({seats[k].get('entry')})" if n in same else n for k, n in out.items()}


_SEAT = re.compile(r"(?<![A-Za-z0-9-])K\d+(?![A-Za-z0-9+-])")


def in_words(text, named: dict[str, str]) -> str:
    """Q8. A role's sentence with every seat label replaced by the contender's name. A label followed by "+" or "-"
    is left as written: that is a keratin (K5+, K14-Cre), not a seat."""
    return _SEAT.sub(lambda m: named.get(m.group(), m.group()), str(text or ""))


_PAIR_SEAT = re.compile(r"\bmechanism ([12])\b", re.IGNORECASE)


def pair_in_words(text, reply: dict, named: dict[str, str]) -> str:
    """Q8. A pair's reason as a reader can follow it: the PI saw the two as "mechanism 1" and "mechanism 2" (the
    seats of that asking); here each is named, and seat labels are replaced as in in_words."""
    seats = {"1": reply.get("a"), "2": reply.get("b")}
    t = _PAIR_SEAT.sub(lambda m: named.get(seats[m.group(1)], m.group()), str(text or ""))
    return in_words(t, named)


def place_entries(entries: list[dict], decision: dict) -> list[dict]:
    """A8. Each entry whose mechanism was seated gets its place in the order ({"place": n, "of": how many heard};
    place None when it was seated and not heard). The first-placed mechanism's entries lose their "instead":
    nothing was put in its place. Returns new entries; the read-out's own are not changed."""
    order, unheard = list((decision or {}).get("order") or []), list((decision or {}).get("unheard") or [])
    if not order and not unheard:
        return entries
    seat: dict[str, str] = {}
    for c in decision.get("contenders") or []:
        for e in list(c.get("entries") or []) + ([c["entry"]] if c.get("entry") else []):
            seat.setdefault(e, c["key"])
    out = []
    for e in entries:
        k = seat.get(e["id"])
        if k in order:
            p = {"place": order.index(k) + 1, "of": len(order)}
        elif k in unheard:
            p = {"place": None, "of": len(order)}
        else:
            out.append(e)
            continue
        out.append({**e, "place": p, "instead": "" if p["place"] == 1 else e.get("instead", "")})
    return out


def decision_text(decision: dict) -> str:
    """The decision as the answer's writer reads it: the order, and for each pair who won, on what, and what would
    flip it. Contenders are named in words (Q8): the writer sees no seat label, also not inside the roles' sentences."""
    if not decision or not (decision.get("order") or decision.get("unheard")):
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
            return f"{nm(k)}: {c.get('title', '')}"
        title = _s(c.get("title"), 300)
        return f"{nm(k)} (argued against earlier, entry {c.get('entry')})" + ("" if "…" not in nm(k) else f": {title}")
    wins = decision.get("wins") or {}
    lines = [] if decision.get("order") else [("No order was decided: fewer than two advocates could be heard. Rank "
                                               "these mechanisms yourself, from the material above.")]
    for n, k in enumerate(decision.get("order") or [], 1):
        b = (decision.get("briefs") or {}).get(k) or {}
        lines.append(f"{n}. {full(k)} | pairs won: {wins.get(k, 0)}"
                     + (f" | rests on: {', '.join(b['grounds'])}" if b.get("grounds") else "")
                     + (f" | prediction: {say(b['prediction'])}" if b.get("prediction") else ""))
    latest = latest_replies(decision.get("decisions"))
    for p in decision.get("pairs") or []:
        d = latest.get((p["a"], p["b"])) or {}
        if p["result"] in by_key:
            on = "argument alone (no evidence basis was carried)" if d.get("story_alone") else ", ".join(d.get("basis") or []) or "-"
            lines.append(f"- {nm(p['a'])} against {nm(p['b'])}: {nm(p['result'])} first, on {on}. "
                         f"{pair_in_words(d.get('why'), d, named)} Would flip it: {pair_in_words(d.get('flip'), d, named) or '-'}")
        else:
            lines.append(f"- {nm(p['a'])} against {nm(p['b'])}: {p['result']}")
    ch = decision.get("challenge") or {}
    if ch.get("rival"):
        lines.append(f"Challenge to {nm(ch['leader'])} from {nm(ch['rival'])}: {say(ch.get('observation', ''))} Result: "
                     f"{ch.get('result')}" + ("" if ch.get("counts") else f" (does not count: {say(ch.get('note')) or '-'})")
                     + (f" {say(ch['text'])}" if ch.get("text") else ""))
    for k in decision.get("unheard") or []:
        lines.append(f"Not heard (its advocate's write-up could not be read; not ranked, still a candidate, and its "
                     f"absence from the order says nothing against it): {full(k)}")
    for u in decision.get("unseated") or []:
        lines.append(f"Not seated ({'an artefact explanation, for the checks' if u.get('rests_on') == ARTIFACT else 'still a candidate'}): "
                     f"{u.get('entry')} {u.get('claim')}")
    return "\n".join(lines)
