"""The decision before the answer (docs/SPEC.md, section A): who sits, what each role's reply may rest on, how a
pair is decided and how the order is made. Synthetic mechanisms only."""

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
    assert d["winner"] == "" and d["counts"] is False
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


def _d(a, b, winner, counts=True):
    return {"a": a, "b": b, "winner": winner, "counts": counts, "basis": ["story"]}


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
    t = decide.tally(keys, ds + [_d("SEAT2", "SEAT3", "SEAT3"), _d("SEAT3", "SEAT2", "SEAT3")])
    assert t["order"] == ["SEAT2", "SEAT3", "SEAT1"] and set(t["order"]) == set(keys)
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
