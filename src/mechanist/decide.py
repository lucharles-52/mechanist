"""The decision before the answer (docs/SPEC.md, section A). Roles write; this module decides what their replies may
rest on. Who sits (contenders), what an advocate's brief, a reader's reading and the challenger's result count for
(check_brief, check_readings, check_challenge), whether a pair's winner has a basis that counts (check_pair) and the
order the pairs give (tally). No model calls and no study knowledge: passages are found by the E3 matcher and a
reading against a mechanism needs E2's positive control (both in investigate.py)."""

from __future__ import annotations

from mechanist import investigate as inv

BASES = ("bench", "literature", "clinical", "data_for", "data_against", "timing", "story")
KNOWN = ("bench", "literature", "clinical")  # a step known this way needs its passage found
RESTS = ("bench", "question", "literature", "other")  # seating order among the read-out's mechanisms
ARTIFACT = "artifact"  # an explanation that is not biology (site, batch, capture): the checks own it, it does not sit
READINGS = ("for", "against", "silent")
ASPECTS = {"comparator": ("involved", "specific"), "timeline": ("starts", "maintains"), "clinician": ("clinical",)}
CHALLENGE = ("for_leader", "for_rival", "against_leader", "not_run")
MECHANISM_KINDS = ("hypothesis", "alternative")


def _s(x, cap: int = 600) -> str:
    return " ".join(str(x or "").split())[:cap]


def _word(x) -> str:
    return str(x or "").strip().lower().replace(" ", "_").replace("-", "_")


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


def _passage(by: str, passage, ids: list[str], pool, results: dict, lab: str) -> tuple[bool, str, str]:
    """A passage said to come from the bench note, a paper or a clinical report: (found, why not, as stored)."""
    where = list(dict.fromkeys(list(ids) + [i for i in pool if i in results]))
    ok, why, _on = inv.standing_quote("bench" if by == "bench" else "literature", passage, where, results, lab)
    return ok, why, inv.quoted_passage(passage) if ok else ""


def eligible(entries: list[dict]) -> list[dict]:
    """The read-out's mechanisms that still stand: whole explanations (not a cell's role, not a single test)."""
    return [e for e in entries or [] if e.get("kind") in MECHANISM_KINDS and e.get("standing") == "candidate"
            and e.get("verdict") != "ruled_out"]


def contenders(circs: list[dict], entries: list[dict], seating: dict, cap: int, lab: str = "", question: str = ""
               ) -> tuple[list[dict], list[dict]]:
    """A2. Every circuit sits, in rank order; then the standing mechanisms that are not one of the circuits, those
    resting on the bench results first, then those the question proposed, then the literature's, then the rest. The
    seating reply says which circuit a mechanism repeats and what it rests on; "bench" and "question" count only
    with a passage found in that text. An explanation that is not biology ("artifact") does not sit. Returns
    (seated, not seated)."""
    seated = [{"key": "", "source": "circuit", "rank": c.get("rank"), "entry": "", "title": _s(c.get("title"), 300),
               "summary": _s(c.get("summary"), 1500), "rests_on": "", "entries": []} for c in circs or []]
    by_rank = {str(c["rank"]): c for c in seated}
    extra, out = [], []
    for e in eligible(entries):
        s = (seating or {}).get(e["id"]) or {}
        same = by_rank.get(str(s.get("same_as") or "").strip())
        rests = _word(s.get("rests_on"))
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
    seated += extra[:room]
    for k, c in enumerate(seated, 1):
        c["key"] = f"K{k}"
    return seated, out + [{"entry": c["entry"], "claim": c["title"], "rests_on": c["rests_on"]} for c in extra[room:]]


def check_brief(raw, key: str, pool, results: dict, lab: str = "") -> dict:
    """A3. The advocate's brief as it may be used: a step known from the bench, a paper or a clinical report keeps
    that standing only when its passage is found; otherwise it is "argued". Data for the mechanism must cite a
    result of this run. "grounds" lists what the brief can carry in a decision."""
    raw = raw if isinstance(raw, dict) else {}
    steps, grounds = [], set()
    for s in raw.get("steps") or []:
        if not isinstance(s, dict) or not _s(s.get("step")):
            continue
        by, ids, note, passage = _word(s.get("known_by")), _known_ids(s.get("ids"), results), "", ""
        if by in KNOWN:
            ok, why, passage = _passage(by, s.get("passage"), ids, pool, results, lab)
            if ok:
                grounds.add(by)
            else:
                by, note = "argued", f"said to be known ({_word(s.get('known_by'))}), but {why or 'no passage was found'}"
        else:
            by = "argued"
        steps.append({"step": _s(s.get("step"), 400), "known_by": by, "passage": passage, "ids": ids, "note": note})
    data = [{"what": _s(d.get("what"), 400), "ids": _known_ids(d.get("ids"), results)}
            for d in raw.get("data_for") or [] if isinstance(d, dict)]
    data = [d for d in data if d["what"] and d["ids"]]
    if data:
        grounds.add("data_for")
    return {"key": key, "version": _s(raw.get("version"), 1500), "steps": steps, "data_for": data,
            "bridge": _s(raw.get("bridge"), 800), "prediction": _s(raw.get("prediction"), 800),
            "test": _s(raw.get("test"), 800), "grounds": sorted(grounds)}


def check_readings(raw, reader: str, keys: list[str], pool, results: dict, lab: str = "") -> list[dict]:
    """A4. A reader's readings, one per mechanism and aspect. A reading counts in a decision when it rests on a
    found passage (bench, literature, clinical) or on results of this run; a reading AGAINST from these data counts
    only with a valid positive control (E2). A reading that does not count is kept, with why."""
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict) or r.get("key") not in keys or _word(r.get("aspect")) not in ASPECTS[reader]:
            continue
        reading = _word(r.get("reading"))
        reading = reading if reading in READINGS else "silent"
        by, ids, note, passage, control = _word(r.get("by")), _known_ids(r.get("ids"), results), "", "", {}
        counts = reading != "silent"
        if counts and by in KNOWN:
            counts, why, passage = _passage(by, r.get("passage"), ids, pool, results, lab)
            note = "" if counts else f"no passage found: {why}"
        elif counts:
            by = "data"
            if not ids:
                counts, note = False, "it cites no result of this run"
            elif reading == "against":
                control, why = inv.valid_control(r.get("control"), [i for i in pool if i in results], lab)
                counts = bool(control)
                note = "" if counts else f"a reading against from these data needs a positive control: {why}"
        out.append({"reader": reader, "key": r["key"], "aspect": _word(r.get("aspect")), "reading": reading,
                    "text": _s(r.get("text"), 800), "by": by if by in KNOWN else "data", "passage": passage, "ids": ids,
                    "control": control, "counts": counts, "note": note})
    return out


def check_challenge(raw, leader: str, keys: list[str], pool, results: dict, lab: str = "") -> dict:
    """A5. The challenger's test of the leader. A result for either side needs a result of this run; a result
    against the leader also needs a positive control (E2), or it moves nothing."""
    raw = raw if isinstance(raw, dict) else {}
    rival = raw.get("rival") if raw.get("rival") in keys and raw.get("rival") != leader else ""
    result = _word(raw.get("result"))
    result = result if result in CHALLENGE else "not_run"
    ids, control, note = _known_ids(raw.get("ids"), results), {}, ""
    counts = bool(rival) and result != "not_run"
    if counts and not ids:
        counts, note = False, "it cites no result of this run"
    elif counts and result == "against_leader":
        control, why = inv.valid_control(raw.get("control"), [i for i in pool if i in results], lab)
        counts = bool(control)
        note = "" if counts else f"a result against the leader needs a positive control: {why}"
    elif not rival:
        note = "it names no rival that sits"
    return {"leader": leader, "rival": rival, "observation": _s(raw.get("observation"), 600),
            "test": _s(raw.get("test"), 600), "result": result, "text": _s(raw.get("text"), 1000), "ids": ids,
            "control": control, "counts": counts, "note": note}


def _has(basis: str, winner: str, loser: str, briefs: dict, readings: list[dict], challenge: dict | None) -> str:
    """"" when the winner may rest on this basis, else why not."""
    won = set((briefs.get(winner) or {}).get("grounds") or [])
    live = [r for r in readings or [] if r.get("counts")]
    ch = challenge if challenge and challenge.get("counts") else {}
    if basis == "story":
        return ""
    if basis in KNOWN:
        if basis in won or any(r["key"] == winner and r["reading"] == "for" and r.get("by") == basis for r in live):
            return ""
        return f"no found passage of that kind for {winner}"
    if basis == "data_for":
        fav = {"for_leader": ch.get("leader"), "for_rival": ch.get("rival")}.get(ch.get("result"))
        if "data_for" in won or fav == winner or any(
                r["key"] == winner and r["reading"] == "for" and r.get("by") == "data" for r in live):
            return ""
        return f"no result of this run cited for {winner}"
    if basis == "data_against":
        if any(r["key"] == loser and r["reading"] == "against" and r.get("by") == "data" for r in live) or (
                ch.get("result") == "against_leader" and ch.get("leader") == loser):
            return ""
        return f"no test against {loser} with a positive control"
    if basis == "timing":
        if any(r.get("reader") == "timeline" and ((r["key"] == winner and r["reading"] == "for")
                                                  or (r["key"] == loser and r["reading"] == "against")) for r in live):
            return ""
        return "no timing reading that counts"
    return "not a basis"


def check_pair(raw, a: str, b: str, briefs: dict, readings: list[dict], challenge: dict | None = None) -> dict:
    """A6. One pair as the PI decided it, a in the first seat: the winner, and the bases that hold. A reply with no
    winner, or with no basis left, decides nothing."""
    raw = raw if isinstance(raw, dict) else {}
    winner = {"1": a, "2": b}.get(str(raw.get("winner")).strip(), "")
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
    return {"a": a, "b": b, "winner": winner, "basis": kept, "dropped": dropped, "why": _s(raw.get("why"), 800),
            "flip": _s(raw.get("flip"), 600), "counts": bool(winner and kept), "story_alone": kept == ["story"]}


def pair_list(keys: list[str]) -> list[tuple[str, str]]:
    """Every pair, in both orders (the first seat is not an advantage a win may rest on)."""
    return [p for i, x in enumerate(keys) for y in keys[i + 1:] for p in ((x, y), (y, x))]


def tally(keys: list[str], decisions: list[dict]) -> dict:
    """A7. The order: pairs won, ties keeping the earlier order. A pair is won when both of its orders name the
    same winner on a basis that counts; two different winners split it; anything less leaves it undecided. A pair
    asked again is read from its latest replies. Nobody leaves the list."""
    latest = {(d["a"], d["b"]): d for d in decisions or []}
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
        mark = "COUNTS" if r.get("counts") else "does not count" + (f": {r['note']}" if r.get("note") else "")
        L.append(f"- {r['reader']}, {r['aspect']}: {r['reading']} [{mark}; by {r.get('by')}] {r.get('text', '')}"
                 + (f" \"{r['passage']}\"" if r.get("passage") else "")
                 + (f" ({', '.join(r['ids'])})" if r.get("ids") else ""))
    return "\n".join(x for x in L if x)


def decision_text(decision: dict) -> str:
    """The decision as the answer's writer reads it: the order, and for each pair who won, on what, and what would
    flip it."""
    if not decision or not decision.get("order"):
        return ""
    by_key = {c["key"]: c for c in decision.get("contenders") or []}
    wins = decision.get("wins") or {}
    lines = []
    for n, k in enumerate(decision["order"], 1):
        c, b = by_key.get(k) or {}, (decision.get("briefs") or {}).get(k) or {}
        src = f"circuit {c.get('rank')}" if c.get("source") == "circuit" else f"read-out {c.get('entry')}"
        lines.append(f"{n}. {k} ({src}): {c.get('title', '')} | pairs won: {wins.get(k, 0)}"
                     + (f" | rests on: {', '.join(b['grounds'])}" if b.get("grounds") else "")
                     + (f" | prediction: {b['prediction']}" if b.get("prediction") else ""))
    latest = {(d["a"], d["b"]): d for d in decision.get("decisions") or []}
    for p in decision.get("pairs") or []:
        d = latest.get((p["a"], p["b"])) or {}
        if p["result"] in by_key:
            lines.append(f"- {p['a']} against {p['b']}: {p['result']} first, on {', '.join(d.get('basis') or []) or '-'}. "
                         f"{d.get('why', '')} Would flip it: {d.get('flip') or '-'}")
        else:
            lines.append(f"- {p['a']} against {p['b']}: {p['result']}")
    ch = decision.get("challenge") or {}
    if ch.get("rival"):
        lines.append(f"Challenge to {ch['leader']} from {ch['rival']}: {ch.get('observation', '')} Result: "
                     f"{ch.get('result')}" + ("" if ch.get("counts") else f" (does not count: {ch.get('note') or '-'})")
                     + (f" {ch['text']}" if ch.get("text") else ""))
    for u in decision.get("unseated") or []:
        lines.append(f"Not seated ({'an artefact explanation, for the checks' if u.get('rests_on') == ARTIFACT else 'still a candidate'}): "
                     f"{u.get('entry')} {u.get('claim')}")
    return "\n".join(lines)
