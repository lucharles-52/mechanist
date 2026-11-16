"""The decision before the answer, end to end on the synthetic study with a scripted model (docs/SPEC.md, section A):
the roles run as threads, their write-ups are checked, every pair is decided in both orders, the challenger aims at
the leader, and the answer's prompt carries the order."""

import json

from conftest import make_cells
from test_runner import _cfg

from mechanist import agents, decide, report
from mechanist.llm import Replay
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


def _pair(winner, basis):
    return json.dumps({"winner": winner, "basis": basis, "why": "it is known to work", "flip": "blockade does nothing"})


def _replay(**over):
    rep = {
        "decide:seat": json.dumps({"seats": [{"id": "N02", "same_as": 0, "rests_on": "bench", "passage":
                                              "Recombinant ligand alpha added to cultured stromal cells induced the chemokine"}]}),
        # threads: three advocates (Q01-Q03), comparator, timeline, clinician (Q04-Q06), then the challenger (Q07)
        "decide:Q01": _thread("R0001"), "decide:Q02": _thread("R0006"), "decide:Q03": _thread("R0011"),
        "decide:Q04": _thread("R0016"), "decide:Q05": _thread("R0021"), "decide:Q06": _thread("R0026"),
        "decide:Q07": _thread("R0027"),
        "decide:brief:K1": json.dumps({"version": "myeloid loop", "steps": [], "data_for": [{"what": "B cells present", "ids": ["R0001"]}],
                                       "bridge": "", "prediction": "p1", "test": "t1"}),
        "decide:brief:K2": json.dumps({"version": "T loop", "steps": [
            {"step": "T cells act", "known_by": "literature", "passage": "A sentence no retrieved paper holds at all", "ids": []}],
            "data_for": [], "bridge": "", "prediction": "p2", "test": "t2"}),
        "decide:brief:K3": json.dumps({"version": "alpha loop", "steps": [
            {"step": "alpha acts on stroma", "known_by": "bench", "passage": "Blocking the receptor abolished the response", "ids": []}],
            "data_for": [], "bridge": "b3", "prediction": "p3", "test": "t3"}),
        "decide:reading:comparator": json.dumps({"readings": [
            {"key": "K3", "aspect": "specific", "reading": "against", "text": "not above the comparator", "by": "data", "ids": ["R0016"]},
            {"key": "K1", "aspect": "involved", "reading": "for", "text": "present", "by": "data", "ids": ["R0016"]}]}),
        "decide:reading:timeline": json.dumps({"readings": []}),
        "decide:reading:clinician": "not json", "decide:reading:clinician#retry": "still not json",
        "decide:pair:K1:K2": _pair(1, ["data_for"]), "decide:pair:K2:K1": _pair(2, ["data_for", "literature"]),
        "decide:pair:K1:K3": _pair(2, ["bench"]), "decide:pair:K3:K1": _pair(1, ["bench", "story"]),
        "decide:pair:K2:K3": _pair(2, ["bench"]), "decide:pair:K3:K2": _pair(1, ["bench"]),
        "decide:challenge": json.dumps({"rival": "K1", "observation": "o", "test": "t", "result": "against_leader",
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
    assert [(c["key"], c["source"]) for c in decision["contenders"]] == [("K1", "circuit"), ("K2", "circuit"), ("K3", "readout")]
    assert decision["order"] == ["K3", "K1", "K2"] and decision["leader"] == "K3"
    assert decision["wins"] == {"K1": 1, "K2": 0, "K3": 2}
    # K2 was asked second and named itself on data it does not have and a passage nobody found: K1 wins that pair
    k21 = next(d for d in decision["decisions"] if (d["a"], d["b"]) == ("K2", "K1"))
    assert k21["winner"] == "K1" and k21["basis"] == ["data_for"] and {x["basis"] for x in k21["dropped"]} == {"literature"}
    assert decision["briefs"]["K3"]["grounds"] == ["bench"] and decision["briefs"]["K2"]["steps"][0]["known_by"] == "argued"
    # the comparator's reading against K3 had no positive control: kept, and it does not count
    against = next(x for x in decision["readings"] if x["key"] == "K3")
    assert against["reading"] == "against" and against["counts"] is False
    # the challenger aimed at the leader; its result against it had no control, so no pair was asked again
    assert decision["challenge"]["leader"] == "K3" and decision["challenge"]["counts"] is False
    assert len(decision["decisions"]) == 6
    assert [q["id"] for q in decision["questions"]] == [f"Q{n:02d}" for n in range(1, 8)]
    assert {x.id for x in new_res} >= {"R0001", "R0027"}
    assert any("clinician" in o for o in objs)  # a role whose write-up could not be read is said, not hidden


def test_a_challenge_that_counts_reopens_only_the_leaders_pair(projects, findings, tmp_path):
    rep = _replay(**{
        "decide:challenge": json.dumps({"rival": "K1", "observation": "o", "test": "t", "result": "for_rival",
                                        "text": "the rival's signal is there", "ids": ["R0027"]}),
        "decide:pair2:K3:K1": _pair(2, ["data_for"]), "decide:pair2:K1:K3": _pair(1, ["data_for"])})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["challenge"]["counts"] is True and len(decision["decisions"]) == 8
    assert decision["order"] == ["K1", "K3", "K2"] and decision["wins"] == {"K1": 2, "K2": 0, "K3": 1}


def test_no_decision_without_two_contenders_or_when_switched_off(projects, findings, tmp_path):
    r, ctx = _runner(projects, tmp_path, {})
    assert r._decide(ctx, CIRCS[:1], ENTRIES[:1], {}, []) == ({}, [], [])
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
    assert "THE DECISION" in seen["user"] and '1. "The alpha to stroma to chemokine loop" (argued against earlier, entry N02)' in seen["user"]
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
    assert "THE DECISION" in seen[1][1] and '1. "The alpha to stroma to chemokine loop" (argued against earlier, entry N02)' in seen[1][1]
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


def test_a_reading_on_a_finding_of_this_run_counts_as_data(projects, findings, tmp_path):
    """The comparator's natural evidence is the run's own per-donor contrasts (findings): they are data of this run."""
    r, ctx = _runner(projects, tmp_path, _replay())
    fid = ctx["findings"]["findings"][0]["id"]
    rep = _replay(**{"decide:reading:comparator": json.dumps({"readings": [
        {"key": "K2", "aspect": "involved", "reading": "for", "text": "raised in the disease", "by": "data", "ids": [fid]}]})})
    r, ctx = _runner(projects, tmp_path / "f", rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = next(x for x in decision["readings"] if x["key"] == "K2")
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
        "decide:brief:K2": json.dumps({"version": "T loop", "steps": [
            {"step": "T cells act", "known_by": "literature", "passage": sentence, "ids": []}],
            "data_for": [], "bridge": "", "prediction": "p2", "test": "t2"})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {"R0000": old}, [])
    assert decision["briefs"]["K2"]["steps"][0]["known_by"] == "literature"
    assert decision["briefs"]["K2"]["grounds"] == ["literature"]


def test_a_mechanism_whose_advocate_was_not_heard_is_not_ranked(projects, findings, tmp_path):
    """A7: no mechanism loses a pair because its advocate's write-up could not be read."""
    rep = _replay(**{"decide:brief:K2": "not json", "decide:brief:K2#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["K2"]
    assert decision["order"] == ["K3", "K1"] and "K2" not in decision["wins"]
    assert all("K2" not in (d["a"], d["b"]) for d in decision["decisions"]) and len(decision["decisions"]) == 2
    assert [c["key"] for c in decision["contenders"]] == ["K1", "K2", "K3"]  # still a contender, nothing removed
    assert any("K2" in o and "not heard" in o for o in objs)
    assert "Not heard" in decide.decision_text(decision)
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "Not heard" in md and "Every pair of mechanisms was put" not in md  # K2's pairs were not put to the PI


def test_an_empty_brief_is_not_heard_either(projects, findings, tmp_path):
    rep = _replay(**{"decide:brief:K2": json.dumps({})})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert decision["unheard"] == ["K2"] and decision["order"] == ["K3", "K1"]


def test_a_finding_is_data_and_never_the_positive_control(projects, findings, tmp_path):
    """E2's control is a test that was run (a result); the findings stage's contrasts are data, not controls."""
    r, ctx = _runner(projects, tmp_path, _replay())
    f1, f2 = (f["id"] for f in ctx["findings"]["findings"][:2])
    seen = [_call("lineage_share", lineage="B cell"),  # the comparator's answer cites both findings, so it had them
            _answer(f"B cells are present in the disease (R0016, {f1}, {f2}).", ["R0016", f1, f2])]
    rep = _replay(**{"decide:Q04": seen, "decide:reading:comparator": json.dumps({"readings": [
        {"key": "K2", "aspect": "involved", "reading": "against", "text": "not raised", "by": "data", "ids": [f1],
         "control": {"id": f1, "shows": "the same contrast detects another gene in these cells", "known_by": f2}}]})})
    r, ctx = _runner(projects, tmp_path / "f", rep)
    decision, _res, _objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    got = next(x for x in decision["readings"] if x["key"] == "K2")
    assert got["counts"] is False and "positive control" in got["note"]


def test_with_one_advocate_heard_there_is_no_order(projects, findings, tmp_path):
    rep = _replay(**{"decide:brief:K2": "not json", "decide:brief:K2#retry": "still not json",
                     "decide:brief:K1": "not json", "decide:brief:K1#retry": "still not json"})
    r, ctx = _runner(projects, tmp_path, rep)
    decision, _res, objs = r._decide(ctx, CIRCS, ENTRIES, {}, [])
    assert not decision.get("order") and any("not heard" in o for o in objs)
    assert decision["unheard"] == ["K1", "K2"]
    text = decide.decision_text(decision)  # the answer's writer is still told who was not heard, and that no order exists
    assert "Not heard" in text and "circuit 1" in text and "circuit 2" in text and "no order" in text.lower()
    md = "\n".join(report.decision_section({"ruled_out": {"decision": decision}}))
    assert "Not heard" in md and "no order" in md.lower()
