"""scripts/ruled_out_readout.py: a finished ruled-out stage read again. What the script itself decides is tested here
(the folder it may write to, the results the decision and the answer are given, what it says it did); the decision and
the answer are the stage's own code (tests/test_decide_stage.py), stood in for by a recorder."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml
from test_runner import _cfg

from mechanist.records import Question, ToolResult
from mechanist.runner import Runner

spec = importlib.util.spec_from_file_location("ror", Path(__file__).parents[1] / "scripts" / "ruled_out_readout.py")
ror = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ror)

QUESTION = "Does the alpha to stroma to chemokine loop drive the lesion?"
NOT_SEATED = "No decision was made: fewer than two mechanisms were seated (1), so there was nothing to compare."


def _res(rid, text):
    return ToolResult(id=rid, tool="test", args={}, ok=True, summary=text).model_dump()


def _source(tmp_path, projects, standing=True, **cfg) -> Path:
    """A finished ruled-out stage: one stress-test thread (R0001, R0002), then the results its own decision and
    answer added (R0003, R0004), which a stage that decides now would not yet have, and one only its read-out's
    entry cites (R0005)."""
    src = tmp_path / "runs" / "src"
    src.mkdir(parents=True)
    c = _cfg(projects).model_copy(update={"guidance": QUESTION, **cfg})
    (src / "config.yaml").write_text(yaml.safe_dump(c.model_dump(), sort_keys=False))
    ro = {"items": [{"id": "N01", "kind": "alternative", "claim": "The alpha loop", "recorded": "set aside",
                     "source": "circuits", "ids": [], "reason": "", "question_id": "Q01", "cell": ""}],
          "entries": [{"id": "N01", "kind": "alternative", "claim": "The alpha loop",
                       **({"standing": "candidate"} if standing else {}),
                       "verdict": "not_shown", "because": "", "tests": [{"what": "w", "result": "r", "ids": ["R0002", "R0005"]}]}],
          "questions": [Question(id="Q01", text="Claim: The alpha loop", result_ids=["R0001", "R0002"]).model_dump()],
          "results": [_res("R0001", "thread, first"), _res("R0002", "thread, second"),
                      _res("R0003", "a role thread of the earlier decision"), _res("R0004", "the earlier answer's own check"),
                      _res("R0005", "what the read-out's entry cites")],
          "decision": {}, "answers": [{"id": "A1", "answer": "the earlier answer"}], "whats_new": [],
          "objections": ["Numbers not found in Q01's answer: 7.", "An objection of the earlier answer."]}
    (src / "ruled_out.json").write_text(json.dumps(ro))
    return src


BANNER = "> **A replay of the ruled-out stage.** Redone on the stress tests of `src`: "
REREAD = [{"id": "N01", "kind": "alternative", "claim": "The alpha loop", "standing": "candidate", "verdict": "not_shown",
           "because": "read again", "tests": []}]


def _run(monkeypatch, capsys, src, out, *flags, answers=({"id": "A1", "answer": "the new answer"},), decision=None,
         objections=(NOT_SEATED,), answer_only=True):
    seen = {}

    def read_out(self, circs, items, qs, every):
        seen.update(readout=sorted(every))
        return REREAD, ["A read-out objection."]

    def stand_in(self, ctx, circs, entries, every, ro_qs, decide_on=True):
        seen.update(every=sorted(every), decide_on=decide_on)
        return {"entries": entries, "decision": decision or {}, "answers": list(answers), "whats_new": [],
                "results": [ToolResult(id="R0003", tool="test", args={}, ok=True, summary="the new answer's check")],
                "objections": list(objections) if decide_on else []}
    monkeypatch.setattr(Runner, "decide_and_answer", stand_in)
    monkeypatch.setattr(Runner, "readout_ruled_out", read_out)
    monkeypatch.setattr(ror.report, "build", lambda cfg, ctx, out: ("# Report\n\nThe body.", {}))
    monkeypatch.setattr(sys, "argv", ["ruled_out_readout.py", "--from", str(src), "--out", str(out),
                                      *(["--answer-only"] if answer_only else []), *flags])
    ror.main()
    return seen, json.loads((out / "ruled_out.json").read_text()), (out / "report.md").read_text(), capsys.readouterr().out


def test_the_decision_is_given_the_results_the_stage_had_and_no_later_ones(projects, tmp_path, monkeypatch, capsys):
    """B. A replay stands for a run of the stage: its roles may not read the source answer's own checks, which a stage
    that decides before its answer does not have yet (the nine runs of 18 Nov had 17 to 25 such results)."""
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    seen, new, md, said = _run(monkeypatch, capsys, src, out)
    assert seen == {"every": ["R0001", "R0002", "R0005"], "decide_on": True}  # the read-out was kept, with what it cites
    assert [(r["id"], r["summary"]) for r in new["results"]] == [
        ("R0001", "thread, first"), ("R0002", "thread, second"), ("R0005", "what the read-out's entry cites"),
        ("R0003", "the new answer's check")]
    assert new["objections"] == ["Numbers not found in Q01's answer: 7.", NOT_SEATED]
    assert new["answers"] == [{"id": "A1", "answer": "the new answer"}]
    # what was redone is said as it was (second review, A 3.3, B S1): no decision was made here, so none was redone
    why = "fewer than two mechanisms were seated (1), so there was nothing to compare"
    assert md == (f"# Report\n\n{BANNER}the answer and its own checks. No decision before the answer was made ({why}). "
                  "Every earlier stage is that run's, unchanged.\n\nThe body.")
    assert f"no decision ({why})" in said


def test_without_answer_only_the_read_out_is_redone_and_said(projects, tmp_path, monkeypatch, capsys):
    """B8. The read-out is redone from the threads' results alone (what a kept entry cites belongs to the read-out
    that is being replaced), its objections are kept, and the report says it was redone. --answer-only keeps a
    read-out only when every entry has a standing."""
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    seen, new, md, _said = _run(monkeypatch, capsys, src, out, answer_only=False)
    assert seen["readout"] == ["R0001", "R0002"] == seen["every"]
    assert new["entries"] == REREAD
    assert new["objections"] == ["Numbers not found in Q01's answer: 7.", "A read-out objection.", NOT_SEATED]
    assert md.split("\n\n")[1].startswith(BANNER + "the read-out, the answer and its own checks. No decision")
    src2 = _source(tmp_path / "b", projects, standing=False)
    seen2, new2, md2, _said = _run(monkeypatch, capsys, src2, tmp_path / "runs" / "new2")
    assert seen2["readout"] == ["R0001", "R0002"] and new2["entries"] == REREAD and (BANNER + "the read-out, ") in md2


def test_a_decision_that_was_made_is_said_as_redone(projects, tmp_path, monkeypatch, capsys):
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    two = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
           {"key": "SEAT2", "source": "circuit", "rank": 2, "title": "T cell loop"}]
    decision = {"contenders": two, "order": ["SEAT2", "SEAT1"], "unheard": [], "wins": {"SEAT2": 1}, "decisions": [{}, {}],
                "pairs": [{"a": "SEAT1", "b": "SEAT2", "result": "SEAT2"}]}
    seen, _new, md, said = _run(monkeypatch, capsys, src, out, decision=decision, objections=())
    assert "readout" not in seen  # kept
    # B8 (whole-branch review, 4 Dec): the banner said "its roles ran new tests in the data" of every decision. Here
    # no role thread added a result (the one new result is the answer's check), and that is what is said
    assert md.split("\n\n")[1] == (BANNER + "the decision before the answer (its roles added no new result), the "
                                    "answer and its own checks. Every earlier stage is that run's, unchanged.")
    assert "decided order: circuit 2, circuit 1" in said


def test_what_the_roles_added_and_a_first_place_left_open_are_said_as_they_happened(projects, tmp_path, monkeypatch,
                                                                                     capsys):
    """B8 (whole-branch review, 4 Dec). A role thread that added a result is counted from the decision's own threads,
    and an order whose first place the decision left open (A7: the askings did not separate the top two, the top is
    level, or a seated mechanism was not heard) is not printed as the decided order."""
    two = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
           {"key": "SEAT2", "source": "circuit", "rank": 2, "title": "T cell loop"}]
    made = {"contenders": two, "order": ["SEAT2", "SEAT1"], "unheard": [], "wins": {"SEAT2": 1}, "decisions": [{}, {}],
            "pairs": [{"a": "SEAT1", "b": "SEAT2", "result": "SEAT2"}],
            "questions": [{"id": "Q02", "result_ids": ["R0003"]}, {"id": "Q03", "result_ids": []}]}
    _seen, _new, md, said = _run(monkeypatch, capsys, _source(tmp_path, projects), tmp_path / "runs" / "new",
                                 decision=made, objections=())
    assert (BANNER + "the decision before the answer (its roles added 1 new result), the answer") in md
    assert "decided order: circuit 2, circuit 1" in said
    for n, how in enumerate(({"first": {"pair": ["SEAT2", "SEAT1"], "askings": 4, "won": {"SEAT2": 2, "SEAT1": 2},
                                        "firm": False}},
                             {"level": [["SEAT2", "SEAT1"]]},
                             {"unheard": ["SEAT3"]})):
        _seen, _new, _md, said = _run(monkeypatch, capsys, _source(tmp_path / f"s{n}", projects),
                                      tmp_path / "runs" / f"open{n}", decision={**made, **how}, objections=())
        assert "order with first place left open: circuit 2, circuit 1" in said and "decided order" not in said, how


def test_a_source_run_without_the_decision_is_replayed_without_it_and_said(projects, tmp_path, monkeypatch, capsys):
    """Second review (B): without --no-decide the replay follows the source run's config; the last line said "no
    decision (no reason was given)"."""
    src, out = _source(tmp_path, projects, decide=False), tmp_path / "runs" / "new"
    _seen, _new, md, said = _run(monkeypatch, capsys, src, out, objections=())
    why = "switched off in the source run's config: decide is false"
    assert f"No decision before the answer was made ({why})." in md and f"no decision ({why})" in said


def test_the_refusal_names_the_first_stage_files_it_found(tmp_path):
    out = tmp_path / "taken"
    out.mkdir()
    for n in "abcde":
        (out / f"{n}.json").write_text("{}")
    assert ror.refusal(tmp_path / "src", out) == (
        "--out already holds stage files (a.json, b.json, c.json, d.json, ...): give a new folder, a replay never "
        "writes into a run")
    (out / "e.json").unlink()
    assert "(a.json, b.json, c.json, d.json): " in ror.refusal(tmp_path / "src", out)


def test_without_the_decision_the_banner_and_the_last_line_say_so(projects, tmp_path, monkeypatch, capsys):
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    seen, _new, md, said = _run(monkeypatch, capsys, src, out, "--no-decide")
    assert seen["decide_on"] is False
    assert md.split("\n\n")[1] == (BANNER + "the answer and its own checks. No decision before the answer was made "
                                    "(switched off with --no-decide). Every earlier stage is that run's, unchanged.")
    assert "no decision (switched off with --no-decide)" in said


def test_a_decision_without_an_order_is_said_as_that(projects, tmp_path, monkeypatch, capsys):
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    two = [{"key": "SEAT1", "source": "circuit", "rank": 1, "title": "Myeloid loop"},
           {"key": "SEAT2", "source": "circuit", "rank": 2, "title": "T cell loop"}]
    decision = {"contenders": two, "order": [], "unheard": [], "decisions": [{}, {}],
                "pairs": [{"a": "SEAT1", "b": "SEAT2", "result": "undecided"}]}
    _seen, _new, _md, said = _run(monkeypatch, capsys, src, out, decision=decision, objections=())
    assert "no order was decided" in said and "no decision" not in said


def test_a_folder_that_holds_a_runs_stage_files_is_refused(projects, tmp_path, monkeypatch, capsys):
    """A replay records its source and reads every other stage through it: a stage file already in --out would be
    read in place of the source's, and the run it belongs to would get a second ruled-out stage."""
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "taken"
    out.mkdir(parents=True)
    (out / "circuits.json").write_text("{}")
    with pytest.raises(SystemExit) as e:
        _run(monkeypatch, capsys, src, out)
    assert "circuits.json" in str(e.value) and not (out / "ruled_out.json").exists()
    with pytest.raises(SystemExit, match="not the source run"):
        _run(monkeypatch, capsys, src, src)
    # a replay that died part-way left no stage file: its folder can be used again (its model calls are kept there)
    part = tmp_path / "runs" / "part"
    (part / "llm_cache").mkdir(parents=True)
    (part / "events.jsonl").write_text("")
    _run(monkeypatch, capsys, src, part)
    assert (part / "ruled_out.json").exists()


def test_a_question_left_without_an_answer_fails_the_job(projects, tmp_path, monkeypatch, capsys):
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    with pytest.raises(SystemExit) as e:
        _run(monkeypatch, capsys, src, out, answers=())
    assert e.value.code not in (0, None) and "was not answered" in str(e.value)
    assert json.loads((out / "ruled_out.json").read_text())["answers"] == []  # what there is was written first
    # no question, no answer owed
    src2 = _source(tmp_path / "b", projects, guidance="")
    _run(monkeypatch, capsys, src2, tmp_path / "runs" / "new2", answers=())
