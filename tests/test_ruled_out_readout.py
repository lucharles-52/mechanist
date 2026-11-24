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


def _source(tmp_path, projects, **cfg) -> Path:
    """A finished ruled-out stage: one stress-test thread (R0001, R0002), then the results its own decision and
    answer added (R0003, R0004), which a stage that decides now would not yet have."""
    src = tmp_path / "runs" / "src"
    src.mkdir(parents=True)
    c = _cfg(projects).model_copy(update={"guidance": QUESTION, **cfg})
    (src / "config.yaml").write_text(yaml.safe_dump(c.model_dump(), sort_keys=False))
    ro = {"items": [{"id": "N01", "kind": "alternative", "claim": "The alpha loop", "recorded": "set aside",
                     "source": "circuits", "ids": [], "reason": "", "question_id": "Q01", "cell": ""}],
          "entries": [{"id": "N01", "kind": "alternative", "claim": "The alpha loop", "standing": "candidate",
                       "verdict": "not_shown", "because": "", "tests": [{"what": "w", "result": "r", "ids": ["R0002"]}]}],
          "questions": [Question(id="Q01", text="Claim: The alpha loop", result_ids=["R0001", "R0002"]).model_dump()],
          "results": [_res("R0001", "thread, first"), _res("R0002", "thread, second"),
                      _res("R0003", "a role thread of the earlier decision"), _res("R0004", "the earlier answer's own check")],
          "decision": {}, "answers": [{"id": "A1", "answer": "the earlier answer"}], "whats_new": [],
          "objections": ["Numbers not found in Q01's answer: 7.", "An objection of the earlier answer."]}
    (src / "ruled_out.json").write_text(json.dumps(ro))
    return src


def _run(monkeypatch, capsys, src, out, *flags, answers=({"id": "A1", "answer": "the new answer"},), decision=None,
         objections=(NOT_SEATED,)):
    seen = {}

    def stand_in(self, ctx, circs, entries, every, ro_qs, decide_on=True):
        seen.update(every=sorted(every), decide_on=decide_on)
        return {"entries": entries, "decision": decision or {}, "answers": list(answers), "whats_new": [],
                "results": [ToolResult(id="R0003", tool="test", args={}, ok=True, summary="the new answer's check")],
                "objections": list(objections) if decide_on else []}
    monkeypatch.setattr(Runner, "decide_and_answer", stand_in)
    monkeypatch.setattr(ror.report, "build", lambda cfg, ctx, out: ("# Report\n\nThe body.", {}))
    monkeypatch.setattr(sys, "argv", ["ruled_out_readout.py", "--from", str(src), "--out", str(out), "--answer-only", *flags])
    ror.main()
    return seen, json.loads((out / "ruled_out.json").read_text()), (out / "report.md").read_text(), capsys.readouterr().out


def test_the_decision_is_given_the_results_the_stage_had_and_no_later_ones(projects, tmp_path, monkeypatch, capsys):
    """B. A replay stands for a run of the stage: its roles may not read the source answer's own checks, which a stage
    that decides before its answer does not have yet (the nine runs of 18 Nov had 17 to 25 such results)."""
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    seen, new, md, said = _run(monkeypatch, capsys, src, out)
    assert seen == {"every": ["R0001", "R0002"], "decide_on": True}
    assert [(r["id"], r["summary"]) for r in new["results"]] == [
        ("R0001", "thread, first"), ("R0002", "thread, second"), ("R0003", "the new answer's check")]
    assert new["objections"] == ["Numbers not found in Q01's answer: 7.", NOT_SEATED]
    assert new["answers"] == [{"id": "A1", "answer": "the new answer"}]
    # what was redone is said as it was: a decision ran new tests, so "nothing else was rerun" was not true
    assert "nothing else was rerun" not in md and "the decision before the answer" in md and "`src`" in md
    assert md.startswith("# Report\n\n> ") and md.endswith("The body.")
    assert "no decision (fewer than two mechanisms were seated (1), so there was nothing to compare)" in said


def test_without_the_decision_the_banner_and_the_last_line_say_so(projects, tmp_path, monkeypatch, capsys):
    src, out = _source(tmp_path, projects), tmp_path / "runs" / "new"
    seen, _new, md, said = _run(monkeypatch, capsys, src, out, "--no-decide")
    assert seen["decide_on"] is False
    assert "decision" not in md.split("\n\n")[1] and "the answer" in md.split("\n\n")[1]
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
