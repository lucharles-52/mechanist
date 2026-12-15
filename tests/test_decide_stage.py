"""The decision before the answer, end to end on the synthetic study with a scripted model (docs/SPEC.md, section A):
the roles run as threads, their write-ups are checked, every pair is decided in both orders, the challenger aims at
the leader, and the answer's prompt carries the order."""

import json

from conftest import make_cells
from test_runner import _cfg

from mechanist import agents, decide, report
from mechanist.llm import LoggedLLM, Replay
from mechanist.present import load_run
from mechanist.runner import Runner

LAB = ("Recombinant ligand alpha added to cultured stromal cells induced the chemokine within six hours in three "
       "donors. Blocking the receptor abolished the response.")
QUESTION = "Does the alpha to stroma to chemokine loop drive the lesion?"
CIRCS = [{"rank": 1, "title": "Myeloid loop", "summary": "myeloid cells feed themselves"},
         {"rank": 2, "title": "T cell loop", "summary": "T cells drive it"}]
ENTRIES = [{"id": "N01", "kind": "role", "claim": "B cells organize", "standing": "candidate", "verdict": "not_shown",
            "because": "", "tests": []},
           {"id": "N02", "kind": "alternative", "claim": "The alpha to stroma to chemokine loop", "standing": "candidate",
            "verdict": "not_shown", "because": "never tested directly", "tests": []}]


def _call(tool, **args):
    return json.dumps({"thought": "look", "tool": tool, "args": args})


def _answer(text, ids):
    return json.dumps({"thought": "enough", "answer": {"status": "answered", "answer": text, "answer_ids": ids,
                                                       "conclusion": "observed"}})


def _thread(rid):
    return [_call("lineage_share", lineage="B cell"), _answer(f"B cells are present in the disease ({rid}).", [rid])]


def _pair(winner, basis, why="it is known to work"):
    return json.dumps({"winner": winner, "basis": basis, "why": why, "flip": "blockade does nothing"})


def _again(tag="decide:pair", first="SEAT3", second="SEAT1", basis=("bench",)):
    """The confirming askings of a top pair, each a new reply for `first` (the replay backend would otherwise give
    the standing reply back word for word, which is no fresh draw: A7)."""
    return {f"{tag}:{a}:{b}:again{n}": _pair(1 if a == first else 2, list(basis), f"asked again ({a} seated first, draw {n})")
            for n in (1, 2) for a, b in ((first, second), (second, first))}


# E11 (changes A5): a challenger's result counts only with its positive control, whichever way it went
CONTROL = {"id": "R0027", "shows": "the same measurement detects the response in the positive tissue", "known_by": "bench"}
FIRST = {"story_alone": 0, "ruled": 0, "unread": 0, "repeats": 0}


# A seating reply of this build that ties no result of the bench note to a mechanism: N02 sits as a mechanism of its
# own, and the bench rule (E11) is then armed only by a reader's reading, which this fixture has none of. For the
# tests of A7's counting, in which the PI names SEAT1 over SEAT3 in some asking and that choice has to stand as its
# own. (The default reply below is in the earlier form, which code reads as a tie of the note to N02.)
UNTIED = json.dumps({"seats": [{"id": "N02", "same_as": 0, "rests_on": "other", "passage": ""}], "bench": []})


def _untied(**over):
    return _replay(**{"decide:seat": UNTIED, **over})


def _replay(**over):
    rep = {
        "decide:seat": json.dumps({"seats": [{"id": "N02", "same_as": 0, "rests_on": "bench", "passage":
                                              "Recombinant ligand alpha added to cultured stromal cells induced the chemokine"}]}),
        # threads: three advocates (Q01-Q03), comparator, timeline, clinician (Q04-Q06), then the challenger (Q07)
        "decide:Q01": _thread("R0001"), "decide:Q02": _thread("R0006"), "decide:Q03": _thread("R0011"),
        "decide:Q04": _thread("R0016"), "decide:Q05": _thread("R0021"), "decide:Q06": _thread("R0026"),
        "decide:Q07": _thread("R0027"),
        "decide:brief:SEAT1": json.dumps({"version": "myeloid loop", "steps": [], "data_for": [{"what": "B cells present", "ids": ["R0001"]}],
                                       "bridge": "", "prediction": "p1", "test": "t1"}),
        "decide:brief:SEAT2": json.dumps({"version": "T loop", "steps": [
            {"step": "T cells act", "known_by": "literature", "passage": "A sentence no retrieved paper holds at all", "ids": []}],
            "data_for": [], "bridge": "", "prediction": "p2", "test": "t2"}),
        "decide:brief:SEAT3": json.dumps({"version": "alpha loop", "steps": [
            {"step": "alpha acts on stroma", "known_by": "bench", "passage": "Blocking the receptor abolished the response", "ids": []}],
            "data_for": [], "bridge": "b3", "prediction": "p3", "test": "t3"}),
        "decide:reading:comparator": json.dumps({"readings": [
            {"key": "SEAT3", "aspect": "specific", "reading": "against", "text": "not above the comparator", "by": "data", "ids": ["R0016"]},
            {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0016"]}]}),
        "decide:reading:timeline": json.dumps({"readings": []}),
        "decide:reading:clinician": "not json", "decide:reading:clinician#retry": "still not json",
        "decide:pair:SEAT1:SEAT2": _pair(1, ["data_for"]), "decide:pair:SEAT2:SEAT1": _pair(2, ["data_for", "literature"]),
        "decide:pair:SEAT1:SEAT3": _pair(2, ["bench"]), "decide:pair:SEAT3:SEAT1": _pair(1, ["bench", "story"]),
        "decide:pair:SEAT2:SEAT3": _pair(2, ["bench"]), "decide:pair:SEAT3:SEAT2": _pair(1, ["bench"]),
        "decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t", "result": "against_leader",
                                        "text": "flat", "ids": ["R0027"]}),
    }
    rep.update(over)
    return rep


def _runner(projects, tmp_path, rep, **cfg):
    c = _cfg(projects).model_copy(update={"thread_steps": 3, "thread_workers": 2, "lab_results": LAB,
                                          "guidance": QUESTION, **cfg})
    r = Runner(c, tmp_path / "runs" / "d", llm_backend=Replay(rep), cells=make_cells())
    r.run(stop_after="findings")
    ctx, _res = load_run(tmp_path / "runs" / "d")
    return r, ctx


def test_roles_run_pairs_are_decided_and_the_bench_backed_mechanism_leads(projects, findings, tmp_path):
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, new_res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert [(c["key"], c["source"]) for c in decision["contenders"]] == [("SEAT1", "circuit"), ("SEAT2", "circuit"), ("SEAT3", "readout")]
    assert decision["order"] == ["SEAT3", "SEAT1", "SEAT2"] and decision["leader"] == "SEAT3"
    assert decision["wins"] == {"SEAT1": 1, "SEAT2": 0, "SEAT3": 2}
    # SEAT2 was asked second and named itself on data it does not have and a passage nobody found: SEAT1 wins that pair
    k21 = next(d for d in decision["decisions"] if (d["a"], d["b"]) == ("SEAT2", "SEAT1"))
    assert k21["winner"] == "SEAT1" and k21["basis"] == ["data_for"] and {x["basis"] for x in k21["dropped"]} == {"literature"}
    assert decision["briefs"]["SEAT3"]["grounds"] == ["bench"] and decision["briefs"]["SEAT2"]["steps"][0]["known_by"] == "argued"
    # the comparator's reading against SEAT3 had no positive control: kept, and it does not count
    against = next(x for x in decision["readings"] if x["key"] == "SEAT3")
    assert against["reading"] == "against" and against["counts"] is False
    # the challenger aimed at the leader; its result against it had no control, so no pair was asked again
    assert decision["challenge"]["leader"] == "SEAT3" and decision["challenge"]["counts"] is False
    assert len(decision["decisions"]) == 6
    assert [q["id"] for q in decision["questions"]] == [f"Q{n:02d}" for n in range(1, 8)]
    assert {x.id for x in new_res} >= {"R0001", "R0027"}
    assert any("clinician" in o for o in objs)  # a role whose write-up could not be read is said, not hidden


def test_a_challenge_that_counts_reopens_only_the_leaders_pair(projects, findings, tmp_path):
    rep = _untied(**{
        "decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t", "result": "for_rival",
                                        "text": "the rival's signal is there", "ids": ["R0027"], "control": CONTROL}),
        "decide:pair2:SEAT3:SEAT1": _pair(2, ["data_for"]), "decide:pair2:SEAT1:SEAT3": _pair(1, ["data_for"])})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["challenge"]["counts"] is True and len(decision["decisions"]) == 8
    assert decision["order"] == ["SEAT1", "SEAT3", "SEAT2"] and decision["wins"] == {"SEAT1": 2, "SEAT2": 0, "SEAT3": 1}


def test_no_decision_without_two_contenders_or_when_switched_off(projects, findings, tmp_path):
    r, ctx = _runner(projects, tmp_path, {})
    assert r._decide(ctx, CIRCS[:1], ENTRIES[:1], {}, [])[:2] == ({}, [])  # and it is said (A2): tested further down
    r2, ctx2 = _runner(projects, tmp_path / "off", _replay(), decide=False)
    assert r2._decide(ctx2, CIRCS, ENTRIES, {}, []) == ({}, [], [])


def test_the_answer_is_written_from_the_decided_order(projects, findings, tmp_path, monkeypatch):
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    assert "THE DECISION" in seen["user"] and '1. "The alpha to stroma to chemokine loop" (entry N02)' in seen["user"]
    r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert "THE DECISION" not in seen["user"]


def test_the_revision_keeps_the_decided_order_and_the_decisions_prose_is_no_number_source(projects, findings, tmp_path,
                                                                                         monkeypatch):
    from mechanist.records import ToolResult
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    decision["decisions"][0]["why"] = "It is 87.5 fold higher."  # as if unchecked prose had slipped through
    seen = []

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen.append((tag, user))
        return {"answers": [{"question": "q", "answer": "The alpha loop drives it.", "why_first": "It is 87.5 fold higher.",
                             "runners_up": [{"answer": "the myeloid loop", "why_lower": "less known", "splits": "blockade"}]}],
                "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: (
        [ToolResult(id="R0900", tool="robustness", args={"feature": "x"}, ok=True, summary="holds in 3 of 4 donors")], []))
    answers, _new, _aobjs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    tags = [t for t, _u in seen]
    assert tags == ["ruled_out:answer", "ruled_out:answer_revise"]
    assert "THE DECISION" in seen[1][1] and '1. "The alpha to stroma to chemokine loop" (entry N02)' in seen[1][1]
    assert answers[0]["why_first"] == ""  # 87.5 stands only in the decision's prose: not a source of numbers


def test_an_answer_that_could_not_be_revised_says_so(projects, findings, tmp_path, monkeypatch):
    """The checks ran but the revision could not be read: the first answer stands, and the reader is told it was
    written before the checks' results."""
    from mechanist.records import ToolResult
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    first = {"answers": [{"question": "q", "answer": "The alpha loop drives it.", "why_first": "It is known to work.",
                          "runners_up": [{"answer": "the myeloid loop", "why_lower": "less known", "splits": "blockade"}]}],
             "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: (
        first if tag == "ruled_out:answer" else {"answers": [], "whats_new": []}))
    monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: (
        [ToolResult(id="R0900", tool="robustness", args={"feature": "x"}, ok=True, summary="holds in 3 of 4 donors")], []))
    answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    assert answers and answers[0]["answer"] == "The alpha loop drives it."
    assert any("not revised" in o and "R0900" in o for o in objs)


def _ans(question, text):
    return {"question": question, "answer": text, "why_first": "It is known to work.",
            "runners_up": [{"answer": "the myeloid loop", "why_lower": "less known", "splits": "blockade"}]}


def _answering(r, monkeypatch, first, revised):
    """The first pass and the revision as scripted replies, with one check that ran (R0900)."""
    from mechanist.records import ToolResult
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: (
        first if tag == "ruled_out:answer" else revised))
    monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: (
        [ToolResult(id="R0900", tool="robustness", args={"feature": "x"}, ok=True, summary="holds in 3 of 4 donors")], []))


def test_a_revision_with_no_answer_that_can_be_shown_leaves_the_first_answer(projects, findings, tmp_path, monkeypatch):
    """A revision that came back with a new finding and no answer, or with answers that are not answers, used to
    replace the first answer: the page then said the question was not answered."""
    r, ctx = _runner(projects, tmp_path, _replay())
    first = {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []}
    for revised in ({"answers": [], "whats_new": [{"claim": "Alpha tracks the chemokine.", "kind": "positive"}]},
                    {"answers": ["The alpha loop."], "whats_new": []}, {"answers": [{"question": "q", "answer": " "}]}):
        _answering(r, monkeypatch, first, revised)
        answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
        assert [a["answer"] for a in answers] == ["The alpha loop drives it."]
        assert any("not revised" in o and "R0900" in o for o in objs)
        assert "The submitter's question was not answered." not in objs


def test_a_question_the_revision_left_out_keeps_its_first_answer(projects, findings, tmp_path, monkeypatch):
    r, ctx = _runner(projects, tmp_path, _replay())
    first = {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it."),
                         _ans("Which cell starts it?", "Myeloid cells start it.")], "whats_new": []}
    _answering(r, monkeypatch, first, {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it in most donors.")]})
    answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert [a["answer"] for a in answers] == ["The alpha loop drives it in most donors.", "Myeloid cells start it."]
    assert any('"Which cell starts it?"' in o and "before the checks" in o and "R0900" in o for o in objs)
    # a revision that answers as many questions in other words left nothing out
    _answering(r, monkeypatch, first, {"answers": [_ans("Is the loop the driver?", "Yes, the alpha loop."),
                                                   _ans("Which cell is first?", "Myeloid cells.")]})
    answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert [a["answer"] for a in answers] == ["Yes, the alpha loop.", "Myeloid cells."]
    assert not any("before the checks" in o for o in objs)


def test_a_new_finding_the_revision_dropped_is_named(projects, findings, tmp_path, monkeypatch):
    r, ctx = _runner(projects, tmp_path, _replay())
    found = {"claim": "Alpha tracks the chemokine across donors.", "kind": "positive", "novelty": "new", "why_new": "Not reported."}
    first = {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": [found]}
    _answering(r, monkeypatch, first, {"answers": first["answers"], "whats_new": []})
    _answers, new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert new == []  # the revision may have dropped it for what the checks showed: it is not put back
    assert any('"Alpha tracks the chemokine across donors."' in o and "not in the revision" in o for o in objs)
    _answering(r, monkeypatch, first, {"answers": first["answers"], "whats_new": [found]})
    _answers, new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert len(new) == 1 and not any("not in the revision" in o for o in objs)


def test_the_stage_and_the_replay_script_place_entries_and_name_seats_the_same_way(projects, findings, tmp_path, monkeypatch):
    """One method runs the decision and the answer for both (A8, Q8): the entries carry this decision's place and no
    objection names a seat label."""
    import re
    label = re.compile(rf"(?i){decide.SEAT}[ -]?\d")
    rep = _replay(**{"decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json"})
    raw, ctx0 = _runner(projects, tmp_path / "raw", rep)
    _d, _res, objs = raw._decide(ctx0, CIRCS, ENTRIES, {}, [])
    assert any(label.search(o) for o in objs)  # the decision's own objections do name seats
    r, ctx = _runner(projects, tmp_path, rep)
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: {
        "answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []})
    every = {}
    out = r.decide_and_answer(ctx, CIRCS, ENTRIES, every, [])
    assert set(out) == {"entries", "decision", "answers", "whats_new", "results", "objections"}
    assert out["decision"]["order"] == ["SEAT3", "SEAT1"] and out["decision"]["unheard"] == ["SEAT2"]
    assert [e.get("place") for e in out["entries"]] == [None, {"place": 1, "of": 2}]
    assert out["objections"] and not any(label.search(o) for o in out["objections"])
    assert {x.id for x in out["results"]} <= set(every) and out["answers"][0]["answer"] == "The alpha loop drives it."
    # without the decision (the fixes-only replay): a place the entries came in with is not carried over
    off = r.decide_and_answer(ctx, CIRCS, out["entries"], {}, [], decide_on=False)
    assert off["decision"] == {} and all("place" not in e for e in off["entries"])


def test_a_reading_on_a_finding_of_this_run_counts_as_data(projects, findings, tmp_path):
    """The comparator's natural evidence is the run's own per-donor contrasts (findings): they are data of this run."""
    r, ctx = _runner(projects, tmp_path, _replay())
    fid = ctx["findings"]["findings"][0]["id"]
    rep = _replay(**{"decide:reading:comparator": json.dumps({"readings": [
        {"key": "SEAT2", "aspect": "involved", "reading": "for", "text": "raised in the disease", "by": "data", "ids": [fid]}]})})
    r, ctx = _runner(projects, tmp_path / "f", rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = next(x for x in decision["readings"] if x["key"] == "SEAT2")
    assert got["counts"] is True and got["ids"] == [fid]


def test_a_role_may_quote_an_earlier_result_its_thread_cited(projects, findings, tmp_path):
    """A role thread leans on results of earlier stages; a passage from one it cited in its answer is found."""
    from mechanist.records import ToolResult
    sentence = "Ligand beta from T cells induced the chemokine in stromal cells in two cohorts."
    old = ToolResult(id="R0000", tool="literature_search", args={"query": "beta"}, ok=True,
                     summary=f'1 paper\nPMID 1 A paper\n  "{sentence}"',
                     data={"papers": [{"pmid": "1", "title": "A paper", "quotes": [sentence]}]})
    rep = _replay(**{
        "decide:Q02": [_call("lineage_share", lineage="B cell"),
                       _answer("T cells act through ligand beta (R0006, R0000).", ["R0006", "R0000"])],
        "decide:brief:SEAT2": json.dumps({"version": "T loop", "steps": [
            {"step": "T cells act", "known_by": "literature", "passage": sentence, "ids": []}],
            "data_for": [], "bridge": "", "prediction": "p2", "test": "t2"})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {"R0000": old}, [])
    assert decision["briefs"]["SEAT2"]["steps"][0]["known_by"] == "literature"
    assert decision["briefs"]["SEAT2"]["grounds"] == ["literature"]


def test_a_mechanism_whose_advocate_was_not_heard_is_not_ranked(projects, findings, tmp_path):
    """A7: no mechanism loses a pair because its advocate's write-up could not be read."""
    rep = _replay(**{"decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["SEAT2"]
    assert decision["order"] == ["SEAT3", "SEAT1"] and "SEAT2" not in decision["wins"]
    assert all("SEAT2" not in (d["a"], d["b"]) for d in decision["decisions"]) and len(decision["decisions"]) == 2
    assert [c["key"] for c in decision["contenders"]] == ["SEAT1", "SEAT2", "SEAT3"]  # still a contender, nothing removed
    assert any("SEAT2" in o and "not heard" in o for o in objs)
    assert "Not heard" in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "Not heard" in md and "Every pair of mechanisms was put" not in md  # SEAT2's pairs were not put to the PI


def test_an_empty_brief_is_not_heard_either(projects, findings, tmp_path):
    rep = _replay(**{"decide:brief:SEAT2": json.dumps({})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["SEAT2"] and decision["order"] == ["SEAT3", "SEAT1"]


def test_a_finding_is_data_and_never_the_positive_control(projects, findings, tmp_path):
    """E2's control is a test that was run (a result); the findings stage's contrasts are data, not controls."""
    r, ctx = _runner(projects, tmp_path, _replay())
    f1, f2 = (f["id"] for f in ctx["findings"]["findings"][:2])
    seen = [_call("lineage_share", lineage="B cell"),  # the comparator's answer cites both findings, so it had them
            _answer(f"B cells are present in the disease (R0016, {f1}, {f2}).", ["R0016", f1, f2])]
    rep = _replay(**{"decide:Q04": seen, "decide:reading:comparator": json.dumps({"readings": [
        {"key": "SEAT2", "aspect": "involved", "reading": "against", "text": "not raised", "by": "data", "ids": [f1],
         "control": {"id": f1, "shows": "the same contrast detects another gene in these cells", "known_by": f2}}]})})
    r, ctx = _runner(projects, tmp_path / "f", rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = next(x for x in decision["readings"] if x["key"] == "SEAT2")
    assert got["counts"] is False and "positive control" in got["note"]


def test_a_result_cited_from_outside_a_roles_material_counts_and_the_stage_says_so(projects, findings, tmp_path):
    """A3 (9 Dec 2026). SEAT1's advocate ran R0001 and the comparator R0016. A brief that cites the result of another
    role's thread still carries "data for", and a reading that does still counts; one objection for each role names
    the id, because that write-up was not shown the result's text."""
    r, ctx = _runner(projects, tmp_path, _replay())
    _decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert not any("outside its material" in o for o in objs)  # each role cited what it was shown
    rep = _replay(**{
        "decide:brief:SEAT1": json.dumps({"version": "myeloid loop", "steps": [], "bridge": "", "prediction": "p1", "test": "t1",
                                          "data_for": [{"what": "B cells present", "ids": ["R0006", "R0001"]}]}),
        "decide:reading:comparator": json.dumps({"readings": [
            {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0001"]},
            {"key": "SEAT2", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0006", "R0016"]}]})})
    r, ctx = _runner(projects, tmp_path / "out", rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["briefs"]["SEAT1"]["grounds"] == ["data_for"]
    assert decision["briefs"]["SEAT1"]["data_for"][0]["ids"] == ["R0006", "R0001"]
    assert [(x["key"], x["counts"], x["ids"]) for x in decision["readings"]] == [
        ("SEAT1", True, ["R0001"]), ("SEAT2", True, ["R0006", "R0016"])]
    said = [o for o in objs if "outside its material" in o]
    assert said == [
        ("The advocate of SEAT1 cited R0006, which lies outside its material (its write-up was not shown its text); it "
         "counts as before."),
        ("The comparator cited R0001 and R0006, which lie outside its material (its write-up was not shown their text); "
         "they count as before.")]


def test_with_one_advocate_heard_there_is_no_order(projects, findings, tmp_path):
    rep = _replay(**{"decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json",
                     "decide:brief:SEAT1": "not json", "decide:brief:SEAT1#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert not decision.get("order") and any("not heard" in o for o in objs)
    assert decision["unheard"] == ["SEAT1", "SEAT2"]
    text = decide.decision_text(decision)  # the answer's writer is still told who was not heard, and that no order exists
    assert "Not heard" in text and "circuit 1" in text and "circuit 2" in text and "no order" in text.lower()
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "Not heard" in md and "no order" in md.lower()


def _tags(tmp_path):
    return [json.loads(line)["tag"] for line in (tmp_path / "runs" / "d" / "llm_calls.jsonl").read_text().splitlines()]


def test_a_roles_write_up_is_shown_each_result_as_far_as_its_thread_was(projects, findings, tmp_path, monkeypatch):
    """A3. A figure the thread read is in front of its write-up. It used to be cut at 900 characters, and readings
    came back "silent" because the rows they needed lay past the cut."""
    from mechanist import tools
    long = "B cell as % of all cells:\n" + "\n".join(f"row {n}: donor value {n}.5" for n in range(110))
    assert 2500 < len(long) < 3500 and long.index("row 100:") > 900
    monkeypatch.setattr(tools.Toolbox, "lineage_share", lambda self, lineage: (long, {}, []))
    r, ctx = _runner(projects, tmp_path, _replay())
    seen, real = {}, agents.role_readout

    def spy(llm, tag, system, user, key=None, **kw):
        seen.setdefault(tag, user)
        return real(llm, tag, system, user, key, **kw)
    monkeypatch.setattr(agents, "role_readout", spy)
    r._decide(ctx, CIRCS, ENTRIES, {}, [])
    for tag in ("decide:brief:SEAT1", "decide:reading:comparator", "decide:challenge"):
        assert "row 100: donor value 100.5" in seen[tag] and "TRUNCATED" not in seen[tag]


def test_a_readers_write_up_is_shown_every_paper_of_a_search(projects, findings, tmp_path, monkeypatch):
    """E13 (b). A search of twelve papers runs past the 3,500 characters other results are cut at; the clinician's
    write-up is shown its last paper. On p061 the one report of patients responding was the sixth paper of eight."""
    from mechanist.records import ToolResult
    search = "12 shown:\n" + "\n".join(
        f'PMID {1000 + i} (2024) Paper {i}\n  "{"Alpha was measured in the stroma of every patient. " * 8}"\n'
        f'  "Outcome {i}: the patients responded."' for i in range(12))
    assert 5500 < len(search) < 7000
    old = ToolResult(id="R0000", tool="literature_search", args={"query": "kinase inhibitor"}, ok=True, summary=search,
                     data={"papers": []})
    rep = _replay(**{"decide:Q06": [_call("lineage_share", lineage="B cell"),
                                    _answer("A kinase inhibitor is reported to work (R0026, R0000).", ["R0026", "R0000"])]})
    r, ctx = _runner(projects, tmp_path, rep)
    seen, real = {}, agents.role_readout

    def spy(llm, tag, system, user, key=None, **kw):
        seen.setdefault(tag, user)
        return real(llm, tag, system, user, key, **kw)
    monkeypatch.setattr(agents, "role_readout", spy)
    r._decide(ctx, CIRCS, ENTRIES, {"R0000": old}, [])
    shown = seen["decide:reading:clinician"]
    assert "[R0000] literature_search: 12 shown:" in shown and "Outcome 11: the patients responded." in shown
    assert "TRUNCATED" not in shown


def test_each_reader_is_written_up_three_times_and_found_evidence_is_kept(projects, findings, tmp_path):
    """A4. The first write-up was silent on SEAT2; the second found it in the data, and code checked it."""
    rep = _replay(**{"decide:reading:comparator:draw2": json.dumps({"readings": [
        {"key": "SEAT2", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0016"]},
        {"key": "SEAT1", "aspect": "involved", "reading": "silent", "text": "nothing either way", "by": "data", "ids": []}]})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = {(x["key"], x["aspect"]): x for x in decision["readings"] if x["reader"] == "comparator"}
    assert (got[("SEAT2", "involved")]["reading"], got[("SEAT2", "involved")]["counts"], got[("SEAT2", "involved")]["draw"]) == ("for", True, 2)
    assert (got[("SEAT1", "involved")]["reading"], got[("SEAT1", "involved")]["draw"]) == ("for", 1)  # not displaced by a later silence
    assert sorted(t for t in _tags(tmp_path) if t.startswith("decide:reading:comparator")) == [
        "decide:reading:comparator", "decide:reading:comparator:draw2", "decide:reading:comparator:draw3"]
    assert any("The clinician's readings could not be read" in o for o in objs)  # none of its three write-ups
    # one write-up, as before the rule, when the setting says so
    r1, ctx1 = _runner(projects, tmp_path / "one", rep, decide_reads=1)
    d1, _res, _objs = r1._decide(ctx1, CIRCS, ENTRIES, {}, [])
    assert not any((x["key"], x["aspect"]) == ("SEAT2", "involved") for x in d1["readings"])


def test_first_place_is_asked_again_and_is_firm_when_every_asking_agrees(projects, findings, tmp_path):
    r, ctx = _runner(projects, tmp_path, _replay(**_again()))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 6, "won": {"SEAT3": 6, "SEAT1": 0}, "firm": True, **FIRST}
    assert sorted((d["a"], d["b"]) for d in decision["confirm"]) == [("SEAT1", "SEAT3")] * 2 + [("SEAT3", "SEAT1")] * 2
    assert len(decision["decisions"]) == 6  # the confirming replies are kept apart: the order is the first askings'
    assert sorted(t for t in _tags(tmp_path) if ":again" in t) == [
        "decide:pair:SEAT1:SEAT3:again1", "decide:pair:SEAT1:SEAT3:again2",
        "decide:pair:SEAT3:SEAT1:again1", "decide:pair:SEAT3:SEAT1:again2"]
    assert not any("not separated" in o or "not confirmed" in o or "left out" in o for o in objs)
    # no confirming askings when the setting says none: nothing was confirmed, and nothing is said about first place
    r0, ctx0 = _runner(projects, tmp_path / "none", _replay(), decide_confirm=0)
    d0, _res, objs0 = r0._decide(ctx0, CIRCS, ENTRIES, {}, [])
    assert d0["first"] == {} and d0["confirm"] == []
    assert not any("First place" in o for o in objs0)
    assert "First place" not in decide.decision_text(d0) and "FIRST PLACE" not in decide.decision_text(d0)
    assert "First place" not in "\n".join(report.decision_section({"ruled_out": {"decision": d0}}))


def test_a_backend_that_gives_the_same_reply_every_time_confirms_nothing(projects, findings, tmp_path):
    """A7, L4. The replay backend answers a confirming asking with the standing reply, word for word: four askings
    that are one. "Firm in all 6" would be untrue, so nothing is said about first place and an objection says why."""
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert len(decision["confirm"]) == 4 and decision["first"] == {}
    assert any("First place was not confirmed" in o and "4 confirming replies" in o
               and "4 repeated an earlier reply word for word" in o for o in objs)
    assert not any("not separated" in o for o in objs)
    assert "First place" not in decide.decision_text(decision)


def test_a_confirming_reply_that_could_not_be_read_is_left_out_and_said(projects, findings, tmp_path):
    """A7. One reply in six stopped or unusable: the five that were read all named the leader, so first place is
    firm, and the objection says one was not read. It used to turn 5 of 5 into "not separated"."""
    rep = _replay(**{**_again(), "decide:pair:SEAT1:SEAT3:again2": "not json",
                     "decide:pair:SEAT1:SEAT3:again2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 5, "won": {"SEAT3": 5, "SEAT1": 0}, "firm": True,
                                 **FIRST, "unread": 1}
    assert any("left out of the count of first place" in o and "1 gave no choice (unreadable, or naming neither of the two)" in o for o in objs)
    assert not any("not separated" in o for o in objs)
    assert "Left out of this count: 1 reply that gave no choice (unreadable, or naming neither of the two)." in decide.decision_text(decision)


def test_one_asking_the_other_way_leaves_the_top_two_not_separated_and_the_answer_is_told(projects, findings, tmp_path,
                                                                                         monkeypatch):
    """A7. The PI chose in every asking; code declares the close call, and the order is left as the first askings
    gave it."""
    rep = _untied(**{**_again(), "decide:pair:SEAT1:SEAT3:again2": _pair(1, ["data_for"])})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 6, "won": {"SEAT3": 5, "SEAT1": 1}, "firm": False, **FIRST}
    assert decision["order"] == ["SEAT3", "SEAT1", "SEAT2"] and decision["wins"] == {"SEAT1": 1, "SEAT2": 0, "SEAT3": 2}
    assert any("not separated" in o and "5 of 6" in o for o in objs)
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    assert "FIRST PLACE IS NOT SEPARATED" in seen["user"] and "in 5 of 6" in seen["user"] and "circuit 1 in 1 of 6" in seen["user"]
    assert "FIRST PLACE IS NOT SEPARATED" in agents.DECISION_BLOCK  # the answer's writer is told what to do with it


def test_the_confirming_askings_see_the_challengers_test_when_it_is_about_that_pair(projects, findings, tmp_path, monkeypatch):
    rep = _untied(**{
        "decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t", "result": "for_rival",
                                        "text": "the rival's signal is there", "ids": ["R0027"], "control": CONTROL}),
        "decide:pair2:SEAT3:SEAT1": _pair(2, ["data_for"]), "decide:pair2:SEAT1:SEAT3": _pair(1, ["data_for"]),
        **_again("decide:pair2", "SEAT1", "SEAT3", ("data_for",))})
    r, ctx = _runner(projects, tmp_path, rep)
    seen, real = {}, agents.decide_pair

    def spy(llm, tag, user, draw=0):
        seen[tag] = user
        return real(llm, tag, user, draw=draw)
    monkeypatch.setattr(agents, "decide_pair", spy)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["order"][:2] == ["SEAT1", "SEAT3"]
    assert decision["first"] == {"pair": ["SEAT1", "SEAT3"], "askings": 6, "won": {"SEAT1": 6, "SEAT3": 0}, "firm": True, **FIRST}
    again = [t for t in _tags(tmp_path) if ":again" in t]
    assert len(again) == 4 and all(t.startswith("decide:pair2:") for t in again)  # asked as the pair last stood
    # the test itself is in front of the PI in each confirming asking, as it was when the pair was reopened
    assert "THE CHALLENGER'S TEST (it counts)" in seen["decide:pair2:SEAT1:SEAT3"]
    assert all("THE CHALLENGER'S TEST (it counts)" in seen[t] and "the rival's signal is there" in seen[t] for t in again)
    assert "THE CHALLENGER'S TEST" not in seen["decide:pair:SEAT1:SEAT3"]


def test_a_write_up_that_could_not_be_read_is_said_even_when_another_was(projects, findings, tmp_path):
    """A4. One of the comparator's three write-ups is unusable: its readings come from the other two, and the
    objection says how many could not be read. It used to be said only when all of them failed."""
    rep = _replay(**{"decide:reading:comparator:draw2": "not json", "decide:reading:comparator:draw2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert any(x["reader"] == "comparator" and x["counts"] for x in decision["readings"])
    assert any("1 of the comparator's 3 write-ups could not be read" in o for o in objs)
    assert any("The clinician's readings could not be read: none of its 3 write-ups could be" in o for o in objs)
    assert not any("timeline's 3 write-ups" in o for o in objs)  # all three were read; they held no reading


def test_a_reading_that_does_not_count_is_said_even_when_another_write_up_has_one_that_does(projects, findings, tmp_path):
    """A4. Pooling keeps the reading that counts; the refusal of the other one is still an objection."""
    rep = _replay(**{"decide:reading:comparator:draw2": json.dumps({"readings": [
        {"key": "SEAT3", "aspect": "specific", "reading": "for", "text": "present", "by": "data", "ids": ["R0016"]}]})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    kept = [x for x in decision["readings"] if (x["reader"], x["key"], x["aspect"]) == ("comparator", "SEAT3", "specific")]
    assert [(x["reading"], x["counts"]) for x in kept] == [("for", True)]  # the "against" without a control is not kept
    said = [o for o in objs if o.startswith("SEAT3 comparator specific (against) does not count")]
    assert len(said) == 1  # said once, though two write-ups gave it


def test_an_advocate_whose_write_up_cannot_be_used_is_written_up_again(projects, findings, tmp_path):
    """A3, L4. One unusable write-up does not silence an advocate: the next is a fresh draw, and the first one heard
    is the brief. A reply in JSON that only says the write-up was not produced says nothing."""
    good = _replay()["decide:brief:SEAT2"]
    rep = _replay(**{"decide:brief:SEAT2": json.dumps({"status": "not_produced", "note": "the write-up was stopped"}),
                     "decide:brief:SEAT2:draw2": good})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == [] and decision["order"] == ["SEAT3", "SEAT1", "SEAT2"]
    assert decision["briefs"]["SEAT2"]["steps"][0]["step"] == "T cells act" and len(decision["decisions"]) == 6
    tags = _tags(tmp_path)
    assert sorted({t for t in tags if t.startswith("decide:brief:SEAT2")}) == ["decide:brief:SEAT2", "decide:brief:SEAT2:draw2"]
    assert [t for t in tags if t.startswith("decide:brief:SEAT1")] == ["decide:brief:SEAT1"]  # heard at once: written up once
    assert any("SEAT2" in o and "write-up 2" in o for o in objs)


def test_first_place_is_open_while_an_advocate_was_never_heard(projects, findings, tmp_path):
    """A7. Every write-up of SEAT2's advocate is unusable: SEAT2 was compared with nothing, so first place holds
    only among the two compared, however that pair's askings went."""
    rep = _replay(**{**_again(), "decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["SEAT2"] and decision["order"] == ["SEAT3", "SEAT1"]
    assert {t for t in _tags(tmp_path) if t.startswith("decide:brief:SEAT2") and "#" not in t} == {
        "decide:brief:SEAT2", "decide:brief:SEAT2:draw2", "decide:brief:SEAT2:draw3"}
    assert any(o.startswith("The advocate of SEAT2 was not heard: none of its 3 write-ups could be used") for o in objs)
    assert any(o.startswith("First place is open: SEAT2 was not compared, so SEAT3 is first only among the 2 of the 3") for o in objs)
    text = decide.decision_text(decision)
    assert "FIRST PLACE IS OPEN: 2 of the 3 seated mechanisms were compared" in text and "First place is firm" not in text
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**First place is open.**" in md and "First place is firm" not in md


def test_a_pi_that_names_neither_gave_no_choice_and_is_left_out(projects, findings, tmp_path):
    """A1, A7, third cold review 1.1, 3.1. The form has no field in which to abstain. A reply that names neither, or
    gives something that is not one of the two seats, also when asked once more, is left out and said; the five
    that chose still decide first place."""
    for i, winner in enumerate(("neither", "Mechanism 3")):
        off = json.dumps({"winner": winner, "basis": ["story"], "why": "These two cannot be separated.", "flip": "x"})
        rep = _replay(**{**_again(), "decide:pair:SEAT1:SEAT3:again2": off, "decide:pair:SEAT1:SEAT3:again2#retry": off})
        r, ctx = _runner(projects, tmp_path / str(i), rep)
        decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
        assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 5, "won": {"SEAT3": 5, "SEAT1": 0}, "firm": True,
                                     **FIRST, "unread": 1}, winner
        assert any(o.startswith("1 reply about SEAT3 and SEAT1 was left out of the count of first place: 1 gave no choice")
                   for o in objs) and not any("not separated" in o for o in objs), winner


def test_a_pi_that_names_the_rival_off_the_form_is_counted(projects, findings, tmp_path):
    """A7, fourth cold review 1b. "Mechanism 1" in the asking with SEAT1 in the first seat names SEAT1, the leader's
    rival: it is an asking the rival won, so first place is not separated (it was dropped, and came out firm)."""
    off = json.dumps({"winner": "Mechanism 1", "basis": ["story"], "why": "It explains the lesion more completely.", "flip": "x"})
    rep = _untied(**{**_again(), "decide:pair:SEAT1:SEAT3:again2": off})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 6, "won": {"SEAT3": 5, "SEAT1": 1}, "firm": False,
                                 **FIRST, "story_alone": 1}
    assert any(o.startswith("First place is not separated between SEAT3 and SEAT1") for o in objs)
    assert not any("gave no choice" in o for o in objs)
    assert [t for t in _tags(tmp_path) if t.startswith("decide:pair:SEAT1:SEAT3:again2")] == ["decide:pair:SEAT1:SEAT3:again2"]  # no retry


def test_a_write_up_with_nothing_left_once_checked_is_written_up_again(projects, findings, tmp_path):
    """A3, A7, third cold review 3.2. A write-up whose only content is a sentence with a number its sources lack is
    read, and nothing is left of it once checked. That is as unusable as one that cannot be read: the next draw is
    asked for, and with none usable the mechanism is not heard (it used to be ranked last on an empty brief)."""
    empty = json.dumps({"version": "The signal is 87123 fold higher in the disease.", "steps": [], "data_for": []})
    good = _replay()["decide:brief:SEAT2"]
    r, ctx = _runner(projects, tmp_path / "one", _replay(**{"decide:brief:SEAT2": empty, "decide:brief:SEAT2:draw2": good}))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == [] and decision["briefs"]["SEAT2"]["version"] == "T loop"
    assert any(o == "The advocate's brief for SEAT2 is write-up 2: the 1 before it could not be used." for o in objs)
    r3, ctx3 = _runner(projects, tmp_path / "all", _replay(**{**_again(), "decide:brief:SEAT2": empty}))
    d3, _res, objs3 = r3._decide(ctx3, CIRCS, ENTRIES, {}, [])
    assert d3["unheard"] == ["SEAT2"] and d3["order"] == ["SEAT3", "SEAT1"]
    assert all("SEAT2" not in (d["a"], d["b"]) for d in d3["decisions"])  # it lost no pair on an empty brief
    assert any(o.startswith("The advocate of SEAT2 was not heard: none of its 3 write-ups could be used") for o in objs3)
    assert "because no write-up of its advocate could be used" in decide.decision_text(d3)
    # fourth cold review 1a: the same with a step whose only sentence carries such a number (a placeholder is no step)
    step = json.dumps({"version": "The signal is 87123 fold higher.", "data_for": [],
                       "steps": [{"step": "Ligand rises 87123 fold in stroma.", "known_by": "argued"}]})
    r4, ctx4 = _runner(projects, tmp_path / "step", _replay(**{"decide:brief:SEAT2": step, "decide:brief:SEAT2:draw2": good}))
    d4, _res, objs4 = r4._decide(ctx4, CIRCS, ENTRIES, {}, [])
    assert d4["unheard"] == [] and d4["briefs"]["SEAT2"]["version"] == "T loop"
    assert any(o == "The advocate's brief for SEAT2 is write-up 2: the 1 before it could not be used." for o in objs4)
    r5, ctx5 = _runner(projects, tmp_path / "one_read", _replay(**{"decide:brief:SEAT2": step}), decide_reads=1)
    d5, _res, objs5 = r5._decide(ctx5, CIRCS, ENTRIES, {}, [])
    assert d5["unheard"] == ["SEAT2"]
    assert ("The advocate of SEAT2 was not heard: its write-up could not be used (unreadable, or nothing left once checked). "
            "SEAT2 is not ranked and stays a candidate.") in objs5


def test_a_challenger_whose_write_up_cannot_be_read_is_said_as_that(projects, findings, tmp_path):
    """L4, third cold review 1.2. The challenger is written up once. When that reply cannot be read the challenge does
    not count, and the objection says the write-up could not be read, not that it "names no rival"."""
    rep = _replay(**{**_again(), "decide:challenge": "not json", "decide:challenge#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["challenge"]["counts"] is False
    assert "The challenger's write-up could not be read: the challenge to SEAT3 does not count." in objs
    assert not any("names no rival" in o for o in objs)
    # fourth cold review 4: the saved challenge says the same, and the writer and the report are told
    assert decision["challenge"]["note"] == "the challenger's write-up could not be read"
    assert "was made: the challenger's write-up could not be read." in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**The challenger's test.** None was made: the challenger's write-up could not be read." in md


def test_open_and_nothing_confirmed_lists_the_first_and_does_not_call_it_first(projects, findings, tmp_path):
    """A7, fourth cold review 3a. SEAT2 never heard, and the replay backend gives each confirming asking the standing
    reply back word for word, so nothing was confirmed: the objection says "is listed first", in step with "The
    decision says nothing about first place"."""
    rep = _replay(**{"decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["SEAT2"] and decision["first"] == {}
    assert any("The decision says nothing about first place." in o for o in objs)
    assert any(o.startswith("First place is open: SEAT2 was not compared, so SEAT3 is listed first only among the 2 of the 3")
               for o in objs)
    assert not any("is first only among" in o for o in objs)
    assert "is listed first only among the 2 compared" in decide.decision_text(decision)


def test_open_and_not_separated_together_name_no_single_first(projects, findings, tmp_path):
    """A7, third cold review 7.1. SEAT2 never heard, and the pair that was compared split when asked again."""
    rep = _untied(**{**_again(first="SEAT1", second="SEAT3"), "decide:brief:SEAT2": "not json",
                     "decide:brief:SEAT2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["SEAT2"] and decision["first"]["firm"] is False
    assert any(o.startswith("First place is open: SEAT2 was not compared, so SEAT3 and SEAT1 lead only among the 2 of the 3")
               for o in objs)
    assert not any("is first only among" in o for o in objs)
    assert "is first only among" not in decide.decision_text(decision)


def test_the_objections_about_first_place_are_written_from_the_counts(projects, findings, tmp_path):
    """Second cold review 6, 8, 9. The unread replies are counted over all replies of the pair, not as confirming
    replies; one reply "was" left out; and askings won on argument alone are said where first place is not separated."""
    bad = {f"decide:pair:{a}:{b}{x}{y}": "not json" for a, b in (("SEAT1", "SEAT3"), ("SEAT3", "SEAT1"))
           for x in (":again1", ":again2") for y in ("", "#retry")}
    rep = _replay(**{**bad, "decide:pair:SEAT1:SEAT3": "not json", "decide:pair:SEAT1:SEAT3#retry": "not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    _decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert any("First place was not confirmed" in o and "none of the 4 confirming replies" in o
               and "of all the replies about that pair, 5 gave no choice (unreadable, or naming neither of the two)" in o for o in objs)
    one = _replay(**{**_again(), "decide:pair:SEAT1:SEAT3:again2": "not json", "decide:pair:SEAT1:SEAT3:again2#retry": "no"})
    r1, ctx1 = _runner(projects, tmp_path / "one", one)
    _d1, _res, objs1 = r1._decide(ctx1, CIRCS, ENTRIES, {}, [])
    assert any(o.startswith("1 reply about SEAT3 and SEAT1 was left out of the count of first place: 1 gave no choice (unreadable, or naming neither of the two).") for o in objs1)
    story = _untied(**_again(first="SEAT1", second="SEAT3", basis=("story",)))
    r2, ctx2 = _runner(projects, tmp_path / "story", story)
    d2, _res, objs2 = r2._decide(ctx2, CIRCS, ENTRIES, {}, [])
    assert d2["first"]["won"] == {"SEAT3": 2, "SEAT1": 4} and d2["first"]["story_alone"] == 4
    assert any("First place is not separated" in o and "4 of them rested on argument alone" in o for o in objs2)


# ---- the whole-branch cold review (18 Nov): two fresh reviewers of `git diff ship..roles` ----
THIRD = {"id": "N03", "kind": "hypothesis", "claim": "A nerve to mast cell relay", "standing": "candidate",
         "verdict": "not_shown", "because": "not tested", "tests": []}


def _spy_pairs(monkeypatch):
    seen, real = {}, agents.decide_pair

    def spy(llm, tag, user, draw=0):
        seen[tag] = user
        return real(llm, tag, user, draw=draw)
    monkeypatch.setattr(agents, "decide_pair", spy)
    return seen


def _no_choice(rep, *pairs):
    """Replies that cannot be read, also when asked once more, for these pairs (every pair when none is named)."""
    for k in [k for k in rep if k.startswith("decide:pair:")]:
        if not pairs or tuple(k.split(":")[2:4]) in pairs or tuple(k.split(":")[2:4])[::-1] in pairs:
            rep[k] = "not json"
    rep["decide:pair"] = "still not json"  # the retry of a pair with no reply of its own
    return rep


def test_a_seating_reply_that_cannot_be_read_is_asked_for_again(projects, findings, tmp_path):
    """A2 (review, finding 3). One unreadable seating reply used to seat every standing mechanism as "other", in
    silence: the mechanism the bench backs lost its standing, and with the seats full its seat."""
    rep = _replay(**{"decide:seat": "not json", "decide:seat#retry": "still not json",
                     "decide:seat:draw2": _replay()["decide:seat"]})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["contenders"][2]["entry"] == "N02" and decision["contenders"][2]["rests_on"] == "bench"
    assert "decide:seat:draw2" in _tags(tmp_path)
    assert any("seating is draw 2" in o for o in objs)  # a draw may hold two replies (its one retry)


def test_a_seating_that_was_never_read_is_said_with_the_mechanisms_it_left_as_other(projects, findings, tmp_path):
    """A2 (review, finding 3). A seat given without the seating call is never silent."""
    rep = _replay(**{"decide:seat": "not json", "decide:seat#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["contenders"][2]["rests_on"] == "other"
    said = [o for o in objs if "seating" in o and "could not be read" in o]
    assert len(said) == 1 and "N02" in said[0] and "The alpha to stroma to chemokine loop" in said[0] and "3 draws" in said[0]
    assert sorted(t for t in _tags(tmp_path) if t.startswith("decide:seat") and "#" not in t) == [
        "decide:seat", "decide:seat:draw2", "decide:seat:draw3"]
    # with the seats full, the mechanism the bench backs is then not seated at all: the objection is the only trace
    r2, ctx2 = _runner(projects, tmp_path / "full", rep, decide_contenders=2)
    d2, _res, objs2 = r2._decide(ctx2, CIRCS, ENTRIES, {}, [])
    assert [u["entry"] for u in d2["unseated"]] == ["N02"]
    assert any("seating" in o and "could not be read" in o and "N02" in o for o in objs2)


def test_a_mechanism_the_seating_reply_left_out_is_named(projects, findings, tmp_path):
    """A2 (review, finding 3). The reply seats N02 and says nothing of N03."""
    r, ctx = _runner(projects, tmp_path, _replay(), decide_contenders=3)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES + [THIRD], {}, [])
    assert [u["entry"] for u in decision["unseated"]] == ["N03"]
    assert any("seating reply left out" in o and "N03" in o and "A nerve to mast cell relay" in o and "N02" not in o
               for o in objs)


def test_an_entry_the_seating_reply_gives_two_rows_keeps_the_first_and_says_so(projects, findings, tmp_path):
    """A2 (whole-branch review, 4 Dec). The reply had a second row for N02, with the id in lower case: the later row
    was the one read and nothing was said, where a reader's later row for one mechanism and aspect is not read (A4).
    The first row sits N02 on its own; the later one would merge it into circuit 2 and take its advocate away."""
    seat = json.loads(_replay()["decide:seat"])
    seat["seats"].append({"id": "n02", "same_as": 2, "rests_on": "other", "passage": ""})
    got = agents.seat(LoggedLLM(Replay({"s": json.dumps(seat)}), tmp_path), "s", "user")
    assert got["seats"] == {"N02": seat["seats"][0]} and got["later"] == [seat["seats"][1]]
    r, ctx = _runner(projects, tmp_path / "run", _replay(**{"decide:seat": json.dumps(seat)}))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["contenders"][2]["entry"] == "N02" and decision["contenders"][1]["entries"] == []
    assert [o for o in objs if "rows for" in o] == [
        ('The seating reply has 2 rows for N02: the first is the one read, and the one after it was not (given there: '
         'same as "2", rests on "other").')]
    assert decide.seating_repeats([{"id": "N03", "same_as": 0}, {"id": "n03 ", "same_as": 1, "rests_on": "bench"}]) == [
        ('The seating reply has 3 rows for N03: the first is the one read, and the 2 after it were not (given there: '
         'same as "0", rests on ""; same as "1", rests on "bench").')]
    # rows that name no entry are no two rows for one entry: nothing is said of an entry "NONE"
    seat["seats"] = seat["seats"][:1] + [{"same_as": 1, "rests_on": "other"}, {"id": "", "same_as": 2}, {"id": None}]
    got = agents.seat(LoggedLLM(Replay({"t": json.dumps(seat)}), tmp_path / "t"), "t", "user")
    assert "later" not in got and got["seats"]["N02"] == seat["seats"][0]


def test_a_same_as_that_names_no_circuit_is_said(projects, findings, tmp_path):
    """A2 (second review, B C3). The reply calls N02 the same as "2 (T cell loop)": that is no number, so nothing is
    merged (a merge takes the advocate away), N02 sits beside circuit 2, and the objections say what was written."""
    seat = json.loads(_replay()["decide:seat"])
    seat["seats"][0]["same_as"] = "2 (T cell loop)"
    r, ctx = _runner(projects, tmp_path, _replay(**{"decide:seat": json.dumps(seat)}))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["contenders"][2]["entry"] == "N02" and decision["contenders"][1]["entries"] == []
    assert [o for o in objs if '"same as"' in o] == [
        ('The seating reply\'s "same as" for N02 ("2 (T cell loop)") names no seated circuit, so it was not merged into '
         "one and is placed as a mechanism of its own.")]
    # "rank 2" is the seating prompt's own word for it: merged, and nothing to say
    seat["seats"][0]["same_as"] = "rank 2"
    r2, ctx2 = _runner(projects, tmp_path / "b", _replay(**{"decide:seat": json.dumps(seat)}))
    d2, _res, objs2 = r2._decide(ctx2, CIRCS, ENTRIES, {}, [])
    assert d2["contenders"][1]["entries"] == ["N02"] and len(d2["contenders"]) == 2
    assert not any('"same as"' in o for o in objs2)


def test_first_place_remains_open_is_a_hedge_unless_the_decision_left_it_open(projects, findings, tmp_path, monkeypatch):
    """A7 (second review, A 2.2, B S2). The answer's check is told whether the decision left first place unsettled."""
    said = {"answers": [_ans("Does the loop drive it?", "The alpha loop is listed first, but first place remains open.")],
            "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: said)
    hedges = "A1 hedges instead of betting on the top-ranked answer."
    rep = _untied(**{**_again(), "decide:pair:SEAT1:SEAT3:again2": _pair(1, ["data_for"])})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["first"]["firm"] is False  # the top two were not separated
    assert hedges not in r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)[2]
    firm = {**decision, "first": {**decision["first"], "firm": True}}
    assert hedges in r._answer_question(ctx, CIRCS, ENTRIES, {}, firm)[2]
    assert hedges in r._answer_question(ctx, CIRCS, ENTRIES, {}, None)[2]  # no decision was made


def test_the_seating_call_is_made_when_there_is_no_circuit(projects, findings, tmp_path):
    """A2 (review, finding 3). Without a circuit the seating was skipped: nothing was seated on the bench results."""
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, _objs = r._decide(ctx, [], [THIRD] + ENTRIES, {}, [])
    assert "decide:seat" in _tags(tmp_path)
    assert [(c["entry"], c["rests_on"]) for c in decision["contenders"]] == [("N02", "bench"), ("N03", "other")]


def test_with_fewer_than_two_seated_no_decision_is_made_and_it_is_said(projects, findings, tmp_path):
    """A2 (review, finding 3). One circuit and no standing mechanism: nothing to compare, and the run says so."""
    r, ctx = _runner(projects, tmp_path, {})
    decision, res, objs = r._decide(ctx, CIRCS[:1], ENTRIES[:1], {}, [])
    assert (decision, res) == ({}, []) and len(objs) == 1
    assert "No decision was made" in objs[0] and "fewer than two" in objs[0]


def test_the_pi_is_shown_no_seat_label_and_the_challengers_test_in_words(projects, findings, tmp_path, monkeypatch):
    """A6, Q8 (review, finding 4). A role's sentence that names a seat reaches the PI as "mechanism 1" or
    "mechanism 2" for the two in front of it and by name for any other; the counted challenge is put in sentences."""
    import re
    rep = _replay(**{
        "decide:reading:comparator": json.dumps({"readings": [
            {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "SEAT1 is present where SEAT3 is not.",
             "by": "data", "ids": ["R0016"]}]}),
        "decide:challenge": json.dumps({"rival": "SEAT1", "observation": "SEAT1 predicts a signal that SEAT3 does not.",
                                        "test": "t", "result": "for_rival", "text": "the rival's signal is there",
                                        "ids": ["R0027"], "control": CONTROL}),
        "decide:pair2:SEAT3:SEAT1": _pair(2, ["data_for"]), "decide:pair2:SEAT1:SEAT3": _pair(1, ["data_for"])})
    r, ctx = _runner(projects, tmp_path, rep)
    seen = _spy_pairs(monkeypatch)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["challenge"]["counts"] is True and len(seen) >= 8
    assert [t for t, u in seen.items() if re.search(rf"(?i){decide.SEAT}[ -]?\d", u)] == []
    assert "mechanism 1 is present where mechanism 2 is not." in seen["decide:pair:SEAT1:SEAT3"]
    assert "mechanism 2 is present where mechanism 1 is not." in seen["decide:pair:SEAT3:SEAT1"]
    assert 'mechanism 1 is present where "The alpha to stroma to chemokine loop" is not.' in seen["decide:pair:SEAT1:SEAT2"]
    again = seen["decide:pair2:SEAT3:SEAT1"]  # the leader in the first seat, the rival the test was made for in the second
    assert "THE CHALLENGER'S TEST (it counts)" in again and "the rival's signal is there" in again
    assert "aimed at mechanism 1" in again and "The result went for mechanism 2" in again and "(R0027)" in again
    assert "mechanism 2 predicts a signal that mechanism 1 does not." in again
    assert "for_rival" not in again and '"rival"' not in again and '"counts"' not in again


def test_when_no_pair_is_won_no_order_is_decided_and_nothing_follows(projects, findings, tmp_path):
    """A7 (review, finding 6). Every pair undecided: the seating order used to be given as the decided order, its
    first seat as the leader, a challenger aimed at it and "first place" asked again."""
    r, ctx = _runner(projects, tmp_path, _no_choice(_replay()))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["order"] == [] and "leader" not in decision
    assert decision["wins"] == {"SEAT1": 0, "SEAT2": 0, "SEAT3": 0} and len(decision["decisions"]) == 6
    assert decision["challenge"] == {} and not decision.get("confirm") and not decision.get("first")
    assert [q["id"] for q in decision["questions"]] == [f"Q{n:02d}" for n in range(1, 7)]  # no challenger thread
    assert not [t for t in _tags(tmp_path) if ":again" in t or t.startswith(("decide:challenge", "decide:Q07"))]
    assert any("No pair was won" in o and "no order was decided" in o for o in objs)
    assert sum("undecided (no order from this pair)" in o for o in objs) == 3
    assert decide.place_entries(ENTRIES, decision)[1]["place"] == {"place": None, "of": 0, "heard": True}
    assert "none of the 3 pairs put to the PI was won" in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "none of the 3 pairs put to the PI was won" in md and "| 1 |" not in md


def test_three_level_at_the_top_are_not_asked_again_and_no_first_place_is_stated(projects, findings, tmp_path):
    """A7 (second review, 1.1). A circle: each of the three won one pair. Asking the first two of the list again
    could call first place "firm" between two of three that the pairs did not order."""
    rep = _untied(**{"decide:pair:SEAT1:SEAT3": _pair(2, ["bench"]), "decide:pair:SEAT3:SEAT1": _pair(1, ["bench"]),
                     "decide:pair:SEAT2:SEAT3": _pair(1, ["story"]), "decide:pair:SEAT3:SEAT2": _pair(2, ["story"]),
                     "decide:challenge": json.dumps({"rival": "SEAT2", "observation": "o", "test": "t", "result": "not_run",
                                                     "text": "", "ids": []})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["wins"] == {"SEAT1": 1, "SEAT2": 1, "SEAT3": 1}
    assert decision["order"] == ["SEAT1", "SEAT2", "SEAT3"] and decision["level"] == [["SEAT1", "SEAT2", "SEAT3"]]
    assert decision["confirm"] == [] and decision["first"] == {} and not [t for t in _tags(tmp_path) if ":again" in t]
    assert any("First place is level among SEAT1, SEAT2, SEAT3" in o and "was not asked again" in o for o in objs)
    placed = decide.place_entries(ENTRIES, decision)
    assert placed[1]["place"] == {"place": 1, "of": 3, "level": [1, 3]}
    text = decide.decision_text(decision)
    assert text.count("\n1=. ") + text.startswith("1=. ") == 3 and "First place is firm" not in text
    # A5 (9 Dec 2026): none of the three led, so none is saved as the leader and the challenge is said as that
    assert "leader" not in decision and decision["challenge"]["level"] == ["SEAT2", "SEAT3"]
    assert ("The challenge to SEAT1 does not count: the test was not run. No mechanism led at the time: SEAT1 was "
            "level with SEAT2 and SEAT3 (the pairs had not ordered them), and the challenger was aimed at SEAT1 because "
            "it was listed first among them.") in objs
    assert "is level with SEAT2 and SEAT3 (the pairs did not order them)" in " ".join(decision["questions"][-1]["text"].split())


def test_at_a_level_top_the_challenger_tests_the_first_listed_and_nothing_calls_it_the_leader(projects, findings,
                                                                                              tmp_path, monkeypatch):
    """A5 (9 Dec 2026). SEAT1 and SEAT3 split their own pair and each won its pair with SEAT2: level at the top, no
    leader. The challenger is aimed at SEAT1, the first-listed of the two; its prompt names the one level with it;
    the write-up's prompt, the objection, the answer's writer and the report say they were level when the test ran;
    and the decision saves no leader. Until then every one of these called SEAT1 the leader."""
    seen, real = {}, agents.role_readout

    def spy(llm, tag, system, user, key=None, **kw):
        seen[tag] = (system, user)
        return real(llm, tag, system, user, key, **kw)
    monkeypatch.setattr(agents, "role_readout", spy)
    split = {"decide:pair:SEAT1:SEAT3": _pair(1, ["data_for"]), "decide:pair:SEAT3:SEAT1": _pair(1, ["bench"]),
             "decide:challenge": json.dumps({"rival": "SEAT3", "observation": "o", "test": "t", "result": "against_leader",
                                             "text": "flat", "ids": ["R0027"]})}
    r, ctx = _runner(projects, tmp_path, _untied(**split))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["order"] == ["SEAT1", "SEAT3", "SEAT2"] and decision["level"] == [["SEAT1", "SEAT3"]]
    ch = decision["challenge"]
    assert (ch["leader"], ch["rival"], ch["level"], ch["counts"]) == ("SEAT1", "SEAT3", ["SEAT3"], False)
    ask = " ".join(decision["questions"][-1]["text"].split())
    assert ask.startswith("Challenger. No mechanism leads. SEAT1: Myeloid loop is level with SEAT3 (the pairs did not "
                          "order them) and is listed first among them: it is the mechanism you test. Its nearest rival is "
                          "SEAT3: The alpha to stroma to chemokine loop")
    assert "leader" not in ask.lower()
    system, user = seen["decide:challenge"]
    assert user.startswith("NO MECHANISM LEADS. THE MECHANISM TESTED: SEAT1, level with SEAT3 when the test ran")
    assert "THE LEADER" not in user and "leading mechanism" not in system and "the mechanism tested" in system
    level = ("No mechanism led at the time: {0} was level with {1} (the pairs had not ordered them), and the challenger "
             "was aimed at {0} because it was listed first among them.")
    note = "a result against the mechanism tested needs a positive control: "
    assert [o for o in objs if o.startswith(f"The challenge to SEAT1 does not count: {note}")
            and o.endswith(level.format("SEAT1", "SEAT3"))]
    assert not any("leader" in o.lower() for o in objs)
    assert "leader" not in decision  # first place: one asking each, so the two are not separated and neither leads
    assert decision["first"]["firm"] is False and decision["first"]["won"] == {"SEAT1": 1, "SEAT3": 1}
    text = decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert level.format("circuit 1", '"The alpha to stroma to chemokine loop"') in text
    assert level.format("Myeloid loop", "The alpha to stroma to chemokine loop") in md
    assert f"It does not count: {note}" in text and f"This moved nothing: {note}" in md
    assert "leader" not in text.lower() and "leader" not in md.lower()
    # level by the first askings, and then every asking of first place names the first-listed: it is first (A7), so
    # the decision saves it as the leader; the challenger's test still ran while the two were level, and says so
    rep = _untied(**{**split, **_again(first="SEAT1", second="SEAT3", basis=("data_for",)),
                     "decide:pair:SEAT3:SEAT1": "not json", "decide:pair:SEAT3:SEAT1#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path / "named", rep)
    named, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert named["level"] == [["SEAT1", "SEAT3"]] and named["first"]["firm"] is True and named["first"]["pair"] == ["SEAT1", "SEAT3"]
    assert named["leader"] == "SEAT1" and named["challenge"]["level"] == ["SEAT3"]
    assert level.format("circuit 1", '"The alpha to stroma to chemokine loop"') in decide.decision_text(named)


def test_of_two_level_at_the_top_the_one_named_in_every_asking_is_listed_first(projects, findings, tmp_path):
    """A7 (9 Dec 2026). SEAT1 and SEAT3 each won its pair with SEAT2, and their own pair was not won (one of its two
    replies could not be read): they are level, and SEAT1, the circuit, is listed first. The reply that was read and
    every confirming reply name SEAT3. SEAT3 is first and is listed first, the record says it was named in every
    asking, the decision saves it as the leader, and an objection says the list was changed and why. Until then the
    decision listed SEAT1 first and said first place was not separated, SEAT1 named in 0 of 5 askings, SEAT3 in 5."""
    lost = {"decide:pair:SEAT3:SEAT1": "not json", "decide:pair:SEAT3:SEAT1#retry": "still not json",
            "decide:challenge": json.dumps({"rival": "SEAT3", "observation": "o", "test": "t", "result": "not_run",
                                            "text": "", "ids": []})}
    r, ctx = _runner(projects, tmp_path, _untied(**{**_again(), **lost}))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["wins"] == {"SEAT1": 1, "SEAT2": 0, "SEAT3": 1}
    assert decision["order"] == ["SEAT3", "SEAT1", "SEAT2"] and decision["level"] == [["SEAT3", "SEAT1"]]
    assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 5, "won": {"SEAT3": 5, "SEAT1": 0}, "firm": True,
                                 **FIRST, "unread": 1}
    assert decision["leader"] == "SEAT3"
    # the challenger ran before first place was asked again: the two were level then, and SEAT1 was listed first
    assert (decision["challenge"]["leader"], decision["challenge"]["level"]) == ("SEAT1", ["SEAT3"])
    assert ("SEAT3 is listed first: it and SEAT1 were level (the pairs did not order them), SEAT1 was listed first, and "
            "all 5 askings of first place named SEAT3.") in objs
    assert ("1 reply about SEAT3 and SEAT1 was left out of the count of first place: 1 gave no choice (unreadable, or "
            "naming neither of the two).") in objs
    assert not any("not separated" in o for o in objs)
    assert decide.place_entries(ENTRIES, decision)[1]["place"] == {"place": 1, "of": 3}  # SEAT3's entry: first, alone
    text = decide.decision_text(decision)
    assert text.startswith('1. "The alpha to stroma to chemokine loop" (entry N02) | pairs won: 1') and "1=. " not in text
    assert ('First place: "The alpha to stroma to chemokine loop" was named ahead of circuit 1 in all 5 askings of that '
            "pair.") in text and "NOT SEPARATED" not in text
    # one confirming reply for SEAT1: the two stay as they were listed, and first place is not separated
    r, ctx = _runner(projects, tmp_path / "one", _untied(**{**_again(), **lost,
                                                             "decide:pair:SEAT1:SEAT3:again2": _pair(1, ["data_for"])}))
    one, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert one["order"] == ["SEAT1", "SEAT3", "SEAT2"] and one["level"] == [["SEAT1", "SEAT3"]] and "leader" not in one
    assert one["first"]["won"] == {"SEAT1": 1, "SEAT3": 4} and one["first"]["firm"] is False
    assert any(o.startswith("First place is not separated between SEAT1 and SEAT3") for o in objs)
    assert not any("is listed first:" in o for o in objs)


def test_when_the_challenge_leaves_no_pair_won_no_order_is_decided_either(projects, findings, tmp_path):
    """A7 (review, finding 6). One pair was won, the challenger's test counted, and asked again that pair split:
    no pair is won any more. The challenge is kept and shown; no first place is asked about."""
    rep = _no_choice(_untied(**{
        "decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t", "result": "for_rival",
                                        "text": "the rival's signal is there", "ids": ["R0027"], "control": CONTROL}),
        "decide:pair2:SEAT3:SEAT1": _pair(1, ["bench"]), "decide:pair2:SEAT1:SEAT3": _pair(1, ["data_for"])}),
        ("SEAT1", "SEAT2"), ("SEAT2", "SEAT3"))
    r, ctx = _runner(projects, tmp_path, rep)
    decision, res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["challenge"]["counts"] is True and len(decision["decisions"]) == 8
    assert decision["order"] == [] and "leader" not in decision and decision["wins"] == {"SEAT1": 0, "SEAT2": 0, "SEAT3": 0}
    assert not decision.get("confirm") and not [t for t in _tags(tmp_path) if ":again" in t]
    assert any("No pair was won once the challenger's test was put to the PI (3 pairs put to the PI" in o
               and "no order was decided" in o for o in objs)
    assert "the rival's signal is there" in decide.decision_text(decision)
    # second review (A 1.3, 3.4; B C5): there is no leader any more, and the reader is told what happened to the pair
    lost = ("The pair of these two was then put to the PI again with this test in front of it and was not won; it had "
            "been the only pair won, so no order was left.")
    text = decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "**The challenger's test.** What would put Myeloid loop ahead of" in md and "to the leader" not in md
    assert "Tested in these data, the result went for Myeloid loop: the rival's signal is there " + lost in md
    assert "The result went for circuit 1: the rival's signal is there " + lost in text
    assert "for_rival" not in md and "for_rival" not in text
    # the roles' results are returned without an order too, and the run's event says how the challenge went
    assert {"R0001", "R0027"} <= {x.id for x in res}
    ev = [json.loads(x) for x in (tmp_path / "runs" / "d" / "events.jsonl").read_text().splitlines()]
    assert [e["challenge"] for e in ev if e.get("action") == "decision"] == ["for_rival"]


def test_a_revision_is_told_that_an_order_stands_only_when_one_was_decided(projects, findings, tmp_path, monkeypatch):
    """A7 (review, finding 6). With no pair won the revision's prompt said "The order of the mechanisms was decided
    before your first pass ... and it stands here too", above a decision that says no order was decided."""
    from mechanist.records import ToolResult

    def revise_prompt(rep, sub):
        r, ctx = _runner(projects, tmp_path / sub, rep)
        decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
        seen = {}

        def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
            seen[tag] = user
            return {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []}
        monkeypatch.setattr(agents, "answer_question", fake)
        monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: (
            [ToolResult(id="R0900", tool="robustness", args={"feature": "x"}, ok=True, summary="holds in 3 of 4 donors")], []))
        r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
        return seen["ruled_out:answer_revise"]
    stands = "The order of the mechanisms was decided before your first pass"
    none = revise_prompt(_no_choice(_replay()), "none")
    assert "THE DECISION" in none and "No order was decided" in none and stands not in none
    assert "do not reorder the decided mechanisms" not in none
    assert stands in revise_prompt(_replay(), "order")


def test_a_step_is_named_in_its_objection_by_whole_words(projects, findings, tmp_path):
    """Q7 (review, finding 7). The step's first 80 characters, cut at a word: it used to end "... and t"."""
    step = "Alpha from the myeloid cells reaches the stromal cells of the upper dermis and there induces the chemokine"
    rep = _replay(**{"decide:brief:SEAT2": json.dumps({"version": "T loop", "steps": [
        {"step": step, "known_by": "literature", "passage": "A sentence no retrieved paper holds at all", "ids": []}],
        "data_for": [], "bridge": "", "prediction": "p2", "test": "t2"})})
    r, ctx = _runner(projects, tmp_path, rep)
    _decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert any(o.startswith("SEAT2: Alpha from the myeloid cells reaches the stromal cells of the upper dermis and…: ")
               for o in objs)


def test_a_decision_too_long_for_the_answers_prompt_is_cut_between_lines_and_said(projects, findings, tmp_path, monkeypatch):
    """A7, Q7 (review, finding 7). The decision was cut at 20,000 characters wherever that fell, in silence."""
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    monkeypatch.setattr(decide, "decision_text", lambda d: "\n".join(f"line {n:03d} " + "x" * 90 + " end." for n in range(300)))
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    _answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    kept = [n for n in range(300) if f"line {n:03d} " in seen["user"]]
    assert kept == list(range(len(kept))) and 150 < len(kept) < 300
    assert f"line {kept[-1]:03d} " + "x" * 90 + " end.\n[" in seen["user"]  # the last line shown is whole
    assert f"[{300 - len(kept)} more lines of the decision are not shown here for want of room]" in seen["user"]
    assert any(f"{300 - len(kept)} lines" in o and "decision" in o and "not shown" in o for o in objs)


def test_the_decisions_room_is_25000_characters(projects, findings, tmp_path, monkeypatch):
    """A7 (2026-11-24). The room is 25,000 characters (the longest saved decision's text is well inside it with the
    listing of Q9): a text of 24,999 or of exactly 25,000 is given whole, and one of 25,001 or of 25,099 is cut and
    says so. Exact, so that the test holds the room where SPEC puts it (fifth cold review: a text of 22,000 given
    whole pinned no room)."""
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    texts = ["\n".join(f"line {k:03d} " + "x" * 90 for k in range(n)) for n in (250, 251)]
    assert [len(t) for t in texts] == [24_999, 25_099]
    # the room ends at 25,000: a text of exactly that is whole and one character more is cut (second cold review of
    # the whole branch, 4 Dec: 24,999 and 25,099 held no room between them, 25,050 passed)
    for text, whole in ((texts[0], True), (texts[1], False), (texts[0] + "x", True), (texts[0] + "xx", False)):
        monkeypatch.setattr(decide, "decision_text", lambda d, text=text: text)
        _answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
        assert (text in seen["user"]) is whole, len(text)
        assert ("not shown here for want of room" in seen["user"]) is not whole, len(text)
        assert any("not shown" in o for o in objs) is not whole, len(text)


# What reviewer 2's mutations of the code slipped past: each of these fails with its mutation in place.
def test_a_number_from_a_result_the_decision_cites_may_stand_in_the_answer(projects, findings, tmp_path, monkeypatch):
    from mechanist import tools
    monkeypatch.setattr(tools.Toolbox, "lineage_share", lambda self, lineage: (
        "B cell as % of all cells: disease 73.25, normal 4.5", {}, []))
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, new_res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert "R0001" in decide.cited_ids(decision)
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: {
        "answers": [{**_ans("Does the loop drive it?", "The alpha loop drives it."),
                     "why_first": "B cells are 73.25 percent of the cells in the disease."}], "whats_new": []})
    answers, _new, _aobjs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {x.id: x for x in new_res}, decision)
    assert answers[0]["why_first"] == "B cells are 73.25 percent of the cells in the disease."


def test_the_decisions_own_counts_may_stand_in_the_answer(projects, findings, tmp_path, monkeypatch):
    """A7 (second review, A 3.2). The decision's own counts are a source for the answer's numbers; its roles'
    sentences are still none (above)."""
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, new_res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    monkeypatch.setattr(decide, "own_counts", lambda d: "4711" if d is decision else "", raising=False)
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: {
        "answers": [{**_ans("Does the loop drive it?", "The alpha loop drives it."),
                     "why_first": "It was first of the 4711 mechanisms compared."}], "whats_new": []})
    answers, _new, _aobjs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {x.id: x for x in new_res}, decision)
    assert answers[0]["why_first"] == "It was first of the 4711 mechanisms compared."


def test_a_number_from_the_researchers_lab_results_may_stand_in_the_answer(projects, findings, tmp_path, monkeypatch):
    """Q10. The answer says what the bench result was seen in, as the lab results give it: a number the lab results
    state is no invented number, and one they do not state is still dropped."""
    r, ctx = _runner(projects, tmp_path, _replay(), lab_results=LAB + " The response fell by 87.5 percent.")
    seen, made = "Blocking the receptor cut the response by 87.5 percent.", "It fell by 91.25 percent in the lesion."
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: {
        "answers": [{**_ans("Does the loop drive it?", "The alpha loop drives it."), "against": f"{seen} {made}",
                     "why": [{"text": seen, "ids": ["LAB"]}, {"text": made, "ids": ["LAB"]}]}], "whats_new": []})
    answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert [w["text"] for w in answers[0]["why"]] == [seen] and answers[0]["against"] == seen
    assert "A1: a reason dropped, its numbers are not in the material." in objs


def test_digits_inside_a_name_in_the_lab_results_state_no_number_for_the_answer(projects, findings, tmp_path, monkeypatch):
    """Q10. The lab results are a source for the numbers they state, as whole numbers: "CD45" states no 45 and
    "IL-17A" no 17, so an answer may not rest a count on them. A number they write against its unit is one they
    state ("96h" states 96), so an answer that writes "after 96 hours" restates them."""
    r, ctx = _runner(projects, tmp_path, _replay(),
                     lab_results=LAB + " CD45 cells made IL-17A. The response fell by 87.5 percent at 96h.")
    seen, made = "Blocking the receptor cut the response by 87.5 percent after 96 hours.", "It fell by 45 percent in 17 lesions."
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: {
        "answers": [{**_ans("Does the loop drive it?", "The alpha loop drives it."), "against": f"{seen} {made}",
                     "why": [{"text": seen, "ids": ["LAB"]}, {"text": made, "ids": ["LAB"]}]}], "whats_new": []})
    answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert [w["text"] for w in answers[0]["why"]] == [seen] and answers[0]["against"] == seen
    assert "A1: a reason dropped, its numbers are not in the material." in objs


def test_a_statement_on_what_a_bench_result_leaves_open_that_was_not_kept_is_said_in_the_objections(projects, findings, tmp_path):
    """E12. A reader's statement that code did not keep (a system with a number the lab results do not state, a design
    off the form) is said in the run's objections, as a reading that does not count is, and the decision writes it as
    not kept: not as a statement the reader left out."""
    rep = _replay(**{**_again(), "decide:reading:timeline": json.dumps({"readings": [
        {"key": "SEAT3", "aspect": "starts", "reading": "for", "text": "known at the bench", "by": "bench",
         "passage": "Blocking the receptor abolished the response",
         "scope": {"system": "mouse, 8 weeks old", "design": "knockout", "not_shown": "It does not show the loop in the lesion."}}]})})
    r, ctx = _runner(projects, tmp_path, rep, decide_reads=1)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    row = next(x for x in decision["readings"] if x["reader"] == "timeline" and x["key"] == "SEAT3")
    assert row["counts"] is True and row["scope"] == {
        "system": "", "design": "", "not_shown": "It does not show the loop in the lesion.",
        "dropped": {"system": "it gives a number the lab results do not state", "design": "it is none of the three designs"}}
    head = "SEAT3 timeline starts (for), what the bench result leaves open: "
    assert [o for o in objs if o.startswith(head)] == [
        head + "its system was not kept: it gives a number the lab results do not state.",
        head + "its design was not kept: it is none of the three designs."]
    assert decision["order"][0] == "SEAT3" and decision["first"]["firm"] is True
    text = decide.decision_text(decision)
    assert ("as the timeline keeper gave it of the passage \"Blocking the receptor abolished the response\": seen in: not kept "
            "(it gives a number the lab results do not state). Design: not kept (it is none of the three designs). Not "
            "shown in this disease: It does not show the loop in the lesion.") in text


def test_a_statement_not_kept_in_a_later_write_up_is_said_though_the_reading_kept_is_the_first(projects, findings, tmp_path):
    """E12, A4. The objections cover every write-up, not only the reading that pooling kept: the first write-up's
    reading stands with its three statements, and the sentence the second write-up gave and code did not keep is
    still said, named as the sentence on what the result does not show."""
    def reading(not_shown):
        return json.dumps({"readings": [
            {"key": "SEAT3", "aspect": "starts", "reading": "for", "text": "known at the bench", "by": "bench",
             "passage": "Blocking the receptor abolished the response",
             "scope": {"system": "cultured stromal cells", "design": "removed", "not_shown": not_shown}}]})
    rep = _replay(**{**_again(), "decide:reading:timeline": reading("It does not show the loop in the lesion."),
                     "decide:reading:timeline:draw2": reading("It does not show the loop in 40 lesions.")})
    r, ctx = _runner(projects, tmp_path, rep, decide_reads=2)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    row = next(x for x in decision["readings"] if x["reader"] == "timeline" and x["key"] == "SEAT3")
    assert (row["draw"], row["scope"]) == (1, {"system": "cultured stromal cells", "design": "removed",
                                               "not_shown": "It does not show the loop in the lesion."})
    said = ("SEAT3 timeline starts (for), what the bench result leaves open: its sentence on what it does not show was "
            "not kept: it gives a number the lab results do not state.")
    assert [o for o in objs if "what the bench result leaves open" in o] == [said]


def test_a_check_that_failed_is_no_result_the_revised_answer_may_cite(projects, findings, tmp_path, monkeypatch):
    from mechanist.records import ToolResult
    r, ctx = _runner(projects, tmp_path, _replay())
    first = {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []}
    revised = {"answers": [{**first["answers"][0], "checked": [
        {"what": "alpha per donor", "result": "It holds in the donors.", "ids": ["R0900"]},
        {"what": "beta per donor", "result": "It could not be scored.", "ids": ["R0901"]}]}], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: (
        first if tag == "ruled_out:answer" else revised))
    monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: ([
        ToolResult(id="R0900", tool="robustness", args={"feature": "x"}, ok=True, summary="holds in 3 of 4 donors"),
        ToolResult(id="R0901", tool="robustness", args={"feature": "y"}, ok=False, summary="failed: no such feature")], []))
    answers, _new, _objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert [c["ids"] for c in answers[0]["checked"]] == [["R0900"]]


def test_a_challenge_counts_only_on_a_result_of_the_challengers_own_thread(projects, findings, tmp_path):
    """A5. R0001 is the first advocate's result: the challenger ran no test of its own."""
    rep = _replay(**{"decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t",
                                                     "result": "for_rival", "text": "the rival's signal is there",
                                                     "ids": ["R0001"]})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["challenge"]["counts"] is False and len(decision["decisions"]) == 6
    assert any(o.startswith("The challenge to SEAT3 does not count") for o in objs)


def test_the_challenger_is_shown_only_the_mechanisms_that_were_heard(projects, findings, tmp_path):
    """A5, A7. SEAT2's advocate was not heard: the challenger cannot name it as the rival, and is not shown it."""
    rep = _replay(**{"decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    asked = decision["questions"][-1]["text"]
    assert asked.startswith(agents.CHALLENGER_MARK) and "Myeloid loop" in asked and "T cell loop" not in asked


def test_an_undecided_pair_is_said_like_a_split_one(projects, findings, tmp_path):
    r, ctx = _runner(projects, tmp_path, _no_choice(_replay(), ("SEAT1", "SEAT2")))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["order"] == ["SEAT3", "SEAT1", "SEAT2"] and decision["wins"] == {"SEAT1": 0, "SEAT2": 0, "SEAT3": 2}
    assert [o for o in objs if "no order from this pair" in o] == ["SEAT1 against SEAT2: undecided (no order from this pair)"]


def test_the_pis_own_sentence_with_a_number_it_was_not_shown_is_dropped(projects, findings, tmp_path):
    """E10. The PI's reason is checked against the prompt it answered."""
    rep = _replay(**{"decide:pair:SEAT1:SEAT3": _pair(2, ["bench"], "It is known to work. It is 87.5 fold higher.")})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = next(d for d in decision["decisions"] if (d["a"], d["b"]) == ("SEAT1", "SEAT3"))
    assert got["winner"] == "SEAT3" and got["why"] == "It is known to work."


def test_a_mechanism_a_reader_left_out_is_said(projects, findings, tmp_path):
    """A4. The comparator read SEAT1 and SEAT3 and said nothing of SEAT2."""
    r, ctx = _runner(projects, tmp_path, _replay())
    _decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert any(o.startswith("The comparator gave no reading for:") and "SEAT2" in o for o in objs)


def test_a_pi_that_first_names_neither_is_asked_once_more_and_that_choice_is_kept(projects, findings, tmp_path):
    """A1, A7. "Neither" is no reply to the form: the second asking named one, and that is the choice."""
    off = json.dumps({"winner": "neither", "basis": ["bench"], "why": "These two cannot be separated.", "flip": "x"})
    rep = _replay(**{"decide:pair:SEAT1:SEAT3": off,
                     "decide:pair:SEAT1:SEAT3#retry": _pair(2, ["bench"], "Asked once more it is the bench result.")})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = next(d for d in decision["decisions"] if (d["a"], d["b"]) == ("SEAT1", "SEAT3"))
    assert got["winner"] == "SEAT3" and got["why"] == "Asked once more it is the bench result."
    assert decision["order"] == ["SEAT3", "SEAT1", "SEAT2"]


def test_the_bench_rule_gives_an_asking_to_the_bench_backed_mechanism_and_the_run_says_so(projects, findings, tmp_path,
                                                                                         monkeypatch):
    """E11. A reader (the comparator, not the mechanism's advocate) reads the bench note in favour of SEAT3. In one
    asking the PI chose SEAT1 on what speaks for SEAT1 and named nothing against SEAT3: that asking goes to SEAT3.
    The record keeps the PI's choice, an objection says the rule decided, and the answer's writer is told how many
    askings were the PI's own."""
    rep = _replay(**{
        "decide:reading:comparator": json.dumps({"readings": [
            {"key": "SEAT3", "aspect": "involved", "reading": "for", "text": "the bench note shows the response",
             "by": "bench", "passage": "Blocking the receptor abolished the response", "ids": []},
            {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0016"]}]}),
        "decide:pair:SEAT1:SEAT3": _pair(1, ["data_for", "story"], "the data point to mechanism 1"), **_again()})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decide.bench_backed("SEAT3", decision["readings"]) and not decide.bench_backed("SEAT1", decision["readings"])
    d13 = next(d for d in decision["decisions"] if (d["a"], d["b"]) == ("SEAT1", "SEAT3"))
    assert (d13["winner"], d13["basis"], d13["counts"], d13["rule"]) == ("SEAT3", ["bench"], True, "E11")
    assert d13["chose"] == {"winner": "SEAT1", "basis": ["data_for", "story"], "story_alone": False}
    assert d13["why"] == "the data point to mechanism 1"  # the PI's own reason is kept as it wrote it
    assert [d.get("rule") for d in decision["decisions"] + decision["confirm"]].count("E11") == 1
    assert decision["order"] == ["SEAT3", "SEAT1", "SEAT2"] and decision["wins"] == {"SEAT1": 1, "SEAT2": 0, "SEAT3": 2}
    assert decision["first"] == {"pair": ["SEAT3", "SEAT1"], "askings": 6, "won": {"SEAT3": 6, "SEAT1": 0}, "firm": True,
                                 **FIRST, "ruled": 1}
    said = [o for o in objs if "bench rule" in o]
    assert len(said) == 1 and "SEAT1" in said[0] and "SEAT3" in said[0] and "1 asking" in said[0]
    assert not any("not separated" in o for o in objs)
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    assert "in all 6 askings of that pair, 5 by the PI's choice and 1 by the bench rule." in seen["user"]
    assert "In 1 of the 6 askings the PI chose circuit 1 (on data_for; story)" in seen["user"]
    # Q9: this run's clinician could not be read, so the run cannot say what is reported, and says that
    assert ("What was found in papers: this run cannot say whether a response to a treatment is reported: no "
            "reading of the clinician could be used.") in seen["user"]
    assert "the clinician gave a reading for every mechanism seated" not in seen["user"]
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "5 by the PI's choice and 1 by the bench rule." in md and "it named The alpha" not in md


def test_a_clinician_that_read_every_mechanism_and_found_no_paper_is_told_to_the_writer_as_that(projects, findings, tmp_path,
                                                                                            monkeypatch):
    """Q9. "None found" is said only when the clinician gave a reading for every seated mechanism and none rests on a
    passage found in a paper. A clinician that read one mechanism of the three leaves the run unable to say, and the
    line says for which it gave none. With no decision the writer is shown nothing about it."""
    none = ("What was found in papers: the clinician gave a reading for every mechanism seated and quoted no passage found "
            "in a paper, and no advocate gave a passage found in a paper as a clinical response.")
    cannot = ("What was found in papers: this run cannot say whether a response to a treatment is reported: the "
              "clinician gave no reading for ")
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    for keys, said, unsaid in ((("SEAT1", "SEAT2", "SEAT3"), none, cannot), (("SEAT1",), cannot, none)):
        rep = _replay(**{"decide:reading:clinician": json.dumps({"readings": [
            {"key": k, "aspect": "clinical", "reading": "silent", "text": "no report found", "by": "literature", "ids": []}
            for k in keys]})})
        r, ctx = _runner(projects, tmp_path / str(len(keys)), rep)
        decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
        assert [c["key"] for c in decision["contenders"]] == ["SEAT1", "SEAT2", "SEAT3"]
        assert [(x["key"], x["reading"], x["counts"]) for x in decision["readings"] if x["reader"] == "clinician"] == [
            (k, "silent", False) for k in keys]
        r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
        assert said in seen["user"] and unsaid not in seen["user"], keys
    r._answer_question(ctx, CIRCS, ENTRIES, {})
    assert "What was found in papers" not in seen["user"] and "quoted no report" not in seen["user"]


def test_the_answer_may_say_this_run_cannot_say_whether_a_response_is_reported_where_the_decision_says_it(
        projects, findings, tmp_path, monkeypatch):
    """Q9, A7 (whole-branch review, 4 Dec). The writer is told to say that this run cannot say whether one is
    reported where the decision's lines say so, and the hedge check then objected to those words. They are no hedge
    there; where the decision says that none was quoted, the same words are one."""
    told = {"answers": [_ans("Does the loop drive it?", "The alpha loop comes first. This run cannot say whether one is "
                             "reported.")], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", lambda llm, tag, user, system=agents.ANSWER_SYSTEM: told)
    hedges = "A1 hedges instead of betting on the top-ranked answer."
    for keys, hedge in ((("SEAT1",), False), (("SEAT1", "SEAT2", "SEAT3"), True)):
        rep = _replay(**{"decide:reading:clinician": json.dumps({"readings": [
            {"key": k, "aspect": "clinical", "reading": "silent", "text": "no report found", "by": "literature", "ids": []}
            for k in keys]})})
        r, ctx = _runner(projects, tmp_path / str(len(keys)), rep)
        decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
        assert decide.unreported(decision) is not hedge
        _answers, _new, objs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
        assert (hedges in objs) is hedge, keys
    assert decide.unreported({}) is False and decide.unreported(None) is False  # no decision: the writer was told nothing


def test_a_report_the_clinician_quoted_under_a_silent_reading_reaches_the_writer(projects, findings, tmp_path, monkeypatch):
    """Q9 (fourth cold review). The clinician's first write-up quotes nothing. Its second quotes, under a reading of
    silent, a passage of a paper its thread cited: a report on patients tells no two mechanisms apart. The reading
    kept for the PI is the first, silent and without a passage; the decision keeps what every write-up quoted, and
    the answer's writer is shown the passage and is not told that none was quoted."""
    from mechanist.records import ToolResult
    sentence = "Eleven of twelve patients cleared on the kinase inhibitor in an open series."
    old = ToolResult(id="R0000", tool="literature_search", args={"query": "kinase inhibitor"}, ok=True,
                     summary=f'1 paper\nPMID 1 A paper\n  "{sentence}"',
                     data={"papers": [{"pmid": "1", "title": "A paper", "quotes": [sentence]}]})

    def silent(k, **more):
        return {"key": k, "aspect": "clinical", "reading": "silent", "text": "no report tells these apart", "by": "literature",
                "ids": [], **more}
    keys = ("SEAT1", "SEAT2", "SEAT3")
    rep = _replay(**{
        "decide:Q06": [_call("lineage_share", lineage="B cell"),
                       _answer("A kinase inhibitor is reported to work (R0026, R0000).", ["R0026", "R0000"])],
        "decide:reading:clinician": json.dumps({"readings": [silent(k) for k in keys]}),
        "decide:reading:clinician:draw2": json.dumps({"readings": [
            silent("SEAT1"), silent("SEAT3"),
            silent("SEAT2", by="clinical", passage="Eleven of twelve patients cleared on the kinase inhibitor", ids=["R0000"],
                   text="The inhibitor works whichever mechanism holds.")]})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {"R0000": old}, [])
    assert [(x["key"], x["reading"], x["counts"], x["passage"], x["draw"]) for x in decision["readings"]
            if x["reader"] == "clinician"] == [(k, "silent", False, "", 1) for k in keys]
    assert [(q["reader"], q["key"], q["reading"], q["by"], q["passage"], q["draw"]) for q in decision["quoted"]
            if q["reader"] == "clinician"] == [
        ("clinician", "SEAT2", "silent", "clinical", "Eleven of twelve patients cleared on the kinase inhibitor", 2)]
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    r._answer_question(ctx, CIRCS, ENTRIES, {"R0000": old}, decision)
    line = next(x for x in seen["user"].split("\n") if x.startswith("- silent on "))
    assert line.endswith('The inhibitor works whichever mechanism holds. "Eleven of twelve patients cleared on the kinase '
                         'inhibitor" (R0000)')
    assert "What was found in papers (the passages the clinician quoted from a paper in any of its write-ups" in seen["user"]
    assert not any(x.startswith("What was found in papers: ") for x in seen["user"].split("\n"))  # no "none quoted"


def test_a_figure_of_a_passage_listed_from_a_write_up_not_kept_may_stand_in_the_answer(projects, findings, tmp_path,
                                                                                       monkeypatch):
    """A7, Q9 (fifth cold review). The writer is shown a passage that only the clinician's second write-up quoted;
    the reading kept for the PI is the first write-up's and cites nothing. The result cited with the passage was no
    source for the answer's number check, so the sentence of the answer that gave the passage's figures was dropped."""
    from mechanist.records import ToolResult
    sentence = "In an open series 37 of 41 patients cleared on the kinase inhibitor."
    old = ToolResult(id="R0000", tool="literature_search", args={"query": "kinase inhibitor"}, ok=True,
                     summary=f'1 paper\nPMID 1 A paper\n  "{sentence}"',
                     data={"papers": [{"pmid": "1", "title": "A paper", "quotes": [sentence]}]})

    def silent(k, **more):
        return {"key": k, "aspect": "clinical", "reading": "silent", "text": "no report tells these apart", "by": "literature",
                "ids": [], **more}
    keys = ("SEAT1", "SEAT2", "SEAT3")
    rep = _replay(**{
        "decide:Q06": [_call("lineage_share", lineage="B cell"),
                       _answer("A kinase inhibitor is reported to work (R0026, R0000).", ["R0026", "R0000"])],
        "decide:reading:clinician": json.dumps({"readings": [silent(k) for k in keys]}),
        "decide:reading:clinician:draw2": json.dumps({"readings": [
            silent("SEAT1"), silent("SEAT3"),
            silent("SEAT2", by="clinical", passage="37 of 41 patients cleared on the kinase inhibitor", ids=["R0000"],
                   text="The inhibitor works whichever mechanism holds.")]})})
    r, ctx = _runner(projects, tmp_path, rep)
    every = {"R0000": old}
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, every, [])
    assert [x["ids"] for x in decision["readings"] if x["reader"] == "clinician"] == [[], [], []]
    said = "In an open series 37 of 41 patients cleared on the kinase inhibitor (R0000)."
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen["user"] = user
        return {"answers": [{**_ans("Does the loop drive it?", "A kinase inhibitor is the first candidate."),
                             "why_first": "It is reported to work in patients. " + said}], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: ([], []))
    answers, _new, _aobjs, _checked = r._answer_question(ctx, CIRCS, ENTRIES, every, decision)
    assert '"37 of 41 patients cleared on the kinase inhibitor" (R0000)' in seen["user"]  # the writer is shown it
    assert answers[0]["why_first"] == "It is reported to work in patients. " + said


def test_a_passage_beside_a_reading_that_was_not_found_is_said_in_the_objections(projects, findings, tmp_path):
    """A4 (fifth cold review). A passage quoted beside a reading that does not rest on it moves nothing; where code
    could not find it, the run says so, as it does for a reading that does not count."""
    def silent(k, **more):
        return {"key": k, "aspect": "clinical", "reading": "silent", "text": "no report tells these apart", "by": "literature",
                "ids": [], **more}
    rep = _replay(**{"decide:reading:clinician": json.dumps({"readings": [
        silent("SEAT1"), silent("SEAT3"),
        silent("SEAT2", by="clinical", passage="A sentence that no retrieved paper contains, written from memory",
               text="A drug is said to work.")]})})
    r, ctx = _runner(projects, tmp_path, rep, decide_reads=1)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert [(q["key"], q["reading"], q["by"], q["passage"]) for q in decision["quoted"] if q["reader"] == "clinician"] == [
        ("SEAT2", "silent", "clinical", "")]
    said = [o for o in objs if o.startswith("SEAT2 clinician clinical (silent), the passage quoted beside it: no passage found: ")]
    assert len(said) == 1, objs
    assert not any("clinician clinical (silent) does not count" in o for o in objs)  # the reading itself moves nothing


def test_a_challengers_result_in_favour_of_a_mechanism_reopens_nothing_without_its_control(projects, findings, tmp_path):
    """A5, E11. The result cites the challenger's own thread and went for the rival, or for the leader, with no
    positive control: it is kept, the leader's pair is not put to the PI again, and the run says why."""
    for n, result in enumerate(("for_rival", "for_leader")):
        rep = _replay(**{"decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t", "result": result,
                                                         "text": "the signal is there", "ids": ["R0027"]})})
        r, ctx = _runner(projects, tmp_path / str(n), rep)
        decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
        ch = decision["challenge"]
        assert (ch["result"], ch["counts"], ch["ids"], ch["control"]) == (result, False, ["R0027"], {})
        assert len(decision["decisions"]) == 6 and decision["order"] == ["SEAT3", "SEAT1", "SEAT2"]  # no pair asked again
        said = [o for o in objs if o.startswith("The challenge to SEAT3 does not count")]
        assert len(said) == 1 and "lowers the other, so it needs a positive control" in said[0]



# ---- E11, the tie at seating (30 Nov): the bench note is tied to its mechanism once, before any role argues ----
NOTE = "Blocking the receptor abolished the response"
ADDED = "Recombinant ligand alpha added to cultured stromal cells induced the chemokine within six hours in three donors"
NO_TIE = ("No result of the lab results was tied to a mechanism at seating, so the bench rule holds only for a mechanism "
          "that a reader reads the lab results for.")
BACKED = "Bench-backed: the researcher's bench result supports this mechanism, on "


def _seat(bench, seats=({"id": "N02", "same_as": 0, "rests_on": "other", "passage": ""},)):
    return json.dumps({"seats": list(seats), "bench": bench})


def test_the_seating_ties_the_bench_result_to_a_circuit_and_the_bench_rule_holds_on_that_tie(projects, findings, tmp_path,
                                                                                            monkeypatch):
    """E11. The seating says that one sentence of the bench note shows a step of circuit 2 and the other a step of
    no mechanism. No reader reads the note for circuit 2 (the comparator reads data, the timeline keeper nothing,
    the clinician cannot be read), and the PI chooses another mechanism over it each time without evidence against
    it. Before this rule nothing armed the bench rule in such a run. Now each of those askings goes to circuit 2,
    the PI is shown the tie in a line under the mechanism, and the decision says who tied the result."""
    seen = _spy_pairs(monkeypatch)
    rep = _replay(**{"decide:seat": _seat([{"sentence": NOTE + ".", "supports": 2}, {"sentence": ADDED + ".", "supports": "none"}]),
                     **_again(first="SEAT3", second="SEAT2")})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert [(c["key"], c["rests_on"], c["tied"]) for c in decision["contenders"]] == [
        ("SEAT1", "", []), ("SEAT2", "", [NOTE]), ("SEAT3", "other", [])]
    tied = decide.tied(decision["contenders"])
    assert tied == {"SEAT2": [NOTE]}
    assert not decide.bench_backed("SEAT2", decision["readings"]) and decide.bench_backed("SEAT2", decision["readings"], tied)
    for a, b in (("SEAT1", "SEAT2"), ("SEAT2", "SEAT1")):  # the PI chose circuit 1 on what speaks for circuit 1
        d = next(x for x in decision["decisions"] if (x["a"], x["b"]) == (a, b))
        assert (d["winner"], d["basis"], d["counts"], d["rule"]) == ("SEAT2", ["bench"], True, "E11")
        assert (d["chose"]["winner"], d["chose"]["basis"]) == ("SEAT1", ["data_for"])
    # SEAT3's advocate quoted the same sentence for SEAT3, and the PI chose SEAT3 "on bench": an advocate's quote
    # ties nothing, so that asking goes to the mechanism the seating tied the sentence to
    d = next(x for x in decision["decisions"] if (x["a"], x["b"]) == ("SEAT2", "SEAT3"))
    assert (d["winner"], d["rule"], d["chose"]["winner"], d["chose"]["basis"]) == ("SEAT2", "E11", "SEAT3", ["bench"])
    assert decision["order"] == ["SEAT2", "SEAT3", "SEAT1"]
    assert (decision["first"]["pair"], decision["first"]["won"], decision["first"]["ruled"]) == (
        ["SEAT2", "SEAT3"], {"SEAT2": 6, "SEAT3": 0}, 6)
    line = BACKED + f'"{NOTE}".'
    one = seen["decide:pair:SEAT1:SEAT2"]
    assert one.count("Bench-backed:") == 1 and line in one.split("\n") and one.index("MECHANISM 2") < one.index(line)
    assert "Bench-backed:" not in seen["decide:pair:SEAT1:SEAT3"]  # neither of the two is tied: no such line
    assert ("The researcher's bench result supports circuit 2: it was tied to that mechanism when the mechanisms were "
            f'seated, before any role argued, on "{NOTE}"; no reader gave a reading of the lab results for it that '
            "counts.") in decide.decision_text(decision).split("\n")
    assert NO_TIE not in objs and not any("that tie was not made" in o for o in objs)
    assert len([o for o in objs if "bench rule" in o]) == 2  # one for each pair the rule decided askings of


def test_a_seating_reply_in_the_earlier_form_is_read_as_a_tie(projects, findings, tmp_path, monkeypatch):
    """E11 (read to the letter, c). The earlier form: N02's own row says that it rests on "bench", with a passage
    of the note. That is a tie: N02 sits on the bench result, the PI is shown the line, and the PI's own choices of
    it stand as its own."""
    seen = _spy_pairs(monkeypatch)
    r, ctx = _runner(projects, tmp_path, _replay())
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    part = "Recombinant ligand alpha added to cultured stromal cells induced the chemokine"
    assert [(c["rests_on"], c["tied"]) for c in decision["contenders"]] == [("", []), ("", []), ("bench", [part])]
    assert BACKED + f'"{part}".' in seen["decide:pair:SEAT1:SEAT3"].split("\n") and NO_TIE not in objs
    assert not any(d.get("rule") for d in decision["decisions"]) and decision["order"][0] == "SEAT3"


def test_with_a_bench_note_the_seating_is_asked_though_no_mechanism_stands_when_two_circuits_sit(projects, findings, tmp_path):
    """E11 (read to the letter, e). With no standing mechanism the seating has nothing to seat, and the bench note
    still has to be tied to one of the circuits. The call is made only with a bench note and two circuits or more:
    one circuit is compared with nothing (the test above gives no reply for the call), and no note is nothing to tie."""
    rep = _replay(**{"decide:seat": _seat([{"sentence": NOTE, "supports": "circuit 2"}], seats=())})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES[:1], {}, [])
    assert "decide:seat" in _tags(tmp_path)
    assert [(c["key"], c["tied"]) for c in decision["contenders"]] == [("SEAT1", []), ("SEAT2", [NOTE])]
    assert decision["order"][0] == "SEAT2" and [d.get("rule") for d in decision["decisions"]] == ["E11", "E11"]
    assert NO_TIE not in objs and not any("seating could not be read" in o or "seating reply left out" in o for o in objs)
    r2, ctx2 = _runner(projects, tmp_path / "none", rep, lab_results="")
    d2, _res, objs2 = r2._decide(ctx2, CIRCS, ENTRIES[:1], {}, [])
    assert "decide:seat" not in _tags(tmp_path / "none")
    assert [c["tied"] for c in d2["contenders"]] == [[], []] and d2["order"][0] == "SEAT1" and NO_TIE not in objs2


def test_a_seating_that_ties_no_result_of_the_bench_note_is_said(projects, findings, tmp_path):
    """E11 (read to the letter, f). With a bench note and no tie, only a reader's reading arms the bench rule, and
    the run says so, once: when the reply gave no tie, when the tie it gave was not made (said too, with why), and
    when the seating could not be read. Nothing is said when a tie is made, or when the run has no bench note."""
    absent = "Ligand alpha drives the lesion in every patient we studied"
    for name, seat, unmade in (("none", _seat([]), 0), ("no_mechanism", _seat([{"sentence": NOTE, "supports": "none"}]), 0),
                               ("absent", _seat([{"sentence": absent, "supports": 2}]), 1),
                               ("unread", "not json", 0)):
        r, ctx = _runner(projects, tmp_path / name, _replay(**{"decide:seat": seat, "decide:seat#retry": "still not json"}))
        decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
        assert objs.count(NO_TIE) == 1 and decide.tied(decision["contenders"]) == {}, name
        made = [o for o in objs if "that tie was not made" in o]
        assert len(made) == unmade and all("circuit 2" in o and absent in o and "not in the bench note" in o for o in made), name
    r, ctx = _runner(projects, tmp_path / "tied", _replay())
    assert NO_TIE not in r._decide(ctx, CIRCS, ENTRIES, {}, [])[2]
    r, ctx = _runner(projects, tmp_path / "no_note", _replay(), lab_results="")
    assert NO_TIE not in r._decide(ctx, CIRCS, ENTRIES, {}, [])[2]


def test_a_mechanism_the_reply_tied_a_result_to_and_gave_no_seat_sits_on_that_result(projects, findings, tmp_path):
    """E11 (read to the letter, d), A2. The reply ties a result to N02 and gives no row for N02 or N03. N02 sits on
    the result (past the number of seats); N03 is taken as "other", as before. Each is said, as what it is."""
    rep = _replay(**{"decide:seat": _seat([{"sentence": NOTE, "supports": "n02"}], seats=())})
    r, ctx = _runner(projects, tmp_path, rep, decide_contenders=2)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES + [THIRD], {}, [])
    assert [(c.get("entry"), c["rests_on"], c["tied"]) for c in decision["contenders"][2:]] == [("N02", "bench", [NOTE])]
    assert [u["entry"] for u in decision["unseated"]] == ["N03"]
    assert [o for o in objs if "seating reply left out" in o] == [
        ('The seating reply left out N03 ("A nerve to mast cell relay"); it is taken as "other": not merged into a circuit, '
         "no standing from the bench results or the question, not set aside as an artefact."),
        ('The seating reply left out N02 ("The alpha to stroma to chemokine loop") of its seats and tied a result of the '
         "lab results to it: it sits on that result, not merged into a circuit.")]


def test_the_seating_reply_is_read_with_its_ties_and_without(tmp_path):
    """A2. The reply holds the seats and, under "bench", the ties. The seats are a list whenever a mechanism still
    stands, as before this rule: a reply without them is asked for again. With no standing mechanism there is
    nobody to seat, and the ties alone are a reply. "bench" may be missing (a reply in the earlier form) and is then
    empty; given as anything but a list it is asked for again, since a tie would otherwise be lost unsaid. A row
    that is no row is left out."""
    def seat(reply, seats=True, **more):
        d = tmp_path / f"s{len(list(tmp_path.iterdir()))}"
        d.mkdir()
        return agents.seat(LoggedLLM(Replay({"s": reply, **more}), d), "s", "user", seats=seats)
    row = {"id": "N02", "same_as": 0, "rests_on": "other"}
    tie = {"sentence": NOTE, "supports": 2}
    good = {"seats": {"N02": row}, "bench": [tie]}
    assert seat(json.dumps({"seats": [row, "x"], "bench": [tie, 7]})) == good
    assert seat(json.dumps({"seats": [row]})) == {"seats": {"N02": row}, "bench": []}
    assert seat(json.dumps({"seats": [row], "bench": None})) == {"seats": {"N02": row}, "bench": []}
    assert seat(json.dumps({"seats": [], "bench": []})) == {"seats": {}, "bench": []}  # it seats nobody: still a reply
    # a mechanism stands and the reply gives no seats: asked again, and then no reply
    again = {"s#retry": json.dumps({"seats": [row], "bench": [tie]})}
    for bad in ({"bench": [tie]}, {"seats": "none", "bench": [tie]}, {"seats": None, "bench": [tie]},
                {"seats": [row], "bench": "none"}, {"seats": [row], "bench": {"sentence": NOTE, "supports": 2}}, {"answer": 1}):
        assert seat(json.dumps(bad), **again) == good, bad
        assert seat(json.dumps(bad), **{"s#retry": json.dumps(bad)}) is None, bad
    # no mechanism stands: the ties alone are a reply; seats given as no list are still not one
    assert seat(json.dumps({"bench": [tie]}), seats=False) == {"seats": {}, "bench": [tie]}
    assert seat(json.dumps({"seats": [], "bench": [tie]}), seats=False) == {"seats": {}, "bench": [tie]}
    assert seat(json.dumps({"seats": None, "bench": [tie]}), seats=False) == {"seats": {}, "bench": [tie]}
    assert seat(json.dumps({"seats": "none", "bench": [tie]}), seats=False, **{"s#retry": json.dumps([1])}) is None
    assert seat(json.dumps({"bench": "none"}), seats=False, **{"s#retry": json.dumps({"bench": "none"})}) is None
    assert seat(json.dumps({}), seats=False, **{"s#retry": json.dumps({"answer": 1})}) is None  # neither list: no reply


def test_a_merged_mechanism_passes_the_bench_result_to_its_circuit_and_the_rule_decides(projects, findings, tmp_path,
                                                                                       monkeypatch):
    """E11, the case the rule was written for. The seating merges the standing mechanism into circuit 2 and ties
    the bench result to that mechanism. Circuit 2 is then the bench-backed one: the PI is shown the line under it,
    chooses circuit 1 each time on what speaks for circuit 1, and every asking goes to circuit 2 by the bench rule.
    No reader read the note for circuit 2. The roles that argue and read are not shown the tie: it would hand each
    of them the answer."""
    seen, roles, real = _spy_pairs(monkeypatch), {}, agents.role_readout

    def spy(llm, tag, system, user, *a, **k):  # the write-ups of the advocates, the readers and the challenger
        roles[tag] = system + "\n" + user
        return real(llm, tag, system, user, *a, **k)
    monkeypatch.setattr(agents, "role_readout", spy)
    rep = _replay(**{"decide:seat": _seat([{"sentence": "blocking the receptor abolished the response.", "supports": "N02"}],
                                          seats=[{"id": "N02", "same_as": 2, "rests_on": "other", "passage": ""}]),
                     **_again(first="SEAT1", second="SEAT2", basis=("data_for",))})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert [(c["key"], c["entries"], c["tied"]) for c in decision["contenders"]] == [("SEAT1", [], []), ("SEAT2", ["N02"], [NOTE])]
    assert not [x for x in decision["readings"] if x.get("by") == "bench"]  # no reader read the note at all
    assert [(d["winner"], d["rule"], d["chose"]["winner"]) for d in decision["decisions"]] == [("SEAT2", "E11", "SEAT1")] * 2
    assert decision["order"] == ["SEAT2", "SEAT1"]
    assert (decision["first"]["won"], decision["first"]["ruled"]) == ({"SEAT2": 6, "SEAT1": 0}, 6)
    for tag in ("decide:pair:SEAT1:SEAT2", "decide:pair:SEAT2:SEAT1"):
        assert seen[tag].count("Bench-backed:") == 1 and BACKED + f'"{NOTE}".' in seen[tag].split("\n"), tag
    assert {"decide:brief:SEAT2", "decide:reading:comparator", "decide:challenge"} <= set(roles)
    assert not [tag for tag, text in roles.items() if "bench-backed" in text.lower()]
    said = ("The researcher's bench result supports circuit 2: it was tied to that mechanism when the mechanisms were "
            f'seated, before any role argued, on "{NOTE}"; no reader gave a reading of the lab results for it that counts.')
    assert said in decide.decision_text(decision).split("\n")
    md = report.decision_section({"ruled_out": {"decision": decision}})
    at = next(i for i, x in enumerate(md) if x.startswith("**The bench result.** "))
    assert md[at] == "**The bench result.** " + said.replace("circuit 2", "T cell loop")
    assert at < next(i for i, x in enumerate(md) if x.startswith("**The bench rule.**"))
    assert NO_TIE not in objs and not any("that tie was not made" in o or "left out" in o for o in objs)


def test_a_seating_reply_without_its_seats_is_asked_for_again_when_a_mechanism_stands(projects, findings, tmp_path):
    """A2. With a standing mechanism, a reply that holds only the ties is no seating: it is asked for again, a
    fresh draw each time, as a reply that cannot be read is. When none can be used the run says so, and that no
    result was tied."""
    only = json.dumps({"bench": [{"sentence": NOTE, "supports": 2}]})
    full = _seat([{"sentence": NOTE, "supports": 2}])
    retry = {"decide:seat": only, "decide:seat#retry": only}  # the first draw and its one retry
    r, ctx = _runner(projects, tmp_path / "second", _replay(**retry, **{"decide:seat:draw2": full}))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decide.tied(decision["contenders"]) == {"SEAT2": [NOTE]}
    assert "The seating is draw 2: the 1 before it could not be read." in objs and NO_TIE not in objs
    r, ctx = _runner(projects, tmp_path / "never", _replay(**retry))
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decide.tied(decision["contenders"]) == {} and objs.count(NO_TIE) == 1
    assert any(o.startswith("The seating could not be read (3 draws)") for o in objs)


# What the second cold review of the whole branch (4 Dec) changed with no test failing: fails with the change in place.
def test_with_one_advocate_heard_the_run_reports_no_comparison(projects, findings, tmp_path):
    """A7. With fewer than two contenders heard there is no order, and the run says why: fewer than two were heard.
    A comparison that never ran is not reported as one, so no objection speaks of pairs that nobody won and the
    record holds no count of wins. One heard is fewer than two. (No pair is asked and no challenger runs with one
    heard whatever the stage's stop says; the two lines on that are a guard, not what the stop is held by.)"""
    rep = _replay(**{"decide:brief:SEAT2": "not json", "decide:brief:SEAT2#retry": "still not json",
                     "decide:brief:SEAT1": "not json", "decide:brief:SEAT1#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["SEAT1", "SEAT2"]  # of three seated, SEAT3 alone was heard
    assert any("Fewer than two advocates were heard" in o for o in objs)
    assert not any("No pair was won" in o for o in objs)
    assert (decision["decisions"], decision["pairs"], decision["order"], decision["wins"], decision["challenge"]) == (
        [], [], [], {}, {})
    assert not [t for t in _tags(tmp_path) if t.startswith(("decide:pair", "decide:challenge"))]


def test_the_prompts_that_are_sent_keep_the_decided_order_and_carry_the_pis_two_cautions(projects, findings, tmp_path, monkeypatch):
    """A1, A4, A7. Read from what the stage sends, so that a sentence dropped from a prompt and a block dropped from
    the stage both fail here. The PI is told that one of the two must be chosen, and that being raised in the
    comparator too does not make a mechanism less involved. With an order decided, the answer's writer is told not to
    reorder it and not to present the first of two mechanisms that were not separated as the winner, and its revision
    is told not to reorder the decided mechanisms on what the checks found. A test can hold that each is sent, not
    that a model heeds it."""
    from mechanist.records import ToolResult
    r, ctx = _runner(projects, tmp_path, _replay())
    sent, real = {}, r.llm.backend.complete

    def complete(tag, system, user, temperature=None):
        sent[tag] = " ".join(f"{system} {user}".split())
        return real(tag, system, user, temperature)
    monkeypatch.setattr(r.llm.backend, "complete", complete)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    pairs = [text for tag, text in sent.items() if tag.startswith("decide:pair")]
    assert decision["order"] and len(pairs) >= 6  # three seated: every pair in both seats
    for text in pairs:
        assert "You must choose one." in text and "does not make a mechanism less involved" in text
    seen = {}

    def fake(llm, tag, user, system=agents.ANSWER_SYSTEM):
        seen[tag] = " ".join(user.split())
        return {"answers": [_ans("Does the loop drive it?", "The alpha loop drives it.")], "whats_new": []}
    monkeypatch.setattr(agents, "answer_question", fake)
    monkeypatch.setattr(r, "_run_answer_checks", lambda ctx, first, every: (
        [ToolResult(id="R0900", tool="robustness", args={"feature": "x"}, ok=True, summary="holds in 3 of 4 donors")], []))
    r._answer_question(ctx, CIRCS, ENTRIES, {}, decision)
    first, revised = seen["ruled_out:answer"], seen["ruled_out:answer_revise"]
    assert "do not reorder it" in first and "must not present the one listed first as the winner" in first
    assert "do not reorder the decided mechanisms" in revised


def _parts(head, n):
    """n sentences that can be told apart and hold no digit: "<head> part ab ends here." """
    return " ".join(f"{head} part {chr(97 + i // 26)}{chr(97 + i % 26)} ends here." for i in range(n))


def test_a_text_cut_for_a_prompt_ends_at_a_sentence_and_the_prompt_says_how_many_are_missing(projects, findings, tmp_path,
                                                                                              monkeypatch):
    """C5, Q7. A circuit's summary and the reason a mechanism stands are cut for the seating prompt, a thread's answer
    for its role's write-up. Each used to be cut at a character count, inside a word, with nothing said. What is
    shown now ends at a whole sentence, and the prompt says how many sentences it does not show."""
    import re
    texts = {"Summary": (_parts("Summary", 40), "decide:seat", "this summary"),
             "Reason": (_parts("Reason", 25), "decide:seat", "this reason"),
             "Answer": (_parts("Answer", 320), "decide:brief:SEAT1", "this answer")}
    assert len(texts["Summary"][0]) > 800 and len(texts["Reason"][0]) > 400 and len(texts["Answer"][0]) > 8000
    circs = [{**CIRCS[0], "summary": texts["Summary"][0]}, CIRCS[1]]
    entries = [ENTRIES[0], {**ENTRIES[1], "because": texts["Reason"][0]}]
    rep = _replay(**{"decide:Q01": [_call("lineage_share", lineage="B cell"), _answer(texts["Answer"][0], ["R0001"])]})
    r, ctx = _runner(projects, tmp_path, rep)
    sent, real = {}, r.llm.backend.complete

    def complete(tag, system, user, temperature=None):
        sent.setdefault(tag, user)
        return real(tag, system, user, temperature)
    monkeypatch.setattr(r.llm.backend, "complete", complete)
    r._decide(ctx, circs, entries, {}, [])
    for head, (text, tag, what) in texts.items():
        total, prompt = text.count(f"{head} part"), sent[tag]
        shown = len(re.findall(rf"{head} part [a-z][a-z] ends here\.", prompt))
        assert 0 < shown < total, (head, shown)
        assert prompt.count(f"{head} part") == shown, f"{head}: a sentence is shown in part"
        assert f"[{total - shown} more sentences of {what} are not shown here for want of room]" in prompt, head
    # a text that fits is sent as it was written
    assert "myeloid cells feed themselves" not in sent["decide:seat"] and "T cells drive it" in sent["decide:seat"]
    assert "not shown here for want of room" not in sent["decide:brief:SEAT2"]


def test_a_second_row_for_one_mechanism_and_aspect_in_a_write_up_is_said_in_the_objections(projects, findings, tmp_path):
    """A4. The comparator's first write-up gave SEAT1 "involved" twice, for and then against. The first row is the
    reading; the objections say that the later one was not read and which reading it gave."""
    rep = _replay(**{"decide:reading:comparator": json.dumps({"readings": [
        {"key": "SEAT1", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0016"]},
        {"key": "SEAT1", "aspect": "involved", "reading": "against", "text": "absent", "by": "data", "ids": ["R0016"]}]})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = [x for x in decision["readings"] if (x["reader"], x["key"], x["aspect"]) == ("comparator", "SEAT1", "involved")]
    assert [x["reading"] for x in got] == ["for"]
    said = [o for o in objs if o.startswith("SEAT1 comparator involved:") and "not read" in o]
    assert len(said) == 1 and '"against"' in said[0] and "1 later row" in said[0]


def test_the_challengers_positive_control_may_be_an_earlier_result_its_thread_cited(projects, findings, tmp_path):
    """A3, A5, E2. The challenger's result is its own thread's (R0027). Its positive control may be a test in the
    material its write-up is shown: here R0000, a result of an earlier stage that its thread's answer cites."""
    from mechanist.records import ToolResult
    old = ToolResult(id="R0000", tool="lineage_share", args={"lineage": "B cell"}, ok=True,
                     summary="B cell share: detected in the positive tissue")
    rep = _replay(**{
        "decide:Q07": [_call("lineage_share", lineage="B cell"),
                       _answer("The rival's signal is there (R0027); the same measurement detects it elsewhere (R0000).",
                               ["R0027", "R0000"])],
        "decide:challenge": json.dumps({"rival": "SEAT1", "observation": "o", "test": "t", "result": "for_rival",
                                        "text": "the rival's signal is there", "ids": ["R0027"],
                                        "control": {**CONTROL, "id": "R0000"}}),
        # the test counts, so the leader's pair with that rival is put to the PI again (A5)
        "decide:pair2:SEAT3:SEAT1": _pair(2, ["data_for"]), "decide:pair2:SEAT1:SEAT3": _pair(1, ["data_for"])})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {"R0000": old}, [])
    ch = decision["challenge"]
    assert (ch["counts"], ch["control"].get("id"), ch["ids"], ch["note"]) == (True, "R0000", ["R0027"], "")


def test_a_reading_word_the_form_does_not_have_is_said_and_ids_in_one_string_are_read(projects, findings, tmp_path):
    """A4. "supports" is none of for, against and silent: the row is kept as silent, does not count, and an objection
    names the word. A reading that gives its ids in one string, in lower case, cites those results and counts."""
    rep = _replay(**{"decide:reading:comparator": json.dumps({"readings": [
        {"key": "SEAT1", "aspect": "involved", "reading": "supports", "text": "present", "by": "data", "ids": ["R0016"]},
        {"key": "SEAT3", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": "r0016"}]})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = {(x["key"], x["aspect"]): x for x in decision["readings"] if x["reader"] == "comparator"}
    assert (got["SEAT1", "involved"]["reading"], got["SEAT1", "involved"]["counts"]) == ("silent", False)
    assert (got["SEAT3", "involved"]["ids"], got["SEAT3", "involved"]["counts"]) == (["R0016"], True)
    said = [o for o in objs if o.startswith("SEAT1 comparator involved:") and '"supports"' in o]
    assert len(said) == 1 and "kept as silent" in said[0]


def test_answer_with_no_rejections_uses_linked_observations_and_prior_work(projects, findings, tmp_path, monkeypatch):
    from mechanist.records import ToolResult

    runner, ctx = _runner(projects, tmp_path, _replay(), lab_results="")
    measured = ToolResult(id="R0010", ok=True, tool="lineage_share", args={}, summary="Group A 14%, group B 8%.")
    paper = ToolResult(id="R0011", ok=True, tool="literature_search", args={},
                       summary="PMID 1234. The response followed the signal.")
    ctx["circuits"] = {"results": [measured.model_dump()]}
    ctx["novelty"] = {"results": [paper.model_dump()], "circuits": [{"rank": 1, "closest_prior": [
        {"id": paper.id, "pmid": "1234", "quote": "The response followed the signal."}]}]}
    runner._agenda = lambda ctx: ([{**CIRCS[0], "edges": [{"ids": [measured.id]}]}], [])
    runner.stage = lambda name, deps, fn: fn()

    def answer(llm, tag, user):
        assert "[R0010] Group A 14%, group B 8%." in user
        assert "[R0011] PMID 1234: The response followed the signal." in user
        return {"answers": [{"answer": "A leads.", "why": [
            {"text": "Group A reached 14%.", "ids": [measured.id]},
            {"text": "The response followed the signal.", "ids": [paper.id]},
            {"text": "The study found 14%.", "ids": [paper.id]},
            {"text": "The lab confirmed this.", "ids": ["LAB"]}]}]}

    monkeypatch.setattr(agents, "answer_question", answer)
    out = runner._s_ruled_out(ctx)
    assert out["items"] == []
    assert [w["ids"] for w in out["answers"][0]["why"]] == [[measured.id], [paper.id]]
    assert sum("reason dropped" in o for o in out["objections"]) == 2
