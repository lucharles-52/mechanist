"""What the reader is shown (docs/SPEC.md Q7, Q8, A8): no text cut inside a sentence, mechanisms named in words and
never by a seat label, and a seated mechanism's place beside its verdict. Synthetic text only."""

import json
import re

import pytest

from mechanist import decide, report
from mechanist import investigate as inv

THREE = "Alpha cells start it. Beta cells keep it going for weeks. Gamma cells arrive last."
BET = "The stromal loop is the best bet because it alone has a bench result behind it."
S1, S2, S3 = (f"{decide.SEAT}{i}" for i in (1, 2, 3))  # the seat labels as the code writes them
LABEL = re.compile(rf"(?i){decide.SEAT}[ -]?\d")


def test_a_limit_keeps_whole_sentences_and_always_the_first():
    assert inv.whole(THREE, 200) == THREE
    assert inv.whole(THREE, 60) == "Alpha cells start it. Beta cells keep it going for weeks."
    assert inv.whole(THREE, 15) == "Alpha cells start it."  # longer than the limit, and still whole
    assert inv.whole("  two\n lines.  ", 50) == "two lines." and inv.whole(None, 50) == ""
    assert inv.whole("Shown by Smith et al. (2020) in mouse wounds. Not in scars.", 30) == \
        "Shown by Smith et al. (2020) in mouse wounds."  # an abbreviation does not end a sentence


def test_one_endless_sentence_is_cut_at_a_word_and_says_so():
    endless = " ".join(["word"] * 100) + "."
    assert inv.whole(endless, 50) == " ".join(["word"] * 20) + "…"  # twice the limit, back to the last whole word


def test_an_answer_ends_on_a_sentence_and_says_when_it_lost_some():
    a = {"question": "Does the loop drive the lesion?", "why_first": "Bench.", "why": [],
         "runners_up": [{"answer": "The myeloid loop.", "why_lower": "No bench.", "splits": "Blockade."}]}
    nine = " ".join([BET] * 9)  # 719 characters: the old cut at 600 ended it mid-sentence
    out, _new, objs = inv.check_question_answers({"answers": [{**a, "answer": nine}]}, "", set())
    assert out[0]["answer"] == nine and not any("not shown" in o for o in objs)
    out, _new, objs = inv.check_question_answers({"answers": [{**a, "answer": " ".join([BET] * 20)}]}, "", set())
    assert out[0]["answer"] == " ".join([BET] * 12)  # 12 sentences are 959 characters, 13 are 1039
    assert "A1: the answer ran long; its last 8 sentences are not shown." in objs


def test_the_runner_up_and_the_reasons_against_end_on_a_sentence_too():
    a = {"question": "Does the loop drive the lesion?", "answer": "Yes.", "why": [], "against": " ".join([BET] * 20),
         "runners_up": [{"answer": " ".join([BET] * 10), "why_lower": "No bench.", "splits": "Blockade."}]}
    out, _new, _objs = inv.check_question_answers({"answers": [a]}, "", set())
    for text in (out[0]["against"], out[0]["runners_up"][0]["answer"]):
        assert text.endswith("behind it.") and text.count(BET) * len(BET) + text.count(BET) - 1 == len(text)


def _decision(unheard=()):
    seated = [{"key": S1, "source": "circuit", "rank": 1, "title": "Myeloid loop", "entries": []},
              {"key": S2, "source": "readout", "rank": None, "entry": "N03", "entries": ["N03"],
               "title": "The alpha to stroma to chemokine loop"},
              {"key": S3, "source": "circuit", "rank": 2, "title": "T cell loop", "entries": ["N04"]}]
    heard = [c["key"] for c in seated if c["key"] not in unheard]
    won = {(S1, S2): S2, (S1, S3): S1, (S2, S3): S2}
    ds = [{"a": a, "b": b, "winner": won.get((a, b)) or won[(b, a)], "counts": True, "basis": ["bench"],
           "why": f"{S2} has the bench result; {S1}'s data are shared with the comparator, also in K1+ basal cells.",
           "flip": f"{S3} leads if blockade fails."} for a, b in decide.pair_list(heard)]
    return {"contenders": seated, "decisions": ds, **decide.tally(heard, ds), "briefs": {}, "unheard": list(unheard),
            "challenge": {"leader": S2, "rival": S1, "observation": f"{S1} leads if alpha is flat.", "result": "for_leader",
                          "counts": True, "text": f"Alpha tracks the chemokine, as {S2} predicts."}, "unseated": []}


def test_the_answers_material_names_mechanisms_in_words_never_by_seat():
    d = _decision()
    assert decide.names(d) == {S1: "circuit 1", S2: '"The alpha to stroma to chemokine loop"', S3: "circuit 2"}
    text = decide.decision_text(d)
    assert not LABEL.search(text)  # no seat label is left for the answer to copy
    assert '1. "The alpha to stroma to chemokine loop" (entry N03) |' in text and "argued against" not in text
    assert "2. circuit 1: Myeloid loop" in text
    assert ('"The alpha to stroma to chemokine loop" has the bench result; circuit 1\'s data are shared with the '
            "comparator, also in K1+ basal cells.") in text  # a keratin is biology, never a seat
    assert "circuit 2 leads if blockade fails." in text and "circuit 1 leads if alpha is flat." in text
    assert 'as "The alpha to stroma to chemokine loop" predicts' in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": d}}))
    assert not LABEL.search(md) and "circuit 2 leads if blockade fails." in md


def test_two_seated_mechanisms_with_the_same_opening_get_different_names():
    long = "An interferon-licensed fibroblast that makes the chemokine and holds B cells in place"
    d = {"contenders": [{"key": S1, "source": "readout", "entry": "N01", "title": long + " early"},
                        {"key": S2, "source": "readout", "entry": "N02", "title": long + " late"}]}
    n = decide.names(d)
    assert n[S1] != n[S2] and "N01" in n[S1] and "N02" in n[S2]


def _entries():
    base = {"kind": "alternative", "recorded": "set aside", "source": "circuits", "standing": "candidate",
            "verdict": "not_shown", "because": "", "tests": [], "power": "", "would_revive": ""}
    return [{**base, "id": "N03", "claim": "The alpha to stroma to chemokine loop", "instead": "Co-occurrence only."},
            {**base, "id": "N04", "claim": "T cells drive the lesion", "instead": "The alpha loop."},
            {**base, "id": "N07", "claim": "One more", "instead": ""}]


def test_a_seated_entry_records_its_place():
    entries = _entries()
    out = decide.place_entries(entries, _decision())
    assert out[0]["place"] == {"place": 1, "of": 3} and out[0]["instead"] == "Co-occurrence only."
    assert out[1]["place"] == {"place": 3, "of": 3} and out[1]["instead"] == "The alpha loop."
    assert "place" not in out[2]  # it never sat
    assert entries[0]["instead"] == "Co-occurrence only." and "place" not in entries[0]  # the read-out is not rewritten
    out = decide.place_entries(entries, _decision(unheard=(S3,)))
    assert out[0]["place"] == {"place": 1, "of": 2} and out[1]["place"] == {"place": None, "of": 2}
    assert decide.place_entries(entries, {}) == entries


def test_the_report_gives_the_place_beside_the_verdict():
    entries = decide.place_entries(_entries(), _decision(unheard=(S3,)))
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in entries]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": entries}}))
    first = md[md.index("**N03."):md.index("**N04.")]
    assert "came first of the 2 mechanisms compared" in first and "Supported instead" not in first
    assert "was seated for the comparison and not heard, so it holds no place" in md[md.index("**N04."):md.index("**N07.")]
    assert "compared" not in md[md.index("**N07."):]
    assert report.place_words({"place": 2, "of": 5}) == "second of the 5 mechanisms compared"


def test_a_pairs_reasons_name_the_mechanisms_not_their_seats_in_the_pair():
    seated = [{"key": S1, "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": S2, "source": "readout", "entry": "N03", "title": "Rank 2. The alpha loop."}]
    ds = [{"a": a, "b": b, "winner": S2, "counts": True, "basis": ["bench"], "flip": "Mechanism 1 leads if blockade fails.",
           "why": f"Mechanism {2 if a == S1 else 1} has the bench passage; mechanism {1 if a == S1 else 2} has only data."}
          for a, b in decide.pair_list([S1, S2])]
    d = {"contenders": seated, "decisions": ds, **decide.tally([S1, S2], ds), "briefs": {}, "challenge": {}}
    assert decide.names(d)[S2] == '"The alpha loop"'  # an earlier stage's "Rank 2." is not part of its name
    for text in (decide.decision_text(d), "\n".join(report.decision_section({"ruled_out": {"decision": d}}))):
        assert '"The alpha loop" has the bench passage; circuit 1 has only data.' in text
        assert "circuit 1 leads if blockade fails." in text and not re.search(r"(?i)\bmechanism [12]\b", text)


# ---- after the cold review of 5d12376..c903b75 (16 Nov 2026) ---------------------------------------------------------

def _seats(n):
    """n circuits seated, with the seat labels exactly as the code gives them."""
    seated, _out = decide.contenders([{"rank": i, "title": f"Loop {i}", "summary": ""} for i in range(1, n + 1)], [], {}, n)
    return seated, [c["key"] for c in seated]


def test_a_keratin_or_a_macrophage_state_is_never_taken_for_a_seat():
    seated, _keys = _seats(5)  # with five seats labelled K1 to K5 this sentence lost its keratins
    text = "Loss of K1 and K10 in the suprabasal layer; K5/K14 basal cells expand (K5 is raised), beside M1 and C3."
    assert decide.in_words(text, decide.names({"contenders": seated})) == text


def test_a_seat_label_is_named_in_a_range_a_compound_and_a_loose_spelling():
    seated, (k1, k2, k3) = _seats(3)
    named = decide.names({"contenders": seated})
    assert decide.in_words(f"{k1}-{k3} all share the chemokine; the {k2}-specific prediction fails.", named) == \
        "circuit 1-circuit 3 all share the chemokine; the circuit 2-specific prediction fails."
    assert decide.in_words(f"{k2.lower()} leads; {k3}'s data are thin ({k1}).", named) == \
        "circuit 2 leads; circuit 3's data are thin (circuit 1)."


def test_a_name_that_was_put_in_is_not_read_again():
    seated, (k1, k2) = _seats(2)
    seated[1].update(source="readout", entry="N03", title=f"{k1} keratinocytes license mechanism 1")
    named = decide.names({"contenders": seated})
    assert decide.pair_in_words("Mechanism 2 has the bench passage.", {"a": k1, "b": k2}, named) == \
        f'"{k1} keratinocytes license mechanism 1" has the bench passage.'


def test_the_pis_other_ways_of_naming_the_two_seats_are_named_too():
    seated, (k1, k2) = _seats(2)
    named = decide.names({"contenders": seated})
    assert decide.pair_in_words("Mechanisms 1 and 2 share the signal; the first mechanism has the passage, the second "
                                "mechanism has none.", {"a": k2, "b": k1}, named) == \
        "circuit 2 and circuit 1 share the signal; circuit 2 has the passage, circuit 1 has none."


def test_a_contender_without_a_rank_or_a_title_still_gets_a_name():
    d = {"contenders": [{"key": "a", "source": "circuit", "rank": None, "title": "Myeloid loop"},
                        {"key": "b", "source": "readout", "entry": "N05", "title": "Rank 3."},
                        {"key": "c", "source": "readout", "entry": "", "title": ""}]}
    assert decide.names(d) == {"a": '"Myeloid loop"', "b": "the mechanism of entry N05", "c": "an unnamed mechanism"}


@pytest.mark.parametrize("text, first", [
    ("Dr. Leung showed it at the bench. The data agree.", "Dr. Leung showed it at the bench."),
    ("Shown by J. Smith in mouse wounds. Not in scars.", "Shown by J. Smith in mouse wounds."),
    ("Seen in vivo (Supp. Fig. 3) and in culture. Not in scars.", "Seen in vivo (Supp. Fig. 3) and in culture."),
    ("Two loops act here: 1. The alpha loop starts it. 2. The beta loop keeps it.",
     "Two loops act here: 1. The alpha loop starts it."),
    ("It rose approx. 3-fold vs. Normal skin, cf. Table 2. Not in scars.",
     "It rose approx. 3-fold vs. Normal skin, cf. Table 2."),  # a number inside a sentence does end it
    ("Seen in 3 of 5. The rest is flat in every donor.", "Seen in 3 of 5."),
    ("Raised in group B. The rest is flat.", "Raised in group B. The rest is flat.")])  # an initial: kept together
def test_an_abbreviation_an_initial_or_a_list_number_does_not_end_a_sentence(text, first):
    assert inv.whole(text, 30) == first


def _answer(**over):
    return {"question": "Does the loop drive the lesion?", "answer": "Yes, the stromal loop.", "why": [],
            "runners_up": [{"answer": "The myeloid loop.", "why_lower": "No bench.", "splits": "Blockade."}], **over}


def test_every_part_of_an_answer_that_lost_sentences_says_so():
    a = _answer(against=" ".join([BET] * 20), kill=" ".join([BET] * 9))  # limits 1200 and 500: 15 and 6 sentences fit
    out, _new, objs = inv.check_question_answers({"answers": [a]}, "", set())
    assert out[0]["against"] == " ".join([BET] * 15) and out[0]["kill"] == " ".join([BET] * 6)
    assert "A1: sentences left out to fit: 5 of what argues against it, 3 of what would overturn it." in objs
    _out, _new, objs = inv.check_question_answers({"answers": [_answer()]}, "", set())
    assert not any("left out" in o for o in objs)


def test_a_first_sentence_cut_at_a_word_is_reported_as_a_cut():
    endless = " ".join(["word"] * 500) + "."  # one sentence of 2500 characters, then two more
    out, _new, objs = inv.check_question_answers({"answers": [_answer(answer=endless + " Two more. And a third.")]}, "", set())
    assert out[0]["answer"].endswith("…")
    assert "A1: the answer ran long; its first sentence is cut at a word and its last 2 sentences are not shown." in objs


def test_a_hedge_in_a_sentence_that_was_left_out_is_still_a_hedge():
    a = _answer(answer=" ".join([BET] * 13) + " Which loop comes first remains unknown.")
    out, _new, objs = inv.check_question_answers({"answers": [a]}, "", set())
    assert "remains unknown" not in out[0]["answer"]
    assert "A1 hedges instead of betting on the top-ranked answer." in objs


def test_the_first_placed_entry_keeps_its_text_and_the_report_leaves_it_out():
    out = decide.place_entries(_entries(), _decision())
    assert out[0]["place"] == {"place": 1, "of": 3} and out[0]["instead"] == "Co-occurrence only."
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in out]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": out}}))
    assert "Supported instead" not in md[md.index("**N03."):md.index("**N04.")]
    assert "**Supported instead:** The alpha loop." in md[md.index("**N04."):md.index("**N07.")]


def test_a_place_from_an_earlier_decision_does_not_survive_the_next_one():
    placed = decide.place_entries(_entries(), _decision())
    assert all("place" not in e for e in decide.place_entries(placed, {}))  # the decision was skipped this time
    seat = _decision()["contenders"][1]["key"]  # the seat of N03, which led; now its advocate is not heard
    again = decide.place_entries(placed, _decision(unheard=(seat,)))
    assert again[0]["place"] == {"place": None, "of": 2} and again[0]["instead"] == "Co-occurrence only."


def test_with_one_advocate_heard_its_entry_says_that_no_order_was_decided():
    d = _decision()
    k1, _heard, k3 = (c["key"] for c in d["contenders"])
    d.update(order=[], wins={}, pairs=[], decisions=[], unheard=[k1, k3])
    out = decide.place_entries(_entries(), d)
    assert out[0]["place"] == {"place": None, "of": 0, "heard": True} and out[1]["place"] == {"place": None, "of": 0}
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in out]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": out}}))
    assert ('*This mechanism was seated for the comparison and was heard, but no order was decided (why is said under '
            '"How the order was decided"). That says nothing for or against it.*') in md[md.index("**N03."):md.index("**N04.")]
    assert "not heard, so it holds no place" in md[md.index("**N04."):md.index("**N07.")]


def test_an_entry_that_lost_sentences_says_so():
    item = {"id": "N01", "kind": "alternative", "claim": "The myeloid loop", "recorded": "set aside", "source": "circuits",
            "ids": [], "reason": "", "question_id": ""}
    raw = {"id": "N01", "verdict": "not_shown", "instead": " ".join([BET] * 12), "would_revive": "Blockade."}  # limit 600: 7 fit
    out, objs = inv.check_ruled_out([raw], [item], {}, {})
    assert out[0]["instead"] == " ".join([BET] * 7) and out[0]["would_revive"] == "Blockade."
    assert "N01: sentences left out to fit: 5 of what is supported instead." in objs
    _out, objs = inv.check_ruled_out([{**raw, "instead": BET}], [item], {}, {})
    assert not any("left out" in o for o in objs)


SAID = ["The stromal loop comes first.", "Blockade stopped it in culture. The myeloid loop is second."]
PROSE = "The stromal loop comes first. Blockade stopped it in culture. The myeloid loop is second."


def test_a_text_written_as_a_list_of_sentences_is_read_as_prose():
    """Q7. One revised answer came back with its texts as lists of sentences; 24 were shown as bracketed lists."""
    a = _answer(answer=SAID, why_first=SAID, against=SAID, kill=SAID, cheapest_test=SAID, why=[{"text": SAID, "ids": ["R0001"]}],
                runners_up=[{"answer": SAID, "why_lower": SAID, "splits": SAID}],
                contrast=[{"measure": "Ligand alpha", "disease": "raised", "comparator": "low", "normal": "low", "plain": SAID}],
                checked=[{"what": SAID, "result": SAID, "ids": ["R0001"]}])
    w = {"claim": SAID, "kind": "positive", "novelty": "new", "why_new": SAID, "expected": SAID, "observed": SAID,
         "so": SAID, "kill": SAID, "cheapest_test": SAID}
    out, new, objs = inv.check_question_answers({"answers": [a], "whats_new": [w]}, "", {"R0001"})
    got = out[0]
    assert [got[k] for k in ("answer", "why_first", "against", "kill", "cheapest_test")] == [PROSE] * 5
    assert got["why"][0]["text"] == PROSE and got["runners_up"] == [{"answer": PROSE, "why_lower": PROSE, "splits": PROSE}]
    assert got["contrast"][0]["plain"] == PROSE and got["checked"] == [{"what": PROSE, "result": PROSE, "ids": ["R0001"]}]
    assert [new[0][k] for k in ("claim", "why_new", "expected", "observed", "so", "kill", "cheapest_test")] == [PROSE] * 7
    assert not re.search(r'": "\[', json.dumps([got, new[0]]))  # no text is a printed list
    assert not any("left out" in o for o in objs)
    # a list of blanks is no answer and no claim; a question written as a list still matches its first answer
    assert inv.usable_answers({"answers": [{"answer": ["", " "]}]}) == []
    first = {"answers": [_answer()], "whats_new": []}
    kept, said = inv.revised_reply(first, {"answers": [_answer(question=["Does the loop drive", "the lesion?"], answer=SAID)],
                                           "whats_new": [{"claim": [" "]}]}, ["R1"])
    assert len(kept["answers"]) == 1 and said == []


def test_an_entry_written_as_lists_of_sentences_is_read_as_prose():
    item = {"id": "N01", "kind": "alternative", "claim": "The myeloid loop", "recorded": "set aside", "source": "circuits",
            "ids": [], "reason": "", "question_id": ""}
    raw = {"id": "N01", "verdict": "not_shown", "because": SAID, "power": SAID, "instead": SAID, "would_revive": SAID}
    out, objs = inv.check_ruled_out([raw], [item], {}, {})
    assert [out[0][k] for k in ("because", "power", "instead", "would_revive")] == [PROSE] * 4
    assert not any("dropped" in o or "left out" in o for o in objs)


def test_the_roles_are_shown_a_seat_label_no_gene_is_written_like():
    from mechanist import agents
    assert f'"key": "{decide.SEAT}1"' in agents.READING_SYSTEM and f'"rival": "{decide.SEAT}2"' in agents.CHALLENGE_SYSTEM
    _seated, keys = _seats(3)
    assert keys == ["SEAT1", "SEAT2", "SEAT3"]


# ---- the whole-branch cold review (18 Nov): the answer's own checks ----
def test_a_dropped_sentence_leaves_no_piece_of_itself_behind():
    """Q7. The answer's prose was split where an abbreviation ends ("et al."), so a sentence dropped for a number the
    material lacks left its first words in the text that was shown."""
    cited = "Alpha is 2.1 in the disease. Smith et al. (2020) reported 9.9 elsewhere."
    kept = "Alpha is 2.1 in the disease."
    a = _answer(why_first=cited, against=cited, why=[{"text": cited, "ids": ["R0001"]}],
                checked=[{"what": "alpha by group", "result": cited, "ids": ["R0001"]}])
    w = {"claim": "Alpha marks the disease", "kind": "positive", "expected": cited, "observed": cited, "so": cited}
    out, new, _objs = inv.check_question_answers({"answers": [a], "whats_new": [w]}, "Alpha: 2.1", {"R0001"})
    assert out[0]["why_first"] == kept and out[0]["against"] == kept
    assert out[0]["why"] == [{"text": kept, "ids": ["R0001"]}] and out[0]["checked"][0]["result"] == kept
    assert [new[0][k] for k in ("expected", "observed", "so")] == [kept] * 3


def test_a_dropped_sentence_of_a_ruled_out_entry_leaves_no_piece_either():
    item = {"id": "N01", "kind": "alternative", "claim": "The myeloid loop", "recorded": "set aside", "source": "circuits",
            "ids": [], "reason": "Alpha: 2.1", "question_id": ""}
    cited = "Alpha is 2.1 in the disease. Smith et al. (2020) reported 9.9 elsewhere."
    out, objs = inv.check_ruled_out([{"id": "N01", "verdict": "not_shown", "because": cited, "power": cited}], [item], {}, {})
    assert out[0]["because"] == "Alpha is 2.1 in the disease." == out[0]["power"]
    assert "N01: 1 sentence(s) dropped, numbers or ids not in its results." in objs


def test_saying_that_first_place_remains_open_is_no_hedge_where_the_decision_left_it_open():
    """A7 (second review, A 2.2, B S2). The answer reports the decision when it says so, and only then: with first
    place firm, or with no decision at all, the same words are a hedge like any other, and so is "remains unknown"
    (never the decision's word)."""
    hedges = "A1 hedges instead of betting on the top-ranked answer."
    a = _answer(answer="The stromal loop is listed first, but first place remains open between it and the myeloid loop.")
    _out, _new, objs = inv.check_question_answers({"answers": [a]}, "", set(), first_open=True)
    assert hedges not in objs
    _out, _new, objs = inv.check_question_answers({"answers": [a]}, "", set())
    assert hedges in objs
    for said in ("What drives the lesion remains open.", "The driver in first place remains unknown."):
        _out, _new, objs = inv.check_question_answers({"answers": [_answer(answer=said)]}, "", set(), first_open=True)
        assert hedges in objs, said


def test_saying_that_this_run_cannot_say_whether_a_response_is_reported_is_no_hedge_where_the_decision_says_so():
    """Q9, A7 (whole-branch review, 4 Dec). Where the decision's lines on what was found in papers say that this run
    cannot say whether a response to a treatment is reported, the writer is told to say so. Those words then report
    the decision, as "first place remains open" does, and only then: another "cannot say" is a hedge all the same."""
    hedges = "A1 hedges instead of betting on the top-ranked answer."
    for told in ("The stromal loop comes first. This run cannot say whether one is reported.",
                 "The stromal loop comes first; this run cannot say whether a response to a treatment is reported.",
                 "The stromal loop comes first. This run cannot say whether a response has been reported."):
        _out, _new, objs = inv.check_question_answers({"answers": [_answer(answer=told)]}, "", set(), unreported=True)
        assert hedges not in objs, told
        _out, _new, objs = inv.check_question_answers({"answers": [_answer(answer=told)]}, "", set())
        assert hedges in objs, told
    for said in ("This run cannot say whether the stromal loop drives the lesion.",
                 "This run cannot say whether one is reported, and it cannot say which loop comes first.",
                 # a hedge on the mechanism in the same sentence as "is reported" (cold review of the fixes, 7 Dec)
                 "This run cannot say whether the stromal loop drives the lesion or whether a response is reported.",
                 "This run cannot say whether the loop or the influx comes first, and no response was reported.",
                 "This run cannot say whether the mechanism is right, though a response to the drug is reported."):
        _out, _new, objs = inv.check_question_answers({"answers": [_answer(answer=said)]}, "", set(), unreported=True)
        assert hedges in objs, said


def test_a_reworded_question_is_matched_before_the_one_the_revision_left_out():
    """A7. The revision reworded two questions and left the middle one out: the first-pass answer kept was the first
    that did not match word for word (a question the revision had answered), and the one left out was lost unsaid."""
    first = {"answers": [_answer(question="Does the stromal loop drive the lesion?", answer="First-pass one."),
                         _answer(question="Which drug should be tried first?", answer="First-pass two."),
                         _answer(question="What starts the myeloid influx?", answer="First-pass three.")],
             "whats_new": [{"claim": "The stromal loop is closed by ligand alpha."},
                           {"claim": "Plasma cells arrive only in old lesions."},
                           {"claim": "The myeloid influx precedes the ulcer."}]}
    revised = {"answers": [_answer(question="Does the stromal loop drive the lesion (question 1)?", answer="Revised one."),
                           _answer(question="What starts the influx of myeloid cells?", answer="Revised three.")],
               "whats_new": [{"claim": "Ligand alpha closes the stromal loop."},
                             {"claim": "The influx of myeloid cells precedes the ulcer."}]}
    kept, said = inv.revised_reply(first, revised, ["R0001"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "Revised three.", "First-pass two."]
    assert len(said) == 2
    assert "did not answer" in said[0] and "Which drug should be tried first?" in said[0]
    assert "is not shown" in said[1] and "Plasma cells arrive only in old lesions." in said[1]


def test_an_answer_to_a_new_question_takes_no_first_answers_place():
    """A7 (second review, B C2). The revision answered one question again and a new one in place of the second: the
    new one was taken for the second reworded, and the second's first answer was lost without a word. A rewording
    keeps most of the words; a question that shares fewer than half of the shorter one's is another question."""
    first = {"answers": [_answer(question="Does IL-17 from T cells drive the neutrophil influx?", answer="First-pass one."),
                         _answer(question="Is the B cell follicle a bystander?", answer="First-pass two.")]}
    revised = {"answers": [_answer(question="Does IL-17 from T cells drive the neutrophil influx?", answer="Revised one."),
                           _answer(question="Which drug is the one to try first?", answer="A new answer.")]}
    kept, said = inv.revised_reply(first, revised, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "A new answer.", "First-pass two."]
    assert len(said) == 1 and 'did not answer "Is the B cell follicle a bystander?"' in said[0] and "R0101" in said[0]
    # the same question in other letters is the same question
    again = {"answers": [_answer(question="does il-17 from t cells  drive the neutrophil influx?", answer="Revised one."),
                         _answer(question="IS THE B CELL FOLLICLE A BYSTANDER?", answer="Revised two.")]}
    kept, said = inv.revised_reply(first, again, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "Revised two."] and said == []


def test_each_revised_answer_takes_the_place_of_one_first_answer_and_no_more():
    """A7 (whole-branch review, 4 Dec). Answers were matched as a set of question texts: two first-pass answers that
    name no question, or one question, were one text, and a revision holding a single answer took the place of both.
    The second went without a word."""
    first = {"answers": [_answer(question="", answer="First-pass one."), _answer(question=None, answer="First-pass two.")]}
    kept, said = inv.revised_reply(first, {"answers": [_answer(question="", answer="Revised one.")]}, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "First-pass two."]
    assert len(said) == 1 and "name no question" in said[0] and '"First-pass two."' in said[0] and "R0101" in said[0]
    first = {"answers": [_answer(answer="First-pass one."), _answer(answer="First-pass two.")]}
    kept, said = inv.revised_reply(first, {"answers": [_answer(answer="Revised one.")]}, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "First-pass two."]
    assert len(said) == 1 and 'to "Does the loop drive the lesion?"' in said[0] and '"First-pass two."' in said[0]
    assert "did not answer" not in said[0]  # it answered that question, once
    # a reworded question takes one first answer too, where two first-pass answers have that one question
    asked = "Does the stromal loop drive the lesion?"
    first = {"answers": [_answer(question=asked, answer="First-pass one."), _answer(question=asked, answer="First-pass two.")]}
    reworded = {"answers": [_answer(question="Does the stromal loop drive the lesion (question 1)?", answer="Revised one.")]}
    kept, said = inv.revised_reply(first, reworded, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "First-pass two."] and len(said) == 1
    # a question the revision gives twice takes one first answer: the repeat is no rewording of a question like it
    one, two = "Does IL-17 from T cells drive the neutrophil influx?", "Does IL-17 from T cells drive the ulcer?"
    first = {"answers": [_answer(question=one, answer="First-pass one."), _answer(question=two, answer="First-pass two.")]}
    twice = {"answers": [_answer(question=one, answer="Revised one."), _answer(question=one, answer="Revised one again.")]}
    kept, said = inv.revised_reply(first, twice, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised one.", "Revised one again.", "First-pass two."]
    assert len(said) == 1 and f'did not answer "{two}"' in said[0]
    # a finding the first pass listed twice and the revision once is in the revision: nothing is said to be missing
    first = {"answers": [_answer()], "whats_new": [{"claim": "Ligand alpha closes the loop."}] * 2}
    kept, said = inv.revised_reply(first, {"answers": [_answer()], "whats_new": [{"claim": "Ligand alpha closes the loop."}]},
                                   ["R0101"])
    assert said == [] and len(kept["whats_new"]) == 1


def test_a_reworded_question_takes_the_one_it_shares_most_of_its_words_with_not_the_longest():
    """A7. Shared words are counted against all the words of the two, so a long question that happens to hold more of
    them is not taken in place of the short one that was reworded."""
    short = "Does the alpha loop drive the lesion?"
    long = ("Which of the alpha loop, the myeloid relay and the stromal niche should the lab block first, and in which "
            "patients does the lesion then clear?")
    first = {"answers": [_answer(question=long, answer="First-pass long."), _answer(question=short, answer="First-pass short.")]}
    revised = {"answers": [_answer(question="Does the alpha loop drive the lesion in patients?", answer="Revised short.")]}
    kept, said = inv.revised_reply(first, revised, ["R0101"])
    assert [a["answer"] for a in kept["answers"]] == ["Revised short.", "First-pass long."]
    assert len(said) == 1 and "Which of the alpha loop" in said[0]


def test_a_list_with_a_number_or_a_record_in_it_is_never_printed_as_a_list():
    """Q7. A text written as a list was read as prose only when every item was a string."""
    assert inv.as_text(["It is the loop.", 3]) == "It is the loop. 3"
    assert inv.as_text([{"x": 1}]) == ""
    assert inv.as_text(["First.", {"x": 1}, None, True, 2.5, " Second. "]) == "First. 2.5 Second."
    out, _new, _objs = inv.check_question_answers(
        {"answers": [_answer(answer=["Yes, the stromal loop.", 3], kill=[{"x": 1}])]}, "", set())
    assert out[0]["answer"] == "Yes, the stromal loop. 3" and out[0]["kill"] == ""
