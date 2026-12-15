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
    # E11 (changes A5): the test sets two mechanisms against each other, so a result for either one lowers the other
    # and needs its positive control too; without one it is kept as a test that ran and counts for neither
    for way in ("for_rival", "for_leader"):
        c = decide.check_challenge({**raw, "result": way}, "SEAT1", ["SEAT1", "SEAT2"], ["R2"], results, "")
        assert (c["result"], c["counts"], c["control"], c["text"]) == (way, False, {}, "flat")
        assert "positive control" in c["note"]
    held = {"R1": _lit("R1"), "R2": _data("R2"), "R3": _data("R3", "interferon response: detected in the positive tissue")}
    control = {"id": "R3", "shows": "the same score detects interferon response in positive tissue", "known_by": "R1"}
    for way in ("for_rival", "for_leader", "against_leader"):
        c = decide.check_challenge({**raw, "result": way, "control": control}, "SEAT1", ["SEAT1", "SEAT2"], list(held), held, "")
        assert (c["result"], c["counts"], c["control"]["id"], c["note"]) == (way, True, "R3", "")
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
    # an unknown word is not a basis, and the record says so (A6)
    assert sorted(x["basis"] for x in d["dropped"]) == ["data_against", "literature", "probability"]
    assert [x["why"] for x in d["dropped"] if x["basis"] == "probability"] == ["not a basis"]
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
            "story_alone": 0, "ruled": 0, "unread": 0, "repeats": 0, **more}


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
    line = next(x for x in decide.decision_text(plain).split("\n") if x.startswith("First place: "))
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
    assert "NOT SEPARATED" not in text and 'First place: "The alpha loop" was named ahead of circuit 1 in all 3 askings' in text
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


def test_a_write_up_is_shown_every_paper_of_a_literature_search():
    """E13 (b), A3. A write-up is shown a result as far as its thread was: a literature search whole, any other result
    to the cap. A search the write-up has no room for is still counted in a line, never cut."""
    from mechanist import agents
    search = "12 shown:\n" + "\n".join(
        f'PMID {1000 + i} (2024) Paper {i}\n  "{"Alpha was measured in the stroma of every patient. " * 8}"\n'
        f'  "Outcome {i}: the patients responded."' for i in range(12))
    assert 5500 < len(search) < 7000
    text = agents.role_results([("R1", "literature_search", search)], cap=3500)
    assert text.startswith("[R1] literature_search: 12 shown:") and "TRUNCATED" not in text
    assert "Outcome 11: the patients responded." in text
    cut = agents.role_results([("R1", "gene_profile", search)], cap=3500)
    assert "Outcome 11" not in cut and "TRUNCATED" in cut
    two = agents.role_results([("R1", "literature_search", search), ("R2", "literature_search", search)], cap=3500, room=9000)
    assert "Outcome 11: the patients responded." in two and "1 more result is not shown here for want of room: R2" in two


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
    assert "FIRST PLACE IS OPEN" not in decide.decision_text(heard) and 'First place: "The alpha loop"' in decide.decision_text(heard)
    from mechanist import agents
    assert "FIRST PLACE IS OPEN" in agents.DECISION_BLOCK and "five" not in agents.DECISION_BLOCK
    block = " ".join(agents.DECISION_BLOCK.split())
    for said in ("then holds only among the mechanisms that were compared", "not a hedge: still commit to the call among those compared",
                 "A mechanism that was not compared holds no place, high or low",
                 "The decision never calls first place firm, and neither do you"):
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


def test_a_curated_lookup_measured_nothing_in_this_study():
    """A3 (9 Dec 2026). A curated lookup is like a retrieved paper: it grounds no "data for" and no reading from these
    data, and it is no positive control. It may say how the signal is known to act there (the third part of E2's
    control). `find_findings` returns findings of this run: data for a reading, never a control, as any finding."""
    assert decide.CURATED == ("known_regulators", "known_pairs", "receptor_paths", "gene_diseases")
    keys, shows = ["SEAT1", "SEAT2"], "the same score detects interferon response in positive tissue"
    nothing = "is a curated lookup, which measured nothing in this study"
    for tool in decide.CURATED:
        results = {"R1": _lit("R1"), "R2": _data("R2"), "R4": _data("R4", "interferon response: detected in the positive tissue"),
                   "R5": ToolResult(id="R5", tool=tool, args={"gene": "ALPHA"}, ok=True, summary="ligand alpha: receptor one"),
                   "R6": ToolResult(id="R6", tool=tool, args={"gene": "BETA"}, ok=True, summary="ligand beta: receptor two")}
        pool = list(results)
        b = decide.check_brief({"version": "alpha acts on stroma", "data_for": [
            {"what": "the pair is curated", "ids": ["R5"]}, {"what": "alpha is raised", "ids": ["R5", "R2"]}]}, "SEAT1", pool, results, LAB)
        assert b["data_for"] == [{"what": "alpha is raised", "ids": ["R2"]}] and b["grounds"] == ["data_for"]
        only = decide.check_brief({"version": "alpha acts on stroma", "data_for": [{"what": "the pair is curated", "ids": ["R5"]}]},
                                  "SEAT1", pool, results, LAB)
        assert only["data_for"] == [] and only["grounds"] == []  # as for a paper: it is no ground, and nothing is said

        def reading(way="for", ids=("R5",), pool=pool, results=results, **control):
            raw = {"key": "SEAT1", "aspect": "involved", "reading": way, "text": "as curated", "by": "data", "ids": list(ids),
                   **({"control": {"shows": shows, **control}} if control else {})}
            return decide.check_readings([raw], "comparator", keys, pool, results, LAB)[0]

        def challenge(way="for_rival", ids=("R5",), pool=pool, results=results, **control):
            raw = {"rival": "SEAT2", "observation": "flat", "test": "look it up", "result": way, "text": "as curated",
                   "ids": list(ids), **({"control": {"shows": shows, **control}} if control else {})}
            return decide.check_challenge(raw, "SEAT1", keys, pool, results, LAB)
        got = reading()
        assert (got["counts"], got["ids"], got["note"]) == (False, [], f"it cites no result of this run: R5 {nothing}")
        got = reading(ids=("R5", "R1", "R6"))  # two lookups and a paper: the lookups are named
        assert got["note"] == "it cites no result of this run: R5 and R6 are curated lookups, which measured nothing in this study"
        got = reading(ids=("R5", "R2"))  # beside a test that ran, the test is what the reading cites
        assert (got["counts"], got["ids"], got["note"]) == (True, ["R2"], "")
        got = challenge()
        assert (got["counts"], got["ids"], got["note"]) == (False, [], f"it cites no result of its own thread: R5 {nothing}")
        for check, way in ((reading, "against"), (challenge, "against_leader")):
            got = check(way, ("R2",), id="R5", known_by="R1")  # the lookup as the control itself
            assert got["counts"] is False and got["control"] == {}
            assert got["note"].endswith(f"needs a positive control: its positive control R5 {nothing}")
            got = check(way, ("R2",), id="R4", known_by="R5")  # the lookup as how the signal is known to act there
            assert (got["counts"], got["control"]["id"], got["control"]["known_by"], got["note"]) == (True, "R4", "R5", "")
    assert decide.check_readings([{"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "t", "by": "data", "ids": ["R1"]}],
                                 "comparator", keys, ["R1"], {"R1": _lit("R1")}, LAB)[0]["note"] == "it cites no result of this run"
    # what the wording does not name stays data of this run (found and not changed: the drug and trial lookups)
    for tool in ("gene_drugs", "trial_search", "gene_profile"):
        results = {"R5": ToolResult(id="R5", tool=tool, args={}, ok=True, summary="a table")}
        got = decide.check_readings([{"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "t", "by": "data", "ids": ["R5"]}],
                                    "comparator", keys, ["R5"], results, LAB)[0]
        assert (got["counts"], got["ids"]) == (True, ["R5"])
    # find_findings: findings of this run. Data for a reading and for a brief; never the control, nor what it rests on
    results = {"R1": _lit("R1"), "R2": _data("R2"), "R4": _data("R4", "interferon response: detected in the positive tissue"),
               "R7": ToolResult(id="R7", tool="find_findings", args={"query": "alpha stroma"}, ok=True, summary="2 findings"),
               "F0001": ToolResult(id="F0001", tool=decide.FINDING, args={}, ok=True, summary="alpha up in stroma")}
    pool = list(results)
    for fid in ("R7", "F0001"):
        row = {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "found", "by": "data", "ids": [fid]}
        got = decide.check_readings([row], "comparator", keys, pool, results, LAB)[0]
        assert (got["counts"], got["ids"], got["note"]) == (True, [fid], "")
        b = decide.check_brief({"version": "v", "data_for": [{"what": "alpha is up", "ids": [fid]}]}, "SEAT1", pool, results, LAB)
        assert b["grounds"] == ["data_for"]
        against = {**row, "reading": "against", "ids": ["R2"], "control": {"id": fid, "shows": shows, "known_by": "R1"}}
        got = decide.check_readings([against], "comparator", keys, pool, results, LAB)[0]
        assert got["counts"] is False and got["control"] == {}
        assert got["note"].endswith(f"its positive control {fid} is findings of this run: data for a reading, never its control")
        rests = {**against, "control": {"id": "R4", "shows": shows, "known_by": fid}}
        got = decide.check_readings([rests], "comparator", keys, pool, results, LAB)[0]
        assert got["counts"] is False and got["note"].endswith("its positive control does not say how we know the signal acts there")


def test_a_result_cited_from_outside_a_roles_material_counts_and_is_said():
    """A3 (9 Dec 2026). A brief or a reading may cite a result or a finding of this run that its role's material does
    not hold. It counts as before, and the objection names the id and the role, because the write-up was not shown
    that result's text."""
    results = {"R1": _lit("R1"), "R2": _data("R2"), "R3": _data("R3", "ligand beta: disease 3.0, normal 1.0 (per donor)"),
               "F0001": ToolResult(id="F0001", tool=decide.FINDING, args={}, ok=True, summary="alpha up in stroma")}
    had = ["R1", "R2"]
    b = decide.check_brief({"version": "alpha acts on stroma", "steps": [
        {"step": "alpha acts on stroma", "known_by": "argued", "ids": ["R3"]}], "data_for": [
        {"what": "alpha is raised", "ids": ["R2", "R3"]}, {"what": "beta is raised", "ids": ["F0001", "R3"]}]},
        "SEAT2", had, results, LAB)
    assert b["grounds"] == ["data_for"] and [d["ids"] for d in b["data_for"]] == [["R2", "R3"], ["F0001", "R3"]]  # as before
    assert decide.outside_words("The advocate of SEAT2", b["steps"] + b["data_for"], had) == (
        "The advocate of SEAT2 cited R3 and F0001, which lie outside its material (its write-up was not shown their "
        "text); they count as before.")
    rows = [{"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "raised", "by": "data", "ids": ["R3"]},
            {"key": "SEAT2", "aspect": "involved", "reading": "for", "text": "raised too", "by": "data", "ids": ["R2"]}]
    got = decide.check_readings(rows, "comparator", ["SEAT1", "SEAT2"], had, results, LAB)
    assert [(x["counts"], x["ids"]) for x in got] == [(True, ["R3"]), (True, ["R2"])]  # as before
    assert decide.outside_words("The comparator", got, had) == (
        "The comparator cited R3, which lies outside its material (its write-up was not shown its text); it counts as "
        "before.")
    assert decide.outside_words("The comparator", got[1:], had) == ""  # every id cited was in front of the write-up
    assert decide.outside_words("The comparator", [], had) == "" and decide.outside_words("The comparator", got, ["R3", "R2"]) == ""
    # a passage quoted beside a reading is looked up in the results its row cited, wherever they lie: named as well
    beside = decide.check_readings([{"key": "SEAT1", "aspect": "involved", "reading": "silent", "text": "nothing here",
                                     "by": "data", "passage": PAPER, "ids": ["R1"]}], "comparator", ["SEAT1"], ["R2"], results, LAB)
    assert beside[0]["aside"]["passage"] and decide.outside_words("The comparator", beside, ["R2"]).startswith(
        "The comparator cited R1, which lies outside its material")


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


def test_at_a_level_top_no_text_calls_the_one_tested_the_leader():
    """A5 (9 Dec 2026). With the top of the order level there is no leader: the challenger tests the first-listed of
    those level, its record keeps who was level with it, and every text that reports the test says so. Until then
    the note, the prompts and the saved decision called the first-listed the leader."""
    from mechanist import agents
    seated, _ds = _two()
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    # SEAT1 and SEAT2 split their own pair and each won its pair with SEAT3: level at the top, SEAT1 listed first
    ds = [{**_d(a, b, w), "why": "known at the bench.", "flip": "blockade fails", "basis": ["bench"]} for a, b, w in (
        ("SEAT1", "SEAT2", "SEAT1"), ("SEAT2", "SEAT1", "SEAT2"), ("SEAT1", "SEAT3", "SEAT1"), ("SEAT3", "SEAT1", "SEAT1"),
        ("SEAT2", "SEAT3", "SEAT2"), ("SEAT3", "SEAT2", "SEAT2"))]
    t = decide.tally(keys, ds)
    assert t["order"] == keys and t["level"] == [["SEAT1", "SEAT2"]]
    results = {"R0027": _data("R0027")}
    raw = {"rival": "SEAT2", "observation": "SEAT2 predicts a signal.", "test": "Score it per donor.",
           "result": "against_leader", "text": "It is flat.", "ids": ["R0027"]}
    ch = decide.check_challenge(raw, "SEAT1", keys, ["R0027"], results, LAB, level=["SEAT1", "SEAT2"])
    assert ch["leader"] == "SEAT1" and ch["level"] == ["SEAT2"] and ch["counts"] is False
    assert ch["note"].startswith("a result against the mechanism tested needs a positive control: ")
    # one led: nothing is level with it, and the note is as it was
    led = decide.check_challenge(raw, "SEAT1", keys, ["R0027"], results, LAB)
    assert led["level"] == [] and led["note"].startswith("a result against the leader needs a positive control: ")
    assert decide.level_then_words(led) == "" and decide.level_then_words({}) == ""
    assert decide.level_then_words(ch) == (
        "No mechanism led at the time: SEAT1 was level with SEAT2 (the pairs had not ordered them), and the challenger "
        "was aimed at SEAT1 because it was listed first among them.")
    assert "was level with SEAT2 and SEAT3 (the pairs" in decide.level_then_words({**ch, "level": ["SEAT2", "SEAT3"]})
    assert "level with SEAT2, SEAT3 and SEAT4 (" in decide.level_then_words({**ch, "level": ["SEAT2", "SEAT3", "SEAT4"]})
    # the answer's writer, the report and the PI's prompt: the sentence stands beside the test, in each one's names
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": ch, "unseated": []}
    text = decide.decision_text(decision)
    assert ('No mechanism led at the time: circuit 1 was level with "The alpha loop" (the pairs had not ordered them), '
            "and the challenger was aimed at circuit 1 because it was listed first among them.") in text
    assert "It does not count: a result against the mechanism tested needs a positive control" in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**The challenger's test.** What would put The alpha loop ahead of Myeloid loop: " in md
    assert ("No mechanism led at the time: Myeloid loop was level with The alpha loop (the pairs had not ordered them), "
            "and the challenger was aimed at Myeloid loop because it was listed first among them.") in md
    shown = decide.challenge_as_seen({**ch, "counts": True}, "SEAT2", "SEAT1", decide.names(decision))
    assert ("No mechanism led at the time: mechanism 2 was level with mechanism 1 (the pairs had not ordered them), and "
            "the challenger was aimed at mechanism 2 because it was listed first among them.") in shown
    for said in (text, md, shown):
        assert "leader" not in said.lower()
    # a challenge that was not made is said with the same sentence: the one it was aimed at did not lead either
    none = {**decision, "challenge": decide.check_challenge(None, "SEAT1", keys, [], {}, "", level=["SEAT1", "SEAT2"])}
    assert none["challenge"]["level"] == ["SEAT2"]
    text = decide.decision_text(none)
    assert ("No challenge to circuit 1 was made: the challenger's write-up could not be read. No mechanism led at the "
            'time: circuit 1 was level with "The alpha loop"') in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": none}}))
    assert ("**The challenger's test.** None was made: the challenger's write-up could not be read. No mechanism led "
            "at the time: Myeloid loop was level with The alpha loop") in md
    # one led: no text gains the sentence
    one = {**decision, "challenge": led, "level": []}
    assert "No mechanism led" not in decide.decision_text(one)
    assert "No mechanism led" not in "\n".join(report.decision_section({"ruled_out": {"decision": one}}))
    assert "No mechanism led" not in decide.challenge_as_seen({**led, "counts": True}, "SEAT2", "SEAT1", decide.names(decision))
    # the challenger's prompt at a level top: the same job in the same words, with no leader in it
    kw = {"leader": "SEAT1", "ltitle": "Myeloid loop", "rival": "SEAT2", "rtitle": "The alpha loop", "table": "TABLE"}
    one, lev = " ".join(agents.CHALLENGER_ASK.format(**kw).split()), " ".join(
        agents.CHALLENGER_ASK_LEVEL.format(level="SEAT2 and SEAT3", **kw).split())
    head = ("No mechanism leads. SEAT1: Myeloid loop is level with SEAT2 and SEAT3 (the pairs did not order them) and is "
            "listed first among them: it is the mechanism you test.")
    assert head in lev and "leader" not in lev.lower()
    assert lev.replace(head, "The leader is SEAT1: Myeloid loop.").replace("the mechanism you test", "the leader") == one
    # and its write-up: told who was level, and that the form's word "leader" stands for the mechanism tested
    wrote = agents.CHALLENGE_HEAD_LEVEL.format(leader="SEAT1", level="SEAT2 and SEAT3", rival="SEAT2", table="TABLE")
    assert "NO MECHANISM LEADS" in wrote and "level with SEAT2 and SEAT3" in wrote and "THE LEADER" not in wrote
    assert "the challenger of the leading mechanism" in agents.CHALLENGE_SYSTEM
    assert "leading mechanism" not in agents.CHALLENGE_SYSTEM_LEVEL and "the mechanism tested" in agents.CHALLENGE_SYSTEM_LEVEL
    assert agents.CHALLENGE_SYSTEM_LEVEL.split("Reply with JSON only:")[1] == agents.CHALLENGE_SYSTEM.split("Reply with JSON only:")[1]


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


def test_of_two_level_at_the_top_the_one_named_in_every_asking_is_first_whichever_was_listed_first():
    """A7 (9 Dec 2026). The pair between the top two was not won (one of its two replies could not be read), so the
    two are level and listed in the earlier order. Every asking of first place then names the second-listed: it is
    first and is listed first, and the record says it was named in every asking. Until then the record said "not
    separated", the first-listed named in 0 of 5 askings and the other in 5 of 5."""
    seated, _ds = _two()
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    ds = [_d(a, b, w) for x, y, w in (("SEAT1", "SEAT3", "SEAT1"), ("SEAT2", "SEAT3", "SEAT2")) for a, b in ((x, y), (y, x))]
    ds += [_d("SEAT1", "SEAT2", "SEAT2"), {"a": "SEAT2", "b": "SEAT1", "winner": "", "counts": False, "basis": []}]
    t = decide.tally(keys, ds)
    assert t["order"] == keys and t["level"] == [["SEAT1", "SEAT2"]]
    again = [_d(a, b, "SEAT2", why=f"asked again, draw {n}.") for n in (1, 2) for a, b in decide.pair_list(["SEAT1", "SEAT2"])]
    got = decide.named_first(t, ds, again)
    assert got["order"] == ["SEAT2", "SEAT1", "SEAT3"] and got["level"] == [["SEAT2", "SEAT1"]]
    assert (got["wins"], got["pairs"]) == (t["wins"], t["pairs"])  # the pairs stay as the first askings gave them
    first = decide.first_place(got["order"], ds, again)
    assert first == _first(["SEAT2", "SEAT1"], 5, (5, 0), True, unread=1)
    es = [{**BASE, "id": "N03", "claim": "The alpha loop", "instead": "Co-occurrence only."},
          {**BASE, "id": "N04", "claim": "Myeloid cells feed themselves", "instead": "The alpha loop."},
          {**BASE, "id": "N06", "claim": "A third mechanism", "instead": "The alpha loop."}]
    decision = {"contenders": seated, **got, "unheard": [], "first": first, "decisions": ds, "confirm": again,
                "briefs": {}, "challenge": {}}
    assert [e["place"] for e in decide.place_entries(es, decision)] == [{"place": 1, "of": 3}, {"place": 2, "of": 3},
                                                                        {"place": 3, "of": 3}]
    assert decide.lead_words(first, got["order"]) == "SEAT2 is first" and not decide.first_unsettled(decision)
    text = decide.decision_text(decision)
    assert 'First place: "The alpha loop" was named ahead of circuit 1 in all 5 askings of that pair.' in text
    assert "NOT SEPARATED" not in text and "=" not in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "it named The alpha loop ahead of Myeloid loop in all 5 askings of that pair" in md and "not separated" not in md
    # nothing else moves the list: an asking that named the first-listed, one that chose on nothing that counts, no
    # confirming reply, and a confirming reply that repeats the standing one word for word (nothing was confirmed)
    one = [*again[:3], _d("SEAT2", "SEAT1", "SEAT1", why="the other one.")]
    weak = [*again[:3], _d("SEAT2", "SEAT1", "SEAT2", counts=False, why="on nothing that counts.")]
    for confirm in (one, weak, [], None, [dict(ds[4])]):
        assert decide.named_first(t, ds, confirm) == t, confirm
    assert decide.first_place(t["order"], ds, one) == _first(["SEAT1", "SEAT2"], 5, (1, 4), False, unread=1)
    assert decide.first_place(t["order"], ds, weak) == _first(["SEAT1", "SEAT2"], 5, (0, 4), False, unread=1)
    # the rule is about two that are level. The first-listed ahead of the second on pairs won stays where it is,
    # also when every asking of their pair names the second (the record gives the counts: not separated)
    ahead = [d for d in ds if {d["a"], d["b"]} != {"SEAT2", "SEAT3"}]  # SEAT2 against SEAT3 was never asked
    t2 = decide.tally(keys, ahead)
    assert t2["order"] == keys and t2["level"] == [["SEAT2", "SEAT3"]]
    assert decide.named_first(t2, ahead, again) == t2
    assert decide.first_place(t2["order"], ahead, again) == _first(["SEAT1", "SEAT2"], 5, (0, 5), False, unread=1)
    # and so do three level at the top (their top pair is not asked again: one pair of three settles no first place)
    three = {**t, "level": [keys]}
    assert decide.named_first(three, ds, again) == three
    assert decide.named_first({"order": ["SEAT1"], "level": []}, [], again) == {"order": ["SEAT1"], "level": []}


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
    # E11 (changes A5): a result for one side says why it does not count too; with its control it says nothing
    assert "positive control" in note("for_rival") and "positive control" in note("for_leader")
    control = {"id": "R2", "shows": "the same measurement detects the response where it is known", "known_by": "bench"}
    c = decide.check_challenge({**raw, "result": "for_rival", "control": control}, "SEAT1", ["SEAT1", "SEAT2"], ["R2"],
                               results, LAB)
    assert (c["counts"], c["note"]) == (True, "")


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



# ---- E11 and Q9 (24 Nov): the bench result comes first, as a rule ----

BENCH2 = [{"reader": "comparator", "key": "SEAT2", "aspect": "involved", "reading": "for", "by": "bench", "counts": True,
           "text": "Blockade abolished it at the bench.", "passage": "Blocking the receptor abolished the response", "ids": []}]
DATA1 = [{"reader": "comparator", "key": "SEAT1", "aspect": "involved", "reading": "for", "by": "data", "counts": True,
          "text": "Raised against normal.", "passage": "", "ids": ["R2"]}]


def _went(d):
    return d["winner"], d["basis"], d["counts"], d["story_alone"], d.get("rule"), d.get("chose")


def test_what_speaks_for_another_mechanism_does_not_put_it_ahead_of_the_bench_backed_one():
    """E11. SEAT2 carries the bench result (a reader's reading in its favour that counts, on a passage of the bench
    note); SEAT1 does not. The PI chose SEAT1 on what speaks for SEAT1: the asking goes to SEAT2 on "bench", and
    the PI's choice, its bases and its reasons are kept in the record."""
    assert decide.bench_backed("SEAT2", BENCH2) and not decide.bench_backed("SEAT1", BENCH2)
    for1 = DATA1 + [
        {"reader": "clinician", "key": "SEAT1", "aspect": "clinical", "reading": "for", "by": "clinical", "counts": True},
        {"reader": "timeline", "key": "SEAT1", "aspect": "starts", "reading": "for", "by": "data", "counts": True}]
    raw = {"winner": 1, "basis": ["data_for", "clinical", "timing", "story", "literature"],
           "why": "These data favour mechanism 1.", "flip": "Blockade abolishes the response in tissue."}
    d = decide.check_pair(raw, "SEAT1", "SEAT2", NONE, BENCH2 + for1)
    kept = ["data_for", "clinical", "timing", "story"]
    assert _went(d) == ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": kept, "story_alone": False})
    assert (d["why"], d["flip"]) == (raw["why"], raw["flip"]) and [x["basis"] for x in d["dropped"]] == ["literature"]
    # a repeat is judged on the PI's own words (A7), whoever the asking went to
    assert d["given"] == decide.check_pair(raw, "SEAT1", "SEAT2", NONE, for1)["given"]
    # the same with the bench-backed mechanism in the first seat
    d = decide.check_pair({**raw, "winner": 2}, "SEAT2", "SEAT1", NONE, BENCH2 + for1)
    assert _went(d) == ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": kept, "story_alone": False})
    # on argument alone, and on no basis the material carries: the asking goes to SEAT2 all the same, and the record
    # says what the PI's choice was left with
    d = decide.check_pair({**raw, "basis": ["story"]}, "SEAT1", "SEAT2", NONE, BENCH2)
    assert _went(d) == ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": ["story"], "story_alone": True})
    d = decide.check_pair({**raw, "basis": ["literature"]}, "SEAT1", "SEAT2", NONE, BENCH2)
    assert _went(d) == ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": [], "story_alone": False})
    # a choice OF the bench-backed mechanism is the PI's own, as before (A6): it stands on a basis the material
    # carries and decides nothing without one
    d = decide.check_pair({**raw, "winner": 2, "basis": ["bench", "story"]}, "SEAT1", "SEAT2", NONE, BENCH2)
    assert _went(d) == ("SEAT2", ["bench", "story"], True, False, None, None)
    d = decide.check_pair({**raw, "winner": 2, "basis": ["literature"]}, "SEAT1", "SEAT2", NONE, BENCH2)
    assert _went(d) == ("SEAT2", [], False, False, None, None)
    # no choice (A1): nothing is decided, and the rule gives the asking to nobody
    d = decide.check_pair({**raw, "winner": "neither"}, "SEAT1", "SEAT2", NONE, BENCH2 + for1)
    assert _went(d) == ("", [], False, False, None, None)


def test_a_choice_against_the_bench_backed_mechanism_stands_only_on_evidence_against_it():
    """E11. Evidence AGAINST the bench-backed mechanism lets a choice of the other stand: a found passage against it,
    a controlled test against its involvement, or a timeline reading against it, each in a reading that counts and
    named by the PI as a basis. "Shared with the comparator" is never that (A4, E6), and neither is what speaks FOR
    the other mechanism."""
    def chose1(basis, readings=(), ch=None):
        return _went(decide.check_pair({"winner": 1, "basis": basis, "why": "w", "flip": "f"}, "SEAT1", "SEAT2", NONE,
                                       BENCH2 + list(readings), ch))

    def against(by, reader="comparator", aspect="involved", counts=True):
        return [{"reader": reader, "key": "SEAT2", "aspect": aspect, "reading": "against", "by": by, "counts": counts}]

    def stands(*basis):
        return ("SEAT1", list(basis), True, False, None, None)
    for by in ("literature", "clinical", "bench"):
        assert chose1([by], against(by)) == stands(by)
    assert chose1(["data_against"], against("data")) == stands("data_against")
    assert chose1(["timing"], against("data", "timeline", "starts")) == stands("timing")
    assert chose1(["timing", "literature"], against("literature", "timeline", "maintains")) == stands("timing", "literature")
    aimed = {"leader": "SEAT2", "rival": "SEAT1", "result": "against_leader", "counts": True}
    assert chose1(["data_against"], ch=aimed) == stands("data_against")
    # beside other bases the choice stands whole
    assert chose1(["data_for", "literature", "story"], against("literature") + DATA1) == stands("data_for", "literature", "story")
    ruled = ("SEAT2", ["bench"], True, False, "E11")
    assert chose1(["literature"], against("literature", aspect="specific"))[:5] == ruled  # shared with the comparator
    assert chose1(["literature"], against("literature", counts=False))[:5] == ruled  # a reading that does not count
    assert chose1(["data_against"], against("data", counts=False))[:5] == ruled  # a negative without its control
    late = [{"reader": "timeline", "key": "SEAT1", "aspect": "starts", "reading": "for", "by": "data", "counts": True}]
    assert chose1(["timing"], late)[:5] == ruled  # timing FOR the other is not against this one
    # evidence against it that the PI did not name is not what its choice rests on
    got = chose1(["data_for", "story"], against("literature") + DATA1)
    assert got[:5] == ruled and got[5]["basis"] == ["data_for", "story"]
    # the challenger's test: a controlled result FOR the rival speaks for the rival; only one AGAINST the bench-backed
    # leader's involvement is evidence against it, and only when it counts
    assert chose1(["data_for"], ch={**aimed, "result": "for_rival"})[:5] == ruled
    assert chose1(["data_against"], ch={**aimed, "counts": False})[:5] == ruled
    turned = {"leader": "SEAT1", "rival": "SEAT2", "result": "against_leader", "counts": True}
    assert chose1(["data_against"], ch=turned)[:5] == ruled


def test_the_bench_rule_says_nothing_when_both_or_neither_carry_the_bench_result():
    """E11. Both or neither: the PI's choice decides as before. The advocate's own quote of the bench note does not
    make its mechanism bench-backed: a reader has to give the reading, in its favour, and it has to count."""
    raw = {"winner": 1, "basis": ["data_for", "story"], "why": "w", "flip": "f"}
    own = ("SEAT1", ["data_for", "story"], True, False, None, None)
    both = BENCH2 + [{**BENCH2[0], "key": "SEAT1"}]
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, both + DATA1)) == own
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, DATA1)) == own
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", _briefs(), [])) == own  # only SEAT2's advocate quoted the note
    for change in ({"counts": False}, {"by": "literature"}, {"reading": "against"}, {"key": "SEAT3"}):
        weak = [{**BENCH2[0], **change}]
        assert not decide.bench_backed("SEAT2", weak)
        assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, weak + DATA1)) == own
    assert not decide.bench_backed("SEAT2", []) and not decide.bench_backed("SEAT2", None)
    for d in (decide.check_pair(raw, "SEAT1", "SEAT2", NONE, DATA1), decide.check_pair(None, "SEAT1", "SEAT2", NONE, BENCH2)):
        assert "rule" not in d and "chose" not in d  # the record carries the rule only where it decided


def _ruled_top():
    """`_two` with its top pair asked again twice: in one asking the PI chose the bench-backed leader, in the other
    it chose the second on what speaks for the second, and the bench rule gave that asking to the leader."""
    seated, ds = _two()
    readings = BENCH2 + DATA1
    ruled = decide.check_pair({"winner": 2, "basis": ["data_for", "story"], "why": "These data favour mechanism 2.",
                               "flip": "Blockade abolishes the chemokine in tissue, as mechanism 1 predicts."},
                              "SEAT2", "SEAT1", NONE, readings)
    own = {**_d("SEAT1", "SEAT2", "SEAT2", why="Bench again."), "flip": "blockade fails in tissue", "basis": ["bench"]}
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    return {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "readings": readings, "challenge": {},
            "unseated": [], "confirm": [ruled, own], "first": decide.first_place(t["order"], ds, [ruled, own])}


def test_first_place_says_how_many_askings_the_bench_rule_decided_and_names_the_rival():
    """E11. An asking the rule decided is not a choice of the PI: "was named ahead in all 4" would be untrue. The
    decision and the report say how many askings the rule decided, what the PI chose there and on what, and name
    the other mechanism as the rival with what would separate the two (Q2)."""
    decision = _ruled_top()
    assert decision["first"] == _first(["SEAT2", "SEAT1"], 4, (4, 0), True, ruled=1)
    text = decide.decision_text(decision)
    assert ('First place: "The alpha loop" is ahead of circuit 1 in all 4 askings of that pair, 3 by the PI\'s '
            'choice and 1 by the bench rule.') in text
    assert ('In 1 of the 4 askings the PI chose circuit 1 (on data_for; story) and named no evidence against "The alpha '
            'loop" that the material carries. The researcher\'s bench result supports "The alpha loop" and not circuit 1, '
            'and what speaks for another mechanism does not put it ahead of the one the bench result supports, so that '
            'asking went to "The alpha loop", and circuit 1 is its rival.') in text
    assert ('What the PI said would make it choose the other: when it chose "The alpha loop": blockade fails; when it '
            'chose circuit 1: Blockade abolishes the chemokine in tissue, as "The alpha loop" predicts.') in text
    assert "was named ahead" not in text and "SEAT" not in text and "E11" not in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert ("**First place.** The first two were put to the PI again: The alpha loop is ahead of Myeloid loop in "
            "all 4 askings of that pair, 3 by the PI's choice and 1 by the bench rule.") in md
    assert ("In 1 of the 4 askings the PI chose Myeloid loop (on these data, in its favour; it explains the phenotype "
            "more completely) and named no evidence against The alpha loop that the material carries.") in md
    assert "so that asking went to The alpha loop, and Myeloid loop is its rival." in md
    assert 'when it chose Myeloid loop: Blockade abolishes the chemokine in tissue, as "The alpha loop" predicts.' in md
    assert "it named The alpha loop ahead" not in md and "SEAT" not in md and "E11" not in md
    # the top pair's own line is about its first two askings, and says so once the pair was asked again: "in one
    # asking (in the other ...)" beside "all 4 askings" would name an asking that is not there (fourth cold review)
    ds = decision["decisions"]
    one = decide.check_pair({"winner": 1, "basis": ["data_for"], "why": "These data favour mechanism 1.", "flip": "f"},
                            "SEAT1", "SEAT2", NONE, decision["readings"])
    two = decide.check_pair({"winner": 2, "basis": ["data_for"], "why": "These data favour mechanism 1.", "flip": "f"},
                            "SEAT2", "SEAT1", NONE, decision["readings"])
    assert one["rule"] and two["rule"] and (one["winner"], two["winner"]) == ("SEAT2", "SEAT2")

    def top(ds):
        t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
        d = {**decision, "decisions": ds, **t, "first": decide.first_place(t["order"], ds, decision["confirm"])}
        return decide.decision_text(d), "\n".join(report.decision_section({"ruled_out": {"decision": d}}))
    for said in top([one] + ds[1:]):
        assert "by the bench rule in one of the first two askings of this pair (in the other of the two the PI itself chose" in said
        assert "in one asking of this pair" not in said and "in the other the PI itself" not in said
    for said in top([one, two] + ds[2:]):
        assert "by the bench rule in both of the first two askings of this pair:" in said
        assert "in both askings of this pair" not in said
    text, md = top([ds[0], two] + ds[2:])
    assert "; in the other of the first two askings of this pair by the bench rule (the PI chose circuit 1 there)" in text
    assert "; in the other of the first two askings of this pair by the bench rule (the PI chose Myeloid loop there)" in md
    assert "in the other asking of this pair" not in text + md
    # a third asking in which the PI chose the second on a paper against the leader: that choice stands, and first
    # place is not separated. What "came first" in an asking is said, never that the PI named it there
    paper = decision["readings"] + [{"reader": "comparator", "key": "SEAT2", "aspect": "involved", "reading": "against",
                                     "by": "literature", "counts": True}]
    stood = decide.check_pair({"winner": 1, "basis": ["literature"], "why": "A paper argues against mechanism 2.",
                               "flip": "the paper is not replicated"}, "SEAT1", "SEAT2", NONE, paper)
    assert _went(stood) == ("SEAT1", ["literature"], True, False, None, None)
    confirm = decision["confirm"] + [stood]
    split = {**decision, "confirm": confirm, "first": decide.first_place(decision["order"], decision["decisions"], confirm)}
    assert split["first"] == _first(["SEAT2", "SEAT1"], 5, (4, 1), False, ruled=1)
    text = decide.decision_text(split)
    assert ('FIRST PLACE IS NOT SEPARATED between "The alpha loop" and circuit 1: of 5 askings of that pair (which of the '
            'two goes to the bench first), "The alpha loop" came first in 4 of 5 and circuit 1 in 1 of 5.') in text
    assert "the PI named" not in text and "In 1 of the 5 askings the PI chose circuit 1 (on data_for; story)" in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": split}}))
    assert ("**First place is not separated.** Of 5 askings of the first two, The alpha loop came first 4 times and "
            "Myeloid loop once.") in md
    assert "the PI chose The alpha loop 4 times" not in md
    assert "In 1 of the 5 askings the PI chose Myeloid loop (on these data, in its favour; it explains" in md
    # the decision's own counts hold the askings the rule decided and those it did not, so the answer may repeat
    # them (A7)
    big = {"contenders": [{"key": "SEAT1"}, {"key": "SEAT2"}], "order": ["SEAT1", "SEAT2"], "wins": {"SEAT1": 1, "SEAT2": 0},
           "pairs": [{"a": "SEAT1", "b": "SEAT2", "result": "SEAT1"}],
           "first": _first(["SEAT1", "SEAT2"], 20, (20, 0), True, ruled=6)}
    assert {"6", "14", "20"} <= set(decide.own_counts(big).split())
    assert not {"6", "14"} & set(decide.own_counts({**big, "first": _first(["SEAT1", "SEAT2"], 20, (20, 0), True)}).split())


def test_a_pair_the_bench_rule_decided_is_listed_so_with_the_pis_own_choice_and_reason():
    """E11. A standing reply the rule decided carries the PI's "why" and "flip" for the OTHER mechanism: listed as
    the winner's reason they would say the opposite of what the PI wrote."""
    seated, ds = _two()
    readings = BENCH2 + DATA1
    raw = {"winner": 1, "basis": ["data_for"], "why": "Mechanism 1 is where these data point.",
           "flip": "Blockade abolishes the chemokine in tissue."}
    ruled = decide.check_pair(raw, "SEAT1", "SEAT2", NONE, readings)
    other = decide.check_pair({**raw, "winner": 2}, "SEAT2", "SEAT1", NONE, readings)

    def texts(ds):
        t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
        assert t["order"][:2] == ["SEAT2", "SEAT1"] and t["wins"]["SEAT2"] == 2  # the pair is the bench-backed one's
        decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "readings": readings,
                    "challenge": {}, "unseated": []}
        return decide.decision_text(decision), "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    text, md = texts([ruled] + ds[1:])
    assert ('- circuit 1 against "The alpha loop": "The alpha loop" first, by the bench rule in one asking of this pair '
            '(in the other the PI itself chose "The alpha loop", on bench): the PI chose circuit 1 (on '
            'data_for) and named no evidence against "The alpha loop" that the material carries. The PI\'s reason for '
            'circuit 1: circuit 1 is where these data point. What it said would make it choose "The alpha loop": '
            'Blockade abolishes the chemokine in tissue.') in text
    assert ("- **The alpha loop** before Myeloid loop: by the bench rule in one asking of this pair (in the other the PI "
            "itself chose The alpha loop, on the lab's bench results): the PI chose Myeloid loop (on these data, in its "
            "favour) and named no evidence against The alpha loop that the material carries. *The PI's reason for Myeloid "
            "loop:* circuit 1 is where these data point. *What it said would make it choose The alpha loop:* Blockade "
            "abolishes the chemokine in tissue.") in md
    # the reply shown is the PI's own and the other asking of the pair was the rule's: said beside it
    text, md = texts([ds[0], other] + ds[2:])
    assert ('- circuit 1 against "The alpha loop": "The alpha loop" first, on bench; in the other asking of this pair by '
            'the bench rule (the PI chose circuit 1 there). known at the bench. Would flip it: blockade fails') in text
    assert ("- **The alpha loop** before Myeloid loop: the lab's bench results; in the other asking of this pair by the "
            "bench rule (the PI chose Myeloid loop there). known at the bench. *Would flip it:* blockade fails") in md
    # both askings of the pair were the rule's
    text, md = texts([ruled, other] + ds[2:])
    assert 'first, by the bench rule in both askings of this pair: the PI chose circuit 1 (on data_for) and named' in text
    assert "by the bench rule in both askings of this pair: the PI chose Myeloid loop (on these data, in its favour)" in md
    # the PI's own choice of the winner in the other asking rested on argument alone: said so
    alone = {**ds[1], "basis": ["story"], "story_alone": True}
    text, md = texts([ruled, alone] + ds[2:])
    assert ('first, by the bench rule in one asking of this pair (in the other the PI itself chose "The alpha loop", on '
            'argument alone (no evidence basis was carried)): the PI chose circuit 1') in text
    assert ("by the bench rule in one asking of this pair (in the other the PI itself chose The alpha loop, on argument "
            "alone: it explains the phenotype more completely): the PI chose Myeloid loop") in md
    # a pair the PI decided itself reads as before
    text, md = texts(ds)
    assert '- circuit 1 against "The alpha loop": "The alpha loop" first, on bench. known at the bench. Would flip it: blockade fails' in text
    assert "bench rule" not in text and "bench rule" not in md


FOUND = "What was found in papers"
HEAD = (FOUND + " (the passages the clinician quoted from a paper in any of its write-ups, each with the mechanism it was "
        "quoted under and how the clinician read it for that mechanism, and the steps an advocate gave as a clinical "
        "response, each with the passage found; a passage is listed once, and \"also quoted as\" then names every other "
        "mechanism it was quoted under and how it was read there; whether a passage reports patients with this disease "
        "responding to a treatment is read from the passage):")
NO_PAPER = (FOUND + ": the clinician gave a reading for every mechanism seated and quoted no passage found in a paper, and "
            "no advocate gave a passage found in a paper as a clinical response.")
CANNOT = FOUND + ": this run cannot say whether a response to a treatment is reported: "
NOT_READ = CANNOT + "no reading of the clinician could be used."
GAP = "This list may be incomplete: "
SEATS = [{"key": "SEAT1"}, {"key": "SEAT2"}]
# one paper per result, one sentence each: what a role may quote and code can find (E3)
PAPERS = {"R3": "Receptor blockade failed in a controlled trial of forty patients.",
          "R4": "Nine of ten patients cleared on the kinase inhibitor in an open series.",
          "R5": "One patient achieved remission on the antibody after two other drugs.",
          "R7": "Twelve of fifteen patients responded to receptor blockade within eight weeks.",
          "R8": "Myeloid cells sustain the loop in culture for several days.",
          "R9": "Myeloid blockade cleared lesions in nine patients of one centre."}
MEMORY = "A sentence that no retrieved paper contains, written from memory"


def _unfound(names):
    return (f"what the clinician gave as known on {names} could not be found (a quoted passage was not found, or none "
            "was quoted)")


def _no_result(names):
    return f"a reading of the clinician for or against {names} cites no result of this run"


def _step_lost(names):
    return f"the passage of a step that the advocate of {names} gave as a clinical response was not found"


def _raw(key, reading="for", by="clinical", passage="Twelve of fifteen patients responded to receptor blockade",
         text="Patients given the receptor blocker improved; SEAT1 was not treated.", ids=("R7",), aspect="clinical"):
    """One reading as a reader writes it."""
    return {"key": key, "aspect": aspect, "reading": reading, "by": by, "passage": passage, "text": text, "ids": list(ids)}


def _nothing(key):
    return _raw(key, reading="silent", by="literature", passage="", text="Nothing found.", ids=[])


def _sources():
    return {**{k: _lit(k, v) for k, v in PAPERS.items()}, "R2": _data("R2")}


def _read(*draws, seats=SEATS, lab="", reader="clinician"):
    """A reader's write-ups as the run reads them: each checked against the sources (A4), the readings pooled for the
    PI, and what every write-up quoted kept for the answer's writer (Q9)."""
    results = _sources()
    checked = [decide.check_readings(list(d), reader, [c["key"] for c in seats], list(results), results, lab) for d in draws]
    return {"contenders": list(seats), "readings": decide.pool_readings(checked), "quoted": decide.quotes(checked)}


MYELOID = _raw("SEAT1", by="literature", passage="Myeloid blockade cleared lesions in nine patients",
               text="A myeloid drug worked in a series.", ids=["R9"])
KINASE = _raw("SEAT2", reading="silent", passage="Nine of ten patients cleared on the kinase inhibitor",
              text="The inhibitor works whichever mechanism holds.", ids=["R4"])
MYELOID_LINE = '- for SEAT1: A myeloid drug worked in a series. "Myeloid blockade cleared lesions in nine patients" (R9)'
KINASE_LINE = ('- silent on SEAT2: The inhibitor works whichever mechanism holds. "Nine of ten patients cleared on the '
               'kinase inhibitor" (R4)')
RECEPTOR_LINE = ('- for SEAT2: Patients given the receptor blocker improved; SEAT1 was not treated. "Twelve of fifteen '
                 'patients responded to receptor blockade" (R7)')


def test_the_writer_is_shown_what_was_found_in_papers_and_the_heading_claims_no_response():
    """Q9. A treatment that patients are reported to respond to can only come from a passage a role found in a paper,
    and the answer's writer was never shown one. Listed: every passage the clinician quoted and code found in a
    paper, marked with the mechanism and how the clinician read it for that mechanism (a reading against can rest on
    a reported response as well), and the steps an advocate gave as a clinical response. The heading claims no
    response: the writer reads that from the passage. Not listed: a passage of the bench note (a dish is not a
    patient), a step given as literature, another reader's passage. The lines stand before the pairs, so that a long
    decision cut for room (A7) keeps them."""
    decision = _ruled_top()
    seats = decision["contenders"]
    clin = _read([_raw("SEAT2"), MYELOID,
                  _raw("SEAT3", reading="against", by="literature", passage="One patient achieved remission on the antibody",
                       text="The drug that worked does not act on SEAT3.", ids=["R5"])], seats=seats)
    comp = _read([_raw("SEAT1", by="literature", passage="Myeloid cells sustain the loop in culture",
                       text="A paper shows the loop.", ids=["R8"], aspect="involved")], seats=seats, reader="comparator")
    assert [(r["reader"], r["counts"], r["by"]) for r in comp["readings"]] == [("comparator", True, "literature")]
    steps = [{"step": "effect: blocking the kinase of SEAT1 is clinically active", "known_by": "clinical",
              "passage": "Nine of ten patients cleared on the kinase inhibitor", "ids": ["R4"]},
             {"step": "the sender makes the signal", "known_by": "literature",
              "passage": "The sender makes the signal in culture", "ids": ["R6"]},
             {"step": "effect: the receptor is the target", "known_by": "clinical",
              "passage": "Twelve of fifteen patients responded to receptor blockade", "ids": ["R7"]}]
    briefs = {**decision["briefs"], "SEAT1": {**decision["briefs"]["SEAT1"], "steps": steps}}
    lines = decide.decision_text({**decision, "briefs": briefs, "quoted": clin["quoted"] + comp["quoted"],
                                  "readings": decision["readings"] + clin["readings"] + comp["readings"]}).split("\n")
    i = lines.index(HEAD)
    # the advocate's step that gave the same passage is not listed again: its mechanism is named on this line
    assert lines[i + 1] == ('- for "The alpha loop": Patients given the receptor blocker improved; circuit 1 was not treated. '
                            '"Twelve of fifteen patients responded to receptor blockade" (R7); also quoted as a step of '
                            'circuit 1 that its advocate gave as a clinical response')
    assert lines[i + 2] == ('- for circuit 1: A myeloid drug worked in a series. "Myeloid blockade cleared lesions in nine '
                            'patients" (R9)')
    assert lines[i + 3] == ('- against "A third mechanism": The drug that worked does not act on "A third mechanism". "One '
                            'patient achieved remission on the antibody" (R5)')
    assert lines[i + 4] == ('- a step of circuit 1 that its advocate gave as a clinical response: effect: blocking the kinase '
                            'of circuit 1 is clinically active "Nine of ten patients cleared on the kinase inhibitor" (R4)')
    assert not lines[i + 5].startswith(("- for ", "- against ", "- silent on ", "- a step of ", GAP)) and NO_PAPER not in lines
    assert not any(x.startswith(CANNOT) for x in lines)
    assert i < next(n for n, x in enumerate(lines) if x.startswith("- circuit 1 against "))
    text = "\n".join(lines)
    assert "Myeloid cells sustain the loop in culture" not in text  # another reader's passage
    assert "The sender makes the signal in culture" not in text  # a step given as literature: how a signal acts
    assert text.count("Twelve of fifteen patients responded to receptor blockade") == 1  # a passage is listed once
    assert "Reported in patients" not in text and "- reported " not in text  # nothing is headed as a response
    # not listed: a passage found in the bench note; a reading that quotes nothing
    bench = _raw("SEAT2", by="bench", passage="Blocking the receptor abolished the response", text="A dish.", ids=[])
    got = _read([MYELOID, bench], lab=LAB)
    assert [(q["key"], q["by"], bool(q["passage"])) for q in got["quoted"]] == [("SEAT1", "literature", True), ("SEAT2", "bench", True)]
    assert decide.reported_lines(got) == [HEAD, MYELOID_LINE]
    assert decide.reported_lines(_read([MYELOID, _nothing("SEAT2")])) == [HEAD, MYELOID_LINE]
    # a reading against is listed whatever its passage says: a drug that failed is the writer's to read as no response
    failed = _raw("SEAT2", reading="against", by="literature", passage="Receptor blockade failed in a controlled trial",
                  text="It failed.", ids=["R3"])
    assert decide.reported_lines(_read([failed], seats=SEATS[1:])) == [
        HEAD, '- against SEAT2: It failed. "Receptor blockade failed in a controlled trial" (R3)']


def test_a_passage_quoted_under_a_silent_reading_or_in_a_write_up_not_kept_reaches_the_writer():
    """Q9 (fourth cold review). A report that patients respond to a drug seldom tells two mechanisms apart, so the
    clinician reads it as silent on the mechanism; a silent reading kept no passage, and of several write-ups one
    reading per mechanism and direction is kept (A4). On a saved run of the study this rule was written for, all
    three write-ups quoted found passages on the drug under "silent" and the writer was told that nothing was found.
    Every passage the clinician quoted and code found in a paper is listed, from every write-up; the reading stays
    silent, and the PI is shown what it was shown before."""
    got = _read([_nothing("SEAT1"), KINASE])
    kept = next(r for r in got["readings"] if r["key"] == "SEAT2")
    assert (kept["reading"], kept["counts"], kept["passage"], kept["note"]) == ("silent", False, "", "")
    assert kept["aside"] == {"passage": "Nine of ten patients cleared on the kinase inhibitor", "by": "clinical", "why": "",
                             "ids": ["R4"]}
    assert got["quoted"] == [{"reader": "clinician", "key": "SEAT2", "reading": "silent", "by": "clinical", "why": "",
                              "passage": "Nine of ten patients cleared on the kinase inhibitor", "ids": ["R4"], "draw": 1,
                              "text": "The inhibitor works whichever mechanism holds.", "aspects": ["clinical"]}]
    seen = decide.mechanism_text({"key": "SEAT2", "title": "T loop"}, {}, got["readings"])  # the PI's view
    assert seen.split("\n")[-1] == ("- clinician, clinical: silent [does not count; by clinical] The inhibitor works "
                                    "whichever mechanism holds. (R4)")
    assert "Nine of ten" not in seen
    assert decide.reported_lines(got) == [HEAD, KINASE_LINE]
    # the first write-up quoted nothing and is the one kept; the second and third each quoted a passage
    got = _read([_nothing("SEAT1"), _nothing("SEAT2")], [_nothing("SEAT1"), KINASE], [_nothing("SEAT1"), _raw("SEAT2")])
    assert [(r["key"], r["reading"], r["draw"]) for r in got["readings"]] == [("SEAT1", "silent", 1), ("SEAT2", "for", 3)]
    assert decide.reported_lines(got) == [HEAD, RECEPTOR_LINE, KINASE_LINE]  # for or against before silent
    # two write-ups whose readings for the same mechanism count: one is kept for the PI, both passages are listed
    other = _raw("SEAT2", by="literature", passage="Myeloid blockade cleared lesions in nine patients",
                 text="Another drug worked too.", ids=["R9"])
    got = _read([_nothing("SEAT1"), _raw("SEAT2")], [_nothing("SEAT1"), other])
    assert [(r["key"], r["passage"]) for r in got["readings"] if r["counts"]] == [
        ("SEAT2", "Twelve of fifteen patients responded to receptor blockade")]
    assert decide.reported_lines(got) == [HEAD, RECEPTOR_LINE, ('- for SEAT2: Another drug worked too. "Myeloid blockade '
                                                                'cleared lesions in nine patients" (R9)')]
    # a passage is listed once: three write-ups that quote it give one line
    assert decide.reported_lines(_read(*[[_nothing("SEAT1"), KINASE]] * 3)) == [HEAD, KINASE_LINE]
    # the same sentence cut differently: the longer is listed, whichever came first and whatever the case
    longer = _raw("SEAT1", passage="Nine of ten patients cleared on the kinase inhibitor in an open series",
                  text="A series.", ids=["R4"])
    line = '- for SEAT1: A series. "Nine of ten patients cleared on the kinase inhibitor in an open series" (R4)'
    shorter = {**KINASE, "passage": "nine of ten patients cleared on the Kinase inhibitor"}
    # the line that is listed names the other mechanism the passage was quoted under (fifth cold review)
    assert decide.reported_lines(_read([longer, shorter])) == [HEAD, line + "; also quoted as silent on SEAT2"]
    assert decide.reported_lines(_read([{**longer, "reading": "silent"}, {**shorter, "reading": "for"}])) == [
        HEAD, line.replace("- for ", "- silent on ") + "; also quoted as for SEAT2: The inhibitor works whichever mechanism holds"]
    # an advocate's clinical step with a passage that a line of the clinician holds is not listed again, and is named
    step = {"step": "effect: the kinase is the target", "known_by": "clinical",
            "passage": "patients cleared on the kinase inhibitor in an open series", "ids": ["R4"]}
    assert decide.reported_lines({**_read([longer, _nothing("SEAT2")]),
                                  "briefs": {"SEAT2": {"key": "SEAT2", "steps": [step]}}}) == [
        HEAD, line + "; also quoted as a step of SEAT2 that its advocate gave as a clinical response"]


def test_a_passage_listed_once_names_every_mechanism_it_was_quoted_under():
    """Q9 (fifth cold review). One line for a passage dropped, with the lines it left out, the other mechanisms the
    passage was quoted under and how it was read there: a response read as against one mechanism was shown as a
    reading for another alone. The line that is listed names them, with the clinician's sentence where the reading
    was for or against. The same mechanism and reading from several write-ups is said once."""
    quote = "Nine of ten patients cleared on the kinase inhibitor"
    hits = _raw("SEAT1", passage=quote, text="The drug hits SEAT1.", ids=["R4"])
    spares = _raw("SEAT2", reading="against", passage=quote, text="The drug does not act on SEAT2.", ids=["R4"])
    line = f'- for SEAT1: The drug hits SEAT1. "{quote}" (R4)'
    also = "; also quoted as against SEAT2: The drug does not act on SEAT2"
    assert decide.reported_lines(_read([hits, spares])) == [HEAD, line + also]
    third = _raw("SEAT3", reading="silent", passage=quote, text="It says nothing on SEAT3.", ids=["R4"])
    assert decide.reported_lines(_read([hits, spares, third], seats=SEATS + [{"key": "SEAT3"}])) == [
        HEAD, line + also + "; as silent on SEAT3"]
    # the same mechanism read the same way in two write-ups: one line, nothing added
    assert decide.reported_lines(_read([hits, _nothing("SEAT2")], [{**hits, "text": "Again."}, _nothing("SEAT2")])) == [HEAD, line]
    # the same mechanism read another way in another write-up is another reading of the passage
    assert decide.reported_lines(_read([hits, _nothing("SEAT2")], [{**hits, "reading": "silent"}, _nothing("SEAT2")])) == [
        HEAD, line + "; also quoted as silent on SEAT1"]
    # in the decision's text the mechanisms are named, in the sentence as well
    decision = _ruled_top()
    got = _read([hits, spares], seats=decision["contenders"])
    text = decide.decision_text({**decision, "readings": decision["readings"] + got["readings"], "quoted": got["quoted"]})
    assert (f'- for circuit 1: The drug hits circuit 1. "{quote}" (R4); also quoted as against "The alpha loop": The drug '
            'does not act on "The alpha loop"') in text.split("\n")


def test_a_passage_beside_a_reading_that_does_not_rest_on_it_is_looked_up():
    """A4, Q9 (fifth cold review). Only a passage under a reading of "silent" that named a ground of the kind
    "known", written as one text, was looked up. A passage beside a silent reading on these data or with no ground
    named, written as a list, or beside a reading for on these data, was not: the writer was told that the clinician
    quoted no passage found in a paper. Each is looked up and kept beside the reading; the reading is as before."""
    quote = "Nine of ten patients cleared on the kinase inhibitor"
    one = _nothing("SEAT1")
    base = _raw("SEAT2", reading="silent", passage=quote, text="Works whichever holds.", ids=["R4"])
    line = f'- silent on SEAT2: Works whichever holds. "{quote}" (R4)'

    def kept(got):
        return next(r for r in got["readings"] if r["key"] == "SEAT2")
    for row, ground in (({**base, "by": "data"}, "literature"), ({k: v for k, v in base.items() if k != "by"}, "literature"),
                        ({**base, "passage": [quote]}, "clinical")):
        got = _read([one, row])
        assert decide.reported_lines(got) == [HEAD, line], row
        assert (kept(got)["reading"], kept(got)["counts"], kept(got)["passage"], kept(got)["note"]) == ("silent", False, "", "")
        assert kept(got)["aside"] == {"passage": quote, "by": ground, "why": "", "ids": ["R4"]}
    # a reading for on these data that cites a result of this run and, beside it, quotes a paper: the reading counts
    # on the data as before, and the passage is listed with what the clinician cited
    got = _read([one, _raw("SEAT2", by="data", passage=quote, text="Raised in the lesion; a drug works.", ids=["R2", "R4"])])
    assert (kept(got)["reading"], kept(got)["by"], kept(got)["counts"], kept(got)["ids"], kept(got)["passage"]) == (
        "for", "data", True, ["R2"], "")
    assert decide.reported_lines(got) == [HEAD, f'- for SEAT2: Raised in the lesion; a drug works. "{quote}" (R2, R4)']
    # one that cites no result: the passage is listed, and the reading that cites nothing is still a gap
    got = _read([one, _raw("SEAT2", by="data", passage=quote, text="A paper says patients responded.", ids=[])])
    assert kept(got)["counts"] is False
    assert decide.reported_lines(got) == [HEAD, f'- for SEAT2: A paper says patients responded. "{quote}"',
                                          GAP + _no_result("SEAT2") + "."]
    # a passage beside a silent reading on these data that no paper holds: the run cannot say
    got = _read([one, {**base, "by": "data", "passage": MEMORY}])
    assert kept(got)["aside"]["passage"] == "" and kept(got)["aside"]["why"].startswith("no passage found: ")
    assert decide.reported_lines(got) == [CANNOT + _unfound("SEAT2") + "."]
    # nothing quoted beside a reading on these data: nothing kept beside it, as before
    got = _read([one, _raw("SEAT2", reading="against", by="data", passage="", text="Not raised.", ids=["R2"])])
    assert "aside" not in kept(got) and got["quoted"] == []


def test_the_comparator_readers_prompt_fixes_no_number_of_groups():
    """A4, and AGENTS.md: nothing study-specific in a prompt (whole-branch review, 4 Dec). The prompt said "across the
    three groups"; a study of a disease and normal tissue alone has two."""
    from mechanist import agents
    ask = agents.READER_ASKS["comparator"]
    assert "three groups" not in ask and "across the groups this study has" in ask


def test_what_a_write_up_cited_with_a_listed_passage_is_cited_by_the_decision():
    """A7, Q9 (fifth cold review). The reading kept for the PI is the first write-up's and cites nothing; the passage
    the writer is shown comes from the second, with the result it cited. That result is one the decision's roles
    cite, so the answer may give the passage's figures (the stage test runs the number check itself)."""
    got = _read([_nothing("SEAT1"), _nothing("SEAT2")], [_nothing("SEAT1"), KINASE])
    assert [r["ids"] for r in got["readings"]] == [[], []]
    assert decide.reported_lines(got) == [HEAD, KINASE_LINE]
    assert decide.cited_ids(got) == {"R4"}


def test_a_response_that_stands_only_in_an_advocates_brief_reaches_the_writer():
    """Q9. A passage on patients responding can stand in an advocate's brief only (the clinician quoted nothing):
    the step that carries it as a clinical response is listed, and "none quoted" is not said. Read as the run reads
    a brief (`check_brief`). A step given as a clinical response whose passage was not found is a gap: the advocate
    said that a response is reported, and the run could not find it (fourth cold review)."""
    results = _sources()
    read = _read([_nothing("SEAT1"), _nothing("SEAT2")])

    def brief(*steps):
        return {"SEAT2": decide.check_brief({"version": "v", "steps": list(steps)}, "SEAT2", list(results), results, "")}
    step = {"step": "effect: the kinase is the target", "known_by": "clinical",
            "passage": "Nine of ten patients cleared on the kinase inhibitor", "ids": ["R4"]}
    got = decide.reported_lines({**read, "briefs": brief(step)})
    assert got == [HEAD, ('- a step of SEAT2 that its advocate gave as a clinical response: effect: the kinase is the target '
                          '"Nine of ten patients cleared on the kinase inhibitor" (R4)')]
    # no such step, or one given as literature (how a signal acts), or one found in the bench note: none quoted
    for steps in ([], [{**step, "known_by": "literature"}]):
        assert decide.reported_lines({**read, "briefs": brief(*steps)}) == [NO_PAPER]
    dish = {"SEAT2": decide.check_brief({"steps": [{**step, "passage": "Blocking the receptor abolished the response", "ids": []}]},
                                        "SEAT2", list(results), results, LAB)}
    assert dish["SEAT2"]["steps"][0]["known_by"] == "bench" and decide.reported_lines({**read, "briefs": dish}) == [NO_PAPER]
    # "found in a paper as a clinical response" is true of the dish too: its passage was found, in the note
    assert decide.reported_lines(read) == [NO_PAPER]  # a decision without briefs
    # given as a clinical response and not found: the run cannot say; beside listed lines it is one more line
    lost = brief({**step, "passage": MEMORY})
    assert [(s["known_by"], s["passage"]) for s in lost["SEAT2"]["steps"]] == [("argued", "")]
    assert decide.reported_lines({**read, "briefs": lost}) == [CANNOT + _step_lost("SEAT2") + "."]
    assert decide.reported_lines({**_read([MYELOID, _nothing("SEAT2")]), "briefs": lost}) == [
        HEAD, MYELOID_LINE, GAP + _step_lost("SEAT2") + "."]
    # a step given as literature or bench whose passage was not found claimed no response: no gap
    for known in ("literature", "bench"):
        assert decide.reported_lines({**read, "briefs": brief({**step, "known_by": known, "passage": MEMORY})}) == [NO_PAPER]


def test_none_quoted_cannot_say_and_not_known_are_different_lines_for_the_writer():
    """Q9. "None quoted" is said only when the decision names its seated mechanisms, the clinician read each, and
    nothing it gave as known, in any write-up, is missing. With a gap (no seated mechanism named, no usable reading,
    a mechanism not read, something given as known that could not be found, a reading for or against that cites
    nothing) the run cannot say, and the line says which; beside listed lines the gap is said as well. A decision
    saved without its readings or without what its readers quoted, or no decision, says nothing."""
    decision = _ruled_top()  # three mechanisms sit; its readings are the comparator's: the clinician gave none
    seats = decision["contenders"]
    one, three = _nothing("SEAT1"), _nothing("SEAT3")

    def lines(*draws, lab=""):
        got = _read(*draws, seats=seats, lab=lab)
        return decide.decision_text({**decision, "readings": decision["readings"] + got["readings"],
                                     "quoted": got["quoted"]}).split("\n")
    got = lines()
    assert NOT_READ in got and NO_PAPER not in got and HEAD not in got
    # every seated mechanism read and nothing quoted from a paper: none quoted
    got = lines([one, _nothing("SEAT2"), three])
    assert NO_PAPER in got and HEAD not in got and not any(x.startswith(CANNOT) for x in got)
    # a passage found in the bench note is no paper, and was found: still none quoted from a paper
    bench = _raw("SEAT2", by="bench", passage="Blocking the receptor abolished the response", text="A dish.", ids=[])
    got = lines([one, bench, three], lab=LAB)
    assert NO_PAPER in got and not any(x.startswith(CANNOT) for x in got)
    # so is a reading against from these data that lacks its control: it rests on results of this run, on no paper
    data = _raw("SEAT2", reading="against", by="data", passage="", text="Not raised in the lesion.", ids=["R2"])
    got = lines([one, data, three])
    assert NO_PAPER in got and not any(x.startswith(CANNOT) for x in got)
    # one mechanism of three read: for the other two the clinician said nothing
    got = lines([one])
    assert CANNOT + 'the clinician gave no reading for "The alpha loop", "A third mechanism".' in got and NO_PAPER not in got
    # all three read, and something the clinician gave as known could not be found: a quote that is in no paper, a
    # quote given as bench, a reading for as known that quotes nothing, and a quote under a silent reading
    for lost in (_raw("SEAT2", passage=MEMORY, text="Patients responded."),
                 _raw("SEAT2", by="bench", passage=MEMORY, text="Patients responded.", ids=[]),
                 _raw("SEAT2", by="literature", passage="", text="Patients responded."),
                 _raw("SEAT2", reading="silent", by="literature", passage=MEMORY, text="A drug is said to work.")):
        got = lines([one, lost, three])
        assert CANNOT + _unfound('"The alpha loop"') + "." in got, (lost["by"], lost["reading"])
        assert NO_PAPER not in got and HEAD not in got
    # a reading for that cites nothing: a paper given as data, a "result" that is none of this run
    cites = _raw("SEAT2", by="data", passage="", text="A paper says patients responded.", ids=[])
    got = lines([one, cites, three])
    assert CANNOT + _no_result('"The alpha loop"') + "." in got and NO_PAPER not in got
    # several gaps at once, each said
    got = lines([_raw("SEAT2", passage=MEMORY, text="Patients responded.")], [cites])
    assert (CANNOT + 'the clinician gave no reading for circuit 1, "A third mechanism"; ' + _unfound('"The alpha loop"')
            + "; " + _no_result('"The alpha loop"') + ".") in got
    # beside listed lines a gap is said, so that "none of the listed reports a response" is not read as "none quoted"
    got = lines([_raw("SEAT2")])
    i = got.index(HEAD)
    assert got[i + 2] == GAP + 'the clinician gave no reading for circuit 1, "A third mechanism".'
    got = lines([one, _raw("SEAT2"), three])
    assert not any(x.startswith(GAP) for x in got)
    # a decision that names no seated mechanism cannot say that every one of them was read
    assert decide.reported_lines({"readings": [{"reader": "clinician", "key": "SEAT1"}], "quoted": []}) == [
        CANNOT + "the decision names no seated mechanism."]
    for none in ([], None):
        assert decide.reported_lines({"readings": none, "quoted": none}) == [
            CANNOT + "the decision names no seated mechanism; no reading of the clinician could be used."]
    assert decide.reported_lines({"contenders": SEATS, "readings": [], "quoted": []}) == [NOT_READ]
    # saved without its readings, or without what its readers quoted: it cannot know, and says nothing
    full = {**decision, **_read([one, _raw("SEAT2"), three], seats=seats)}
    assert FOUND in decide.decision_text(full)
    for key in ("readings", "quoted"):
        old = {k: v for k, v in full.items() if k != key}
        assert FOUND not in decide.decision_text(old) and decide.reported_lines(old) == [], key
    assert decide.reported_lines({}) == [] and decide.reported_lines(None) == []


def test_a_gap_is_read_from_every_write_up_not_from_the_readings_kept():
    """Q9, A4 (third and fourth cold reviews). Of several write-ups one reading per mechanism, aspect and direction
    is kept for the PI; the line for the writer is read from what every write-up quoted. A quote that was not found
    is a gap also after a silent write-up, and beside a write-up whose reading counts."""
    lost = _raw("SEAT1", passage=MEMORY, text="Patients responded.")
    seats = SEATS[:1]
    one = _nothing("SEAT1")
    assert decide.reported_lines(_read([lost], [one], seats=seats)) == [CANNOT + _unfound("SEAT1") + "."]
    got = _read([one], [lost], seats=seats)
    assert [(r["reading"], r["draw"]) for r in got["readings"]] == [("silent", 1)]  # the reading kept is the silent one
    assert decide.reported_lines(got) == [CANNOT + _unfound("SEAT1") + "."]
    data = _raw("SEAT1", by="data", passage="", text="Raised in the lesion.", ids=["R2"])
    got = _read([lost], [data], seats=seats)
    assert [(r["by"], r["counts"]) for r in got["readings"]] == [("data", True)]  # the reading kept is the one that counts
    assert decide.reported_lines(got) == [CANNOT + _unfound("SEAT1") + "."]
    found = {**MYELOID, "text": "A series."}
    line = '- for SEAT1: A series. "Myeloid blockade cleared lesions in nine patients" (R9)'
    assert decide.reported_lines(_read([one], [lost], [found], seats=seats)) == [HEAD, line, GAP + _unfound("SEAT1") + "."]
    assert decide.reported_lines(_read([one], [found], [found], seats=seats)) == [HEAD, line]
    # what was quoted is kept per write-up, found or not, and said once
    assert [(q["reading"], q["by"], q["passage"], q["why"], q["draw"]) for q in _read([lost], [lost], [found], seats=seats)["quoted"]] == [
        ("for", "clinical", "", "no passage found: the quoted passage is not in a paper its thread retrieved", 1),
        ("for", "literature", "Myeloid blockade cleared lesions in nine patients", "", 3)]
    assert decide.quotes([]) == [] and decide.quotes(None) == [] and decide.quotes([[], None]) == []


def test_the_roles_and_the_writer_are_told_the_bench_rule_and_the_first_treatment():
    """E11, Q9. The PI is told the rule, so that a choice against the bench-backed mechanism names the evidence
    against it; the challenger that its result counts only with its control, whichever way it went; the writer how
    to write an asking the rule decided and where a reported treatment is taken from."""
    from mechanist import agents
    pi = " ".join(agents.PAIR_SYSTEM.split())
    assert "choose the other only on evidence AGAINST the bench-backed one" in pi and "not its advocate" in pi
    ask = " ".join(agents.CHALLENGER_ASK.split())
    assert "(only with the positive control)" not in ask and "whichever way it went" in ask
    assert "whichever way it went" in " ".join(agents.CHALLENGE_SYSTEM.split())
    assert '"against_leader" needs its "control"' not in agents.CHALLENGE_SYSTEM
    answer, revise = " ".join(agents.ANSWER_SYSTEM.split()), " ".join(agents.ANSWER_REVISE_SYSTEM.split())
    assert "is the first treatment candidate" in answer and '"What was found in papers"' in answer
    assert "never a recommendation for a patient" in answer
    assert "does not move a reported treatment below an unreported one" in revise
    assert '"What was found in papers"' in revise
    block = " ".join(agents.DECISION_BLOCK.split())
    assert "by the bench rule" in block and '"What was found in papers"' in block
    assert "What the clinician found in papers" not in answer + revise + block
    # Q9: "no report" is said only where the decision's own line says the clinician quoted none: the system prompt,
    # which is also read when there is no decision, never orders it. What is said is what the roles quoted: whether
    # the clinician searched is not checked (fourth cold review)
    assert "no report" not in answer and "say nothing about whether a response is reported" in answer
    assert "found no report" not in block
    assert "say that this run's roles quoted no report of patients responding to a treatment" in block
    assert "Where that heading says that the clinician quoted no passage found in a paper" in block
    assert "unless a found passage elsewhere in this material reports one" in block
    # the steps an advocate gave as a clinical response are listed too, and a gap beside listed lines is said
    assert "and the steps of a mechanism that its advocate gave as a clinical response" in block
    assert "Where a line says that the list may be incomplete, say that as well, with its reason" in block
    assert "Where it says that this run cannot say, say that this run cannot say whether one is reported" in block
    # the lines are readings for or against a mechanism; a failed treatment is no response; listed and none is said
    assert "the passages the clinician quoted from a paper" in block
    assert "how the clinician read the passage for that mechanism (for it, against it, or silent on it)" in block
    # a passage is listed once, and its line names the other mechanisms it was quoted under (fifth cold review)
    assert ('A passage is listed once: "also quoted as" on its line names every other mechanism it was quoted under and '
            "how it was read there.") in block
    assert "the clinician's readings for or against a mechanism" not in block
    assert "none of them reports such a response, say that none does" in block
    assert "Where several treatments are reported this way, each comes ahead of one that only these data suggest" in block
    # the heading claims no response, and the writer is told what a response is not
    for said in (answer, block):
        assert ("used, proposed or might work reports no response, and neither does one reporting that a treatment "
                "failed") in said
    assert "Reported in patients" not in answer + revise + block and "only place in this material" not in block
    # the decided order and the first treatment candidate are two things
    assert "the order of the mechanisms and the first treatment candidate are separate" in block
    # E11: what the PI did in an asking the rule decided is said as the rule reads it (also a choice on no basis)
    assert "on what speaks for that mechanism" not in block
    assert "without naming evidence that the material carries against the one the researcher's bench result supports" in block
    # the rival of the first is a word for the pair at the top; a pair lower down is written as its line says
    assert "Do not write such an asking as the PI choosing the mechanism it went to" in block
    assert "For the pair at the top, give the counts" in block and "For a pair lower down" in block
    assert "as the PI naming the first" not in block
    for said in (pi, ask, answer, revise, block):
        assert "E11" not in said and "Q9" not in said  # a rule's id is no word for a model or a reader


def test_the_log_counts_what_the_bench_rule_decided_among_the_askings_that_stand():
    """E11. One line per pair of mechanisms, for the run's log: how many askings the rule decided, for whom, against
    which choice. It counts what the decision counts: a reply that a later asking of the same seats replaced is no
    asking any more, and a confirming reply that repeats an earlier one word for word never was one (A7)."""
    readings = BENCH2 + DATA1
    raw = {"winner": 1, "basis": ["data_for"], "why": "w", "flip": "f"}
    ruled = decide.check_pair(raw, "SEAT1", "SEAT2", NONE, readings)
    line = ("The bench rule decided 1 asking of SEAT2 against SEAT1: the PI chose SEAT1 there and named no evidence against "
            "SEAT2 that the material carries, and the bench result supports SEAT2 and not SEAT1, so that asking went to SEAT2.")
    assert decide.ruled_objections([ruled]) == [line]
    own = _d("SEAT1", "SEAT2", "SEAT2", why="Bench again.")  # the same seats asked again: the PI chose SEAT2 itself
    assert decide.ruled_objections([ruled, own]) == []
    other = decide.check_pair({**raw, "winner": 2, "why": "w2"}, "SEAT2", "SEAT1", NONE, readings)
    fresh = decide.check_pair({**raw, "why": "again"}, "SEAT1", "SEAT2", NONE, readings)
    repeat = decide.check_pair(raw, "SEAT1", "SEAT2", NONE, readings)
    assert [d.get("rule") for d in (other, fresh, repeat)] == ["E11"] * 3
    said = decide.ruled_objections([ruled, other], [fresh, repeat], ["SEAT2", "SEAT1"])
    assert len(said) == 1 and said[0].startswith("The bench rule decided 3 askings of SEAT2 against SEAT1: ")
    assert said[0].endswith("so those askings went to SEAT2.")
    assert decide.first_place(["SEAT2", "SEAT1"], [ruled, other], [fresh, repeat])["ruled"] == 3  # the same count
    assert decide.ruled_objections([], None, None) == [] and decide.ruled_objections(None) == []



PAPER2 = BENCH2 + DATA1 + [{"reader": "comparator", "key": "SEAT2", "aspect": "involved", "reading": "against",
                            "by": "literature", "counts": True, "text": "A paper found no effect of blockade.",
                            "passage": "Blockade had no effect on lesions", "ids": ["R8"]}]


def _pi(a, b, winner, basis, why="w", ch=None, readings=PAPER2):
    return decide.check_pair({"winner": winner, "basis": basis, "why": why, "flip": "f"}, a, b, NONE, readings, ch)


def test_a_reply_the_bench_rule_decided_takes_no_standing_replys_place_on_nothing():
    """E11 (d). When a pair is asked again (A5), a reply the rule decided does not take the place of the reply that
    stands for that asking when the PI's choice in it kept no basis (before the rule such a reply decided nothing
    and replaced nothing), or when the standing reply is that same choice of the PI, standing on evidence against
    the bench-backed mechanism. In every other case it takes the place as any reply that decides does."""
    k = ("SEAT1", "SEAT2")
    own = _pi(*k, 2, ["bench"], "The bench result.")  # the PI chose the bench-backed mechanism itself
    stood = _pi(*k, 1, ["literature"], "A paper argues against mechanism 2.")  # stands: evidence against SEAT2
    assert _went(own) == ("SEAT2", ["bench"], True, False, None, None)
    assert _went(stood) == ("SEAT1", ["literature"], True, False, None, None)
    nothing = _pi(*k, 1, ["clinical"], "Mechanism 1, on reflection.")  # no basis held: the rule's
    assert _went(nothing) == ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": [], "story_alone": False})
    # a basis that held, for SEAT1, and only through the challenger's test: no reading from these data speaks for SEAT1
    bare = [r for r in PAPER2 if r not in DATA1]
    aimed = {"leader": "SEAT2", "rival": "SEAT1", "result": "for_rival", "counts": True}
    assert _went(_pi(*k, 1, ["data_for"], "No test.", None, bare))[5] == {"winner": "SEAT1", "basis": [], "story_alone": False}
    forit = _pi(*k, 1, ["data_for"], "The challenger's test favours mechanism 1.", aimed, bare)
    assert _went(forit) == ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": ["data_for"], "story_alone": False})
    # on nothing: the reply that stands stays, whichever it was
    assert decide.latest_replies([own, nothing])[k] is own
    assert decide.latest_replies([stood, nothing])[k] is stood
    # the same choice again, now on what speaks for it: the choice that stood on evidence against stays
    assert decide.latest_replies([stood, forit])[k] is stood
    # otherwise the rule's reply takes the place: the PI changed its choice, on a basis that held
    assert decide.latest_replies([own, forit])[k] is forit
    # ... or the standing reply decided nothing (a choice of the bench-backed one on no basis), or there was none
    idle = _pi(*k, 2, ["clinical"], "No basis.")
    assert idle["counts"] is False and decide.latest_replies([idle, nothing])[k] is nothing
    assert decide.latest_replies([nothing])[k] is nothing
    # ... or the standing reply was the rule's too and the new one kept a basis
    again = _pi(*k, 1, ["data_for", "story"], "Again.", aimed, bare)
    assert decide.latest_replies([forit, again])[k] is again and decide.latest_replies([forit, nothing])[k] is forit
    # so a pair that stood for SEAT1 on a paper against SEAT2 is not turned over by the challenger's test in SEAT1's
    # favour, and the log counts no asking of the rule's where its reply does not stand
    other = _pi("SEAT2", "SEAT1", 2, ["literature"])
    for late in (nothing, forit):
        assert decide.tally(["SEAT1", "SEAT2"], [stood, other, late])["pairs"] == [{"a": "SEAT1", "b": "SEAT2", "result": "SEAT1"}]
    assert decide.ruled_objections([own, nothing]) == [] and decide.ruled_objections([stood, forit]) == []
    assert len(decide.ruled_objections([own, forit])) == 1


def _texts(ds, readings=PAPER2):
    seated, rest = _two()
    ds = ds + rest[2:]
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "readings": readings, "challenge": {},
                "unseated": []}
    return t["pairs"][0]["result"], decide.decision_text(decision), "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))


def test_a_split_or_undecided_pair_says_when_the_bench_rule_decided_one_of_its_askings():
    """E11, A6. In a split pair with an asking of the rule's the PI chose the same mechanism twice: "the two askings
    named different winners" would be untrue. The pair's line says what the PI chose in each asking and where the
    rule's asking went; so does a pair left undecided."""
    stood = _pi("SEAT1", "SEAT2", 1, ["literature"], "A paper argues against mechanism 2.")
    ruled = _pi("SEAT2", "SEAT1", 2, ["data_for"], "These data favour mechanism 2.")
    assert ruled["rule"] == "E11" and ruled["winner"] == "SEAT2" and not stood.get("rule")
    result, text, md = _texts([stood, ruled])
    assert result == "split"
    assert ('- circuit 1 against "The alpha loop": split. One asking stands as the PI chose it: circuit 1, on literature. '
            'The other went to "The alpha loop" by the bench rule: in that asking the PI chose circuit 1 (on data_for) and '
            'named no evidence against "The alpha loop" that the material carries.') in text.split("\n")
    assert ("- Myeloid loop and The alpha loop: one asking stands as the PI chose it: Myeloid loop, on a published finding. "
            "The other went to The alpha loop by the bench rule: in that asking the PI chose Myeloid loop (on these data, "
            "in its favour) and named no evidence against The alpha loop that the material carries. No order from this "
            "pair.") in md.split("\n")
    assert "named different winners" not in md and "**The bench rule.**" in md
    # undecided: the PI chose the bench-backed mechanism on no basis in one asking (that decides nothing, A6), and
    # the other asking went to it by the rule
    idle = _pi("SEAT1", "SEAT2", 2, ["clinical"])
    assert idle["counts"] is False and idle["winner"] == "SEAT2"
    result, text, md = _texts([idle, ruled])
    assert result == "undecided"
    assert ('- circuit 1 against "The alpha loop": undecided. One asking decided nothing: no choice on a basis that '
            'counts. The other went to "The alpha loop" by the bench rule: in that asking the PI chose circuit 1 (on '
            'data_for) and named no evidence against "The alpha loop" that the material carries.') in text.split("\n")
    assert ("- Myeloid loop and The alpha loop: one asking decided nothing: no choice on a basis that counts. The other "
            "went to The alpha loop by the bench rule: in that asking the PI chose Myeloid loop (on these data, in its "
            "favour) and named no evidence against The alpha loop that the material carries. No order from this "
            "pair.") in md.split("\n")
    # a pair the PI split itself reads as before, and the report has no paragraph on a rule that decided nothing
    own = _pi("SEAT2", "SEAT1", 1, ["bench"])
    result, text, md = _texts([stood, own])
    assert result == "split" and '- circuit 1 against "The alpha loop": split' in text.split("\n")
    assert "- Myeloid loop and The alpha loop: the two askings named different winners; no order from this pair." in md
    assert "bench rule" not in text and "bench rule" not in md


def test_a_split_top_pair_that_was_asked_again_speaks_of_its_first_two_askings():
    """E11 (fifth cold review). The top pair left split, with an asking of the rule's, was said asking by asking as
    if it had two ("One asking ... The other ...") beside a first place that counts four. Its line speaks of "the
    first two askings of this pair" once first place counted a further asking, and only then: confirming replies
    that repeat the standing ones word for word are no asking (A7), and the pair's two are then the only ones."""
    decision = _ruled_top()
    paper = decision["readings"] + [{"reader": "comparator", "key": "SEAT2", "aspect": "involved", "reading": "against",
                                     "by": "literature", "counts": True}]
    ruled = decide.check_pair({"winner": 1, "basis": ["data_for"], "why": "These data favour mechanism 1.", "flip": "f"},
                              "SEAT1", "SEAT2", NONE, decision["readings"])
    own = decide.check_pair({"winner": 2, "basis": ["literature"], "why": "A paper is against mechanism 1.", "flip": "f"},
                            "SEAT2", "SEAT1", NONE, paper)
    assert (ruled["winner"], ruled.get("rule"), own["winner"], own.get("rule"), own["counts"]) == (
        "SEAT2", "E11", "SEAT1", None, True)
    ds = [ruled, own] + decision["decisions"][2:]

    def said(confirm):
        t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
        d = {**decision, "decisions": ds, **t, "confirm": confirm, "first": decide.first_place(t["order"], ds, confirm)}
        return (d["first"]["askings"], decide.decision_text(d).split("\n"),
                "\n".join(report.decision_section({"ruled_out": {"decision": d}})).split("\n"))
    went = ('went to "The alpha loop" by the bench rule: in that asking the PI chose circuit 1 (on data_for) and named no '
            'evidence against "The alpha loop" that the material carries.')
    went_md = ("went to The alpha loop by the bench rule: in that asking the PI chose Myeloid loop (on these data, in its "
               "favour) and named no evidence against The alpha loop that the material carries.")
    askings, text, md = said(decision["confirm"])  # asked again twice, each a fresh asking: first place counts 4
    assert askings == 4
    assert (f'- circuit 1 against "The alpha loop": split. One of the first two askings of this pair {went} The other of '
            "the two stands as the PI chose it: circuit 1, on literature.") in text
    assert (f"- Myeloid loop and The alpha loop: one of the first two askings of this pair {went_md} The other of the two "
            "stands as the PI chose it: Myeloid loop, on a published finding. No order from this pair.") in md
    # not asked again, or asked again and answered word for word as before: the pair has two askings and says so
    for confirm in ([], [dict(ruled), dict(own)]):
        askings, text, md = said(confirm)
        assert askings == 2
        assert (f'- circuit 1 against "The alpha loop": split. One asking {went} The other stands as the PI chose it: '
                "circuit 1, on literature.") in text
        assert (f"- Myeloid loop and The alpha loop: one asking {went_md} The other stands as the PI chose it: Myeloid "
                "loop, on a published finding. No order from this pair.") in md


def test_the_reports_paragraph_on_the_bench_rule_is_shown_only_where_a_reply_of_the_rule_stands():
    """E11. A reply that a later asking of the same seats replaced decided nothing: the report does not head its
    table with a rule that decided no asking. A reply that stands, or an asking of first place, does show it."""
    banner = "**The bench rule.**"
    ruled = _pi("SEAT1", "SEAT2", 1, ["data_for"], readings=BENCH2 + DATA1)
    kept = _pi("SEAT2", "SEAT1", 1, ["bench"], readings=BENCH2 + DATA1)
    own = _pi("SEAT1", "SEAT2", 2, ["bench"], "Asked again: the bench result.", readings=BENCH2 + DATA1)
    assert ruled["rule"] == "E11" and not own.get("rule") and own["counts"]
    md = _texts([ruled, kept], BENCH2 + DATA1)[2]
    assert banner in md and "such an asking goes to the first, and the PI's own choice is shown with it." in md
    assert "choice and reason" not in md  # the reason is shown where the rule decided the pair, not with every asking
    result, text, md = _texts([ruled, kept, own], BENCH2 + DATA1)
    assert result == "SEAT2" and banner not in md and "bench rule" not in md and "bench rule" not in text
    assert banner in "\n".join(report.decision_section({"ruled_out": {"decision": _ruled_top()}}))  # an asking of first place


def test_a_reply_of_the_rule_with_no_reason_of_the_pi_says_so_and_bases_of_several_askings_hide_none():
    """E11. Where no reason of the PI is left (it gave none, or the checks on its sentences kept none: the two cannot
    be told apart afterwards), the pair's line says that instead of ending on a colon or saying "not given" of a
    reason that was given. Of several askings the rule decided, the bases are given between them, and the askings in
    which none held are counted."""
    ruled = _pi("SEAT1", "SEAT2", 1, ["data_for"], "", readings=BENCH2 + DATA1)
    kept = _pi("SEAT2", "SEAT1", 1, ["bench"], readings=BENCH2 + DATA1)
    _result, text, md = _texts([ruled, kept], BENCH2 + DATA1)
    none = "none is left (it gave none, or the checks kept none of its sentences)."
    assert f"The PI's reason for circuit 1: {none} What it said would make it choose" in text
    assert f"*The PI's reason for Myeloid loop:* {none} *What it said would make it choose The alpha loop:* f" in md
    # the PI gave both, and the number check (E10) kept no sentence of either: said as missing, never "-" or "not given"
    cut = decide.check_pair({"winner": 1, "basis": ["data_for"], "why": "It is 12.4 fold higher in 87% of donors.",
                             "flip": "A fall of 55 fold on blockade."}, "SEAT1", "SEAT2", NONE, BENCH2 + DATA1,
                            src="nothing with a number")
    assert (cut["rule"], cut["why"], cut["flip"]) == ("E11", "", "")
    _result, text, md = _texts([cut, kept], BENCH2 + DATA1)
    assert f'The PI\'s reason for circuit 1: {none} What it said would make it choose "The alpha loop": {none}' in text
    assert f"*The PI's reason for Myeloid loop:* {none} *What it said would make it choose The alpha loop:* {none}" in md
    assert "not given" not in md and 'choose "The alpha loop": -' not in text
    bare = _pi("SEAT1", "SEAT2", 1, ["clinical"], readings=BENCH2 + DATA1)
    assert decide.ruled_choice([ruled, bare], str) == (
        "the PI chose SEAT1 (between them on data_for; in 1 of them on no basis the material carries) and named no "
        "evidence against SEAT2 that the material carries")
    assert decide.ruled_choice([ruled], str) == ("the PI chose SEAT1 (on data_for) and named no evidence against SEAT2 that "
                                                 "the material carries")
    assert decide.ruled_choice([bare, bare], str) == ("the PI chose SEAT1 (on no basis the material carries) and named no "
                                                      "evidence against SEAT2 that the material carries")



NOTE = "Blocking the receptor abolished the response"  # a sentence of LAB
SCOPE = {"system": "cultured stromal cells; three donors", "design": "Removed",  # LAB names no species: none is given
         "not_shown": "It does not show that the loop runs in the lesion."}
KEPT = {**SCOPE, "design": "removed"}
NO_NUMBER, NO_RESULT = "it gives a number the lab results do not state", "it names a result this run does not have"
OFF_FORM = "it is none of the three designs"
NOT_FORM = "it is not written as the form asks"
NAMES = LAB + " CD8 T cells made IL-17A; CD45 cells were sorted from 3 mice."  # digits inside names are no numbers


def _bench(scope=None, **kw):
    return {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "known at the bench", "by": "bench",
            "passage": NOTE, **({} if scope is None else {"scope": scope}), **kw}


def test_a_reading_on_the_bench_note_says_what_the_bench_result_leaves_open():
    """E12. A reader that rests a reading on the bench note says three things with it: the system, the design
    (removed, added or seen together) and what the result does not show in this disease. Code keeps them only where
    the passage is in the note. A reading without them still counts, and the bench rule still holds for it."""
    results = {"R1": _lit("R1"), "R2": _data("R2")}
    raw = [_bench(SCOPE), _bench(None, aspect="specific"),
           {"key": "SEAT2", "aspect": "involved", "reading": "for", "text": "a paper", "by": "literature",
            "passage": PAPER, "ids": ["R1"], "scope": SCOPE},  # a paper is not the bench note
           {"key": "SEAT2", "aspect": "specific", "reading": "for", "text": "raised", "by": "data", "ids": ["R2"],
            "scope": SCOPE}]
    got = decide.check_readings(raw, "comparator", ["SEAT1", "SEAT2"], ["R1", "R2"], results, LAB)
    assert [(r["by"], r["counts"]) for r in got] == [("bench", True), ("bench", True), ("literature", True), ("data", True)]
    assert got[0]["scope"] == KEPT
    assert all("scope" not in r for r in got[1:])
    assert decide.bench_backed("SEAT1", got[1:2])  # without the three it counts all the same (E11)

    def kept(scope, lab=LAB, **kw):
        return decide.check_readings([_bench(scope, **kw)], "comparator", ["SEAT1"], ["R1"], results, lab)[0]
    # called bench, and the passage is in a paper: the ground is the paper, and nothing is kept
    assert "scope" not in kept(SCOPE, passage=PAPER, ids=["R1"])
    # called bench with a passage found nowhere: the reading does not count, and nothing is kept
    lost = kept(SCOPE, passage="A sentence that is in no bench note and in no paper at all")
    assert lost["counts"] is False and "scope" not in lost
    # the design is one of three words, however it is spaced
    assert kept({**SCOPE, "design": "seen together"})["scope"]["design"] == "seen_together"
    assert kept({**SCOPE, "design": "Added."})["scope"]["design"] == "added"
    # what the note does not state is "not stated", however the reader wrote that. What the result does not show is the
    # reader's own sentence: "not stated" says nothing there, and it is not given
    for said in ("not stated", "Not stated.", "not stated in the lab results"):
        assert kept({"system": said, "design": said, "not_shown": said})["scope"] == {
            "system": "not_stated", "design": "not_stated", "not_shown": ""}, said
    # a part beside one that is not stated is kept as the reader wrote it
    part = "not stated; cultured stromal cells; not stated"
    assert kept({**SCOPE, "system": part})["scope"]["system"] == part
    # the form's keys in another case are the same keys
    assert kept({"System": SCOPE["system"], "DESIGN": "removed", "Not shown": SCOPE["not_shown"]})["scope"] == KEPT
    # a design off the form is not kept, and the record says that it was given; the other two statements are kept
    for off in ("knockout", "removed (blocking antibody)", "removed or added"):
        assert kept({**SCOPE, "design": off})["scope"] == {**KEPT, "design": "", "dropped": {"design": OFF_FORM}}, off
    # E10: a system with a number the note does not state was filled in; it is not kept, and the record says so
    assert kept({**SCOPE, "system": "mouse, 8 weeks old; lung"})["scope"] == {
        **KEPT, "system": "", "dropped": {"system": NO_NUMBER}}
    # a number is a whole number: 8 is not stated by "CD8", 17 by "IL-17A", 45 by "CD45"
    for filled in ("mouse, 8 weeks old; lung", "17 lesions", "45 percent of cells"):
        assert kept({**SCOPE, "system": filled}, lab=NAMES)["scope"]["dropped"] == {"system": NO_NUMBER}, filled
        got = kept({**SCOPE, "not_shown": f"It does not show this in {filled}."}, lab=NAMES)["scope"]
        assert got["not_shown"] == "" and got["dropped"] == {"not_shown": NO_NUMBER}, filled
    assert kept({**SCOPE, "system": "mouse; 3 mice; CD8 T cells"}, lab=NAMES)["scope"]["system"] == "mouse; 3 mice; CD8 T cells"
    # what the result does not show is held to the note's numbers too, not to the results the reader could read: the
    # decision prints the sentence, and the note is the source the answer's number check has for it
    assert "2.1" in results["R2"].summary
    assert kept({**SCOPE, "not_shown": "It does not show the 2.1 seen in the disease."}, ids=["R2"])["scope"] == {
        **KEPT, "not_shown": "", "dropped": {"not_shown": NO_NUMBER}}
    # a result the run does not have
    assert kept({**SCOPE, "not_shown": "It does not show what R9 shows."})["scope"]["dropped"] == {"not_shown": NO_RESULT}
    # nothing given is nothing kept; a statement that was given and not kept is on the record
    for none in ({}, "", None, [], {"design": ""}, {"system": "  "}, {"not_shown": None}, {"system": []}):
        assert "scope" not in kept(none), none
    assert kept({"design": "knockout"})["scope"] == {"system": "", "design": "", "not_shown": "",
                                                     "dropped": {"design": OFF_FORM}}
    # so is what was given and is not written as the form asks: a statement that is no text, a scope that is no record
    none = dict.fromkeys(("system", "design", "not_shown"), "")
    assert kept({"not_shown": 3})["scope"] == {**none, "dropped": {"not_shown": NOT_FORM}}
    assert kept({**SCOPE, "design": {"word": "removed"}})["scope"] == {**KEPT, "design": "", "dropped": {"design": NOT_FORM}}
    assert kept({**SCOPE, "system": [{"species": "mouse"}]})["scope"] == {**KEPT, "system": "", "dropped": {"system": NOT_FORM}}
    for off in ("removed", ["removed"], 3):
        assert kept(off)["scope"] == {**none, "dropped": dict.fromkeys(("system", "design", "not_shown"), NOT_FORM)}, off
    # the system written part by part is the parts in the order given; a statement written as a list is its sentences
    parts = {"species": "not stated", "tissue or cell": "cultured stromal cells", "model": "three donors"}
    assert kept({**SCOPE, "system": parts})["scope"]["system"] == "not stated; cultured stromal cells; three donors"
    assert kept({**SCOPE, "system": {"species": "mouse", "age": 8}})["scope"]["dropped"] == {"system": NOT_FORM}
    assert kept({**SCOPE, "design": ["removed"], "not_shown": ["It does not show the loop.", "Nor the cell."]})["scope"] == {
        **KEPT, "not_shown": "It does not show the loop. Nor the cell."}
    # the form's keys however they are joined
    assert kept({"system": SCOPE["system"], "design": "removed", "notShown": SCOPE["not_shown"]})["scope"] == KEPT
    assert kept({"system": SCOPE["system"], "design": "removed", "not-shown": SCOPE["not_shown"]})["scope"] == KEPT
    # a number is the whole number: 5 is not stated by 50, nor 50 by 5
    fifty = LAB + " The response fell in 50 cells."
    assert kept({**SCOPE, "system": "5 cells"}, lab=fifty)["scope"]["dropped"] == {"system": NO_NUMBER}
    assert kept({**SCOPE, "system": "50 cells"}, lab=LAB + " Seen in 5 cells.")["scope"]["dropped"] == {"system": NO_NUMBER}
    assert kept({**SCOPE, "system": "50 cells"}, lab=fifty)["scope"]["system"] == "50 cells"
    # a number written against its unit is that number, in the note and in the statement ("24h" states 24); a digit
    # inside a name still states none
    units = LAB + " Mice were 8wk old and were read at 24h; CD8 cells were counted."
    assert kept({**SCOPE, "system": "mouse, 8 weeks old; read after 24 hours"}, lab=units)["scope"]["system"] == (
        "mouse, 8 weeks old; read after 24 hours")
    assert kept({**SCOPE, "system": "mouse, 8wk old"}, lab=units)["scope"]["system"] == "mouse, 8wk old"
    assert kept({**SCOPE, "system": "mouse, 6wk old"}, lab=units)["scope"]["dropped"] == {"system": NO_NUMBER}
    assert kept({**SCOPE, "system": "mouse, 12 weeks old"}, lab=units)["scope"]["dropped"] == {"system": NO_NUMBER}
    assert kept({**SCOPE, "system": "CD8 cells of 8 mice"}, lab=LAB + " CD8 cells.")["scope"]["dropped"] == {"system": NO_NUMBER}
    # a name of the note that is written like a result id (F4/80, R848) is the note's word, not a result
    ids = LAB + " F4/80+ macrophages were treated with R848."
    assert kept({**SCOPE, "system": "F4/80+ macrophages given R848"}, lab=ids)["scope"]["system"] == "F4/80+ macrophages given R848"
    assert kept({**SCOPE, "system": "F4/80+ macrophages"})["scope"]["dropped"] == {"system": NO_NUMBER}  # LAB has no 80
    assert kept({**SCOPE, "system": "R848-treated cells"})["scope"]["dropped"] == {"system": NO_RESULT}
    # a result this run has may be named
    assert kept({**SCOPE, "not_shown": "It does not show what R2 measures here."}, ids=["R2"])["scope"]["not_shown"] == (
        "It does not show what R2 measures here.")
    # a statement is kept within its length as every prose a role writes is (Q7): whole sentences while they fit, and
    # one sentence longer than twice the length cut at a word
    long = " ".join(f"It does not show part {w} of the loop in the lesion." for w in (
        "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"))
    assert len(long) > 400 and kept({**SCOPE, "not_shown": long})["scope"]["not_shown"] == long[:long.rindex(".", 0, 400) + 1]
    wide = "; ".join(["cultured stromal cells of the donors"] * 20)
    cut = kept({**SCOPE, "system": wide})["scope"]["system"]
    assert len(wide) > 600 and len(cut) <= 601 and cut.endswith("…") and wide.startswith(cut[:-1])
    # a reading against on the bench note says them as well; a silent one rests on nothing
    assert kept(SCOPE, reading="against")["scope"] == KEPT
    assert "scope" not in kept(SCOPE, reading="silent")


def test_a_reading_on_these_data_keeps_no_sentence_whose_number_is_only_in_a_paper_it_cited():
    """A4, E10. A reading on these data rests on results of this run. A paper it cited beside them is no source of
    its numbers: the sentence is checked against the results the reader could read and the data results it cites."""
    results = {"R1": _lit("R1", "Raised in 42 of 50 patients."), "R2": _data("R2")}
    row = {"key": "SEAT1", "aspect": "involved", "reading": "for", "by": "data", "ids": ["R1", "R2"],
           "text": "Raised in 42 of 50 patients. Disease is at 2.1."}
    got = decide.check_readings([row], "comparator", ["SEAT1"], ["R2"], results, LAB)[0]
    assert (got["by"], got["ids"], got["counts"]) == ("data", ["R2"], True)
    assert got["text"] == "Disease is at 2.1."


def test_the_three_statements_are_taken_from_any_write_up_and_the_reading_kept_is_the_first():
    """E12, A4. Pooling keeps the first reading that counts (the PI is shown that one). Where it rests on the bench
    note and says none of the three, they are taken from the first later write-up whose reading of the same mechanism,
    aspect and direction rests on the bench note and says them, and the reading says which write-up that was."""
    bare = _r("SEAT1", "involved", "for", True, "bench, first write-up", by="bench", passage=NOTE)
    said = _r("SEAT1", "involved", "for", True, "bench, second write-up", by="bench", passage=NOTE, scope=KEPT)
    other = _r("SEAT1", "involved", "for", True, "third", by="bench", passage=NOTE, scope={**KEPT, "design": "added"})
    got = decide.pool_readings([[bare], [said], [other]])
    assert got == [{**bare, "draw": 1, "scope": KEPT, "scope_draw": 2}]
    assert decide.pool_readings([[said], [other]]) == [{**said, "draw": 1}]  # its own statements stand
    # not from a reading in the other direction, on another ground, or one that does not count
    against = _r("SEAT1", "involved", "against", True, "x", by="bench", passage=NOTE, scope=KEPT)
    paper = _r("SEAT1", "involved", "for", True, "x", by="literature", passage=PAPER, scope=KEPT)
    off = _r("SEAT1", "involved", "for", False, "x", by="bench", passage="", scope=KEPT)
    got = decide.pool_readings([[bare], [against], [paper], [off]])
    assert [(r["reading"], r["draw"], r.get("scope")) for r in got] == [("for", 1, None), ("against", 2, KEPT)]
    # nor from a write-up that quoted another sentence of the note: its statements describe that experiment
    first = "Recombinant ligand alpha added to cultured stromal cells induced the chemokine within six hours in three donors"
    elsewhere = _r("SEAT1", "involved", "for", True, "x", by="bench", passage=first, scope={**KEPT, "design": "added"})
    assert decide.pool_readings([[bare], [elsewhere]]) == [{**bare, "draw": 1}]
    assert decide.pool_readings([[bare], [elsewhere], [said]]) == [{**bare, "draw": 1, "scope": KEPT, "scope_draw": 3}]
    # nor from a reading of another aspect or of another mechanism, on the same passage
    aspect = _r("SEAT1", "specific", "for", True, "x", by="bench", passage=NOTE, scope=KEPT)
    seat = _r("SEAT2", "involved", "for", True, "x", by="bench", passage=NOTE, scope=KEPT)
    got = decide.pool_readings([[bare], [aspect, seat]])
    assert [(r["key"], r["aspect"], r.get("scope")) for r in got] == [
        ("SEAT1", "involved", None), ("SEAT1", "specific", KEPT), ("SEAT2", "involved", KEPT)]
    # the same passage is the same sentence of the note, however a write-up copied its case, spacing and punctuation
    for copied in (NOTE + ".", NOTE.upper(), "  " + NOTE.replace(" the ", "  the ") + " ", NOTE.replace(" ", ", ", 1)):
        again = _r("SEAT1", "involved", "for", True, "x", by="bench", passage=copied, scope=KEPT)
        assert decide.pool_readings([[bare], [again]]) == [{**bare, "draw": 1, "scope": KEPT, "scope_draw": 2}], copied
    # a kept reading that rests on a paper takes nothing from a bench reading
    lit = _r("SEAT1", "involved", "for", True, "x", by="literature", passage=NOTE)
    assert decide.pool_readings([[lit], [said]]) == [{**lit, "draw": 1}]
    # a reading none of whose statements was kept takes them from a write-up that kept them
    lost = {**bare, "scope": {"system": "", "design": "", "not_shown": "", "dropped": {"design": OFF_FORM}}}
    assert decide.pool_readings([[lost], [said]]) == [{**lost, "draw": 1, "scope": KEPT, "scope_draw": 2}]
    assert decide.pool_readings([[lost], [elsewhere]]) == [{**lost, "draw": 1}]
    # end to end, from what two write-ups gave: the first quoted the sentence bare, the second with its full stop
    results = {"R1": _lit("R1")}
    drawn = [decide.check_readings([_bench(scope, passage=passage)], "comparator", ["SEAT1"], ["R1"], results, LAB)
             for scope, passage in ((None, NOTE), (SCOPE, NOTE + "."))]
    assert [r["counts"] for rows in drawn for r in rows] == [True, True]
    got = decide.pool_readings(drawn)
    assert [(r["draw"], r["passage"], r.get("scope"), r.get("scope_draw")) for r in got] == [(1, NOTE, KEPT, 2)]


def test_what_a_reader_said_is_written_out_whatever_the_saved_record_holds():
    """E12. The line is written from the saved record. A design that is none of the three words is not printed as a
    design, and a value that is no text (a record edited by hand) is written as not given: it does not stop the
    report."""
    assert decide.left_open({**KEPT, "design": "knockout"}) == (
        "seen in: cultured stromal cells; three donors. Design: not given. Not shown in this disease: It does not show "
        "that the loop runs in the lesion.")
    assert decide.left_open({"system": ["mouse"], "design": ["removed"], "not_shown": 3}) == (
        "seen in: not given. Design: not given. Not shown in this disease: not given.")
    assert decide.left_open({"system": 3, "design": "removed", "dropped": {"system": NOT_FORM}}) == (
        "seen in: not kept (it is not written as the form asks). Design: removed (the step was taken away or blocked "
        "and the effect went, so it is needed in that system). Not shown in this disease: not given.")
    assert decide.left_open("removed") == "seen in: not given. Design: not given. Not shown in this disease: not given."


def test_the_readers_form_asks_what_a_bench_result_leaves_open_and_keeps_the_reading():
    """E12. The form asks the three statements of a reading that rests on the lab results, each from their own words,
    "not stated" for what they do not state, and says that the write-up writes them itself (the thread it writes up
    was not asked them, and every other part is "nothing added"). It also says that they do not change the reading: a
    reader that turned a bench reading silent because the result was seen in another system would take the bench
    rule's ground away."""
    from mechanist import agents
    form = agents.READING_SYSTEM.format(reader="comparator reader", aspects="involved, specific", first="involved")
    assert ('"scope": {"system": "species; tissue or cell; model", "design": "removed" | "added" | "seen together" | '
            '"not stated", "not_shown": "one sentence: what the result does not show in this disease"}') in " ".join(form.split())
    said = " ".join(form.split())
    for words in ('"scope" goes only with a reading that rests on the researcher\'s lab results ("by": "bench")',
                  ("It is the one part you write yourself, from the lab results in your material: the role's thread was "
                   "not asked for it"),
                  "It describes the experiment that the passage you copied reports, not another experiment of the lab results",
                  ('"system": the species, the tissue or cell and the model that experiment was done in, in the lab results\' '
                   'own words; for a part of it they do not state, write "not stated", never what is usual'),
                  '"design": one of the three words, or "not stated" where the lab results do not say how the result was obtained',
                  '"removed": the step was taken away or blocked and the effect went',
                  '"added": the step was supplied and the effect came',
                  '"seen together": two things were observed together',
                  '"not_shown": your own sentence, always given: what the result does not show in this disease',
                  "It names no number and no result that the lab results do not state",
                  "The scope does not change the reading",
                  "is still a reading for the mechanism it supports, and it counts as one",
                  'Leave "scope" out of every other reading'):
        assert words in said, words
    assert "each part from the lab results' own words" not in said  # what is not shown is the reader's own sentence
    assert "E12" not in form and "E11" not in form  # a rule's id is never shown to a model
    # the form's design words are the ones code keeps
    for word in ("removed", "added", "seen together"):
        assert decide._word(word) in decide.DESIGNS
    assert decide._UNSTATED.fullmatch("not stated")


COUNT_SAYS = ("The count of askings says that the comparison came out the same each time it was asked, not that the "
              "mechanism is right.")
DESIGN = "Design: removed (the step was taken away or blocked and the effect went, so it is needed in that system)."


def _scoped(decision, scope=KEPT, **more):
    """`decision` with the three statements on each bench reading (`scope` None: as saved before this rule)."""
    put = {**({} if scope is None else {"scope": scope}), **more}
    return {**decision, "readings": [({**r, **put} if r.get("by") == "bench" else r) for r in decision["readings"]]}


def _rests(d):
    """The line on what first place rests on, as the decision's text and as the report print it."""
    return (next(x for x in decide.decision_text(d).split("\n") if "first place" in x and "rests on: " in x),
            next(x for x in report.decision_section({"ruled_out": {"decision": d}}) if "rests on.**" in x))


OPEN = ('What the bench result leaves open, as the comparator reader gave it of the passage "Blocking the receptor '
        'abolished the response": ')
SAID = ("seen in: cultured stromal cells; three donors. " + DESIGN + " Not shown in this disease: It does not show that "
        "the loop runs in the lesion.")


def test_first_place_is_not_called_firm_and_says_what_it_rests_on():
    """E12. The count of askings says that the comparison came out the same each time, not that the mechanism is
    right: neither the decision's text nor the report says "First place is firm". Both say how the askings went and
    what first place rests on: the bases kept in the askings in which the PI named it, the askings the bench rule
    gave it (never written as the PI naming it, A7) and, where the bench note is among them, what each reader that
    read it for the first mechanism said the bench result leaves open, written out by code with the passage."""
    from mechanist import investigate as inv
    decision = _scoped(_ruled_top())
    text = decide.decision_text(decision)
    assert "First place is firm" not in text and "place is firm" not in text.lower()
    assert ('First place: "The alpha loop" is ahead of circuit 1 in all 4 askings of that pair, 3 by the PI\'s choice and 1 '
            'by the bench rule.') in text
    rests = ('What first place rests on: in the 3 of 4 askings in which the PI named "The alpha loop", the bases kept were '
             "bench (in 3); the other went to it by the bench rule, on the researcher's bench result. " + COUNT_SAYS + " "
             + OPEN + SAID)
    lines = text.split("\n")
    assert lines.index(rests) == next(i for i, x in enumerate(lines) if x.startswith("First place: ")) + 1
    assert "firm" not in text.lower() and "SEAT" not in text and "E12" not in text
    L = report.decision_section({"ruled_out": {"decision": decision}})
    md = ("**What first place rests on.** In the 3 of 4 askings in which the PI named The alpha loop, the bases kept were "
          "the lab's bench results (in 3); the other went to it by the bench rule, on the researcher's bench result. "
          + COUNT_SAYS + " " + OPEN + SAID)
    # the report prints it as the paragraph after the one on first place
    assert L.index(md) == next(i for i, x in enumerate(L) if x.startswith("**First place.**")) + 2
    assert "firm" not in "\n".join(L).lower() and "SEAT" not in "\n".join(L) and "E12" not in "\n".join(L)
    # every number of the line is one of the decision's own counts or stated by the bench note: both are sources for
    # the answer's number check
    counts = set(decide.own_counts(decision).split())
    for x in _rests(decision):
        assert set(inv._numbers(x)) <= counts, x
    note = LAB + " Seen in 12 mice at 96h."
    row = decide.check_readings([_bench({**SCOPE, "system": "mouse; 12 mice; read after 96 hours"})], "comparator",
                                ["SEAT1"], [], {}, note)[0]
    for x in _rests(_scoped(_ruled_top(), row["scope"])):
        assert {"12", "96"} <= decide.stated(x) and not {"12", "96"} & counts, x
        assert decide.stated(x) <= counts | decide.stated(note), x
    # the PI is shown the reading and not the three statements: they move no choice of its
    seat = next(c for c in decision["contenders"] if c["key"] == "SEAT2")
    shown = decide.mechanism_text(seat, decision["briefs"]["SEAT2"], decision["readings"])
    assert "Blockade abolished it at the bench." in shown
    assert "three donors" not in shown and "does not show" not in shown and "removed" not in shown

    # a reading saved without the three still counts; the line says that the reader did not say. So does a saved
    # value that is no record
    for d in (_scoped(_ruled_top(), None), _ruled_top(), _scoped(_ruled_top(), "removed")):
        for x in _rests(d):
            assert x.endswith(COUNT_SAYS + " The comparator reader read the bench result for it and did not say what it "
                              "leaves open."), x
    # a statement the reader left out is "not given"; what it gave as not stated in the lab results is said so
    part = {"system": "not_stated", "design": "", "not_shown": KEPT["not_shown"]}
    for x in _rests(_scoped(_ruled_top(), part)):
        assert "seen in: not stated in the lab results. Design: not given. Not shown in this disease: It does not show" in x, x
    for x in _rests(_scoped(_ruled_top(), {**KEPT, "design": "not_stated", "not_shown": ""})):
        assert "Design: not stated in the lab results. Not shown in this disease: not given." in x, x
    for x in _rests(_scoped(_ruled_top(), {**KEPT, "design": "seen_together"})):
        assert ("Design: seen together (two things were observed together, which shows neither that the step is needed "
                "nor that it is enough).") in x, x
    # a statement the reader gave and code did not keep is "not kept", with why: it is not written as left out
    lost = {**KEPT, "system": "", "design": "", "dropped": {"system": NO_NUMBER, "design": OFF_FORM}}
    for x in _rests(_scoped(_ruled_top(), lost)):
        assert x.endswith(OPEN + f"seen in: not kept ({NO_NUMBER}). Design: not kept ({OFF_FORM}). Not shown in this "
                          "disease: It does not show that the loop runs in the lesion."), x
    only = {"system": "", "design": "", "not_shown": "", "dropped": {"not_shown": NO_RESULT}}
    for x in _rests(_scoped(_ruled_top(), only)):
        assert x.endswith(OPEN + f"seen in: not given. Design: not given. Not shown in this disease: not kept ({NO_RESULT})."), x
    # a seat label inside a reader's sentence is written in words (Q8)
    for x in _rests(_scoped(_ruled_top(), {**KEPT, "not_shown": "It does not show that SEAT2 runs in the lesion."})):
        assert "SEAT2" not in x and "does not show that" in x


def _reading(reader, key, aspect, reading, by="bench", counts=True, **kw):
    return {"reader": reader, "key": key, "aspect": aspect, "reading": reading, "by": by, "counts": counts,
            "text": "A reading.", "passage": NOTE, "ids": [], **kw}


def test_the_line_gives_each_reader_that_read_the_bench_note_for_the_first_or_against_the_second():
    """E12. The bench basis holds on a reading of the note for the first mechanism or against the second's
    involvement (E3), so the line gives either: per reader one statement, a reading for the first before one against
    the second, and of several the first that keeps a statement. A reading that does not count, one on a paper, one
    for the second or against the first, and "shared with the comparator" are none."""
    base = _scoped(_ruled_top())
    for_it = "The timeline keeper read the bench result for it and did not say what it leaves open."
    two = {**base, "readings": base["readings"] + [
        _reading("timeline", "SEAT2", "starts", "for"),
        _reading("clinician", "SEAT1", "clinical", "for", scope={**KEPT, "system": "zebrafish"}),  # for the second
        _reading("clinician", "SEAT2", "clinical", "against", scope={**KEPT, "system": "hamster"})]}  # against the first
    for x in _rests(two):
        assert x.endswith(SAID + " " + for_it), x
        assert "zebrafish" not in x and "hamster" not in x and "clinician" not in x
    # a reading of the note against the second mechanism is given, and said to be that
    for x, second in zip(_rests({**base, "readings": base["readings"] + [
            _reading("clinician", "SEAT1", "clinical", "against", scope={**KEPT, "system": "hamster"})]}),
            ("circuit 1", "Myeloid loop")):
        assert x.endswith(SAID + ' What the bench result leaves open, as the clinician gave it of the passage "Blocking the '
                          f'receptor abolished the response", which it read against {second}: seen in: hamster. ' + DESIGN
                          + " Not shown in this disease: It does not show that the loop runs in the lesion."), x
    for x, second in zip(_rests({**base, "readings": base["readings"] + [
            _reading("clinician", "SEAT1", "clinical", "against")]}), ("circuit 1", "Myeloid loop")):
        assert x.endswith(f"The clinician read the bench result against {second} and did not say what it leaves open."), x
    # "shared with the comparator" is not against the second's involvement; a reading that does not count, and one on a
    # paper, are no reading of the bench note
    none = [_reading("timeline", "SEAT1", "specific", "against", scope={**KEPT, "system": "hamster"}),
            _reading("timeline", "SEAT2", "starts", "for", counts=False, scope={**KEPT, "system": "zebrafish"}),
            _reading("clinician", "SEAT2", "clinical", "for", by="literature", scope={**KEPT, "system": "gerbil"})]
    for x in _rests({**base, "readings": base["readings"] + none}):
        assert x.endswith(OPEN + SAID), x
    # of one reader's readings: one for the first before one against the second, and the first that keeps a statement
    said = {**KEPT, "system": "hamster"}
    lost = {"system": "", "design": "", "not_shown": "", "dropped": {"design": OFF_FORM}}
    for rows, want in (
            ([_reading("timeline", "SEAT1", "starts", "against", scope=said),
              _reading("timeline", "SEAT2", "maintains", "for", scope={**KEPT, "system": "gerbil"})], "seen in: gerbil."),
            ([_reading("timeline", "SEAT2", "starts", "for"),
              _reading("timeline", "SEAT2", "maintains", "for", scope=said)], "seen in: hamster."),
            ([_reading("timeline", "SEAT2", "starts", "for", scope=lost),
              _reading("timeline", "SEAT2", "maintains", "for", scope=said)], "seen in: hamster."),
            ([_reading("timeline", "SEAT2", "starts", "for"),
              _reading("timeline", "SEAT1", "maintains", "against", scope=said)], "which it read against"),
            ([_reading("timeline", "SEAT2", "starts", "for"),
              _reading("timeline", "SEAT2", "maintains", "for", scope=lost)], f"Design: not kept ({OFF_FORM}).")):
        for x in _rests({**base, "readings": base["readings"] + rows}):
            assert x.count("the timeline keeper gave it") == 1 and want in x.split("the timeline keeper gave it")[1], x
            assert "The timeline keeper read" not in x


def test_what_first_place_rests_on_follows_the_bases_kept_and_is_said_only_of_a_first_place():
    """E12. Without the bench note among the bases the line gives the bases and what the count says, and nothing of a
    bench result. With it and no reader's reading on the note, it says so. Where first place is open it speaks of
    first place among those compared; where the top two are not separated, or nothing was confirmed, there is no
    first place to speak of, and no line."""
    seated, ds = _two()
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    again = [{**_d("SEAT2", "SEAT1", "SEAT2", why="again."), "flip": "f", "basis": ["bench", "literature"]},
             {**_d("SEAT1", "SEAT2", "SEAT2", why="once more."), "flip": "g", "basis": ["data_for"]}]
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "readings": DATA1, "challenge": {},
                "unseated": [], "confirm": again, "first": decide.first_place(t["order"], ds, again)}
    assert decision["first"]["firm"] is True and decision["first"]["askings"] == 4

    def rests(d):
        return ([x for x in decide.decision_text(d).split("\n") if x.startswith("What first place")],
                [x for x in report.decision_section({"ruled_out": {"decision": d}}) if "rests on.**" in x])
    text, md = rests(decision)
    assert text == ['What first place rests on: in the 4 askings that named "The alpha loop", the bases kept were bench '
                    "(in 3), literature (in 1), data_for (in 1). " + COUNT_SAYS + " No reader read the bench result for "
                    "it or against circuit 1, so none said what it leaves open."]
    assert md == ["**What first place rests on.** In the 4 askings that named The alpha loop, the bases kept were the "
                  "lab's bench results (in 3), a published finding (in 1), these data, in its favour (in 1). " + COUNT_SAYS
                  + " No reader read the bench result for it or against Myeloid loop, so none said what it leaves open."]
    # a reader read the note for the first mechanism and its passage was not found: the reading does not count, and
    # the line says that, where it said that no reader had read the note (whole-branch review, 4 Dec)
    lost = decide.check_readings([{"key": "SEAT2", "aspect": "involved", "reading": "for", "by": "bench",
                                   "text": "Known at the bench.", "passage": MEMORY, "ids": []}],
                                 "comparator", ["SEAT1", "SEAT2", "SEAT3"], [], {}, LAB)
    assert [(r["by"], r["counts"]) for r in lost] == [("bench", False)]
    text, md = rests({**decision, "readings": DATA1 + lost})
    said = (" No reading of the bench result for it or against {} counts: the comparator reader gave one, with no "
            "passage that is found in the lab results. None said what the result leaves open.")
    assert text[0].endswith(COUNT_SAYS + said.format("circuit 1")) and md[0].endswith(COUNT_SAYS + said.format("Myeloid loop"))
    assert "No reader read" not in text[0] + md[0]
    # the same when an earlier write-up of that reader was silent: the pooled reading is then the silent one, and the
    # reading on the note is among what the reader gave as known (`quotes`; cold review of the fixes, 7 Dec)
    keys = ["SEAT1", "SEAT2", "SEAT3"]
    silent = decide.check_readings([{"key": "SEAT2", "aspect": "involved", "reading": "silent", "text": "Nothing."}],
                                   "comparator", keys, [], {}, LAB)
    pooled = decide.pool_readings([silent, lost])
    assert [(r["reading"], r["counts"]) for r in pooled] == [("silent", False)]
    text, md = rests({**decision, "readings": DATA1 + pooled, "quoted": decide.quotes([silent, lost])})
    assert text[0].endswith(COUNT_SAYS + said.format("circuit 1")) and md[0].endswith(COUNT_SAYS + said.format("Myeloid loop"))
    # and when the reader named the bench note and quoted no passage at all: the sentence is still true of it
    bare = decide.check_readings([{"key": "SEAT2", "aspect": "involved", "reading": "for", "by": "bench",
                                   "text": "Known at the bench."}], "comparator", keys, [], {}, LAB)
    assert [(r["by"], r["counts"], r["passage"]) for r in bare] == [("bench", False, "")]
    text, md = rests({**decision, "readings": DATA1 + bare})
    assert text[0].endswith(COUNT_SAYS + said.format("circuit 1"))
    # a reading against the second on "specific" says it is shared with the comparator, not that it is not involved:
    # in a later write-up as in the pooled reading, it is no reading against it
    shared = decide.check_readings([{"key": "SEAT1", "aspect": "specific", "reading": "against", "by": "bench",
                                     "text": "Shared.", "passage": MEMORY, "ids": []}], "comparator", keys, [], {}, LAB)
    quiet = decide.check_readings([{"key": "SEAT1", "aspect": "specific", "reading": "silent", "text": "Nothing."}],
                                  "comparator", keys, [], {}, LAB)
    for d in ({**decision, "readings": DATA1 + shared},
              {**decision, "readings": DATA1 + decide.pool_readings([quiet, shared]), "quoted": decide.quotes([quiet, shared])}):
        text, md = rests(d)
        assert text[0].endswith("No reader read the bench result for it or against circuit 1, so none said what it leaves open.")
    # the line speaks only of a reading of the bench note, for the first or against the second. A paper's passage that
    # was not found, a reading for the second, and a reading against the first or on a third are none of that,
    # among the pooled readings as among what the reader gave as known (cold review of the fixes, 7 Dec)
    def unfound(key, reading, by="bench"):
        return decide.check_readings([{"key": key, "aspect": "involved", "reading": reading, "by": by, "text": "Known.",
                                       "passage": MEMORY, "ids": []}], "comparator", keys, [], {}, LAB)
    for other in (unfound("SEAT2", "for", "literature"), unfound("SEAT1", "for"), unfound("SEAT3", "for"),
                  unfound("SEAT2", "against"), unfound("SEAT3", "against")):
        assert [(r["counts"], r["note"].startswith(decide.NO_PASSAGE)) for r in other] == [(False, True)]
        given = decide.quotes([other])
        assert [(q["passage"], q["why"].startswith(decide.NO_PASSAGE)) for q in given] == [("", True)]
        for d in ({**decision, "readings": DATA1 + other}, {**decision, "readings": DATA1, "quoted": given}):
            text, md = rests(d)
            assert text[0].endswith("No reader read the bench result for it or against circuit 1, so none said what it "
                                    "leaves open."), (other[0]["key"], other[0]["reading"], other[0]["by"])
    # a decision saved without its readings cannot know what a reader said: the line stops at the count
    text, md = rests({k: v for k, v in decision.items() if k != "readings"})
    assert text[0].endswith("data_for (in 1). " + COUNT_SAYS) and md[0].endswith("(in 1). " + COUNT_SAYS)
    # no bench note among the bases: nothing is said of a bench result
    plain = [{**d, "basis": ["data_for"]} for d in ds]
    more = [{**d, "basis": ["story"], "story_alone": True} for d in again]
    nobench = {**decision, "decisions": plain, "confirm": more, "readings": BENCH2 + DATA1,
               "first": decide.first_place(t["order"], plain, more)}
    text, md = rests(nobench)
    assert text == ['What first place rests on: in the 4 askings that named "The alpha loop", the bases kept were '
                    "data_for (in 2), story (in 2). " + COUNT_SAYS]
    assert "bench result" not in md[0] and md[0].endswith(COUNT_SAYS)
    # a count of the line that no other count of the decision gives is one of the decision's own counts: with six
    # askings and the bench note kept in five, "5"
    six = again + [{**_d("SEAT2", "SEAT1", "SEAT2", why=f"asking {n}."), "flip": "f", "basis": ["bench"]} for n in (3, 4)]
    wide = {**decision, "confirm": six, "first": decide.first_place(t["order"], ds, six)}
    assert wide["first"]["askings"] == 6 and "bench (in 5)" in rests(wide)[0][0]
    assert "5" in decide.own_counts(wide).split() and "5" not in decide.own_counts(decision).split()
    # first place open: among those compared
    out = {**decision, "unheard": ["SEAT3"]}
    text, md = rests(out)
    assert text[0].startswith('What first place among those compared rests on: in the 4 askings that named "The alpha loop"')
    assert md[0].startswith("**What first place among those compared rests on.** In the 4 askings")
    assert "firm" not in decide.decision_text(out).lower()
    # not separated, and nothing confirmed: no first place is stated, and nothing is said to rest on anything
    split = again[:1] + [{**_d("SEAT1", "SEAT2", "SEAT1", why="the other."), "flip": "h", "basis": ["data_for"]}]
    apart = {**decision, "confirm": split, "first": decide.first_place(t["order"], ds, split)}
    assert apart["first"]["firm"] is False and rests(apart) == ([], [])
    assert rests({**decision, "confirm": [], "first": {}}) == ([], [])
    assert decide.rests_on({}) == [] and decide.rests_on(None) == []


def test_an_asking_the_bench_rule_decided_is_not_written_as_the_pi_naming_the_first():
    """E12, A7, E11. Where the bench rule gave every asking of the top pair to the first mechanism, the PI named it in
    none: the line says so, gives no basis as kept by the PI, and still says what the bench result leaves open."""
    seated, ds = _two()
    readings = _scoped({"readings": BENCH2 + DATA1})["readings"]

    def ruled(a, b, n):
        return decide.check_pair({"winner": 1 if a == "SEAT1" else 2, "basis": ["data_for", "story"],
                                  "why": f"These data favour it, asking {n}.", "flip": "Blockade fails in tissue."},
                                 a, b, NONE, readings)
    rule = [ruled("SEAT1", "SEAT2", 1), ruled("SEAT2", "SEAT1", 2)]
    assert all(d["rule"] and d["winner"] == "SEAT2" and d["chose"]["winner"] == "SEAT1" for d in rule)
    ds = rule + ds[2:]
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)
    again = [ruled("SEAT1", "SEAT2", 3), ruled("SEAT2", "SEAT1", 4)]
    decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "readings": readings, "challenge": {},
                "unseated": [], "confirm": again, "first": decide.first_place(t["order"], ds, again)}
    assert decision["first"] == _first(["SEAT2", "SEAT1"], 4, (4, 0), True, ruled=4)
    text, md = _rests(decision)
    assert text == ('What first place rests on: the PI named "The alpha loop" in none of the 4 askings: all went to it by '
                    "the bench rule, on the researcher's bench result. " + COUNT_SAYS + " " + OPEN + SAID)
    assert md == ("**What first place rests on.** The PI named The alpha loop in none of the 4 askings: all went to it by "
                  "the bench rule, on the researcher's bench result. " + COUNT_SAYS + " " + OPEN + SAID)
    # two of four by the rule
    half = {**decision, "confirm": [{**_d("SEAT1", "SEAT2", "SEAT2", why="Bench."), "flip": "f", "basis": ["bench", "story"]},
                                    {**_d("SEAT2", "SEAT1", "SEAT2", why="Bench again."), "flip": "g", "basis": ["bench"]}]}
    half["first"] = decide.first_place(t["order"], ds, half["confirm"])
    assert half["first"] == _first(["SEAT2", "SEAT1"], 4, (4, 0), True, ruled=2)
    assert _rests(half)[0].startswith(
        'What first place rests on: in the 2 of 4 askings in which the PI named "The alpha loop", the bases kept were bench '
        "(in 2), story (in 1); the other 2 went to it by the bench rule, on the researcher's bench result. " + COUNT_SAYS)


def test_the_writer_is_told_what_a_bench_first_place_leaves_open_and_never_to_call_it_firm():
    """Q10, E12. The answer's writer is told, in both passes, to say what a first call that rests on the bench result
    was seen in, what it does not show in this disease and what would overturn it; to commit all the same; and not to
    call the mechanism established, proven or firm on the bench result or on the count of askings. A signal these
    data do not show in this tissue is a limit of that call, not a second call beside it."""
    from mechanist import agents
    answer, revise = " ".join(agents.ANSWER_SYSTEM.split()), " ".join(agents.ANSWER_REVISE_SYSTEM.split())
    block = " ".join(agents.DECISION_BLOCK.split())
    for said in (('Where your top answer rests on the researcher\'s LAB RESULTS: say in "why", as one of its three '
                  "reasons, what was seen and in what system (the species, the tissue or cell, the model), as the lab "
                  "results give it"),
                 "a part of the system they do not state you give as not stated, never filled in from what is usual",
                 'say in "against" what that result does not show in this disease',
                 'give in "kill" the result that would overturn the call',
                 "Still commit: that answer leads, and the runner-up is named with the test that separates the two",
                 "A bench result is true for what was seen; what it means in this disease is your inference",
                 "do not call the mechanism established, proven or firm on it",
                 'say so in "against" as a limit of the call ("not shown in this tissue")',
                 "it is not a second call beside the first"):
        assert said in answer, said
    for said in ("A check in this data does not make a bench result more or less true",
                 'keep what the answer says the bench result was seen in and does not show in this disease',
                 "A check that did not show the bench result's signal in this tissue does not lower that answer",
                 'as a limit of the call ("not shown in this tissue"), not as a second call beside it',
                 ("Only a check against the answer that shows a positive control can lower it, as the rule on re-ranking "
                  "above says"),
                 "Do not call the mechanism established, proven or firm on a bench result."):
        assert said in revise, said
    # the revision pass is not shown the lab results: what the first pass took from them stands
    assert ("The researcher's LAB RESULTS are not in your material in this pass: what your first pass says a bench result "
            'was seen in and does not show in this disease stands as you wrote it, and you do not change it to "not '
            'stated".') in " ".join(agents.REVISE_DECISION.split())
    assert "{lab}" not in agents.ANSWER_REVISE_USER and "{lab}" in agents.ANSWER_USER
    assert "keep the call" not in revise  # it stood beside the rule on re-ranking and said the opposite
    for said in ("The decision never calls first place firm, and neither do you",
                 "The line about the pair at the top says how its askings went",
                 ('the line after it, which begins "What first place", gives the bases kept in the askings in which the PI '
                  "named the first mechanism; where any asking went to it by the bench rule, how many did; and, where the "
                  "researcher's bench result is among these, what each reader said that result leaves open, with the "
                  "passage it read"),
                 ("The count of askings says that the comparison came out the same each time it was asked, not that the "
                  "mechanism is right: give it as a count, never as proof or as certainty"),
                 ('the committed call for that part says in "why", as one of its three reasons, what was seen and in what '
                  'system, and in "against" what that does not show in this disease, in plain sentences from that line'),
                 ('its "kill" is the result that would overturn the call, from what the decision says would make the PI '
                  "choose the other mechanism"),
                 "and it still commits to that mechanism ahead of its runner-up",
                 ('Where that line gives the system or the design as "not given" or "not kept", take it from the LAB '
                  "RESULTS where they are in your material and state it; otherwise say that it is not stated"),
                 'One it gives as "not stated in the lab results" you give as not stated. Never fill one in',
                 ("Where it gives no sentence on what the result does not show in this disease, that sentence is yours to "
                  "write"),
                 ("Where that line and the LAB RESULTS differ, or two readers do, go by the LAB RESULTS, and give both "
                  "readers where the LAB RESULTS do not settle it"),
                 ("Where a reader did not say what the bench result leaves open, say what was seen and in what system only "
                  "as far as your material states it")):
        assert said in block, said
    # the words the writer is told to look for are the words code prints, with a mechanism unheard too
    d = _scoped(_ruled_top())
    for text in (decide.decision_text(d), decide.decision_text({**d, "unheard": ["SEAT3"]})):
        assert sum(1 for x in text.split("\n") if x.startswith("What first place")) == 1
    for word in ("not given", "not kept (", "not stated in the lab results"):
        assert word in decide.left_open({"system": "not_stated", "design": "", "not_shown": "", "dropped": {"not_shown": "x"}})
    # said once, for every case: the two cases that carried their own "do not call first place firm" no longer do
    assert block.count("first place firm") == 1 and "do not call first place firm" not in block
    for text in (agents.ANSWER_SYSTEM, agents.ANSWER_REVISE_SYSTEM, agents.DECISION_BLOCK, agents.READING_SYSTEM):
        assert not [x for x in ("E12", "Q10", "E11", "B9") if x in text]  # a rule's id is never shown to a model
    assert decide.COUNT_SAYS.rstrip(".") in block  # the writer is told the sentence the decision prints


# ---- E11, the tie at seating (30 Nov): the bench note is tied to its mechanism once, before any role argues ----

ADDED = "Recombinant ligand alpha added to cultured stromal cells induced the chemokine within six hours in three donors"
NOT_MADE = "and that tie was not made: "


def _ties(said, seating=None, lab=LAB):
    return decide.bench_ties(said, seating or {}, _circs(), _entries(), lab)


def test_the_seating_ties_each_result_of_the_bench_note_to_one_mechanism():
    """E11, A2. The seating reply says, for each result of the bench note, which one mechanism it shows a step of: a
    circuit by its rank or a standing mechanism by its id, with the sentence. Code makes the tie when the sentence
    is in the note and the mechanism is one of the run's; "none" is no tie, and nothing is said of it."""
    ties, notes = _ties([{"sentence": ADDED, "supports": 2}, {"sentence": NOTE, "supports": "N03"}])
    assert ties == {2: [ADDED], "N03": [NOTE]} and notes == []
    # the circuit and the id are read as loosely as a "same as" and a seat's id are (A2)
    for supports, key in (("circuit 2", 2), ("rank 1", 1), (2.0, 2), ("#1", 1), ("n03", "N03"), (" N06 ", "N06")):
        assert _ties([{"sentence": NOTE, "supports": supports}]) == ({key: [NOTE]}, []), supports
    for supports in ("none", "None", 0, "0", "", None, False, "n/a"):  # no mechanism: no tie, and no objection
        assert _ties([{"sentence": NOTE, "supports": supports}]) == ({}, []), supports
    # a result given with no "supports" at all names no mechanism and does not say "none": no tie, and it is said
    assert _ties([{"sentence": NOTE}]) == ({}, [
        (f'The seating reply gave a result of the lab results ("{NOTE}") without saying which mechanism it supports, so '
         "it was tied to none.")])
    assert _ties([{}, {"sentence": ""}, {"sentence": None}]) == ({}, [])  # a row with no result in it is no row
    for said in (None, [], "N03", [None, "x", 3]):  # no reply, or one that is no list of rows: nothing is tied
        assert _ties(said) == ({}, [])
    # the same tie given twice is one tie; two results for one mechanism are both kept, in the reply's order
    assert _ties([{"sentence": NOTE, "supports": 2}, {"sentence": NOTE.upper() + ".", "supports": "circuit 2"},
                  {"sentence": ADDED, "supports": 2}]) == ({2: [NOTE, ADDED]}, [])


def test_a_tie_that_code_does_not_make_is_said():
    """E11, A2. A tie is made only on a sentence found in the note, to a circuit of the run or a standing mechanism
    the seating did not set aside as an artefact, and one sentence is tied to one mechanism. Each tie that is not
    made is said, with the mechanism as the reply named it and why."""
    absent = "Ligand alpha drives the lesion in every patient we studied"
    ties, notes = _ties([{"sentence": absent, "supports": 2}])
    assert ties == {} and len(notes) == 1
    assert notes[0].startswith("The seating tied a result of the lab results to circuit 2, " + NOT_MADE)
    assert "not in the bench note" in notes[0] and absent in notes[0]
    # a term is no passage, and no lab results hold no sentence
    assert "a few words" in _ties([{"sentence": "abolished the response", "supports": "N03"}])[1][0]
    ties, notes = _ties([{"sentence": NOTE, "supports": 2}], lab="")
    assert ties == {} and len(notes) == 1 and NOT_MADE in notes[0]
    # the mechanism named is none of the run's: a circuit that does not sit, a role, a mechanism set aside, a sentence
    for supports in (7, "N01", "N05", "N99", "the alpha loop", [1, 2], True, "circuit 2 (T cell loop)", {"id": "N03"},
                     "N03 or N06"):
        ties, notes = _ties([{"sentence": NOTE, "supports": supports}])
        assert ties == {} and len(notes) == 1, supports
        assert "names no circuit of the run and no mechanism that still stands" in notes[0] and NOTE in notes[0]
    # an artefact explanation is not biology: the bench note is tied to none
    ties, notes = _ties([{"sentence": NOTE, "supports": "N02"}], {"N02": {"rests_on": "Artefact."}})
    assert ties == {} and len(notes) == 1 and "N02" in notes[0] and "set aside as an artefact" in notes[0]
    # one sentence, one mechanism: the first tie stands and the second is said, whatever the case and punctuation
    ties, notes = _ties([{"sentence": NOTE, "supports": 2}, {"sentence": NOTE.lower() + ".", "supports": "N03"},
                         {"sentence": ADDED, "supports": "N03"}])
    assert ties == {2: [NOTE], "N03": [ADDED]} and len(notes) == 1
    assert "N03" in notes[0] and "already tied to circuit 2" in notes[0] and NOT_MADE in notes[0]
    assert all("SEAT" not in x and "E11" not in x for x in notes)


def test_a_seating_row_that_says_bench_is_still_read_as_a_tie_after_the_replys_own_list():
    """E11 (read to the letter, c). A reply written to the earlier form: a standing mechanism's own row says that it
    rests on "bench", with a passage. Found in the note, that is a tie of the passage to the mechanism; not found,
    it is nothing, as before. It is read after the reply's own list, so the list decides where the two disagree."""
    row = {"N03": {"same_as": 0, "rests_on": "bench", "passage": NOTE},
           "N07": {"same_as": 0, "rests_on": "bench", "passage": "this passage is in no bench note at all, anywhere"},
           "N01": {"rests_on": "bench", "passage": ADDED}}  # a role is no mechanism: its row ties nothing
    assert _ties([], row) == ({"N03": [NOTE]}, [])
    assert _ties([{"sentence": NOTE, "supports": "N03"}], row) == ({"N03": [NOTE]}, [])  # said twice: one tie
    ties, notes = _ties([{"sentence": NOTE, "supports": 1}], row)
    assert ties == {1: [NOTE]} and len(notes) == 1 and "N03" in notes[0] and "already tied to circuit 1" in notes[0]


def test_a_tied_mechanism_rests_on_the_bench_results_and_a_merged_one_passes_its_tie_to_its_circuit():
    """E11, A2. What a standing mechanism "rests on" is asked apart from the tie: the question may propose a
    mechanism that the bench note supports. A tied mechanism sits on the bench results (first, and past the number
    of seats); one merged into a circuit passes its tie to the circuit; every seated mechanism keeps its sentences."""
    seating = {"N03": {"same_as": 0, "rests_on": "question", "passage": "the alpha to stroma to chemokine loop that our grant proposes"},
               "N04": {"same_as": 2, "rests_on": "other"}, "N06": {"same_as": 0, "rests_on": "literature"},
               "N02": {"same_as": 0, "rests_on": "other"}, "N07": {"same_as": 1, "rests_on": "other"}}
    said = [{"sentence": NOTE, "supports": "N03"}, {"sentence": ADDED, "supports": "N04"}]
    ties, notes = _ties(said, seating)
    assert ties == {"N03": [NOTE], "N04": [ADDED]} and notes == []
    seated, unseated = decide.contenders(_circs(), _entries(), seating, cap=3, lab=LAB, question=QUESTION, ties=ties)
    assert [(c["key"], c.get("entry") or c["rank"], c["rests_on"], c["tied"]) for c in seated] == [
        ("SEAT1", 1, "", []), ("SEAT2", 2, "", [ADDED]), ("SEAT3", "N03", "bench", [NOTE])]
    assert seated[1]["entries"] == ["N04"] and [u["entry"] for u in unseated] == ["N06", "N02"]
    assert decide.tied(seated) == {"SEAT2": [ADDED], "SEAT3": [NOTE]}
    assert decide.tied([]) == {} and decide.tied(None) == {} and decide.tied([{"key": "SEAT1"}]) == {}
    # a tie straight to the circuit and one through a mechanism merged into it are both the circuit's, each once
    both, _n = _ties(said + [{"sentence": NOTE, "supports": 2}], seating)
    assert both == {"N03": [NOTE], "N04": [ADDED]}  # the sentence was tied to N03 first: one sentence, one mechanism
    both, _n = _ties([{"sentence": NOTE, "supports": 2}, {"sentence": ADDED, "supports": "N04"}], seating)
    seated, _un = decide.contenders(_circs(), _entries(), seating, cap=3, lab=LAB, question=QUESTION, ties=both)
    assert seated[1]["tied"] == [NOTE, ADDED] and [c.get("entry") for c in seated[2:]] == ["N03"]
    assert seated[2]["rests_on"] == "question" and seated[2]["tied"] == []
    # a circuit and a mechanism merged into it are one mechanism: the same sentence tied to both is one tie, in
    # either order, and nothing is said of it; tied to another mechanism after that, the first is named as the circuit
    for pair in ([2, "N04"], ["N04", 2]):
        ties, notes = _ties([{"sentence": NOTE, "supports": x} for x in pair], seating)
        assert notes == [] and set(ties) == {2, "N04"}, pair
        seated, _un = decide.contenders(_circs(), _entries(), seating, cap=3, lab=LAB, question=QUESTION, ties=ties)
        assert seated[1]["tied"] == [NOTE], pair
    ties, notes = _ties([{"sentence": NOTE, "supports": "N04"}, {"sentence": NOTE, "supports": "N03"},
                         {"sentence": NOTE, "supports": "N07"}], seating)  # N07 is merged into circuit 1
    assert ties == {"N04": [NOTE]} and len(notes) == 2 and all("already tied to circuit 2" in x for x in notes)
    # with no tie, the row's word "bench" gives no standing: the form no longer offers it (a passage not found)
    seated, _un = decide.contenders(_circs(), _entries(), {"N07": {"rests_on": "bench", "passage": "not in the note at all, anywhere"}},
                                    cap=7, lab=LAB)
    assert next(c for c in seated if c.get("entry") == "N07")["rests_on"] == "other"
    # called without the ties, the seating rows are read for them (the earlier form): as before this rule
    seated, _un = decide.contenders(_circs(), _entries(), {"N03": {"rests_on": "bench", "passage": NOTE}}, cap=2, lab=LAB)
    assert [(c.get("entry"), c["rests_on"], c["tied"]) for c in seated[2:]] == [("N03", "bench", [NOTE])]


def test_a_tied_mechanism_the_reply_left_out_of_its_seats_keeps_the_tie():
    """E11 (read to the letter, d). The reply ties a result to N06 and gives N06 no row: it sits on that result."""
    ties, notes = _ties([{"sentence": NOTE, "supports": "N06"}], {"N02": {"rests_on": "literature"}})
    assert ties == {"N06": [NOTE]} and notes == []
    seated, _out = decide.contenders(_circs(), _entries(), {"N02": {"rests_on": "literature"}}, cap=2, lab=LAB, ties=ties)
    assert [(c.get("entry"), c["rests_on"], c["tied"]) for c in seated[2:]] == [("N06", "bench", [NOTE])]
    assert "N06" in decide.seating_gaps(_entries(), {"N02": {}})  # and it is still named as left out


TIED2 = {"SEAT2": [NOTE]}


def test_a_seating_tie_makes_the_mechanism_bench_backed_whatever_the_readers_wrote():
    """E11. The bench result supports a mechanism the seating tied a result to, or one a reader reads the note for:
    either is enough. A reader that wrote the note under another mechanism, or did not read it, does not disarm the
    rule. The advocate's own quote is still not enough."""
    assert decide.bench_backed("SEAT2", [], TIED2) and not decide.bench_backed("SEAT1", [], TIED2)
    assert decide.bench_backed("SEAT2", BENCH2) and decide.bench_backed("SEAT2", BENCH2, {})  # a reader alone, as before
    assert not decide.bench_backed("SEAT2", None, None) and not decide.bench_backed("SEAT2", [], {"SEAT2": []})
    assert decide.backing("SEAT2", BENCH2, TIED2) == [{"sentence": NOTE, "by": "seating"}, {"sentence": NOTE, "by": "comparator"}]
    assert decide.backing("SEAT2", BENCH2) == [{"sentence": NOTE, "by": "comparator"}]
    assert decide.backing("SEAT1", BENCH2, TIED2) == [] and decide.backing("SEAT2", None, None) == []
    # the reader wrote the note's sentence as a reading against SEAT1 and gave SEAT2 none; the PI chose SEAT1 on what
    # speaks for SEAT1: without the tie the rule is not armed, with it the asking goes to SEAT2
    elsewhere = [{**BENCH2[0], "key": "SEAT1", "reading": "against", "aspect": "specific"}] + DATA1
    raw = {"winner": 1, "basis": ["data_for", "story"], "why": "These data favour mechanism 1.", "flip": "f"}
    own = ("SEAT1", ["data_for", "story"], True, False, None, None)
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, elsewhere)) == own
    ruled = ("SEAT2", ["bench"], True, False, "E11", {"winner": "SEAT1", "basis": ["data_for", "story"], "story_alone": False})
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, elsewhere, tied=TIED2)) == ruled
    assert _went(decide.check_pair({**raw, "winner": 2}, "SEAT2", "SEAT1", NONE, DATA1, tied=TIED2)) == ruled
    # evidence against the tied mechanism still lets the other choice stand, as the rule has it
    against = DATA1 + [{"reader": "comparator", "key": "SEAT2", "aspect": "involved", "reading": "against", "by": "data",
                        "counts": True}]
    d = decide.check_pair({**raw, "basis": ["data_against"]}, "SEAT1", "SEAT2", NONE, against, tied=TIED2)
    assert _went(d) == ("SEAT1", ["data_against"], True, False, None, None)
    # both tied (different sentences), or one tied and the other read for by a reader: the rule says nothing
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, DATA1, tied={**TIED2, "SEAT1": [ADDED]})) == own
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", NONE, DATA1 + [{**BENCH2[0], "key": "SEAT1"}], tied=TIED2)) == own
    # the advocate's quote of the note ties nothing: only SEAT2's advocate quoted it, and the rule is not armed
    assert _went(decide.check_pair(raw, "SEAT1", "SEAT2", _briefs(), [])) == own


def test_the_basis_bench_is_carried_for_a_winner_the_seating_tied_a_result_to():
    """E11 (read to the letter, a), A6. The PI is told a tied mechanism is bench-backed. Its choice of that
    mechanism "on bench" holds on the tie, as it does on a reader's reading for it: without this the choice would be
    left with no basis, and decide nothing."""
    raw = {"winner": 2, "basis": ["bench"], "why": "w", "flip": "f"}
    d = decide.check_pair(raw, "SEAT1", "SEAT2", NONE, DATA1)
    assert d["counts"] is False and [x["basis"] for x in d["dropped"]] == ["bench"]
    d = decide.check_pair(raw, "SEAT1", "SEAT2", NONE, DATA1, tied=TIED2)
    assert _went(d) == ("SEAT2", ["bench"], True, False, None, None) and d["dropped"] == []
    d = decide.check_pair({**raw, "winner": 1}, "SEAT1", "SEAT2", NONE, DATA1, tied={"SEAT1": [], "SEAT2": [NOTE]})
    assert [x["basis"] for x in d["dropped"]] == ["bench"]  # the tie is the other mechanism's: it carries nothing here


def test_the_pi_is_shown_which_mechanism_the_bench_result_supports_in_a_line_code_writes():
    """E11, A6. Under a mechanism the bench result supports, the PI's material says so in a line that begins
    "Bench-backed:", with the sentences, each once: those the seating tied and those a reader read for it. No seat
    label and no rule's id; no such line under a mechanism it does not support. The PI's prompt points at the line."""
    from mechanist import agents
    c1 = {"key": "SEAT1", "title": "Myeloid loop", "summary": "myeloid cells feed themselves", "tied": []}
    c2 = {"key": "SEAT2", "title": "The alpha loop", "summary": "alpha acts on stroma", "tied": [ADDED]}
    line = [x for x in decide.mechanism_text(c2, {}, BENCH2 + DATA1).split("\n") if x.startswith("Bench-backed:")]
    assert line == [f"Bench-backed: the researcher's bench result supports this mechanism, on \"{ADDED}\"; \"{NOTE}\"."]
    text = decide.mechanism_text(c2, {}, DATA1)  # no reader read the note for it: the tie alone
    assert f"Bench-backed: the researcher's bench result supports this mechanism, on \"{ADDED}\"." in text.split("\n")
    assert "SEAT" not in text and "E11" not in text
    same = decide.mechanism_text({**c2, "tied": [NOTE]}, {}, BENCH2)  # the seating and a reader on one sentence: once
    assert f"Bench-backed: the researcher's bench result supports this mechanism, on \"{NOTE}\"." in same.split("\n")
    assert "Bench-backed" not in decide.mechanism_text(c1, _briefs()["SEAT1"], BENCH2 + DATA1)
    assert "Bench-backed" not in decide.mechanism_text({k: v for k, v in c2.items() if k != "tied"}, {}, DATA1)
    # a reader alone, on a contender saved before this build
    old = decide.mechanism_text({k: v for k, v in c2.items() if k != "tied"}, {}, BENCH2)
    assert f"Bench-backed: the researcher's bench result supports this mechanism, on \"{NOTE}\"." in old.split("\n")
    pi = " ".join(agents.PAIR_SYSTEM.split())
    assert 'A mechanism is bench-backed when its text below says so in a line that begins "Bench-backed:"' in pi
    assert "[COUNTS; by bench]" not in pi  # it no longer has to find a mark on a reader's row
    assert "choose the other only on evidence AGAINST the bench-backed one" in pi and "not its advocate" in pi
    assert "E11" not in pi and "SEAT" not in pi
    seat = " ".join(agents.SEAT_SYSTEM.split())
    for said in ('"rests_on": "question"', '"bench": [{"sentence":', '"supports":', "You argue for no mechanism",
                 "ONE mechanism", "word for word", '"none"'):
        assert said in seat, said
    assert '"rests_on": "bench"' not in seat and "E11" not in seat and "A2" not in seat
    # the PI may name "bench" for a mechanism the line marks: the list of bases says so too
    assert '"bench" also for a winner whose text has the "Bench-backed:" line' in pi
    # the seating is told what to tie and to what, and nothing on how to judge an experiment; its example names no rank
    assert "A result shows a step of a mechanism when" not in seat and "makes that step happen or stops it" not in seat
    assert '"supports": 2' not in seat and "the rank of a circuit (2)" not in seat
    assert "the rank of a circuit (its number)" in seat and '"supports": "<a rank, an id or none>"' in seat


def _tied_top(tied=(NOTE,), readings=None):
    """`_ruled_top` as a decision of this build: the contenders keep the seating's ties, SEAT2 its sentence."""
    d = _ruled_top()
    cs = [{**c, "tied": list(tied) if c["key"] == "SEAT2" else []} for c in d["contenders"]]
    return {**d, "contenders": cs, **({} if readings is None else {"readings": readings})}


def test_the_decision_and_the_report_say_which_mechanism_the_bench_result_supports_and_who_tied_it():
    """E11. One sentence per mechanism the bench result supports: which mechanism, on which sentence, whether the
    seating tied it, and which readers read the note for it or that none did. In the decision's text (the answer's
    material) and in the report. A decision saved before this build keeps no ties and is given no such sentence."""
    seated = ("The researcher's bench result supports {m}: it was tied to that mechanism when the mechanisms were seated, "
              f'before any role argued, on "{NOTE}"')
    both = seated + "; the comparator reader read the lab results for it too."
    d = _tied_top()
    assert decide.backed_words(d) == [both.format(m="SEAT2")]
    text, md = decide.decision_text(d).split("\n"), report.decision_section({"ruled_out": {"decision": d}})
    assert both.format(m='"The alpha loop"') in text and "**The bench result.** " + both.format(m="The alpha loop") in md
    # it stands after the order and before first place; in the report before the paragraph on the bench rule
    at = text.index(both.format(m='"The alpha loop"'))
    assert text[at - 1].startswith("3. ") and text[at + 1].startswith("First place: ")
    assert md.index("**The bench result.** " + both.format(m="The alpha loop")) < next(
        i for i, x in enumerate(md) if x.startswith("**The bench rule.**"))
    # the seating alone: no reader read the note for it
    none = seated.format(m="SEAT2") + "; no reader gave a reading of the lab results for it that counts."
    assert decide.backed_words(_tied_top(readings=DATA1)) == [none]
    assert decide.backed_words(_tied_top(readings=[])) == [none]
    # a reader read the note for it and that reading does not count: still none that counts
    assert decide.backed_words(_tied_top(readings=[{**BENCH2[0], "counts": False}])) == [none]
    # a decision saved without its readings says nothing of the readers
    assert decide.backed_words({k: v for k, v in _tied_top().items() if k != "readings"}) == [seated.format(m="SEAT2") + "."]
    # a reader alone, and two readers: no result was tied to it at seating
    reader = _tied_top(tied=(), readings=BENCH2 + [_reading("timeline", "SEAT2", "starts", "for", passage=ADDED)] + DATA1)
    assert decide.backed_words(reader) == [
        ("The researcher's bench result supports SEAT2: the comparator reader and the timeline keeper read the lab "
         f'results for it, on "{NOTE}"; "{ADDED}"; no result was tied to it when the mechanisms were seated.')]
    # nothing supports any mechanism: no sentence. And none for a decision saved before this build
    assert decide.backed_words(_tied_top(tied=(), readings=DATA1)) == []
    old = _ruled_top()
    assert decide.backed_words(old) == [] and decide.backed_words({}) == [] and decide.backed_words(None) == []
    assert "The researcher's bench result supports" not in decide.decision_text(old).replace(
        "The researcher's bench result supports \"The alpha loop\" and not", "")
    assert not [x for x in report.decision_section({"ruled_out": {"decision": old}}) if x.startswith("**The bench result.**")]
    for x in text + md:
        assert "SEAT" not in x and "E11" not in x and "the seating" not in x  # no word of the build in what is read


def test_the_line_gives_a_statement_kept_on_the_tied_sentence_under_another_mechanism():
    """E12, E11. A reader wrote the sentence the seating tied to the first mechanism as a reading under another
    mechanism, and kept its three statements there. They describe the experiment the sentence reports, so the line
    prints them, with the mechanism the reader wrote them under and how it read the passage there; also on a part of
    the tied sentence, or on a longer passage that holds it. A reading for the first or against the second comes
    first, as before; a decision saved before this build is written as before."""
    part = "Blocking the receptor abolished"  # whole words in a row of the tied sentence
    hamster = {**KEPT, "system": "hamster"}
    gone = "No reader read the bench result for it or against"

    def top(rows, tied=(NOTE,)):
        return _tied_top(tied, DATA1 + rows)
    for passage in (NOTE, part, LAB):
        x_text, x_md = _rests(top([_reading("comparator", "SEAT3", "specific", "against", passage=passage, scope=hamster)]))
        for x, first, other in ((x_text, '"The alpha loop"', '"A third mechanism"'), (x_md, "The alpha loop", "A third mechanism")):
            # "against" on what is specific to the disease is "shared with the comparator", never against the mechanism
            assert x.endswith(f'What the bench result leaves open, as the comparator reader gave it of the passage "{passage}", '
                              f"from the result tied to {first} when the mechanisms were seated, which it read under "
                              f"{other} as shared with the comparator, not against its involvement: seen in: hamster. "
                              + DESIGN + " Not shown in this disease: It does not show that the loop runs in the lesion."), x
            assert gone not in x and f"read against {other}" not in x
    # read against a third mechanism's involvement, or against the first mechanism itself: said as against it
    for key, names in (("SEAT3", ('"A third mechanism"', "A third mechanism")), ("SEAT2", ('"The alpha loop"', "The alpha loop"))):
        got = _rests(top([_reading("timeline", key, "involved", "against", scope=hamster)]))
        for x, first, other in zip(got, ('"The alpha loop"', "The alpha loop"), names):
            assert (f"from the result tied to {first} when the mechanisms were seated, which it read against {other}: "
                    "seen in: hamster.") in x, x
    # read for the second mechanism, and with no statement: said as that
    for x, first, second in zip(_rests(top([_reading("clinician", "SEAT1", "clinical", "for")])),
                                ('"The alpha loop"', "The alpha loop"), ("circuit 1", "Myeloid loop")):
        assert x.endswith(f"The clinician read the bench result for {second}, on a passage from the result tied to {first} "
                          "when the mechanisms were seated, and did not say what it leaves open."), x
    # read as shared with the comparator under the second mechanism, with no statement: not written as against it
    for x, first, second in zip(_rests(top([_reading("comparator", "SEAT1", "specific", "against")])),
                                ('"The alpha loop"', "The alpha loop"), ("circuit 1", "Myeloid loop")):
        assert x.endswith(f"The comparator reader read the bench result under {second} as shared with the comparator, not "
                          f"against its involvement, on a passage from the result tied to {first} when the mechanisms were "
                          "seated, and did not say what it leaves open."), x
    # a reading for the first comes before it, and one against the second: per reader one, as before
    rows = [_reading("comparator", "SEAT3", "specific", "against", scope=hamster),
            _reading("comparator", "SEAT2", "involved", "for", scope={**KEPT, "system": "gerbil"})]
    for x in _rests(top(rows)):
        assert "seen in: gerbil." in x and "hamster" not in x and "from the result tied to" not in x
    # of one reader's readings the first that keeps a statement, whichever of the three it is
    rows = [_reading("comparator", "SEAT2", "involved", "for"),
            _reading("comparator", "SEAT3", "specific", "against", scope=hamster)]
    for x in _rests(top(rows)):
        assert "seen in: hamster." in x and "from the result tied to" in x and "did not say" not in x
        assert "the seating" not in x and "as silent on" not in x
    # another sentence of the note, a passage that only shares words, a reading that does not count: none of them
    for row in (_reading("comparator", "SEAT3", "specific", "against", passage=ADDED, scope=hamster),
                _reading("comparator", "SEAT3", "specific", "against", passage="the receptor abolished the respons", scope=hamster),
                _reading("comparator", "SEAT3", "specific", "against", counts=False, scope=hamster),
                _reading("comparator", "SEAT3", "specific", "against", by="literature", scope=hamster)):
        for x in _rests(top([row])):
            assert gone in x and "hamster" not in x, x
    # no tie to the first mechanism (a reader's reading alone backs it), and a decision saved before this build
    for d in (top([_reading("comparator", "SEAT3", "specific", "against", scope=hamster)], tied=()),
              {**_ruled_top(), "readings": DATA1 + [_reading("comparator", "SEAT3", "specific", "against", scope=hamster)]}):
        for x in _rests(d):
            assert gone in x and "hamster" not in x, x


def test_a_tie_keeps_the_result_in_the_notes_own_words():
    """E11 (read to the letter, a). The sentence kept for a tie is printed as the researcher's bench result, to the
    PI and in the report, so it is the note's own words: from the first word of the note the copied sentence touches
    to the last, whatever the reply's case, spacing and spelling, and where it cut a word. The parts of a quote
    joined by "..." are each a sentence of their own."""
    for wrote in ("blocking  the RECEPTOR abolished the response!", "locking the receptor abolished the respons",
                  f'The second result: "{NOTE}."', NOTE.upper() + "."):
        assert _ties([{"sentence": wrote, "supports": 2}]) == ({2: [NOTE]}, []), wrote
    # a number or a Greek letter the reply re-spelled is never printed as the researcher's: "25-fold" is no result
    lab = "Adding TNF-α raised the chemokine 2.5-fold in 1,250 cells (n = 3). Blocking the receptor abolished the response."
    ties, notes = _ties([{"sentence": "adding TNF-alpha raised the chemokine 25-fold in 1250 cells", "supports": 2}], lab=lab)
    assert ties == {2: ["Adding TNF-α raised the chemokine 2.5-fold in 1,250 cells"]} and notes == []
    head = "Recombinant ligand alpha added to cultured stromal cells"
    ties, notes = _ties([{"sentence": f"{head.lower()} ... {NOTE}", "supports": 2}])
    assert ties == {2: [head, NOTE]} and notes == []
    # a row of the earlier form too
    assert _ties([], {"N03": {"rests_on": "bench", "passage": NOTE.upper()}}) == ({"N03": [NOTE]}, [])


def test_one_result_is_tied_to_one_mechanism_however_the_reply_cut_it():
    """E11 (read to the letter, a). One result, one mechanism, by what the sentences hold and not by how they were
    cut: a sentence that is a part of one already tied to another mechanism, or that holds one, is that result
    again, and the tie is refused and said. For the same mechanism a part adds nothing and nothing is said."""
    whole = LAB.rstrip(".")
    for first, second, kept, to in (((LAB, 2), (NOTE, "N03"), {2: [whole]}, "circuit 2"),
                                    ((NOTE, "N03"), (LAB, 2), {"N03": [NOTE]}, "N03"),
                                    ((NOTE, 1), ("the receptor abolished the response", 2), {1: [NOTE]}, "circuit 1")):
        ties, notes = _ties([{"sentence": s, "supports": m} for s, m in (first, second)])
        assert ties == kept and len(notes) == 1, (first, second)
        assert f"already tied to {to}" in notes[0] and NOT_MADE in notes[0] and "one result is tied to one mechanism" in notes[0]
    # two parts of one quote: the part another mechanism holds is refused, the other is tied
    ties, notes = _ties([{"sentence": NOTE, "supports": "N03"}, {"sentence": f"{ADDED} ... {NOTE}", "supports": 2}])
    assert ties == {"N03": [NOTE], 2: [ADDED]} and len(notes) == 1 and "already tied to N03" in notes[0]
    # the same mechanism: a part of what it holds adds nothing; a longer passage that holds it is kept beside it
    assert _ties([{"sentence": LAB, "supports": 2}, {"sentence": NOTE, "supports": 2}]) == ({2: [whole]}, [])
    assert _ties([{"sentence": NOTE, "supports": 2}, {"sentence": LAB, "supports": 2}]) == ({2: [NOTE, whole]}, [])
    # a circuit and a mechanism merged into it are one mechanism here too
    merged = {"N04": {"same_as": 2, "rests_on": "other"}}
    assert _ties([{"sentence": LAB, "supports": 2}, {"sentence": NOTE, "supports": "N04"}], merged) == ({2: [whole]}, [])
    # sentences that only share words are two results
    assert _ties([{"sentence": NOTE, "supports": 1}, {"sentence": ADDED, "supports": 2}]) == ({1: [NOTE], 2: [ADDED]}, [])


def test_the_mechanism_a_tie_names_is_read_as_loosely_as_a_reply_writes_it():
    """E11 (read to the letter, b). Quote marks, a closing full stop, "mechanism" or "entry" before an id and a list
    of one are spelling: the tie is made. "None" in a sentence is still none, and nothing is said of it. What names
    two mechanisms, or adds words of its own, is not read (the test above): it is said."""
    for supports, key in (('"N03"', "N03"), ("N03.", "N03"), ("mechanism N03", "N03"), ("Entry n03", "N03"),
                          (["N03"], "N03"), ([2], 2), ("Circuit 2.", 2), ("'circuit 1'", 1), ("mechanism 2", 2)):
        assert _ties([{"sentence": NOTE, "supports": supports}]) == ({key: [NOTE]}, []), supports
    for supports in ("None.", "none of them", "Neither", "neither mechanism", "no mechanism", ["none"], [], [None]):
        assert _ties([{"sentence": NOTE, "supports": supports}]) == ({}, []), supports


# ---- second cold review of the whole branch (4 Dec): the places its reviewer changed with no test failing ----
# Each test of this block failed with its change in place and passes on the code as it is. The places are listed in
# docs/STATUS.md ("Cold review of the whole branch, the second"); the tests on what is sent and on the stage are in
# test_decide_stage.py.

def _row(key, reading, by, aspect="involved", counts=True, reader="comparator", **more):
    return {"reader": reader, "key": key, "aspect": aspect, "reading": reading, "by": by, "counts": counts, **more}


def _asked(basis, rows):
    """The PI names SEAT1 on these bases; the two briefs carry nothing, so only these readings can hold a basis."""
    return decide.check_pair({"winner": 1, "basis": list(basis), "why": "w", "flip": "f"}, "SEAT1", "SEAT2", NONE, rows)


def test_a_reading_that_does_not_count_carries_no_basis():
    """A4, A6, E2. A reading marked as not counting (the mark is set where readings are checked; here it is given)
    holds no basis of a decision, whichever basis the PI names on it. A basis named on such a reading alone is
    dropped and the reply decides nothing. The same reading, counting, carries it."""
    cases = (("data_against", _row("SEAT2", "against", "data", counts=False)),
             ("data_for", _row("SEAT1", "for", "data", counts=False)),
             ("bench", _row("SEAT1", "for", "bench", counts=False)),
             ("literature", _row("SEAT2", "against", "literature", counts=False)),
             ("clinical", _row("SEAT1", "for", "clinical", "clinical", counts=False, reader="clinician")),
             ("timing", _row("SEAT2", "against", "data", "starts", counts=False, reader="timeline")))
    for basis, r in cases:
        d = _asked([basis], [r])
        assert (d["winner"], d["basis"], d["counts"]) == ("SEAT1", [], False), basis
        assert [x["basis"] for x in d["dropped"]] == [basis], basis
        kept = _asked([basis], [{**r, "counts": True}])
        assert (kept["basis"], kept["counts"], kept["dropped"]) == ([basis], True, []), basis
    # E2, as the record says it: the test against the other mechanism had no positive control
    assert "positive control" in _asked(["data_against"], [cases[0][1]])["dropped"][0]["why"]


def test_a_reading_against_on_specific_is_no_evidence_against_the_bench_backed_mechanism():
    """E11, A4, A6. SEAT2 carries the bench result. The PI chooses SEAT1 on a paper for SEAT1, a basis that
    holds, and the only reading against SEAT2 is on "specific": its signal is raised in the comparator too, which is
    not against its involvement. No kept basis is carried by evidence against SEAT2, so the asking goes to SEAT2 on
    "bench" and the record keeps what the PI chose. Where a paper is read against SEAT2 itself, the choice stands."""
    paper = _row("SEAT1", "for", "literature")
    shared = _asked(["literature"], BENCH2 + [paper, _row("SEAT2", "against", "literature", "specific")])
    assert _went(shared) == ("SEAT2", ["bench"], True, False, "E11",
                             {"winner": "SEAT1", "basis": ["literature"], "story_alone": False})
    against = _row("SEAT2", "against", "literature", "clinical", reader="clinician")
    assert _went(_asked(["literature"], BENCH2 + [paper, against])) == ("SEAT1", ["literature"], True, False, None, None)


def test_timing_is_carried_only_by_a_reading_of_the_timeline_reader():
    """A6. "timing" is a timeline reading that counts, for the winner or against the loser. A reading of the
    comparator reader or of the clinician that counts, for the winner or against the loser, says nothing about the
    order of arrival: "timing" named on it alone is dropped and the reply decides nothing."""
    others = (_row("SEAT1", "for", "data"), _row("SEAT2", "against", "data"), _row("SEAT1", "for", "literature"),
              _row("SEAT1", "for", "clinical", "clinical", reader="clinician"),
              _row("SEAT2", "against", "clinical", "clinical", reader="clinician"))
    for r in others:
        d = _asked(["timing"], [r])
        assert (d["basis"], d["counts"], [x["basis"] for x in d["dropped"]]) == ([], False, ["timing"]), r
    for r in (_row("SEAT1", "for", "data", "starts", reader="timeline"),
              _row("SEAT2", "against", "literature", "maintains", reader="timeline")):
        d = _asked(["timing"], [r])
        assert (d["basis"], d["counts"], d["dropped"]) == (["timing"], True, []), r


def test_the_pi_is_shown_a_reading_against_on_specific_as_shared_not_as_against():
    """A4, E6. "Specific: against" says the signal is shared with the comparator. The PI's material marks it so, in
    words, and gives no such mark to a reading against the mechanism's involvement or to a reading for on
    "specific"."""
    c = {"key": "SEAT1", "title": "Myeloid loop", "summary": ""}

    def line(r):
        return decide.mechanism_text(c, {}, [r]).split("\n")[-1]
    shared = "shared with the comparator, not against its involvement"
    marked = line(_row("SEAT1", "against", "literature", "specific", text="Raised in the comparator too."))
    assert "specific: against" in marked and shared in marked and marked.endswith("Raised in the comparator too.")
    for r in (_row("SEAT1", "for", "literature", "specific", text="Higher than in the comparator."),
              _row("SEAT1", "against", "literature", "involved", text="Absent from the lesion.")):
        assert "COUNTS" in line(r) and "shared with the comparator" not in line(r), r


def test_a_reading_word_off_the_form_is_kept_as_silent_and_does_not_count():
    """A4. A reading is for, against or silent. A row whose word takes no side says neither for nor against,
    whatever passage stands beside it: it is kept as "silent" and does not count. The same row with the form's word
    counts. (A word that leans one way, "supports", is silent in the code too; SPEC does not say what such a word
    becomes, so it is not held here.)"""
    results = {"R1": _lit("R1")}
    raw = {"key": "SEAT1", "aspect": "involved", "text": "The paper shows the step.", "by": "literature",
           "passage": PAPER, "ids": ["R1"]}

    def read(word):
        got = decide.check_readings([{**raw, "reading": word}], "comparator", ["SEAT1", "SEAT2"], ["R1"], results, LAB)
        return got[0]["reading"], got[0]["counts"]
    assert read("for") == ("for", True)
    for word in ("mixed", "", None):
        assert read(word) == ("silent", False), word
    d = _asked(["literature"], decide.check_readings([{**raw, "reading": "mixed"}], "comparator", ["SEAT1", "SEAT2"],
                                                    ["R1"], results, LAB))
    assert (d["basis"], d["counts"]) == ([], False)  # and so it holds no basis


def test_the_room_of_a_roles_write_up_for_its_results_ends_at_120000_characters():
    """A3. What a write-up has no room for is named, never cut in silence. The room is the code's own figure
    (120,000 characters; SPEC gives none), held here so that it moves only on purpose: at a tenth of it a role would
    be shown the first few of its results and a line naming the rest. Results of 119,999 characters with their line
    breaks are shown whole and 120,001 are not. A text of exactly 120,000 is shown whole, as the decision's room lets
    its exact figure through (`fit_lines`): the code used to count a break after the last line and cut it."""
    from mechanist import agents

    def rows(lengths):  # "[R01] gene_profile: " is 20 characters
        return [(f"R{n:02d}", "gene_profile", "x" * (size - 20)) for n, size in enumerate(lengths, 1)]
    fits = agents.role_results(rows([2999] * 40), cap=3500)  # 40 lines of 2,999 and the 39 breaks: 119,999
    assert "for want of room" not in fits and fits.count("\n") == 39 and "[R40] gene_profile: x" in fits
    over = agents.role_results(rows([2999] * 39 + [3001]), cap=3500)  # two characters more: 120,001
    assert "[R39] gene_profile: x" in over and "[R40]" not in over
    assert over.endswith("[1 more result is not shown here for want of room: R40]")
    exact = agents.role_results(rows([2999] * 39 + [3000]), cap=3500)  # 120,000 with the 39 breaks
    assert len(exact) == 120_000 and "for want of room" not in exact and "[R40] gene_profile: x" in exact


def test_an_asking_nobody_won_is_counted_where_first_place_is_not_separated():
    """A6, A7. A reply that chose on nothing that counts is an asking nobody won. The line that says first
    place is not separated gives it, so that the counts add up to the askings; with none such it says nothing."""
    seated, ds = _two()
    t = decide.tally(["SEAT1", "SEAT2", "SEAT3"], ds)

    def line(again):
        first = decide.first_place(t["order"], ds, again)
        decision = {"contenders": seated, "decisions": ds, **t, "briefs": _briefs(), "challenge": {}, "unseated": [],
                    "confirm": again, "first": first}
        return first, next(x for x in decide.decision_text(decision).split("\n") if x.startswith("FIRST PLACE IS NOT"))
    other = {**_d("SEAT2", "SEAT1", "SEAT1", why="it explains the lesion."), "flip": "x", "basis": ["bench"]}
    nobody = {**_d("SEAT1", "SEAT2", "SEAT1", counts=False, why="it reads better."), "flip": "y", "basis": []}
    first, said = line([other, nobody])
    assert (first["askings"], first["won"]) == (4, {"SEAT2": 2, "SEAT1": 1})
    assert "2 of 4" in said and "1 of 4" in said and "1 decided nothing" in said
    first, said = line([other])
    assert (first["askings"], first["won"]) == (3, {"SEAT2": 2, "SEAT1": 1})
    assert "2 of 3" in said and "1 of 3" in said and "decided nothing" not in said


def test_an_advocate_that_left_only_results_of_this_run_was_heard():
    """A3, A7. Not heard is a write-up with no version, no step and no data left once checked. One whose
    version and steps are gone and whose data for the mechanism stand was heard."""
    raw = {"version": "The signal is 87123 fold higher.", "steps": [], "data_for": [{"what": "raised", "ids": ["R2"]}]}
    brief = decide.check_brief(raw, "SEAT1", ["R2"], {"R2": _data("R2")}, "")
    assert brief["version"] == "" and brief["steps"] == [] and [x["ids"] for x in brief["data_for"]] == [["R2"]]
    assert decide.heard(brief) is True
    assert decide.heard({**brief, "data_for": []}) is False


def _story_decision(unseated, **over):
    seated = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
              {"key": "SEAT2", "source": "readout", "entry": "N03", "title": "The alpha loop", "rests_on": "other"}]
    ds = [{**_d(a, b, "SEAT2"), "why": "fuller.", "flip": "f", "basis": ["story"], "story_alone": True, **over}
          for a, b in (("SEAT1", "SEAT2"), ("SEAT2", "SEAT1"))]
    decision = {"contenders": seated, "decisions": ds, **decide.tally(["SEAT1", "SEAT2"], ds), "briefs": {},
                "challenge": {}, "unseated": unseated}
    return report.decision_section({"ruled_out": {"decision": decision}})


def test_the_report_marks_the_pair_that_was_decided_on_argument_alone():
    """A6. A decision resting on argument alone is marked where the decision is shown. Held here for the report's
    line of a pair (the mark inside a line written by the bench rule is not): the pair decided on argument alone
    says so, and a pair decided on a basis the material carries does not."""
    md = _story_decision([])
    pair = next(x for x in md if x.startswith("- **The alpha loop** before Myeloid loop: "))
    assert "on argument alone" in pair
    md = _story_decision([], basis=["bench"], story_alone=False)
    pair = next(x for x in md if x.startswith("- **The alpha loop** before Myeloid loop: "))
    assert "argument alone" not in pair


def test_the_report_lists_no_artefact_among_the_mechanisms_that_are_still_candidates():
    """A2. An explanation that is not biology (site, batch, depth, capture) does not sit and is left to the checks.
    The report names it under a heading of its own, never as a mechanism that is still a candidate."""
    art = {"entry": "N20", "claim": "Site and batch explain it", "rests_on": "artifact"}
    def listed(md):  # (under "not biology", under "still candidates")
        return ([x for x in md if x.startswith("Explanations that are not biology") and "Site and batch explain it" in x],
                [x for x in md if "still candidates" in x])
    own, still = listed(_story_decision([art, {"entry": "N21", "claim": "A stromal relay", "rests_on": "other"}]))
    assert len(own) == 1 and len(still) == 1 and "A stromal relay" in still[0] and "Site and batch" not in still[0]
    own, still = listed(_story_decision([art]))
    assert len(own) == 1 and still == []
    # the heading names the four kinds the rule and the seating prompt name ("depth" was missing: review, 4 Dec)
    from mechanist import agents
    kinds = "site, batch, depth"
    assert own[0].startswith(f"Explanations that are not biology ({kinds}, capture), left to the checks")
    assert f"an explanation by {kinds} or capture" in agents.SEAT_SYSTEM


def test_a_later_row_for_one_mechanism_and_aspect_is_not_read_and_the_row_kept_says_which_reading_it_gave():
    """A4. One write-up gave two rows for SEAT1 "involved": silent, then for. The first is kept, as before. The later
    row used to vanish; the row kept now carries the reading each later row gave, for the stage's objection."""
    results = {"R2": _data("R2")}
    raw = [{"key": "SEAT1", "aspect": "involved", "reading": "silent", "text": "nothing either way", "by": "data", "ids": []},
           {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "raised against normal", "by": "data", "ids": ["R2"]},
           {"key": "SEAT1", "aspect": "specific", "reading": "for", "text": "above the comparator", "by": "data", "ids": ["R2"]}]
    got = decide.check_readings(raw, "comparator", ["SEAT1"], ["R2"], results, "")
    assert [(r["aspect"], r["reading"]) for r in got] == [("involved", "silent"), ("specific", "for")]
    assert got[0]["unread"] == ["for"] and "unread" not in got[1]
    # a later row that gave no reading word is "none"; one whose reading is a record is named as it was written
    more = [*raw[:2], {"key": "SEAT1", "aspect": "involved", "text": "no word"},
            {"key": "SEAT1", "aspect": "involved", "reading": {"value": "against"}}]
    got = decide.check_readings(more, "comparator", ["SEAT1"], ["R2"], results, "")
    assert got[0]["unread"] == ["for", "none", '{"value": "against"}']
    assert '(reading given: "for", "none", "{"value": "against"}")' in decide.later_rows_words(got[0])


def test_the_sentence_beside_an_entrys_place_says_what_its_verdict_rests_on():
    """A8, E3. An entry argued against on a quoted passage (the bench results or a paper) keeps its place in the
    comparison. The report used to say of every placed entry that its verdict "says only what this tissue could
    show", which is untrue of one whose verdict stands on a passage from outside these data."""
    base = {"kind": "alternative", "recorded": "set aside", "source": "circuits", "standing": "candidate", "because": "",
            "tests": [], "power": "", "instead": "", "would_revive": "", "place": {"place": 2, "of": 3}}
    es = [{**base, "id": "N01", "claim": "Weakened on a paper", "verdict": "weakened", "test_kind": "literature",
           "quote": "Blockade of the ligand left the lesion unchanged in every patient treated."},
          {**base, "id": "N02", "claim": "Weakened on the bench note", "verdict": "weakened", "test_kind": "bench",
           "quote": "Blocking the receptor abolished the response."},
          {**base, "id": "N03", "claim": "Silent in the tissue", "verdict": "not_shown", "test_kind": "indirect", "quote": ""},
          # a verdict read down to "not shown" keeps the kind of test it named and no passage (`check_ruled_out`)
          {**base, "id": "N04", "claim": "Read down from the bench", "verdict": "not_shown", "test_kind": "bench", "quote": ""}]
    items = [{"id": e["id"], "claim": e["claim"], "recorded": e["recorded"], "source": e["source"]} for e in es]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": es}}))
    paper, bench, tissue, down = (md[md.index(f"**{i}."):].split("**N0")[1] for i in ("N01", "N02", "N03", "N04"))
    tissue_only = "The verdict here says only what this tissue could show."
    assert "second of the 3 mechanisms compared" in paper and tissue_only not in paper
    assert "The verdict here rests on a passage quoted from a published paper" in paper
    assert tissue_only not in bench and "The verdict here rests on a passage quoted from the researcher's bench results" in bench
    assert tissue_only in tissue
    assert tissue_only in down and "rests on a passage" not in down  # no passage is kept, so none is what it rests on


def test_a_basis_written_as_one_string_is_read_as_its_names_and_what_is_no_basis_leaves_a_reason():
    """A6, A7. The form asks for a list of names. A PI that writes them in one string still named them; a name that
    is no basis, and a basis written as a record, decide nothing and the record says why."""
    readings = [{"key": "SEAT2", "aspect": "starts", "reading": "for", "by": "data", "counts": True, "reader": "timeline"}]

    def pair(basis):
        return decide.check_pair({"winner": 2, "basis": basis, "why": "w", "flip": "f"}, "SEAT1", "SEAT2", _briefs(), readings)
    d = pair("timing, story")
    assert d["basis"] == ["timing", "story"] and d["counts"] is True and d["dropped"] == []
    assert pair("Timing and story")["basis"] == ["timing", "story"]
    assert pair(["timing; story"])["basis"] == ["timing", "story"]  # the same inside a list of one
    d = pair('["timing", "story"]')  # the list itself written as a string: its brackets and quotes are no part of a name
    assert d["basis"] == ["timing", "story"] and d["dropped"] == []
    d = pair("timing, probability")
    assert d["basis"] == ["timing"] and d["dropped"] == [{"basis": "probability", "why": "not a basis"}]
    d = pair({"timing": "R0001"})  # a record is not read for names: which of its parts names the basis is a guess
    assert d["basis"] == [] and d["counts"] is False
    assert [x["why"] for x in d["dropped"]] == ["not written as the form asks (a list of names)"]
    assert "timing" in d["dropped"][0]["basis"]


def test_the_challengers_control_is_checked_against_its_material_and_its_result_against_its_own_thread():
    """A3, A5, E2. The result the challenger cites is its own thread's. Its positive control may be any test in the
    material its write-up was shown, as for an advocate and a reader."""
    held = {"R1": _lit("R1"), "R2": _data("R2"), "R3": _data("R3", "interferon response: detected in the positive tissue")}
    raw = {"rival": "SEAT2", "observation": "x tracks y", "test": "covary", "result": "for_rival", "text": "flat", "ids": ["R2"],
           "control": {"id": "R3", "shows": "the same score detects interferon response in positive tissue", "known_by": "R1"}}
    keys = ["SEAT1", "SEAT2"]
    c = decide.check_challenge(raw, "SEAT1", keys, ["R2"], held, "", had=["R2", "R1", "R3"])
    assert (c["counts"], c["control"].get("id"), c["ids"], c["note"]) == (True, "R3", ["R2"], "")
    c = decide.check_challenge(raw, "SEAT1", keys, ["R2"], held, "", had=["R2"])  # a control it was never shown
    assert c["counts"] is False and "positive control" in c["note"]
    assert "is not among the results it was shown" in c["note"] and "its own results" not in c["note"]
    c = decide.check_challenge({**raw, "ids": ["R3"]}, "SEAT1", keys, ["R2"], held, "", had=["R2", "R1", "R3"])
    assert c["counts"] is False and "own thread" in c["note"]  # in its material, and not a test its thread ran
    # E10: a number in its sentences is checked against the same material. One that a result it was shown holds is
    # kept, whichever thread ran that result; one that nothing it was shown holds goes with its sentence
    held["R4"] = _data("R4", "receptor beta: disease 7.3, normal 0.2")
    told = {**raw, "text": "The earlier test gave 7.3 in disease. A figure of 55.5 is in no result."}
    c = decide.check_challenge(told, "SEAT1", keys, ["R2"], held, "", had=["R2", "R1", "R3", "R4"])
    assert c["text"] == "The earlier test gave 7.3 in disease."
    assert decide.check_challenge(told, "SEAT1", keys, ["R2"], held, "", had=["R2", "R1", "R3"])["text"] == ""


def test_ids_in_one_string_or_in_lower_case_are_read_and_a_reading_word_off_the_form_is_recorded():
    """A4. The form asks for a list of ids and for one of three words. Ids written in one string, or in lower case,
    are still the results cited. A reading word the form does not have is kept as silent, and the row keeps the word
    so that the stage can say it."""
    results = {"R1": _data("R1"), "R2": _data("R2")}
    row = {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "present", "by": "data"}

    def read(**over):
        return decide.check_readings([{**row, **over}], "comparator", ["SEAT1", "SEAT2"], ["R1", "R2"], results, "")[0]
    assert read(ids=["R1"])["ids"] == ["R1"]
    for ids in ("R1, R2", "r1 and r2", ["r1", "R2"], ["R1 and R2"]):
        r = read(ids=ids)
        assert (r["ids"], r["counts"], r["note"]) == (["R1", "R2"], True, ""), ids
    r = read(reading="supports", ids=["R1"])
    assert (r["reading"], r["counts"], r["wrote"]) == ("silent", False, "supports")
    assert "does not have" in decide.off_form_words(r) and '"supports"' in decide.off_form_words(r)
    for word in ("for", "silent", "", None, [], {}):  # a word of the form, or nothing written, is nothing to say
        assert "wrote" not in read(reading=word, ids=["R1"]), word
    # what is written and is no word (a record, true) is off the form as well, and the row keeps it as written
    r = read(reading={"value": "for"}, ids=["R1"])
    assert (r["reading"], r["counts"], r["wrote"]) == ("silent", False, '{"value": "for"}')
    assert read(reading=True, ids=["R1"])["wrote"] == "true" and '"true"' in decide.off_form_words(read(reading=True, ids=["R1"]))
    # a string is read for ids only when ids are all it holds: a statistic, a marker or a sentence that happens to
    # hold "R2" cites nothing, and a range is not read as its two ends (cold review of the fixes, 7 Dec)
    for ids in ("R2 = 0.4", "see R1", "R1-R2", "R1/80+ cells", ["R2 = 0.4"]):
        r = read(ids=ids)
        assert (r["ids"], r["counts"], r["note"]) == ([], False, "it cites no result of this run"), ids
    for ids in ("[R1], [R2]", "(R1; R2)", "R1 & R2.", '"R1", "R2"', ["R1", "see R2", "R2"]):
        assert read(ids=ids)["ids"] == ["R1", "R2"], ids
    b = decide.check_brief({"version": "v", "steps": [], "data_for": [{"what": "raised", "ids": "r1, r2"}]},
                           "SEAT1", ["R1", "R2"], results, "")
    assert b["data_for"] == [{"what": "raised", "ids": ["R1", "R2"]}] and b["grounds"] == ["data_for"]


def test_a_seated_summary_over_its_limit_says_how_many_sentences_are_not_shown():
    """C5, Q7 (cold review of the fixes, 7 Dec). A mechanism's summary is shown to every role of the decision within
    1,500 characters, whole sentences. The first-ranked circuit's summary ran past that in six of nine development
    runs and lost its last sentences with nothing said, so a role took the part for the whole. The summary as seated
    now ends with how many sentences are not shown; one that fits is as it was written."""
    one = "A" + "b" * 97 + "."  # 99 characters: fifteen of them and their spaces are 1,499, sixteen are over
    assert len(one) == 99
    circs = [{"rank": 1, "title": "Long", "summary": " ".join([one] * 20)}, {"rank": 2, "title": "Short", "summary": one}]
    entries = [{"id": "N01", "kind": "alternative", "standing": "candidate", "verdict": "not_shown", "tests": [],
                "claim": "One of the read-out's", "because": " ".join([one] * 16)}]
    seated, _un = decide.contenders(circs, entries, {"N01": {"same_as": 0, "rests_on": "literature"}}, cap=5)
    assert [c["title"] for c in seated] == ["Long", "Short", "One of the read-out's"]
    assert seated[0]["summary"] == (" ".join([one] * 15) + " [5 more sentences of this summary are not shown here for "
                                    "want of room]")
    assert seated[1]["summary"] == one
    assert seated[2]["summary"] == (" ".join([one] * 15) + " [1 more sentence of this summary is not shown here for "
                                    "want of room]")
    # Q7: one sentence over twice the limit is cut at a word, and that is said as well
    run_on = " ".join(["word"] * 700) + "."  # 3,500 characters with no full stop before the last
    cut = decide.contenders([{"rank": 1, "title": "Run-on", "summary": run_on + " " + one}], [], {}, cap=5)[0][0]["summary"]
    assert cut.endswith("word… [1 more sentence of this summary is not shown here for want of room; the last sentence "
                        "shown of this summary is cut at a word]")
    assert len(cut.split("…")[0]) <= 3000

