"""The decision before the answer (docs/SPEC.md, section A): who sits, what each role's reply may rest on, how a
pair is decided and how the order is made. Synthetic mechanisms only."""

import re

from mechanist import decide, report
from mechanist.records import ToolResult

LAB = ("Recombinant ligand alpha added to cultured stromal cells induced the chemokine within six hours in three "
       "donors. Blocking the receptor abolished the response.")
QUESTION = "Does the alpha to stroma to chemokine loop that our grant proposes drive the lesion?"
PAPER = "Stromal cells exposed to ligand alpha secrete the chemokine and attract lymphocytes into the tissue."


def _lit(rid, sentence=PAPER):
    return ToolResult(id=rid, tool="literature_search", args={"query": "alpha stroma"}, ok=True,
                      summary=f'1 paper\nPMID 1 A paper\n  "{sentence}"',
                      data={"papers": [{"pmid": "1", "title": "A paper", "quotes": [sentence]}]})


def _data(rid, summary="ligand alpha: disease 2.1, comparator 1.9, normal 0.4 (per donor)"):
    return ToolResult(id=rid, tool="gene_profile", args={}, ok=True, summary=summary)


def _circs():
    return [{"rank": 1, "title": "Myeloid loop", "summary": "myeloid cells feed themselves"},
            {"rank": 2, "title": "T cell loop", "summary": "T cells drive it"}]


def _entries():
    base = {"standing": "candidate", "verdict": "not_shown", "because": "", "tests": []}
    return [
        {**base, "id": "N01", "kind": "role", "claim": "B cells organize"},  # a role is not a mechanism
        {**base, "id": "N02", "kind": "alternative", "claim": "A late-arriving cell maintains it"},
        {**base, "id": "N03", "kind": "alternative", "claim": "The alpha to stroma to chemokine loop"},
        {**base, "id": "N04", "kind": "hypothesis", "claim": "T cells drive the lesion"},
        {**base, "id": "N05", "kind": "hypothesis", "claim": "Refuted at the bench", "verdict": "ruled_out", "standing": "set_aside"},
        {**base, "id": "N06", "kind": "alternative", "claim": "A mechanism from the literature"},
        {**base, "id": "N07", "kind": "alternative", "claim": "One more"},
    ]


def test_circuits_sit_first_then_standing_mechanisms_by_what_they_rest_on():
    seating = {
        "N03": {"same_as": 0, "rests_on": "bench", "passage": "Recombinant ligand alpha added to cultured stromal cells induced the chemokine"},
        "N04": {"same_as": 2, "rests_on": "other"},  # the same mechanism as circuit 2: it does not sit twice
        "N06": {"same_as": 0, "rests_on": "literature"},
        "N02": {"same_as": 0, "rests_on": "other"},
        "N07": {"same_as": 9, "rests_on": "bench", "passage": "this passage is in no bench note at all, anywhere"},
    }
    seated, unseated = decide.contenders(_circs(), _entries(), seating, cap=4, lab=LAB, question=QUESTION)
    assert [(c["key"], c["source"], c["title"]) for c in seated] == [
        ("SEAT1", "circuit", "Myeloid loop"), ("SEAT2", "circuit", "T cell loop"),
        ("SEAT3", "readout", "The alpha to stroma to chemokine loop"), ("SEAT4", "readout", "A mechanism from the literature")]
    assert seated[1]["entries"] == ["N04"] and seated[2]["rests_on"] == "bench" and seated[2]["entry"] == "N03"
    # N07 claimed the bench with a passage that is not there, and a circuit that does not exist: it is "other"
    assert [(u["entry"], u["rests_on"]) for u in unseated] == [("N02", "other"), ("N07", "other")]
    assert all("N01" != u["entry"] and "N05" != u["entry"] for u in unseated)


def test_a_mechanism_proposed_in_the_question_sits_before_the_literature_and_no_seating_reply_still_seats():
    seating = {"N06": {"rests_on": "literature"},
               "N02": {"rests_on": "question", "passage": "the alpha to stroma to chemokine loop that our grant proposes"}}
    seated, _un = decide.contenders(_circs(), _entries(), seating, cap=5, lab="", question=QUESTION)
    assert [c.get("entry") for c in seated[2:]] == ["N02", "N06", "N03"]
    seated, unseated = decide.contenders(_circs(), _entries(), {}, cap=3)
    assert [c.get("entry") for c in seated[2:]] == ["N02"] and len(unseated) == 4


def test_the_advocates_known_steps_need_a_passage_that_code_finds():
    results = {"R1": _lit("R1"), "R2": _data("R2")}
    raw = {"version": "alpha makes stroma secrete the chemokine", "steps": [
        {"step": "alpha acts on stroma", "known_by": "bench", "passage": "Blocking the receptor abolished the response", "ids": []},
        {"step": "stroma attracts lymphocytes", "known_by": "literature",
         "passage": "Stromal cells exposed to ligand alpha secrete the chemokine and attract lymphocytes", "ids": ["R1"]},
        {"step": "lymphocytes make antibody", "known_by": "literature",
         "passage": "Antibody from these cells was shown to fix complement in vivo in mice", "ids": ["R1"]},
        {"step": "a drug helps", "known_by": "clinical", "passage": "", "ids": []}],
        "data_for": [{"what": "alpha is raised", "ids": ["R2"]}, {"what": "made up", "ids": ["R99"]}],
        "bridge": "antibody links to complement", "prediction": "chemokine falls with blockade", "test": "stain"}
    b = decide.check_brief(raw, "SEAT3", ["R1", "R2"], results, LAB)
    assert [s["known_by"] for s in b["steps"]] == ["bench", "literature", "argued", "argued"]
    assert b["steps"][2]["note"] and b["steps"][0]["passage"].startswith("Blocking the receptor")
    assert [d["what"] for d in b["data_for"]] == ["alpha is raised"]
    assert b["grounds"] == ["bench", "data_for", "literature"] and b["prediction"] == "chemokine falls with blockade"
    empty = decide.check_brief(None, "SEAT1", [], {}, "")
    assert empty["key"] == "SEAT1" and empty["grounds"] == [] and empty["steps"] == []


def test_a_roles_text_written_as_a_list_of_sentences_is_heard():
    """Q7. A text a role wrote as a list of its sentences was dropped for its shape, so the advocate read as unheard."""
    said = ["Alpha makes stroma secrete the chemokine.", "Lymphocytes follow it into the tissue."]
    raw = {"version": said, "steps": [{"step": ["Alpha acts on stroma."], "known_by": "argued", "ids": []}],
           "bridge": said, "prediction": said, "test": said}
    b = decide.check_brief(raw, "SEAT1", [], {}, "")
    prose = "Alpha makes stroma secrete the chemokine. Lymphocytes follow it into the tissue."
    assert [b[k] for k in ("version", "bridge", "prediction", "test")] == [prose] * 4
    assert [s["step"] for s in b["steps"]] == ["Alpha acts on stroma."] and decide.heard(b)
    assert decide.check_brief({"version": [{"text": "x"}]}, "SEAT1", [], {}, "")["version"] == ""  # not a list of sentences
    # second review 1.2: a list with something else among its sentences lost every sentence; it is read like any
    # other text written as a list (`inv.as_text`): the sentences are kept, what is no text is not shown
    mixed = decide.check_brief({"version": ["Alpha is raised.", {"note": "x"}], "bridge": ["Stroma answers it.", True]},
                               "SEAT1", [], {}, "")
    assert (mixed["version"], mixed["bridge"]) == ("Alpha is raised.", "Stroma answers it.") and decide.heard(mixed)


def test_a_reading_against_needs_a_positive_control_and_a_paper_claim_needs_its_passage():
    results = {"R1": _lit("R1"), "R2": _data("R2"), "R3": _data("R3", "interferon response: detected in the positive tissue")}
    raw = [
        {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "raised against normal", "by": "data", "ids": ["R2"]},
        {"key": "SEAT1", "aspect": "specific", "reading": "against", "text": "not above the comparator", "by": "data", "ids": ["R2"]},
        {"key": "SEAT2", "aspect": "specific", "reading": "against", "text": "absent", "by": "data", "ids": ["R2"],
         "control": {"id": "R3", "shows": "the same score detects interferon response in positive tissue", "known_by": "R1"}},
        {"key": "SEAT2", "aspect": "involved", "reading": "for", "text": "papers say so", "by": "literature",
         "passage": "A sentence that the retrieved paper does not contain, written from memory", "ids": ["R1"]},
        {"key": "SEAT9", "aspect": "involved", "reading": "for", "text": "unknown mechanism", "by": "data", "ids": ["R2"]},
        {"key": "SEAT1", "aspect": "starts", "reading": "for", "text": "not this reader's aspect", "by": "data", "ids": ["R2"]},
    ]
    got = decide.check_readings(raw, "comparator", ["SEAT1", "SEAT2"], ["R1", "R2", "R3"], results, LAB)
    assert [(r["key"], r["aspect"], r["reading"], r["counts"]) for r in got] == [
        ("SEAT1", "involved", "for", True), ("SEAT1", "specific", "against", False),
        ("SEAT2", "specific", "against", True), ("SEAT2", "involved", "for", False)]
    assert "positive control" in got[1]["note"] and "passage" in got[3]["note"]
    assert decide.check_readings(None, "timeline", ["SEAT1"], [], {}, "") == []


def test_the_challenge_moves_nothing_against_the_leader_without_a_control():
    results = {"R2": _data("R2")}
    raw = {"rival": "SEAT2", "observation": "x tracks y", "test": "covary", "result": "against_leader", "text": "flat", "ids": ["R2"]}
    c = decide.check_challenge(raw, "SEAT1", ["SEAT1", "SEAT2"], ["R2"], results, "")
    assert (c["leader"], c["rival"], c["result"], c["counts"]) == ("SEAT1", "SEAT2", "against_leader", False) and c["note"]
    c = decide.check_challenge({**raw, "result": "for_rival"}, "SEAT1", ["SEAT1", "SEAT2"], ["R2"], results, "")
    assert c["counts"] is True
    c = decide.check_challenge({**raw, "result": "for_rival"}, "SEAT1", ["SEAT1", "SEAT2"], [], results, "")
    assert c["counts"] is False and "own thread" in c["note"]  # a result of the run that its thread did not make
    lit = {"R1": _lit("R1")}
    c = decide.check_challenge({**raw, "result": "for_rival", "ids": ["R1"]}, "SEAT1", ["SEAT1", "SEAT2"], ["R1"], lit, "")
    assert c["counts"] is False  # a paper is not a test in these data
    c = decide.check_challenge({**raw, "rival": "SEAT1"}, "SEAT1", ["SEAT1", "SEAT2"], ["R2"], results, "")
    assert c["rival"] == "" and c["counts"] is False
    assert decide.check_challenge(None, "SEAT1", ["SEAT1", "SEAT2"], [], {}, "")["result"] == "not_run"


def _briefs():
    return {"SEAT1": {"key": "SEAT1", "steps": [], "data_for": [{"what": "raised", "ids": ["R2"]}], "grounds": ["data_for"]},
            "SEAT2": {"key": "SEAT2", "steps": [{"step": "s", "known_by": "bench", "passage": "p"}], "data_for": [],
                   "grounds": ["bench"]}}


def test_a_pair_names_a_winner_and_its_basis_is_checked():
    readings = [{"key": "SEAT1", "aspect": "specific", "reading": "against", "by": "data", "counts": False, "reader": "comparator"},
                {"key": "SEAT2", "aspect": "starts", "reading": "for", "by": "data", "counts": True, "reader": "timeline"}]
    d = decide.check_pair({"winner": 2, "basis": ["bench", "literature", "data_against", "timing", "probability"],
                           "why": "known to work", "flip": "blockade fails"}, "SEAT1", "SEAT2", _briefs(), readings)
    assert d["winner"] == "SEAT2" and d["basis"] == ["bench", "timing"] and d["counts"] is True
    assert sorted(x["basis"] for x in d["dropped"]) == ["data_against", "literature"]  # an unknown word is not a basis
    # the data against SEAT2 never had a control, so a decision resting on it alone decides nothing
    d = decide.check_pair({"winner": 1, "basis": ["data_against"], "why": "", "flip": ""}, "SEAT1", "SEAT2", _briefs(), readings)
    assert d["winner"] == "SEAT1" and d["basis"] == [] and d["counts"] is False
    d = decide.check_pair({"winner": 1, "basis": ["story"], "why": "it explains the phenotype", "flip": "x"}, "SEAT1", "SEAT2",
                          _briefs(), readings)
    assert d["counts"] is True and d["story_alone"] is True
    d = decide.check_pair({"winner": "neither", "basis": ["story"]}, "SEAT1", "SEAT2", _briefs(), readings)
    assert d["winner"] == "" and d["counts"] is False and "neither" not in d  # A1: no field in which to abstain
    assert decide.check_pair(None, "SEAT1", "SEAT2", _briefs(), readings)["counts"] is False


def test_data_against_counts_with_a_controlled_reading_or_challenge_on_the_loser():
    readings = [{"key": "SEAT1", "aspect": "specific", "reading": "against", "by": "data", "counts": True, "reader": "comparator"}]
    d = decide.check_pair({"winner": 2, "basis": ["data_against"], "flip": "x"}, "SEAT1", "SEAT2", _briefs(), readings)
    assert d["basis"] == [] and d["counts"] is False  # "not above the comparator" is never a negative (E2, E6)
    readings = [{"key": "SEAT1", "aspect": "involved", "reading": "against", "by": "data", "counts": True, "reader": "comparator"}]
    d = decide.check_pair({"winner": 2, "basis": ["data_against"], "flip": "x"}, "SEAT1", "SEAT2", _briefs(), readings)
    assert d["basis"] == ["data_against"] and d["counts"] is True
    ch = {"leader": "SEAT1", "rival": "SEAT2", "result": "against_leader", "counts": True}
    d = decide.check_pair({"winner": 2, "basis": ["data_against"], "flip": "x"}, "SEAT1", "SEAT2", _briefs(), [], ch)
    assert d["counts"] is True
    ch = {"leader": "SEAT1", "rival": "SEAT2", "result": "for_rival", "counts": True}
    d = decide.check_pair({"winner": 2, "basis": ["data_for"], "flip": "x"}, "SEAT1", "SEAT2", _briefs(), [], ch)
    assert d["basis"] == ["data_for"]


def _d(a, b, winner, counts=True, why=""):
    return {"a": a, "b": b, "winner": winner, "counts": counts, "basis": ["story"], **({"why": why} if why else {})}


def _first(pair, askings, won, firm, **more):
    """A first-place record as `decide.first_place` gives it."""
    return {"pair": pair, "askings": askings, "won": dict(zip(pair, won)), "firm": firm,
            "story_alone": 0, "unread": 0, "repeats": 0, **more}


def test_every_pair_is_asked_in_both_orders_and_a_win_needs_both():
    assert decide.pair_list(["SEAT1", "SEAT2", "SEAT3"]) == [("SEAT1", "SEAT2"), ("SEAT2", "SEAT1"), ("SEAT1", "SEAT3"), ("SEAT3", "SEAT1"),
                                                    ("SEAT2", "SEAT3"), ("SEAT3", "SEAT2")]
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2"),  # SEAT2 beats SEAT1 in both orders
          _d("SEAT1", "SEAT3", "SEAT1"), _d("SEAT3", "SEAT1", "SEAT3"),  # the first seat won each time: split
          _d("SEAT2", "SEAT3", "SEAT3"), _d("SEAT3", "SEAT2", "SEAT3", counts=False)]  # one reply decided nothing: undecided
    t = decide.tally(keys, ds)
    assert t["order"] == ["SEAT2", "SEAT1", "SEAT3"] and t["wins"] == {"SEAT1": 0, "SEAT2": 1, "SEAT3": 0}
    assert [p["result"] for p in t["pairs"]] == ["SEAT2", "split", "undecided"]
    # a pair asked again (after the challenge) is read from its latest replies; nobody leaves the list
    # (SEAT2 and SEAT3 are then level on one pair each, and SEAT3 won the pair between them: it is ahead, A7)
    t = decide.tally(keys, ds + [_d("SEAT2", "SEAT3", "SEAT3"), _d("SEAT3", "SEAT2", "SEAT3")])
    assert t["order"] == ["SEAT3", "SEAT2", "SEAT1"] and set(t["order"]) == set(keys)
    assert decide.tally(keys, [])["order"] == keys
    t = decide.tally(keys, ds + [_d("SEAT1", "SEAT2", "SEAT1", counts=False), _d("SEAT2", "SEAT1", "", counts=False)])
    assert t["wins"]["SEAT2"] == 1 and t["pairs"][0]["result"] == "SEAT2"  # asked again, no usable reply: the earlier stands


def test_the_decision_is_shown_to_the_answer_as_an_order_with_its_reasons():
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "SEAT2", "source": "readout", "entry": "N03", "title": "The alpha loop", "rests_on": "bench"}]
    ds = [{**_d("SEAT1", "SEAT2", "SEAT2"), "why": "known at the bench", "flip": "blockade fails", "basis": ["bench"]},
          {**_d("SEAT2", "SEAT1", "SEAT2"), "why": "bench", "flip": "blockade fails", "basis": ["bench", "story"]}]
    decision = {"contenders": seated, "decisions": ds, **decide.tally(["SEAT1", "SEAT2"], ds), "briefs": _briefs(),
                "challenge": {}, "unseated": [{"entry": "N07", "claim": "One more", "rests_on": "other"}]}
    text = decide.decision_text(decision)
    assert text.index("The alpha loop") < text.index("Myeloid loop")
    assert "bench" in text and "blockade fails" in text and "One more" in text
    assert decide.decision_text({}) == ""


def test_the_report_says_how_the_order_was_decided():
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "SEAT2", "source": "readout", "entry": "N03", "title": "The alpha loop", "rests_on": "bench"}]
    ds = [{**_d("SEAT1", "SEAT2", "SEAT2"), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]},
          {**_d("SEAT2", "SEAT1", "SEAT2"), "why": "bench.", "flip": "blockade fails", "basis": ["bench", "story"]}]
    decision = {"contenders": seated, "decisions": ds, **decide.tally(["SEAT1", "SEAT2"], ds), "briefs": _briefs(),
                "challenge": {"leader": "SEAT2", "rival": "SEAT1", "observation": "x tracks y.", "result": "against_leader",
                              "text": "flat", "counts": False, "note": "no positive control"},
                "unseated": [{"entry": "N07", "claim": "One more", "rests_on": "other"}]}
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert md.index("| 1 | The alpha loop") < md.index("| 2 | Myeloid loop")
    assert "**The alpha loop** before Myeloid loop: the lab's bench results" in md and "blockade fails" in md
    assert "This moved nothing: no positive control." in md and "One more" in md
    # second review (A 1.3, 3.4; B C5): the result is said in words, never by the word of the challenger's form
    assert ("**The challenger's test.** What would put Myeloid loop ahead of The alpha loop: x tracks y. Tested in these "
            "data, the result went against The alpha loop: flat This moved nothing: no positive control.") in md
    text = decide.decision_text(decision)
    assert ('Challenge to "The alpha loop" from circuit 1: x tracks y. The result went against "The alpha loop": '
            "flat It does not count: no positive control.") in text
    for word in decide.CHALLENGE:
        assert word not in md and word not in text
    bare = {**decision, "challenge": {"leader": "SEAT2", "rival": "SEAT1", "observation": "x tracks y.", "result": "not_run",
                                      "text": "", "counts": False, "note": "the test was not run"}}
    md = "\n".join(report.decision_section({"ruled_out": {"decision": bare}}))
    assert "ahead of The alpha loop: x tracks y. This moved nothing: the test was not run." in md and "not_run" not in md
    assert "x tracks y. It does not count: the test was not run." in decide.decision_text(bare)
    assert "not_run" not in decide.decision_text(bare)
    went = {**decision, "challenge": {"leader": "SEAT2", "rival": "SEAT1", "observation": "x tracks y.", "result": "for_rival",
                                      "text": "", "counts": True, "note": ""}}
    md = "\n".join(report.decision_section({"ruled_out": {"decision": went}}))
    assert "x tracks y. Tested in these data, the result went for Myeloid loop.\n" in md
    assert decide.decision_text(went).splitlines()[-2].endswith("x tracks y. The result went for circuit 1.")
    assert report.decision_section({"ruled_out": {"decision": {}}}) == [] and report.decision_section({}) == []


def test_an_artefact_explanation_does_not_sit_as_a_mechanism():
    seating = {"N02": {"rests_on": "artifact"}, "N03": {"rests_on": "other"}}
    seated, unseated = decide.contenders(_circs(), _entries()[:3], seating, cap=5)
    assert [c.get("entry") for c in seated[2:]] == ["N03"]
    assert unseated == [{"entry": "N02", "claim": "A late-arriving cell maintains it", "rests_on": "artifact"}]


def test_the_ground_is_the_source_the_passage_was_found_in_not_the_label():
    results = {"R1": _lit("R1"), "R2": _data("R2")}
    paper = "Stromal cells exposed to ligand alpha secrete the chemokine and attract lymphocytes"
    b = decide.check_brief({"steps": [{"step": "s1", "known_by": "bench", "passage": paper, "ids": ["R1"]}]},
                           "SEAT1", ["R1"], results, "")  # called bench, found in a paper, and there is no bench note
    assert b["grounds"] == ["literature"] and b["steps"][0]["known_by"] == "literature"
    b = decide.check_brief({"steps": [{"step": "s1", "known_by": "literature",
                                       "passage": "Blocking the receptor abolished the response", "ids": []},
                                      {"step": "s2", "known_by": "clinical", "passage": paper, "ids": ["R1"]}]},
                           "SEAT1", ["R1"], results, LAB)
    assert [s["known_by"] for s in b["steps"]] == ["bench", "clinical"] and b["grounds"] == ["bench", "clinical"]
    got = decide.check_readings([{"key": "SEAT1", "aspect": "clinical", "reading": "against", "by": "bench", "passage": paper,
                                  "text": "a drug failed", "ids": ["R1"]}], "clinician", ["SEAT1"], ["R1"], results, "")
    assert got[0]["counts"] is True and got[0]["by"] == "literature"
    # a paper is not data for a mechanism
    b = decide.check_brief({"data_for": [{"what": "a paper says so", "ids": ["R1"]}, {"what": "raised", "ids": ["R2"]}]},
                           "SEAT1", ["R1", "R2"], results, "")
    assert [d["what"] for d in b["data_for"]] == ["raised"]


def test_a_malformed_reply_is_read_as_empty_not_a_crash():
    b = decide.check_brief({"steps": 5, "data_for": "none", "version": ["x"]}, "SEAT1", [], {}, "")
    assert b["steps"] == [] and b["data_for"] == [] and b["grounds"] == []
    assert decide.check_readings({"readings": 1}, "comparator", ["SEAT1"], [], {}, "") == []
    assert decide.check_pair({"winner": [1], "basis": 7}, "SEAT1", "SEAT2", _briefs(), [])["counts"] is False


def test_a_bench_backed_mechanism_sits_past_the_cap_and_the_circuits_always_sit():
    circs = [{"rank": n, "title": f"Circuit {n}", "summary": ""} for n in range(1, 7)]
    seating = {"N03": {"rests_on": "bench", "passage": "Blocking the receptor abolished the response"},
               "N06": {"rests_on": "literature"}}
    seated, unseated = decide.contenders(circs, _entries(), seating, cap=5, lab=LAB)
    assert [c.get("entry") or c["rank"] for c in seated] == [1, 2, 3, 4, 5, 6, "N03"]
    assert {u["entry"] for u in unseated} == {"N02", "N04", "N06", "N07"}


def test_the_seating_reply_is_read_loosely_for_the_circuit_and_the_artefact_word():
    seating = {"N04": {"same_as": "circuit 2"}, "N03": {"same_as": 1.0}, "N02": {"rests_on": "Artefact."},
               "N06": {"same_as": "0"}}
    seated, unseated = decide.contenders(_circs(), _entries(), seating, cap=5)
    assert seated[0]["entries"] == ["N03"] and seated[1]["entries"] == ["N04"]
    assert [c.get("entry") for c in seated[2:]] == ["N06", "N07"]
    assert [(u["entry"], u["rests_on"]) for u in unseated] == [("N02", "artifact")]


def test_one_reading_per_mechanism_and_aspect_and_the_missing_ones_are_named():
    results = {"R2": _data("R2")}
    raw = [{"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "first", "by": "data", "ids": ["R2"]},
           {"key": "SEAT1", "aspect": "involved", "reading": "against", "text": "second", "by": "data", "ids": ["R2"]}]
    got = decide.check_readings(raw, "comparator", ["SEAT1", "SEAT2"], ["R2"], results, "")
    assert [(r["key"], r["aspect"], r["text"]) for r in got] == [("SEAT1", "involved", "first")]
    assert decide.missing_readings(got, "comparator", ["SEAT1", "SEAT2"]) == ["SEAT1 specific", "SEAT2 involved", "SEAT2 specific"]


def test_a_quoted_passage_against_the_loser_can_carry_the_choice():
    readings = [{"key": "SEAT1", "aspect": "clinical", "reading": "against", "by": "clinical", "counts": True, "reader": "clinician"}]
    d = decide.check_pair({"winner": 2, "basis": ["clinical"], "flip": "x"}, "SEAT1", "SEAT2",
                          {"SEAT1": {"grounds": []}, "SEAT2": {"grounds": []}}, readings)
    assert d["basis"] == ["clinical"] and d["counts"] is True
    d = decide.check_pair({"winner": 1, "basis": ["clinical"], "flip": "x"}, "SEAT1", "SEAT2",
                          {"SEAT1": {"grounds": []}, "SEAT2": {"grounds": []}}, readings)
    assert d["counts"] is False  # the passage is against SEAT1, it cannot carry SEAT1


def test_free_text_keeps_only_numbers_and_ids_the_roles_material_holds():
    results = {"R2": _data("R2")}
    b = decide.check_brief({"version": "Alpha is 2.1 in the disease. It is 87 fold higher in every donor.",
                            "prediction": "Blockade lowers it (R0777). The chemokine falls."}, "SEAT1", ["R2"], results, "")
    assert b["version"] == "Alpha is 2.1 in the disease." and b["prediction"] == "The chemokine falls."
    c = decide.check_challenge({"rival": "SEAT2", "result": "for_rival", "ids": ["R2"], "observation": "x tracks y.",
                                "text": "Alpha is 1.9 in the comparator. It rose 12.4 fold."}, "SEAT1", ["SEAT1", "SEAT2"], ["R2"],
                               results, "")
    assert c["text"] == "Alpha is 1.9 in the comparator."
    d = decide.check_pair({"winner": 2, "basis": ["bench"], "why": "Known at the bench. It is 12.4 fold higher in 87% of donors.",
                           "flip": "Blockade fails."}, "SEAT1", "SEAT2", _briefs(), [], src="the bench shows the step; alpha 2.1")
    assert d["why"] == "Known at the bench." and d["flip"] == "Blockade fails."


def test_a_choice_on_story_alone_is_said_so_and_artefacts_are_listed():
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "SEAT2", "source": "readout", "entry": "N03", "title": "The alpha loop", "rests_on": "other"}]
    ds = [{**_d("SEAT1", "SEAT2", "SEAT2"), "why": "fuller.", "flip": "f", "story_alone": True},
          {**_d("SEAT2", "SEAT1", "SEAT2"), "why": "fuller.", "flip": "f", "story_alone": True}]
    decision = {"contenders": seated, "decisions": ds, **decide.tally(["SEAT1", "SEAT2"], ds), "briefs": {}, "challenge": {},
                "unseated": [{"entry": "N20", "claim": "Site and batch explain it", "rests_on": "artifact"}]}
    assert "on argument alone" in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "on argument alone" in md and "Site and batch explain it" in md and "left to the checks" in md


def test_a_seat_label_a_role_wrote_loosely_is_still_read():
    keys = [f"{decide.SEAT}1", f"{decide.SEAT}2"]
    got = decide.check_readings([{"key": "seat 1", "aspect": "involved", "reading": "silent"},
                                 {"key": "K1", "aspect": "specific", "reading": "silent"}], "comparator", keys, [], {})
    assert [(r["key"], r["aspect"]) for r in got] == [(keys[0], "involved")]  # a keratin is no seat
    assert decide.check_challenge({"rival": "Seat-2", "result": "not_run"}, keys[0], keys, [], {})["rival"] == keys[1]


def _r(key, aspect, reading, counts, text="", **kw):
    return {"reader": "comparator", "key": key, "aspect": aspect, "reading": reading, "counts": counts, "text": text, **kw}


def test_a_reading_that_counts_in_any_write_up_is_kept_and_silence_does_not_displace_it():
    """A4. The same thread written up three times: what one write-up found and code checked stands."""
    one = [_r("SEAT1", "involved", "silent", False, "the figures are not shown"),
           _r("SEAT2", "involved", "for", False, "no ids", note="it cites no result of this run")]
    two = [_r("SEAT1", "involved", "for", True, "raised"), _r("SEAT2", "involved", "silent", False)]
    three = [_r("SEAT1", "involved", "for", True, "raised again"), _r("SEAT1", "specific", "silent", False)]
    got = decide.pool_readings([one, two, three])
    assert [(r["key"], r["aspect"], r["reading"], r["counts"], r["text"], r["draw"]) for r in got] == [
        ("SEAT1", "involved", "for", True, "raised", 2),  # found in the second write-up: kept over the first's silence
        ("SEAT2", "involved", "for", False, "no ids", 1),  # none counts: the first reading given, with why not
        ("SEAT1", "specific", "silent", False, "", 3)]
    assert decide.missing_readings(got, "comparator", ["SEAT1", "SEAT2"]) == ["SEAT2 specific"]
    assert decide.pool_readings([one]) == [{**r, "draw": 1} for r in one] and decide.pool_readings([]) == []
    assert decide.pool_readings([[], two]) == [{**two[0], "draw": 2}, {**two[1], "draw": 2}]


def test_counted_readings_for_and_against_are_both_kept_for_the_pi():
    one = [_r("SEAT1", "involved", "for", True, "raised in the lesion")]
    two = [_r("SEAT1", "involved", "against", True, "absent where the control detects it")]
    got = decide.pool_readings([one, two, one])
    assert [(r["reading"], r["draw"]) for r in got] == [("for", 1), ("against", 2)]
    shown = decide.mechanism_text({"key": "SEAT1", "title": "Myeloid loop"}, {}, got)
    assert "raised in the lesion" in shown and "absent where the control detects it" in shown


def _two():
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop", "entries": ["N04"]},
              {"key": "SEAT2", "source": "readout", "entry": "N03", "title": "The alpha loop", "rests_on": "bench"},
              {"key": "SEAT3", "source": "readout", "entry": "N06", "title": "A third mechanism"}]
    ds = [{**_d(a, b, w), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]} for a, b, w in (
        ("SEAT1", "SEAT2", "SEAT2"), ("SEAT2", "SEAT1", "SEAT2"), ("SEAT1", "SEAT3", "SEAT1"), ("SEAT3", "SEAT1", "SEAT1"),
        ("SEAT2", "SEAT3", "SEAT2"), ("SEAT3", "SEAT2", "SEAT2"))]
    return seated, ds


def test_first_place_is_firm_only_when_every_asking_names_the_leader():
    """A7. The top pair asked again: the two replies that stand and the confirming ones."""
    order = ["SEAT2", "SEAT1", "SEAT3"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2"), _d("SEAT2", "SEAT3", "SEAT3"), _d("SEAT3", "SEAT2", "SEAT3")]
    again = [_d("SEAT2", "SEAT1", "SEAT2", why="a."), _d("SEAT1", "SEAT2", "SEAT2", why="b."),
             _d("SEAT2", "SEAT1", "SEAT2", why="c."), _d("SEAT1", "SEAT2", "SEAT2", why="d.")]  # each a new reply
    pair = ["SEAT2", "SEAT1"]
    assert decide.first_place(order, ds, again) == _first(pair, 6, (6, 0), True)
    again[3] = _d("SEAT1", "SEAT2", "SEAT1")  # one asking in six went the other way
    assert decide.first_place(order, ds, again) == _first(pair, 6, (5, 1), False)
    again[3] = _d("SEAT1", "SEAT2", "SEAT2", counts=False, why="e.")  # read, and chosen on nothing that counts: nobody won it
    assert decide.first_place(order, ds, again) == _first(pair, 6, (5, 0), False)
    # the leader on pairs won who lost the pair itself is not firmly first: the counts say so
    lost = [_d("SEAT1", "SEAT2", "SEAT1"), _d("SEAT2", "SEAT1", "SEAT1")]
    more = [_d("SEAT2", "SEAT1", "SEAT1", why="f."), _d("SEAT1", "SEAT2", "SEAT1", why="g.")]
    assert decide.first_place(order, lost, more) == _first(pair, 4, (0, 4), False)
    assert decide.first_place(["SEAT1"], [], []) == {} and decide.first_place([], [], []) == {}


def test_nothing_is_said_about_first_place_when_nothing_was_confirmed():
    """A7. The two replies that stand are what the order was made from: they confirm nothing by themselves."""
    order = ["SEAT2", "SEAT1"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2")]
    assert decide.first_place(order, ds, []) == {}
    assert decide.first_place(order, ds, None) == {}
    # unless they already disagree: that is "not separated" with no confirming reply at all (second cold review, 2)
    split = [_d("SEAT1", "SEAT2", "SEAT1"), _d("SEAT2", "SEAT1", "SEAT2")]
    assert decide.first_place(order, split, []) == _first(order, 2, (1, 1), False)
    lost = [_d("SEAT1", "SEAT2", "SEAT1"), _d("SEAT2", "SEAT1", "SEAT1")]  # SEAT2 first by its other pairs
    assert decide.first_place(order, lost, None) == _first(order, 2, (0, 2), False)
    # and when every confirming reply only repeats them
    assert decide.first_place(order, split, [dict(split[1]), dict(split[0])]) == _first(order, 2, (1, 1), False, repeats=2)


def test_a_reply_that_could_not_be_read_is_no_asking():
    """A7. Stopped by the safety filter, or unusable after its retry: it has no winner, and it is not a vote for a
    tie. It is left out and counted apart."""
    order, pair = ["SEAT2", "SEAT1"], ["SEAT2", "SEAT1"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2")]
    unread = {"a": "SEAT1", "b": "SEAT2", "winner": "", "counts": False, "basis": []}
    again = [_d("SEAT2", "SEAT1", "SEAT2", why="a."), _d("SEAT1", "SEAT2", "SEAT2", why="b."), _d("SEAT2", "SEAT1", "SEAT2", why="c."), unread]
    assert decide.first_place(order, ds, again) == _first(pair, 5, (5, 0), True, unread=1)
    # a standing reply that could not be read is no asking either
    assert decide.first_place(order, [unread, ds[1]], again[:3]) == _first(pair, 4, (4, 0), True, unread=1)
    # none of the confirming replies could be read: nothing was confirmed
    none = [unread, {**unread, "a": "SEAT2", "b": "SEAT1"}]
    assert decide.first_place(order, ds, none) == {}
    top = decide.top_askings(order, ds, none)  # what the objection is written from
    assert (top["asked"], top["unread"], top["repeats"], len(top["rows"])) == (2, 2, 0, 2)


def test_a_confirming_reply_that_repeats_an_earlier_one_word_for_word_is_no_fresh_draw():
    """A7, L4. A backend that answers the same request the same way every time would make "firm in all 6" mean
    "asked once"."""
    order, pair = ["SEAT2", "SEAT1"], ["SEAT2", "SEAT1"]
    one = {**_d("SEAT1", "SEAT2", "SEAT2", why="known at the bench."), "flip": "blockade fails"}
    two = {**_d("SEAT2", "SEAT1", "SEAT2", why="the bench result stands."), "flip": "blockade fails"}
    same = [dict(two), dict(one), dict(two), dict(one)]
    assert decide.first_place(order, [one, two], same) == {}
    top = decide.top_askings(order, [one, two], same)
    assert (top["asked"], top["unread"], top["repeats"], len(top["rows"])) == (4, 0, 4, 2)
    fresh = {**one, "why": "three donors, one direction."}
    assert decide.first_place(order, [one, two], [dict(two), fresh, dict(two), dict(fresh)]) == _first(pair, 3, (3, 0), True, repeats=3)
    # the same words for the other winner are another reply
    other = {**one, "winner": "SEAT1"}
    assert decide.first_place(order, [one, two], [other]) == _first(pair, 3, (2, 1), False)


def test_first_place_says_how_many_askings_rested_on_argument_alone():
    """A6. "Firm in all 4 askings" reads as four choices on evidence unless the ones made on argument alone are counted."""
    seated, ds = _two()
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    again = [{**_d("SEAT2", "SEAT1", "SEAT2", why="it explains the lesion."), "flip": "x", "basis": ["story"], "story_alone": True},
             {**_d("SEAT1", "SEAT2", "SEAT2", why="it explains more."), "flip": "y", "basis": ["story"], "story_alone": True}]
    first = decide.first_place(t["order"], ds, again)
    assert first == _first(["SEAT2", "SEAT1"], 4, (4, 0), True, story_alone=2)
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                "confirm": again, "first": first}
    assert "in all 4 askings of that pair (2 of the 4 on argument alone: no evidence basis was carried)" in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "in all 4 askings of that pair (2 of the 4 on argument alone, with no evidence basis)" in md
    plain = {**decision, "first": {**first, "story_alone": 0}}
    line = next(x for x in decide.decision_text(plain).split("\n") if x.startswith("First place is firm"))
    assert "argument alone" not in line and "Left out" not in line
    # replies left out of the count are said where the count is shown
    left = {**decision, "first": {**first, "unread": 1, "repeats": 2}}
    assert "Left out of this count: 1 reply that gave no choice (unreadable, or naming neither of the two), 2 that repeated an earlier reply word for word." in decide.decision_text(left)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": left}}))
    assert "Left out of this count: 1 reply that gave no choice (unreadable, or naming neither of the two), 2 that repeated an earlier reply word for word." in md


def test_a_leader_that_lost_its_own_pair_is_written_from_the_counts():
    """A7. First on pairs won against the others, and named in none of the askings of its pair with the second."""
    seated, _ds = _two()
    seated = seated + [{"key": "SEAT4", "source": "readout", "entry": "N07", "title": "A fourth mechanism"}]
    ds = [{**_d(a, b, w), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]} for a, b, w in (
        ("SEAT1", "SEAT2", "SEAT1"), ("SEAT2", "SEAT1", "SEAT1"), ("SEAT2", "SEAT3", "SEAT2"), ("SEAT3", "SEAT2", "SEAT2"),
        ("SEAT2", "SEAT4", "SEAT2"), ("SEAT4", "SEAT2", "SEAT2"))]
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3", "SEAT4"], ds)  # SEAT2 won two pairs and lost its own pair with SEAT1
    assert t["order"][:2] == ["SEAT2", "SEAT1"] and t["wins"] == {"SEAT1": 1, "SEAT2": 2, "SEAT3": 0, "SEAT4": 0}
    again = [{**_d("SEAT2", "SEAT1", "SEAT1", why="again."), "flip": "f", "basis": ["bench"]},
             {**_d("SEAT1", "SEAT2", "SEAT1", why="once more."), "flip": "g", "basis": ["bench"]}]
    first = decide.first_place(t["order"], ds, again)
    assert first["won"] == {"SEAT2": 0, "SEAT1": 4} and first["firm"] is False
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                "confirm": again, "first": first}
    text = decide.decision_text(decision)
    assert '"The alpha loop" in 0 of 4 and circuit 1 in 4 of 4' in text
    assert ('In the pair itself the PI never named "The alpha loop" on a basis that counts: it is listed first by the order above (pairs won, '
            'then the pairs won among those level; what is still level keeps the earlier order).') in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "the PI chose The alpha loop never and Myeloid loop 4 times" in md
    assert "In the pair itself the PI never named The alpha loop on a basis that counts" in md
    from mechanist import agents
    assert "each named first in some" not in agents.DECISION_BLOCK  # the prompt may not assert what the counts deny
    assert "from the counts" in agents.DECISION_BLOCK and "challenger's test" in agents.DECISION_BLOCK


def test_a_top_pair_that_is_not_separated_is_put_to_the_answer_with_what_would_settle_it():
    seated, ds = _two()
    again = [{**_d("SEAT2", "SEAT1", "SEAT1"), "why": "the data.", "flip": "the chemokine is absent from the lesion", "basis": ["data_for"]},
             {**_d("SEAT1", "SEAT2", "SEAT2"), "why": "bench.", "flip": "blockade fails", "basis": ["bench"]}]
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    t = decide.tally(keys, ds)
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                "confirm": again, "first": decide.first_place(t["order"], ds, again)}
    assert decision["order"] == ["SEAT2", "SEAT1", "SEAT3"] and decision["first"]["won"] == {"SEAT2": 3, "SEAT1": 1}
    text = decide.decision_text(decision)
    assert 'FIRST PLACE IS NOT SEPARATED between "The alpha loop" and circuit 1' in text
    assert '"The alpha loop" in 3 of 4' in text and "circuit 1 in 1 of 4" in text
    assert "blockade fails" in text and "the chemokine is absent from the lesion" in text
    assert "SEAT" not in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**First place is not separated.**" in md and "The alpha loop 3 times" in md and "Myeloid loop once" in md
    assert "the chemokine is absent from the lesion" in md
    # the same pair, every asking for the leader
    firm = {**decision, "confirm": again[1:], "first": decide.first_place(t["order"], ds, again[1:])}
    text = decide.decision_text(firm)
    assert "NOT SEPARATED" not in text and 'First place is firm: "The alpha loop" was named ahead of circuit 1 in all 3 askings' in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": firm}}))
    assert "not separated" not in md and "in all 3 askings of that pair" in md
    # a decision made before this rule carries no first place: nothing is said about it
    old = {k: v for k, v in decision.items() if k not in ("first", "confirm")}
    assert "First place" not in decide.decision_text(old) and "FIRST PLACE" not in decide.decision_text(old)
    assert "First place" not in "\n".join(report.decision_section({"ruled_out": {"decision": old}}))


def test_entries_of_a_top_pair_that_is_not_separated_say_so():
    """A8. Neither is "first" or "second", and nothing was put in the place of either."""
    seated, ds = _two()
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    first = {"pair": ["SEAT2", "SEAT1"], "askings": 6, "won": {"SEAT2": 4, "SEAT1": 2}, "firm": False}
    base = {"kind": "alternative", "recorded": "set aside", "source": "circuits", "standing": "candidate",
            "verdict": "not_shown", "because": "", "tests": [], "power": "", "would_revive": ""}
    es = [{**base, "id": "N03", "claim": "The alpha loop", "instead": "Co-occurrence only."},
          {**base, "id": "N04", "claim": "Myeloid cells feed themselves", "instead": "The alpha loop."},
          {**base, "id": "N06", "claim": "A third mechanism", "instead": "The alpha loop."}]
    placed = decide.place_entries(es, {"contenders": seated, **t, "unheard": [], "first": first})
    assert [e["place"] for e in placed] == [{"place": 1, "of": 3, "tied": True}, {"place": 2, "of": 3, "tied": True},
                                            {"place": 3, "of": 3}]
    joint = "joint first of the 3 mechanisms compared (the first two could not be separated)"
    assert report.place_words(placed[0]["place"]) == joint and report.place_words(placed[1]["place"]) == joint
    assert report.place_words(placed[2]["place"]) == "third of the 3 mechanisms compared"
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in placed]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": placed}}))
    assert "Supported instead" not in md[md.index("**N03."):md.index("**N06.")]
    assert "**Supported instead:** The alpha loop." in md[md.index("**N06."):]
    firm = decide.place_entries(es, {"contenders": seated, **t, "unheard": [], "first": {**first, "firm": True}})
    assert [e["place"] for e in firm] == [{"place": 1, "of": 3}, {"place": 2, "of": 3}, {"place": 3, "of": 3}]


def test_results_a_write_up_has_no_room_for_are_counted_not_cut_in_silence():
    """A3. Each result as far as the thread saw it; what does not fit is named."""
    from mechanist import agents
    late = "header\n" + "\n".join(f"row {n}: donor value {n}.5" for n in range(110))
    assert 2500 < len(late) < 3500 and late.index("row 100:") > 900
    text = agents.role_results([("R1", "gene_profile", late)], cap=3500)
    assert text.startswith("[R1] gene_profile: header") and "row 100: donor value 100.5" in text and "TRUNCATED" not in text
    assert "TRUNCATED" in agents.role_results([("R1", "gene_profile", late)], cap=900)  # a result is still cut at the cap, and says so
    rows = [(f"R{n}", "gene_profile", "x" * 100) for n in range(1, 6)]
    text = agents.role_results(rows, cap=3500, room=250)
    assert "[R1] gene_profile: " in text and "[R2] " in text and "[R3] " not in text
    assert "3 more results are not shown here for want of room: R3, R4, R5" in text
    # one result too long for the room does not push out a later one that fits
    rows = [("R1", "gene_profile", "x" * 100), ("R2", "gene_profile", "x" * 400), ("R3", "gene_profile", "x" * 20)]
    text = agents.role_results(rows, cap=3500, room=250)
    assert "[R1] gene_profile: " in text and "[R3] gene_profile: " in text and "[R2] gene_profile" not in text
    assert "1 more result is not shown here for want of room: R2" in text
    assert agents.role_results([], cap=3500) == "(none)"


def test_a_repeat_is_judged_on_the_reply_as_the_pi_gave_it():
    """A7, second cold review 1 and 10. Code may drop the PI's sentences (E10): two different replies left with no
    words are two askings, the same reply twice is one, with or without words, and "of its seat" is meant."""
    order, pair = ["SEAT2", "SEAT1"], ["SEAT2", "SEAT1"]

    def g(a, b, given):
        return {**_d(a, b, "SEAT2"), "given": given}
    ds = [g("SEAT1", "SEAT2", "g1"), g("SEAT2", "SEAT1", "g2")]
    assert decide.first_place(order, ds, [g("SEAT2", "SEAT1", "g3"), g("SEAT1", "SEAT2", "g4")]) == _first(pair, 4, (4, 0), True)
    assert decide.first_place(order, ds, [dict(ds[1]), dict(ds[0])]) == {}
    assert decide.first_place(order, ds, [g("SEAT2", "SEAT1", "g1")]) == _first(pair, 3, (3, 0), True)  # the other seat's words
    # replies kept without words and with no record of how they were given: the same choice twice is a repeat
    bare = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2")]
    assert decide.first_place(order, bare, [dict(bare[1]), dict(bare[0])]) == {}
    # another "flip" is another reply
    one = {**_d("SEAT1", "SEAT2", "SEAT2", why="known at the bench."), "flip": "blockade fails"}
    two = {**_d("SEAT2", "SEAT1", "SEAT2", why="the bench result stands."), "flip": "blockade fails"}
    assert decide.first_place(order, [one, two], [{**one, "flip": "the knockout keeps the response"}]) == _first(pair, 3, (3, 0), True)
    # check_pair records the reply as given, before any sentence is dropped
    def pi(n):
        return decide.check_pair({"winner": 1, "basis": ["bench"], "why": f"It is {n} fold higher in every donor.", "flip": "f"},
                                 "SEAT2", "SEAT1", _briefs(), [], src="nothing with a number", known=())
    assert pi(87)["why"] == pi(12)["why"] == "" and pi(87)["given"] != pi(12)["given"] and pi(87)["given"] == pi(87)["given"]


def test_a_reply_off_the_form_gave_no_choice_and_is_left_out():
    """A1, A7, third cold review 1.1, 3.1. The PI's form has no field in which to abstain: a reply that names neither
    of the two, or anything that is not one of the two, gave no choice. It is left out like a reply that could not be
    read. For one commit it was an asking nobody won, and "Mechanism 2" given for the leader, or a stopped reply
    with the field filled, turned a firm first place into "not separated"."""
    order, pair = ["SEAT2", "SEAT1"], ["SEAT2", "SEAT1"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2")]
    again = [_d("SEAT2", "SEAT1", "SEAT2", why="a."), _d("SEAT1", "SEAT2", "SEAT2", why="b."), _d("SEAT2", "SEAT1", "SEAT2", why="c.")]
    for winner in ("neither", "n/a", 3, True, "1 or 2", "12", "Mechanism 3", "", None):
        off = decide.check_pair({"winner": winner, "basis": ["story"], "why": "They cannot be separated."}, "SEAT1", "SEAT2", _briefs(), [])
        assert off["winner"] == "" and off["counts"] is False, winner
        assert decide.first_place(order, ds, [*again, off]) == _first(pair, 5, (5, 0), True, unread=1), winner


def test_a_choice_written_off_the_form_is_still_a_choice():
    """A7, fourth cold review 1b. The prompt heads the two "MECHANISM 1" and "MECHANISM 2". A reply that names one of
    them in those words, as a number (1.0) or with a full stop chose it. Read as "naming neither", a vote for the
    rival was dropped and first place came out firm."""
    for winner, seat in (("Mechanism 1", "SEAT1"), ("mechanism 1", "SEAT1"), (1.0, "SEAT1"), ("1.", "SEAT1"), (" 1 ", "SEAT1"),
                         ("MECHANISM 2", "SEAT2"), (2.0, "SEAT2"), ("2.0", "SEAT2"), (2, "SEAT2")):
        assert decide.choice(winner) == ("1" if seat == "SEAT1" else "2"), winner
        got = decide.check_pair({"winner": winner, "basis": ["story"], "why": "It explains more."}, "SEAT1", "SEAT2", _briefs(), [])
        assert got["winner"] == seat and got["counts"] is True, winner
    for winner in ("neither", "both", "1 or 2", "12", 3, 1.5, True, None, "", "Mechanism", "not 1"):
        assert decide.choice(winner) == "", winner
    order, pair = ["SEAT2", "SEAT1"], ["SEAT2", "SEAT1"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2")]
    again = [_d("SEAT2", "SEAT1", "SEAT2", why="a."), _d("SEAT1", "SEAT2", "SEAT2", why="b."), _d("SEAT2", "SEAT1", "SEAT2", why="c.")]
    rival = decide.check_pair({"winner": "Mechanism 1", "basis": ["story"], "why": "It explains more."}, "SEAT1", "SEAT2", _briefs(), [])
    assert decide.first_place(order, ds, [*again, rival]) == _first(pair, 6, (5, 1), False, story_alone=1)


def test_a_step_whose_wording_was_dropped_is_no_step():
    """A3, A7, fourth cold review 1a. A write-up whose version and only step each carry a number its sources lack has
    nothing left once checked: the placeholder that stands for the dropped step says nothing, so the advocate was
    not heard. A step whose wording was dropped but whose passage was found still carries that passage."""
    raw = {"version": "The signal is 87123 fold higher.", "data_for": [],
           "steps": [{"step": "Ligand rises 87123 fold in stroma.", "known_by": "argued"}]}
    brief = decide.check_brief(raw, "SEAT1", [], {}, "")
    assert brief["version"] == "" and [s["step"] for s in brief["steps"]] == [decide.NO_STEP]
    assert decide.heard(brief) is False
    assert decide.heard({"steps": [{"step": decide.NO_STEP, "known_by": "bench", "passage": "Blocking it abolished the response"}]}) is True
    assert decide.heard({"steps": [{"step": "Ligand rises in stroma.", "known_by": "argued", "passage": ""}]}) is True
    assert decide.heard({"version": "", "steps": [], "data_for": []}) is False


def test_how_an_advocate_that_was_not_heard_is_said():
    """A7, fourth cold review 3b. Three cases, three sentences: no thread (nothing was written up, so nothing was
    "unreadable"), one write-up, several."""
    assert decide.not_heard_words("SEAT2", 0) == (
        "The advocate of SEAT2 was not heard: it left no thread to write up. SEAT2 is not ranked and stays a candidate.")
    assert decide.not_heard_words("SEAT2", 1) == (
        "The advocate of SEAT2 was not heard: its write-up could not be used (unreadable, or nothing left once checked). "
        "SEAT2 is not ranked and stays a candidate.")
    assert decide.not_heard_words("SEAT2", 3) == (
        "The advocate of SEAT2 was not heard: none of its 3 write-ups could be used (unreadable, or nothing left once "
        "checked). SEAT2 is not ranked and stays a candidate.")


def test_a_challenge_that_was_not_made_is_said_with_its_reason():
    """A5, L4, fourth cold review 4. An unreadable challenger write-up is saved as that, not as "names no rival"; and
    a challenge with no rival is told to the answer's writer and the report, so its absence is not read as a leader
    that was tested."""
    assert decide.check_challenge(None, "SEAT2", ["SEAT1", "SEAT2"], [], {}, "")["note"] == "the challenger's write-up could not be read"
    assert decide.check_challenge({"rival": "nobody", "result": "for_rival"}, "SEAT2", ["SEAT1", "SEAT2"], [], {}, "")["note"] == (
        "it names no rival among the mechanisms heard")
    seated, ds = _two()
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    ch = decide.check_challenge(None, t["order"][0], ["SEAT1", "SEAT2", "SEAT3"], [], {}, "")
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": ch, "unseated": []}
    assert 'No challenge to "The alpha loop" was made: the challenger\'s write-up could not be read.' in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**The challenger's test.** None was made: the challenger's write-up could not be read." in md
    none = {**decision, "challenge": {}}  # no challenger ran (fewer than two heard): nothing is said
    assert "challenge" not in decide.decision_text(none).lower()


def test_what_is_said_of_a_pair_that_is_not_separated():
    """A6, A7, second cold review 5, 7, 8: the sentences of the not-separated branch, from the counts."""
    seated, ds = _two()
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    again = [{**_d("SEAT2", "SEAT1", "SEAT1", why="it explains the lesion."), "flip": "x", "basis": ["story"], "story_alone": True},
             {**_d("SEAT1", "SEAT2", "SEAT2", why="the bench again."), "flip": "y", "basis": ["bench"]}]
    again.append({"a": "SEAT1", "b": "SEAT2", "winner": "", "counts": False, "basis": []})  # a reply that gave no choice
    first = decide.first_place(t["order"], ds, again)
    assert (first["askings"], first["won"], first["firm"], first["story_alone"], first["unread"]) == (
        4, {"SEAT2": 3, "SEAT1": 1}, False, 1, 1)
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                "confirm": again, "first": first}
    text = decide.decision_text(decision)
    line = next(x for x in text.split("\n") if x.startswith("FIRST PLACE IS NOT SEPARATED"))
    assert "of 4 askings of that pair" in line and "asked 4 times" not in line
    assert "1 of the 4 askings rested on argument alone." in line
    assert "Left out of this count: 1 reply that gave no choice (unreadable, or naming neither of the two)." in line
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    para = next(x for x in md.split("\n") if x.startswith("**First place is not separated.**"))
    assert "each a new reply" not in para and "times in all" not in para
    assert "argument alone" in para and "Left out of this count: 1 reply that gave no choice (unreadable, or naming neither of the two)." in para
    assert "its choice rested on nothing the material carries" not in para  # every reply counted here chose on a basis


def test_first_place_is_open_while_a_seated_mechanism_was_not_compared():
    """A7. An unheard mechanism was put against nothing: first place holds only among those compared, the text and
    the report say so with the count, and neither calls first place firm."""
    seated, _ds = _two()
    ds = [{**_d(a, b, w), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]} for a, b, w in (
        ("SEAT1", "SEAT2", "SEAT2"), ("SEAT2", "SEAT1", "SEAT2"))]
    t = decide.tally(["SEAT1", "SEAT2"], ds)
    again = [{**_d("SEAT2", "SEAT1", "SEAT2", why="again."), "flip": "f", "basis": ["bench"]},
             {**_d("SEAT1", "SEAT2", "SEAT2", why="once more."), "flip": "g", "basis": ["bench"]}]
    first = decide.first_place(t["order"], ds, again)
    assert first["firm"] is True  # the pair itself: 4 of 4
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                "confirm": again, "first": first, "unheard": ["SEAT3"]}
    text = decide.decision_text(decision)
    assert "FIRST PLACE IS OPEN: 2 of the 3 seated mechanisms were compared" in text and "A third mechanism" in text
    assert "First place is firm" not in text and "Among the 2 compared" in text
    assert "because no write-up of its advocate could be used" in text and "could be read" not in text
    assert '"The alpha loop" is first only among the 2 compared' in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**First place is open.**" in md and "2 of the 3 seated mechanisms were compared" in md and "A third mechanism" in md
    assert "First place is firm" not in md and "because no write-up of its advocate could be used" in md
    assert "The alpha loop is first only among the 2 compared" in md  # the report names a mechanism by its title
    heard = {**decision, "unheard": []}
    assert "FIRST PLACE IS OPEN" not in decide.decision_text(heard) and "First place is firm" in decide.decision_text(heard)
    from mechanist import agents
    assert "FIRST PLACE IS OPEN" in agents.DECISION_BLOCK and "five" not in agents.DECISION_BLOCK
    block = " ".join(agents.DECISION_BLOCK.split())
    for said in ("then holds only among the mechanisms that were compared", "not a hedge: still commit to the call among those compared",
                 "A mechanism that was not compared holds no place, high or low", "do not call first place firm"):
        assert said in block, said
    assert "The pair at the top of the order was put to the PI again." not in agents.DECISION_BLOCK  # second cold review 4


def test_open_with_nothing_said_of_the_top_pair_lists_the_first_and_does_not_call_it_first():
    """A7, fourth cold review 3a. A mechanism unheard and no statement about the top pair (nothing confirmed, or no
    reply of that pair could be read): the order put one mechanism at the top and nothing confirmed it, so the text
    says "is listed first", not "is first"."""
    seated, _ds = _two()
    ds = [{**_d(a, b, w), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]} for a, b, w in (
        ("SEAT1", "SEAT2", "SEAT2"), ("SEAT2", "SEAT1", "SEAT2"))]
    for replies in (ds, [{"a": a, "b": b, "winner": "", "counts": False, "basis": []} for a, b in (("SEAT1", "SEAT2"), ("SEAT2", "SEAT1"))]):
        t = decide.tally(["SEAT1", "SEAT2"], replies)
        first = decide.first_place(t["order"], replies, [])
        assert first == {}
        decision = {"contenders": seated, "decisions": replies, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                    "confirm": [], "first": first, "unheard": ["SEAT3"]}
        text = decide.decision_text(decision)
        top = "The alpha loop" if t["order"][0] == "SEAT2" else "circuit 1"
        assert "FIRST PLACE IS OPEN" in text and "is listed first only among the 2 compared" in text and top in text
        assert "is first only among" not in text
        md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
        assert "is listed first only among the 2 compared" in md and "is first only among" not in md


def test_open_and_not_separated_together_name_no_single_first():
    """A7, third cold review 7.1. An unheard mechanism and a top pair that is not separated: "X is first only among
    the compared" would contradict the next line, so the two lead, and nothing names one of them first."""
    seated, _ds = _two()
    ds = [{**_d(a, b, w), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]} for a, b, w in (
        ("SEAT1", "SEAT2", "SEAT2"), ("SEAT2", "SEAT1", "SEAT2"))]
    t = decide.tally(["SEAT1", "SEAT2"], ds)
    again = [{**_d("SEAT2", "SEAT1", "SEAT1", why="the data again."), "flip": "f", "basis": ["bench"]},
             {**_d("SEAT1", "SEAT2", "SEAT2", why="once more."), "flip": "g", "basis": ["bench"]}]
    first = decide.first_place(t["order"], ds, again)
    assert first["firm"] is False and first["won"] == {"SEAT2": 3, "SEAT1": 1}
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                "confirm": again, "first": first, "unheard": ["SEAT3"]}
    text = decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert '"The alpha loop" and circuit 1 lead only among the 2 compared' in text
    assert "The alpha loop and Myeloid loop lead only among the 2 compared" in md  # the report names by title
    assert "is first only among" not in text and "is first only among" not in md
    assert "FIRST PLACE IS OPEN" in text and "FIRST PLACE IS NOT SEPARATED" in text



# ---- the whole-branch cold review (18 Nov): two fresh reviewers of `git diff ship..roles` ----

NONE = {"SEAT1": {"grounds": []}, "SEAT2": {"grounds": []}}  # two briefs that carry nothing: the readings decide


def test_shared_with_the_comparator_is_no_ground_against_a_mechanism_whatever_it_rests_on():
    """A6, E2, E6 (review, finding 1). "Against" on "specific" says the signal is shared with the comparator. Found in
    a paper it counted as "literature" against the loser: the rule the data basis already kept was open by this door."""
    results = {"R1": _lit("R1")}
    raw = {"key": "SEAT1", "aspect": "specific", "reading": "against", "text": "shared with the comparator",
           "by": "literature", "passage": PAPER, "ids": ["R1"]}
    got = decide.check_readings([raw], "comparator", ["SEAT1", "SEAT2"], ["R1"], results, LAB)
    assert (got[0]["counts"], got[0]["by"]) == (True, "literature")
    d = decide.check_pair({"winner": 2, "basis": ["literature"], "flip": "x"}, "SEAT1", "SEAT2", NONE, got)
    assert d["basis"] == [] and d["counts"] is False
    got = decide.check_readings([{**raw, "aspect": "involved"}], "comparator", ["SEAT1", "SEAT2"], ["R1"], results, LAB)
    d = decide.check_pair({"winner": 2, "basis": ["literature"], "flip": "x"}, "SEAT1", "SEAT2", NONE, got)
    assert d["basis"] == ["literature"]  # a paper against its involvement is a ground


def test_a_positive_control_is_a_test_that_ran_in_these_data():
    """A3, E2 (review, finding 2). The control is the measurement detecting the response: a call that failed detects
    nothing and a retrieved paper is no measurement of these data. A paper may still say how the signal is known to
    act there. The same for a reader's reading and for the challenger's test."""
    results = {"R1": _lit("R1"), "R2": _data("R2"),
               "R3": ToolResult(id="R3", tool="gene_profile", args={}, ok=False, summary="error: the gene is not in these data"),
               "R4": _data("R4", "interferon response: detected in the positive tissue")}
    pool, shows = list(results), "the same score detects interferon response in positive tissue"

    def reading(**control):
        raw = {"key": "SEAT1", "aspect": "involved", "reading": "against", "text": "absent", "by": "data", "ids": ["R2"],
               "control": {"shows": shows, **control}}
        return decide.check_readings([raw], "comparator", ["SEAT1", "SEAT2"], pool, results, LAB)[0]

    def challenge(**control):
        raw = {"rival": "SEAT2", "observation": "flat", "test": "score it", "result": "against_leader", "text": "absent",
               "ids": ["R2"], "control": {"shows": shows, **control}}
        return decide.check_challenge(raw, "SEAT1", ["SEAT1", "SEAT2"], pool, results, LAB)
    for check in (reading, challenge):
        got = check(id="R4", known_by="R1")
        assert got["counts"] is True and got["control"]["id"] == "R4" and got["control"]["known_by"] == "R1"
        assert check(id="R4", known_by="bench")["counts"] is True
        got = check(id="R3", known_by="R1")  # the call failed
        assert got["counts"] is False and got["control"] == {} and "did not run" in got["note"]
        got = check(id="R1", known_by="bench")  # a paper
        assert got["counts"] is False and got["control"] == {} and "paper" in got["note"]
        got = check(id="R4", known_by="R3")  # what vouches for it is a call that failed
        assert got["counts"] is False and got["control"] == {} and "did not run" in got["note"]


def test_the_seating_reply_is_matched_whatever_the_case_of_its_ids():
    """A2 (review, finding 3). "n03" in the reply is N03: a bench-backed mechanism may not lose its seat to a
    lower-case id."""
    seating = {"n03": {"rests_on": "bench", "passage": "Recombinant ligand alpha added to cultured stromal cells induced the chemokine"},
               " n04 ": {"same_as": 2}}
    seated, _un = decide.contenders(_circs(), _entries(), seating, cap=3, lab=LAB)
    assert seated[1]["entries"] == ["N04"]
    assert (seated[2]["entry"], seated[2]["rests_on"]) == ("N03", "bench")
    assert decide.seating_gaps(_entries(), {"n02": {}, " N03": {"same_as": 0}, "N99": {}}) == ["N04", "N06", "N07"]
    assert decide.seating_gaps(_entries(), None) == ["N02", "N03", "N04", "N06", "N07"]
    assert decide.seating_gaps(_entries(), {"N02": "not a row"}) == ["N02", "N03", "N04", "N06", "N07"]


def test_the_same_as_a_circuit_is_read_from_a_number_and_from_nothing_else():
    """A2 (review, finding 3). The first digit of any sentence used to merge a mechanism into a circuit: "not the same
    as circuit 2" merged it into circuit 2, and a merged mechanism never gets an advocate."""
    seating = {"N04": {"same_as": "not the same as circuit 2"}, "N06": {"same_as": "-1"}, "N03": {"same_as": "1 or 2"},
               "N02": {"same_as": "Circuit #2"}, "N07": {"same_as": "2.0"}}
    seated, unseated = decide.contenders(_circs(), _entries(), seating, cap=9)
    assert seated[0]["entries"] == [] and seated[1]["entries"] == ["N02", "N07"]
    assert [c["entry"] for c in seated[2:]] == ["N03", "N04", "N06"] and unseated == []
    assert decide.contenders(_circs(), _entries(), {"N04": {"same_as": True}}, cap=9)[0][0]["entries"] == []
    ranked = [{"rank": 1.0, "title": "Myeloid loop", "summary": ""}, {"rank": 2.0, "title": "T cell loop", "summary": ""}]
    assert decide.contenders(ranked, _entries(), {"N04": {"same_as": 2}}, cap=2)[0][1]["entries"] == ["N04"]


def test_the_pi_is_shown_no_seat_label_also_inside_a_roles_sentence():
    """A6, Q8 (review, finding 4). The PI sees the two of a pair as mechanism 1 and mechanism 2. A role's sentence
    that named a seat gave away the seating order (circuits first), and "SEAT1" could be either of the two."""
    seated, _ds = _two()
    named = decide.names({"contenders": seated})
    seen = decide.as_seen(named, "SEAT3", "SEAT1")
    assert seen == {"SEAT1": "mechanism 2", "SEAT2": '"The alpha loop"', "SEAT3": "mechanism 1"}
    brief = {"version": "Unlike seat-1, this loop needs no myeloid cell.", "steps": [], "data_for": []}
    reading = [{"reader": "comparator", "key": "SEAT3", "aspect": "involved", "reading": "for", "counts": True, "by": "data",
                "text": "Seat 3 is raised where SEAT1 is flat, and SEAT2-specific cells are absent.", "ids": ["R2"]}]
    shown = decide.in_words(decide.mechanism_text(seated[2], brief, reading), seen)
    assert not re.search(r"(?i)seat[ -]?\d", shown)
    assert "Unlike mechanism 2, this loop" in shown
    assert 'mechanism 1 is raised where mechanism 2 is flat, and "The alpha loop"-specific cells are absent.' in shown


def test_the_challengers_test_is_put_to_the_pi_in_words():
    """A6, Q8 (review, finding 4). The counted test was pasted in as its saved record: seat labels, form words."""
    seated, _ds = _two()
    named = decide.names({"contenders": seated})
    ch = {"leader": "SEAT1", "rival": "SEAT3", "observation": "SEAT3's signal is there where SEAT1 predicts none.",
          "test": "Score the signal per donor.", "result": "for_rival", "text": "The signal is raised in every donor.",
          "ids": ["R0027"], "control": {}, "counts": True, "note": ""}
    shown = decide.challenge_as_seen(ch, "SEAT3", "SEAT1", named)
    assert "aimed at mechanism 2" in shown and "for mechanism 1" in shown and "(R0027)" in shown
    assert "mechanism 1's signal is there where mechanism 2 predicts none." in shown
    assert "Score the signal per donor." in shown and "The signal is raised in every donor." in shown
    assert not re.search(r"(?i)seat[ -]?\d", shown) and "{" not in shown and "for_rival" not in shown
    # the other seat order, a pair the rival is not in, and a result against the leader with its control
    against = {**ch, "result": "against_leader", "ids": ["R0027"],
               "control": {"id": "R0030", "shows": "the score detects it in SEAT2's tissue", "known_by": "bench"}}
    shown = decide.challenge_as_seen(against, "SEAT1", "SEAT2", named)
    assert "aimed at mechanism 1" in shown and 'for "A third mechanism"' in shown and "against mechanism 1" in shown
    assert "R0030" in shown and "known by bench" in shown and "mechanism 2's tissue" in shown
    assert not re.search(r"(?i)seat[ -]?\d", shown) and "against_leader" not in shown


def test_level_on_pairs_won_the_one_that_won_their_own_pair_is_ahead():
    """A7 (review, finding 5). Two mechanisms level on pairs won kept the seating order, so a circuit that lost its
    pair to a read-out mechanism was listed first and was the one the challenger tested."""
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2"), _d("SEAT1", "SEAT3", "SEAT1"), _d("SEAT3", "SEAT1", "SEAT1"),
          _d("SEAT2", "SEAT3", "SEAT3", counts=False), _d("SEAT3", "SEAT2", "SEAT3", counts=False)]
    t = decide.tally(keys, ds)
    assert t["wins"] == {"SEAT1": 1, "SEAT2": 1, "SEAT3": 0} and t["order"] == ["SEAT2", "SEAT1", "SEAT3"]
    circle = [_d("SEAT1", "SEAT2", "SEAT1"), _d("SEAT2", "SEAT1", "SEAT1"), _d("SEAT2", "SEAT3", "SEAT2"), _d("SEAT3", "SEAT2", "SEAT2"),
              _d("SEAT1", "SEAT3", "SEAT3"), _d("SEAT3", "SEAT1", "SEAT3")]
    assert decide.tally(keys, circle)["order"] == keys  # each beat one of the others: the earlier order
    four = ["SEAT1", "SEAT2", "SEAT3", "SEAT4"]  # two levels: SEAT3 and SEAT4 on two wins, SEAT1 and SEAT2 on one
    ds = [_d(a, b, w) for x, y, w in (("SEAT3", "SEAT1", "SEAT3"), ("SEAT3", "SEAT2", "SEAT3"), ("SEAT4", "SEAT1", "SEAT4"),
                                      ("SEAT4", "SEAT3", "SEAT4"), ("SEAT2", "SEAT4", "SEAT2"), ("SEAT1", "SEAT2", "SEAT1"))
          for a, b in ((x, y), (y, x))]
    t = decide.tally(four, ds)
    assert t["wins"] == {"SEAT1": 1, "SEAT2": 1, "SEAT3": 2, "SEAT4": 2} and t["order"] == ["SEAT4", "SEAT3", "SEAT1", "SEAT2"]


def test_no_mechanism_is_listed_below_one_it_beat_unless_the_wins_run_in_a_circle():
    """A7 (second review). Three level on one pair each: the one that beat another of the three was still listed
    below it when the third had won its pair outside the three. A circle orders nothing: it is level."""
    keys = ["SEAT1", "SEAT2", "SEAT3", "SEAT4"]

    def won(*ps):
        return [_d(a, b, w) for x, y, w in ps for a, b in ((x, y), (y, x))]
    t = decide.tally(keys, won(("SEAT2", "SEAT1", "SEAT2"), ("SEAT1", "SEAT3", "SEAT1"), ("SEAT3", "SEAT4", "SEAT3")))
    assert t["wins"] == {"SEAT1": 1, "SEAT2": 1, "SEAT3": 1, "SEAT4": 0}
    assert t["order"] == ["SEAT2", "SEAT1", "SEAT3", "SEAT4"] and t["level"] == []
    circle = won(("SEAT1", "SEAT2", "SEAT1"), ("SEAT2", "SEAT3", "SEAT2"), ("SEAT3", "SEAT1", "SEAT3"))
    t = decide.tally(keys[:3], circle)
    assert t["order"] == keys[:3] and t["level"] == [keys[:3]]
    t = decide.tally(keys, circle)  # the circle above a fourth that won nothing
    assert t["order"] == keys and t["level"] == [keys[:3]]
    assert decide.tally(keys, [])["level"] == [keys]


BASE = {"kind": "alternative", "recorded": "set aside", "source": "circuits", "standing": "candidate",
        "verdict": "not_shown", "because": "", "tests": [], "power": "", "would_revive": ""}


def test_what_the_pairs_do_not_order_is_level_and_is_shown_as_level():
    """A7, A8 (second review, 1.1 and 4.1). One pair won of six: the three that won nothing were printed "second",
    "third" and "fourth", the seating order shown as a ranking (13 of the 47 saved decisions had such a group)."""
    seated = [{"key": f"SEAT{n}", "source": "circuit", "rank": n, "title": f"Loop {n}", "entries": [f"N0{n}"]}
              for n in (1, 2, 3, 4)]
    keys = [c["key"] for c in seated]
    ds = [{**_d(a, b, "SEAT2"), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]}
          for a, b in (("SEAT1", "SEAT2"), ("SEAT2", "SEAT1"))]
    t = decide.tally(keys, ds)
    assert t["order"] == ["SEAT2", "SEAT1", "SEAT3", "SEAT4"] and t["level"] == [["SEAT1", "SEAT3", "SEAT4"]]
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": {}, "challenge": {}, "unseated": [], "unheard": [],
                "confirm": [], "first": {}}
    es = [{**BASE, "id": f"N0{n}", "claim": f"Loop {n}", "instead": "Another loop."} for n in (1, 2, 3, 4)]
    placed = decide.place_entries(es, decision)
    span = {"place": 2, "of": 4, "level": [2, 4]}
    assert [e["place"] for e in placed] == [span, {"place": 1, "of": 4}, span, span]
    level = "level with 2 others in places 2 to 4 of the 4 mechanisms compared (the pairs did not order them)"
    assert [report.place_words(e["place"]) for e in placed] == [level, "first of the 4 mechanisms compared", level, level]
    assert report.place_words({"place": 3, "of": 5, "level": [3, 4]}) == (
        "level with 1 other in places 3 and 4 of the 5 mechanisms compared (the pairs did not order them)")
    text = decide.decision_text(decision)
    assert "1. circuit 2: Loop 2 | pairs won: 1" in text
    assert "2=. circuit 1: Loop 1 | pairs won: 0 | level with circuit 3, circuit 4 (the pairs did not order them)" in text
    assert text.count("\n2=. ") == 3 and "\n3. " not in text and "\n4. " not in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "| 1 | Loop 2 |" in md and md.count("| 2= |") == 3 and "| 3 |" not in md and "| 4 |" not in md
    assert 'marked "=" are level: the pairs between them did not order them' in md
    from mechanist import agents
    block = " ".join(agents.DECISION_BLOCK.split())
    assert 'marks as level (the same number with "=") hold one place between them' in block
    # a decision saved before this rule names no level group: it is shown as it was saved
    old = {k: v for k, v in decision.items() if k != "level"}
    assert decide.place_entries(es, old)[0]["place"] == {"place": 2, "of": 4} and "=" not in decide.decision_text(old)


def test_two_level_at_the_top_are_joint_first_unless_the_askings_of_first_place_say_more():
    """A7, A8. The pair between the top two was not won and nothing about first place was confirmed: neither is
    "first" or "second", and nothing was put in the place of either. Where the askings of first place were about
    exactly these two, what they say stands: firm, or not separated."""
    seated, _ds = _two()
    ds = [_d(a, b, w) for x, y, w in (("SEAT1", "SEAT3", "SEAT1"), ("SEAT2", "SEAT3", "SEAT2")) for a, b in ((x, y), (y, x))]
    ds += [_d("SEAT1", "SEAT2", "SEAT1"), {"a": "SEAT2", "b": "SEAT1", "winner": "", "counts": False, "basis": []}]
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    assert t["order"] == ["SEAT1", "SEAT2", "SEAT3"] and t["level"] == [["SEAT1", "SEAT2"]]
    assert decide.first_place(t["order"], ds, []) == {}  # the one reply that was read names the first: nothing to say
    es = [{**BASE, "id": "N03", "claim": "The alpha loop", "instead": "Co-occurrence only."},
          {**BASE, "id": "N04", "claim": "Myeloid cells feed themselves", "instead": "The alpha loop."},
          {**BASE, "id": "N06", "claim": "A third mechanism", "instead": "The alpha loop."}]
    decision = {"contenders": seated, **t, "unheard": [], "first": {}}
    placed = decide.place_entries(es, decision)
    assert [e["place"] for e in placed] == [{"place": 1, "of": 3, "level": [1, 2]}, {"place": 1, "of": 3, "level": [1, 2]},
                                            {"place": 3, "of": 3}]
    joint = "joint first with 1 other of the 3 mechanisms compared (the pairs did not order them)"
    assert report.place_words(placed[0]["place"]) == joint == report.place_words(placed[1]["place"])
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in placed]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": placed}}))
    assert "Supported instead" not in md[md.index("**N03."):md.index("**N06.")]
    assert "**Supported instead:** The alpha loop." in md[md.index("**N06."):]
    apart = {"pair": ["SEAT1", "SEAT2"], "askings": 5, "won": {"SEAT1": 3, "SEAT2": 2}, "firm": False}
    placed = decide.place_entries(es, {**decision, "first": apart})
    assert [e["place"] for e in placed][:2] == [{"place": 2, "of": 3, "tied": True}, {"place": 1, "of": 3, "tied": True}]
    placed = decide.place_entries(es, {**decision, "first": {**apart, "won": {"SEAT1": 5, "SEAT2": 0}, "firm": True}})
    assert [e["place"] for e in placed][:2] == [{"place": 2, "of": 3}, {"place": 1, "of": 3}]
    assert "=" not in decide.decision_text({**decision, "decisions": ds, "briefs": {}, "challenge": {}, "first": apart})


def test_no_pair_won_is_no_order_and_is_said_as_that():
    """A7, A8 (review, finding 6). Every pair undecided or split gave the seating order as "the order": circuit 1
    "listed first", a table numbered 1, 2, 3, entries placed "1 of 3". Nothing was decided, and that is what is said."""
    seated, _ds = _two()
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    ds = [{"a": a, "b": b, "winner": "", "counts": False, "basis": []} for a, b in decide.pair_list(keys)]
    t = decide.tally(keys, ds)
    assert not any(t["wins"].values())
    decision = {"contenders": seated, "decisions": ds, "order": [], "wins": t["wins"], "pairs": t["pairs"],
                "briefs": {}, "readings": [], "challenge": {}, "unseated": [], "unheard": [], "confirm": [], "first": {}}
    assert decide.no_order_words(decision) == ("No order was decided: the mechanisms were compared, and none of the 3 "
                                               "pairs put to the PI was won (every pair came out undecided or split).")
    one = {**decision, "pairs": t["pairs"][:1]}
    assert "the one pair put to the PI was not won (it came out undecided or split)" in decide.no_order_words(one)
    assert decide.no_order_words({"order": [], "unheard": ["SEAT2"]}) == (
        "No order was decided: fewer than two advocates could be heard.")
    text = decide.decision_text(decision)
    assert "none of the 3 pairs" in text and "fewer than two" not in text and "Rank these mechanisms yourself" in text
    assert not re.search(r"(?m)^\d\. ", text) and "listed first" not in text
    assert "- circuit 1 against \"The alpha loop\": undecided" in text  # what was asked is still shown
    entries = [{"id": "N03", "kind": "alternative", "claim": "The alpha loop", "standing": "candidate"},
               {"id": "N04", "kind": "hypothesis", "claim": "T cells", "standing": "candidate"}]
    assert [e["place"] for e in decide.place_entries(entries, decision)] == [{"place": None, "of": 0, "heard": True}] * 2
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "none of the 3 pairs" in md and "fewer than two" not in md and "| # |" not in md
    assert "written without a decided order" not in md  # the report does not say what the answer did


def test_a_dropped_sentence_is_a_whole_sentence():
    """Q7, E10 (review, finding 7). The older splitter broke after "et al.", so the number check dropped the half
    with the number and kept "Smith et al." as a sentence of the brief."""
    raw = {"version": "Alpha is 2.1 in the disease. Smith et al. (2020) showed a rise of 40 percent."}
    assert decide.check_brief(raw, "SEAT1", ["R2"], {"R2": _data("R2")}, "")["version"] == "Alpha is 2.1 in the disease."
    got = decide.check_readings([{"key": "SEAT1", "aspect": "involved", "reading": "for", "by": "data", "ids": ["R2"],
                                  "text": "Alpha is 2.1 in the disease. It is 87 fold higher."}],
                                "comparator", ["SEAT1"], ["R2"], {"R2": _data("R2")}, "")
    assert got[0]["text"] == "Alpha is 2.1 in the disease."  # a reader's sentence is checked like an advocate's


def test_a_text_too_long_for_its_room_is_cut_between_lines_and_says_how_much_is_missing():
    """A7, Q7 (review, finding 7). The decision was cut at a character count, in mid sentence and without a word."""
    lines = [f"{n}. " + "a mechanism and its reasons " * 1 + "x" * 6 for n in range(10)]
    text = "\n".join(lines)
    assert decide.fit_lines(text, 5000) == (text, 0)
    cut, lost = decide.fit_lines(text, 220)
    assert lost > 0 and cut.split("\n")[:-1] == lines[:10 - lost] and len(cut) <= 220
    assert cut.split("\n")[-1] == f"[{lost} more lines of the decision are not shown here for want of room]"
    cut, lost = decide.fit_lines(text, 10)  # the first line is always kept
    assert lost == 9 and cut.split("\n")[0] == lines[0]
    cut, lost = decide.fit_lines("\n".join(lines[:2]), 50)
    assert cut.split("\n")[-1] == "[1 more line of the decision is not shown here for want of room]"


def test_two_circuits_of_the_same_rank_are_told_apart():
    """Q8 (review, finding 14). Two contenders with one name read as one mechanism in every sentence."""
    seats = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
             {"key": "SEAT2", "source": "circuit", "rank": 1, "title": "T cell loop"},
             {"key": "SEAT3", "source": "circuit", "rank": 2, "title": "Stromal loop"}]
    named = decide.names({"contenders": seats})
    assert named == {"SEAT1": 'circuit 1 ("Myeloid loop")', "SEAT2": 'circuit 1 ("T cell loop")', "SEAT3": "circuit 2"}
    # the decision's text gives a title once: where the name carries it, it is not repeated after it
    text = decide.decision_text({"contenders": seats, "order": ["SEAT1", "SEAT2", "SEAT3"], "wins": {}, "pairs": []})
    assert '1. circuit 1 ("Myeloid loop") | pairs won: 0' in text and "3. circuit 2: Stromal loop | pairs won: 0" in text


# ---- checks the suite did not hold: each of these lines could be removed and every test still passed ----

def test_timing_is_its_own_basis_and_not_data_against_involvement():
    late = [{"key": "SEAT1", "aspect": "starts", "reading": "against", "by": "data", "counts": True, "reader": "timeline"}]
    d = decide.check_pair({"winner": 2, "basis": ["data_against"], "flip": "x"}, "SEAT1", "SEAT2", NONE, late)
    assert d["basis"] == [] and "involvement" in d["dropped"][0]["why"]
    d = decide.check_pair({"winner": 2, "basis": ["timing"], "flip": "x"}, "SEAT1", "SEAT2", NONE, late)
    assert d["basis"] == ["timing"]  # against the loser, by the timeline reader
    d = decide.check_pair({"winner": 1, "basis": ["timing"], "flip": "x"}, "SEAT1", "SEAT2", NONE, late)
    assert d["basis"] == []


def test_a_result_that_failed_is_not_data_for_a_mechanism():
    results = {"R3": ToolResult(id="R3", tool="gene_profile", args={}, ok=False, summary="error: not in these data")}
    b = decide.check_brief({"version": "v", "data_for": [{"what": "raised", "ids": ["R3"]}]}, "SEAT1", ["R3"], results, "")
    assert b["data_for"] == [] and b["grounds"] == []


def test_a_challenge_counts_only_for_the_side_it_went_for():
    ch = {"leader": "SEAT1", "rival": "SEAT2", "result": "against_leader", "counts": True}
    d = decide.check_pair({"winner": 1, "basis": ["data_against"], "flip": "x"}, "SEAT1", "SEAT2", NONE, [], ch)
    assert d["basis"] == []  # a test against the leader is no data against its rival
    ch = {"leader": "SEAT1", "rival": "SEAT2", "result": "for_leader", "counts": True}
    d = decide.check_pair({"winner": 1, "basis": ["data_for"], "flip": "x"}, "SEAT1", "SEAT2", NONE, [], ch)
    assert d["basis"] == ["data_for"]
    d = decide.check_pair({"winner": 2, "basis": ["data_for"], "flip": "x"}, "SEAT1", "SEAT2", NONE, [], ch)
    assert d["basis"] == []


def test_a_reading_for_the_winner_carries_the_basis_it_was_found_on():
    clinical = [{"key": "SEAT2", "aspect": "clinical", "reading": "for", "by": "clinical", "counts": True, "reader": "clinician"}]
    d = decide.check_pair({"winner": 2, "basis": ["clinical"], "flip": "x"}, "SEAT1", "SEAT2", NONE, clinical)
    assert d["basis"] == ["clinical"]
    paper = [{"key": "SEAT2", "aspect": "involved", "reading": "for", "by": "literature", "counts": True, "reader": "comparator"}]
    d = decide.check_pair({"winner": 2, "basis": ["data_for"], "flip": "x"}, "SEAT1", "SEAT2", NONE, paper)
    assert d["basis"] == []  # a paper for it is not a result of this run


def test_proposed_in_the_question_needs_its_passage_found_there():
    seating = {"N06": {"rests_on": "question", "passage": "a sentence that is in no question at all, anywhere"}}
    seated, _un = decide.contenders(_circs(), _entries(), seating, cap=9, question=QUESTION)
    assert next(c["rests_on"] for c in seated if c.get("entry") == "N06") == "other"


def test_the_writer_and_the_pi_are_told_what_code_does():
    """Second review (A 3.1, 3.2, 3.5). The answer's prompt said "they were compared" of mechanisms that were never
    compared (fewer than two heard), and sent the writer for measured values to results it is not shown; the PI was
    not told that "shared with the comparator" is no ground against a mechanism on a known basis either (A6)."""
    from mechanist import agents
    block = " ".join(agents.DECISION_BLOCK.split())
    assert ("say in plain words that no order was decided and why, as the decision gives it (the mechanisms were compared "
            "and no pair was won, or fewer than two could be heard and none was compared)") in block
    assert "say in plain words that they were compared" not in block
    assert ("A measured value from the decision's sentences stands in your answer only where a result or finding its roles "
            "cited carries it (code checks this and drops the sentence otherwise); how many mechanisms were seated and "
            "compared, the pairs won and how the askings went are the decision's own counts, and those you take from it."
            ) in block
    assert "(their R and F ids), not from its sentences" not in block
    pi = " ".join(agents.PAIR_SYSTEM.split())
    assert ('or one against the loser in a reading that COUNTS (a reading that the loser is shared with the comparator is '
            'not against it, on any basis)') in pi
    # without an order the writer is sent to its material, wherever that stands in its prompt (the revision's is not above)
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "SEAT2", "source": "circuit", "rank": 2, "title": "T cell loop"}]
    text = decide.decision_text({"contenders": seated, "order": [], "unheard": ["SEAT2"], "pairs": []})
    assert text.splitlines()[0] == ("No order was decided: fewer than two advocates could be heard. Rank these mechanisms "
                                    "yourself, from the material you were given.")


def test_the_decisions_own_counts_are_a_source_for_the_answers_numbers():
    """A7 (second review, A 3.2). The writer is told to take the decision's counts from it, so the number check must
    hold them: "none of the 15 pairs was won" is the decision's own sentence."""
    keys = [f"SEAT{n}" for n in range(1, 7)]
    pairs = [{"a": a, "b": b, "result": "undecided"} for i, a in enumerate(keys) for b in keys[i + 1:]]
    none = {"contenders": [{"key": k} for k in keys + ["SEAT7"]], "order": [], "unheard": ["SEAT7"], "pairs": pairs,
            "wins": dict.fromkeys(keys, 0)}
    assert "15" in decide.own_counts(none).split() and "none of the 15 pairs" in decide.no_order_words(none)
    first = {"pair": ["SEAT1", "SEAT2"], "askings": 12, "won": {"SEAT1": 8, "SEAT2": 1}, "firm": False,
             "story_alone": 5, "unread": 13, "repeats": 14}
    got = decide.own_counts({**none, "order": keys, "wins": {**dict.fromkeys(keys, 0), "SEAT1": 10}, "first": first,
                             "unseated": [{}] * 11}).split()
    #       seated, compared, not seated, pairs won, askings, named, argument alone, left out, decided nothing (12-8-1)
    assert {"7", "6", "11", "10", "12", "8", "1", "5", "13", "14", "3"} <= set(got)
    assert decide.own_counts({}) == "" and decide.own_counts(None) == ""



# ---- second cold review (23 Nov): what reviewer B could change without a test failing, and its findings ----

def test_a_same_as_that_names_no_circuit_is_said_and_merges_nothing():
    """A2 (second review, B C3). "rank 2" is the seating prompt's own word for a circuit. Anything else that is
    given and names no seated circuit merges nothing (a merged mechanism gets no advocate) and is reported, so a
    mechanism seated beside its own circuit is never silent."""
    seating = {"N04": {"same_as": "rank 2"}, "N03": {"same_as": "2 (T cell loop)"}, "N06": {"same_as": 7},
               "N07": {"same_as": "none"}, "N02": {"same_as": 0}}
    seated, _un = decide.contenders(_circs(), _entries(), seating, cap=9)
    assert seated[1]["entries"] == ["N04"] and [c["entry"] for c in seated[2:]] == ["N02", "N03", "N06", "N07"]
    assert decide.seating_unread(_entries(), seating, _circs()) == [("N03", "2 (T cell loop)"), ("N06", "7")]
    quiet = {"N02": {"same_as": ""}, "N03": {"same_as": None}, "N04": {"same_as": "0"}, "N06": {"same_as": "N/A"},
             "N07": {"same_as": False}, "N05": {"same_as": "circuit 9"}, "N01": {"same_as": "circuit 9"}}  # N01, N05 do not stand
    assert decide.seating_unread(_entries(), quiet, _circs()) == []
    assert decide.seating_unread(_entries(), None, _circs()) == [] and decide.seating_unread(_entries(), {"N02": {}}, []) == []
    assert decide.seating_unread(_entries(), {"n02": {"same_as": True}, "N03": {"same_as": 2.5}}, _circs()) == [
        ("N02", "True"), ("N03", "2.5")]
    # a number with a fraction is no circuit, and a circuit's rank may have been saved as text
    assert decide.contenders(_circs(), _entries(), {"N04": {"same_as": 2.5}}, cap=9)[0][1]["entries"] == []
    ranked = [{"rank": "1", "title": "Myeloid loop", "summary": ""}, {"rank": "2", "title": "T cell loop", "summary": ""}]
    assert decide.contenders(ranked, _entries(), {"N04": {"same_as": 2}}, cap=2)[0][1]["entries"] == ["N04"]


def test_a_text_named_by_its_beginning_stays_within_its_length():
    """Q7 (second review, B C6). One word longer than the length was returned whole."""
    assert decide.short("a" * 200) == "a" * 80 + "…"
    assert decide.short("word " * 60) == ("word " * 16).strip() + "…" and decide.short("short") == "short"
    # one line has no place to be cut: it is whole, nothing is missing, and nothing is said to be
    assert decide.fit_lines("x" * 50, 10) == ("x" * 50, 0)


def test_a_challenge_that_did_not_count_says_which_way_it_failed():
    """A5. "The test was not run" is false of a result written off the form."""
    results = {"R2": _data("R2")}
    raw = {"rival": "SEAT2", "observation": "x tracks y", "test": "covary", "text": "flat", "ids": ["R2"]}
    def note(result):
        return decide.check_challenge({**raw, "result": result}, "SEAT1", ["SEAT1", "SEAT2"], ["R2"], results, "")["note"]
    assert note("not_run") == "the test was not run" == note("")
    assert note("partly, in two donors") == "the write-up does not say which way the result went"
    assert note("for_rival") == ""


def test_a_pair_is_said_as_lost_again_only_after_a_test_that_counted():
    """A7. "Put to the PI again and not won" is true only of a challenge that counted: one that did not count is
    never put to the PI, and where an order is left the pair was won."""
    said = ("The pair of these two was then put to the PI again with this test in front of it and was not won; it had "
            "been the only pair won, so no order was left.")
    ch = {"leader": "SEAT1", "rival": "SEAT2", "counts": True}
    assert decide.lost_again_words({"order": [], "challenge": ch}) == said
    assert decide.lost_again_words({"order": [], "challenge": {**ch, "counts": False}}) == ""
    assert decide.lost_again_words({"order": ["SEAT2", "SEAT1"], "challenge": ch}) == ""
    assert decide.lost_again_words({}) == "" == decide.lost_again_words(None)


def test_whether_the_decision_left_first_place_unsettled():
    """A7 (second review, A 2.2, B S2). "First place remains open" reports the decision only where it left first
    place unsettled."""
    firm = {"contenders": [{}], "order": ["SEAT1", "SEAT2"], "first": _first(["SEAT1", "SEAT2"], 6, [6, 0], True)}
    assert decide.first_unsettled(firm) is False
    assert decide.first_unsettled({**firm, "unheard": ["SEAT3"]}) is True  # firm only among those compared
    assert decide.first_unsettled({**firm, "first": _first(["SEAT1", "SEAT2"], 6, [3, 2], False)}) is True
    # nothing confirmed: the decision makes no statement about a leader the pairs did name, so there is none to report
    assert decide.first_unsettled({**firm, "first": {}}) is False
    three = {**firm, "order": ["SEAT1", "SEAT2", "SEAT3"], "first": {}}
    assert decide.first_unsettled({**three, "level": [["SEAT1", "SEAT2", "SEAT3"]]}) is True  # level at the top
    assert decide.first_unsettled({**three, "first": firm["first"], "level": [["SEAT2", "SEAT3"]]}) is False  # level below it
    assert decide.first_unsettled({"contenders": [{}], "order": [], "pairs": [{}]}) is True  # no order was decided
    assert decide.first_unsettled({}) is False and decide.first_unsettled(None) is False  # no decision was made


def test_the_decision_section_says_what_was_asked_and_what_came_of_each_pair():
    """The report's sentences about a decision that no test read whole (second review)."""
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "SEAT2", "source": "readout", "entry": "N03", "title": "The alpha loop", "rests_on": "bench"},
              {"key": "SEAT3", "source": "readout", "entry": "N04", "title": ""}]
    ds = [_d("SEAT1", "SEAT2", "SEAT2"), _d("SEAT2", "SEAT1", "SEAT2"),
          _d("SEAT1", "SEAT3", "SEAT1", counts=False), _d("SEAT3", "SEAT1", "SEAT1", counts=False),
          _d("SEAT2", "SEAT3", "SEAT2"), _d("SEAT3", "SEAT2", "SEAT3")]
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    decision = {"contenders": seated, "decisions": ds, **decide.tally(keys, ds), "briefs": _briefs(),
                "first": _first(["SEAT2", "SEAT1"], 4, [0, 2], False)}
    L = report.decision_section({"ruled_out": {"decision": decision}})
    md = "\n".join(L)
    asked = ("Every pair of mechanisms was put to the PI with one question: only one can go to the bench first, which? "
             "Each pair was asked in both seats, so that the first seat is no advantage. An evidence basis counts only "
             "when the roles' material carries it: a quoted bench result or paper, results of this run, or a test "
             "against the other mechanism that had a positive control. A choice made on argument alone is marked.")
    assert L[:6] == ["## How the order was decided", "", asked + " Last place is still a candidate.", "",
                     "| # | Mechanism | From | Pairs won | Its brief carries |", "|---|---|---|---|---|"]
    assert "SEAT" not in md  # a mechanism without a title goes by the name it has everywhere else, never by its seat
    assert "- Myeloid loop and the mechanism of entry N04: no choice on a basis that counts; no order from this pair." in L
    assert ("- The alpha loop and the mechanism of entry N04: the two askings named different winners; no order from "
            "this pair.") in L
    assert ("In the pair itself the PI never named The alpha loop on a basis that counts: it is listed first by the order "
            "of the table (pairs won, then the pairs won among those level; what is still level keeps the earlier order). "
            "The order of these two in the table decides nothing between them.") in md
    # no order: what was asked is still said when pairs were put to the PI, and not when none was
    none = {"contenders": seated, "decisions": ds, "order": [], "wins": {}, "unheard": [],
            "pairs": [{"a": "SEAT1", "b": "SEAT2", "result": "undecided"}]}
    L = report.decision_section({"ruled_out": {"decision": none}})
    assert L[:5] == ["## How the order was decided", "", (
        asked + " No order was decided: the mechanisms were compared, and the one pair put to the PI was not won (it "
        "came out undecided or split). What came of each pair is listed below."), "",
        "- Myeloid loop and The alpha loop: no choice on a basis that counts; no order from this pair."]
    unheard = {"contenders": seated, "order": [], "wins": {}, "pairs": [], "unheard": ["SEAT1", "SEAT3"]}
    L = report.decision_section({"ruled_out": {"decision": unheard}})
    assert L[:4] == ["## How the order was decided", "",
                     "No order was decided: fewer than two advocates could be heard. So no pair was put to the PI.", ""]
    assert L[4].startswith("Not heard, so not ranked")  # one blank line between paragraphs, never two

