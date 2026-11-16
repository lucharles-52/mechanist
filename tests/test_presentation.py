"""What the reader is shown (docs/SPEC.md Q7, Q8, A8): no text cut inside a sentence, mechanisms named in words and
never by a seat label, and a seated mechanism's place beside its verdict. Synthetic text only."""

import re

from mechanist import decide, report
from mechanist import investigate as inv

THREE = "Alpha cells start it. Beta cells keep it going for weeks. Gamma cells arrive last."
BET = "The stromal loop is the best bet because it alone has a bench result behind it."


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
    seated = [{"key": "K1", "source": "circuit", "rank": 1, "title": "Myeloid loop", "entries": []},
              {"key": "K2", "source": "readout", "rank": None, "entry": "N03", "entries": ["N03"],
               "title": "The alpha to stroma to chemokine loop"},
              {"key": "K3", "source": "circuit", "rank": 2, "title": "T cell loop", "entries": ["N04"]}]
    heard = [c["key"] for c in seated if c["key"] not in unheard]
    won = {("K1", "K2"): "K2", ("K1", "K3"): "K1", ("K2", "K3"): "K2"}
    ds = [{"a": a, "b": b, "winner": won.get((a, b)) or won[(b, a)], "counts": True, "basis": ["bench"],
           "why": "K2 has the bench result; K1's data are shared with the comparator, also in K1+ basal cells.",
           "flip": "K3 leads if blockade fails."} for a, b in decide.pair_list(heard)]
    return {"contenders": seated, "decisions": ds, **decide.tally(heard, ds), "briefs": {}, "unheard": list(unheard),
            "challenge": {"leader": "K2", "rival": "K1", "observation": "K1 leads if alpha is flat.", "result": "for_leader",
                          "counts": True, "text": "Alpha tracks the chemokine, as K2 predicts."}, "unseated": []}


def test_the_answers_material_names_mechanisms_in_words_never_by_seat():
    d = _decision()
    assert decide.names(d) == {"K1": "circuit 1", "K2": '"The alpha to stroma to chemokine loop"', "K3": "circuit 2"}
    text = decide.decision_text(d)
    assert not re.search(r"\bK\d+\b(?!\+)", text)  # no seat label is left for the answer to copy
    assert '1. "The alpha to stroma to chemokine loop" (argued against earlier, entry N03)' in text
    assert "2. circuit 1: Myeloid loop" in text
    assert ('"The alpha to stroma to chemokine loop" has the bench result; circuit 1\'s data are shared with the '
            "comparator, also in K1+ basal cells.") in text  # a keratin is not a seat
    assert "circuit 2 leads if blockade fails." in text and "circuit 1 leads if alpha is flat." in text
    assert 'as "The alpha to stroma to chemokine loop" predicts' in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": d}}))
    assert not re.search(r"\bK\d+\b(?!\+)", md) and "circuit 2 leads if blockade fails." in md


def test_two_seated_mechanisms_with_the_same_opening_get_different_names():
    long = "An interferon-licensed fibroblast that makes the chemokine and holds B cells in place"
    d = {"contenders": [{"key": "K1", "source": "readout", "entry": "N01", "title": long + " early"},
                        {"key": "K2", "source": "readout", "entry": "N02", "title": long + " late"}]}
    n = decide.names(d)
    assert n["K1"] != n["K2"] and "N01" in n["K1"] and "N02" in n["K2"]


def _entries():
    base = {"kind": "alternative", "recorded": "set aside", "source": "circuits", "standing": "candidate",
            "verdict": "not_shown", "because": "", "tests": [], "power": "", "would_revive": ""}
    return [{**base, "id": "N03", "claim": "The alpha to stroma to chemokine loop", "instead": "Co-occurrence only."},
            {**base, "id": "N04", "claim": "T cells drive the lesion", "instead": "The alpha loop."},
            {**base, "id": "N07", "claim": "One more", "instead": ""}]


def test_a_seated_entry_records_its_place_and_the_leader_shows_no_replacement():
    entries = _entries()
    out = decide.place_entries(entries, _decision())
    assert out[0]["place"] == {"place": 1, "of": 3} and out[0]["instead"] == ""
    assert out[1]["place"] == {"place": 3, "of": 3} and out[1]["instead"] == "The alpha loop."
    assert "place" not in out[2]  # it never sat
    assert entries[0]["instead"] == "Co-occurrence only." and "place" not in entries[0]  # the read-out is not rewritten
    out = decide.place_entries(entries, _decision(unheard=("K3",)))
    assert out[0]["place"] == {"place": 1, "of": 2} and out[1]["place"] == {"place": None, "of": 2}
    assert decide.place_entries(entries, {}) == entries


def test_the_report_gives_the_place_beside_the_verdict():
    entries = decide.place_entries(_entries(), _decision(unheard=("K3",)))
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in entries]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": entries}}))
    first = md[md.index("**N03."):md.index("**N04.")]
    assert "came first of the 2 mechanisms compared" in first and "Supported instead" not in first
    assert "was seated for the comparison and not heard, so it holds no place" in md[md.index("**N04."):md.index("**N07.")]
    assert "compared" not in md[md.index("**N07."):]
    assert report.place_words({"place": 2, "of": 5}) == "second of the 5 mechanisms compared"


def test_a_pairs_reasons_name_the_mechanisms_not_their_seats_in_the_pair():
    seated = [{"key": "K1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "K2", "source": "readout", "entry": "N03", "title": "Rank 2. The alpha loop."}]
    ds = [{"a": a, "b": b, "winner": "K2", "counts": True, "basis": ["bench"], "flip": "Mechanism 1 leads if blockade fails.",
           "why": f"Mechanism {2 if a == 'K1' else 1} has the bench passage; mechanism {1 if a == 'K1' else 2} has only data."}
          for a, b in decide.pair_list(["K1", "K2"])]
    d = {"contenders": seated, "decisions": ds, **decide.tally(["K1", "K2"], ds), "briefs": {}, "challenge": {}}
    assert decide.names(d)["K2"] == '"The alpha loop"'  # an earlier stage's "Rank 2." is not part of its name
    for text in (decide.decision_text(d), "\n".join(report.decision_section({"ruled_out": {"decision": d}}))):
        assert '"The alpha loop" has the bench passage; circuit 1 has only data.' in text
        assert "circuit 1 leads if blockade fails." in text and not re.search(r"(?i)\bmechanism [12]\b", text)
