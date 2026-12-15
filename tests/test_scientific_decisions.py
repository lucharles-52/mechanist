"""Regression tests for the scientific decisions that reach the answer page."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from mechanist import investigate, present
from mechanist.records import ToolResult
from mechanist.runner import Runner


def synthetic_result(rid, tool):
    return ToolResult(id=rid, tool=tool, args={}, ok=True, summary="Synthetic evidence")


class DecisionChecks(unittest.TestCase):
    def test_01_question_survives_an_empty_rejection_list(self):
        """A supplied question still reaches the answer writer without any rejections."""
        runner = object.__new__(Runner)
        runner.cfg = SimpleNamespace(ruled_out_items=10, guidance="")
        runner.stage = lambda name, dependencies, fn: fn()
        runner._agenda = lambda ctx: ([{"rank": 1, "title": "A"}], [])
        runner._answer_question = Mock(return_value=([{"answer": "A"}], [], [], []))
        context = {"load": {"question": "Which explanation leads?"}, "circuits": {}}
        result = runner._s_ruled_out(context)
        self.assertTrue(
            result.get("answers") or runner._answer_question.called, "No rejection to check also suppressed the answer."
        )

    def test_02_unresolved_fact_is_not_published_as_evidence(self):
        """A made-up source cannot become a reason with empty provenance."""
        answer = {
            "answer": "I favor a compositional difference.",
            "why": [{"text": "The cell fraction doubled.", "ids": ["R9999"]}],
        }
        rows, _, _ = investigate.check_question_answers({"answers": [answer]}, "", set())
        self.assertFalse(
            any(r.get("why") for r in rows), "The citation disappeared but the supposed observation survived."
        )

    def test_03_a_bare_hedge_is_not_a_decision(self):
        """An objection alone does not keep a non-answer off the page."""
        rows, _, _ = investigate.check_question_answers({"answers": [{"answer": "The data cannot say."}]}, "", set())
        self.assertFalse(rows, "The answer list still contains the bare hedge.")

    def test_04_support_without_comparison_is_not_a_win(self):
        """A compatible result for B never assessed A. It cannot split the pair."""
        readout = [{"test": "T1", "bears_on": [{"circuit": 2, "outcome": "supports"}]}]
        order, _, _ = investigate.regrade_order([2, 1], [{"rank": 1}, {"rank": 2}], readout)
        self.assertFalse(order, "A one-sided result authorized a reversal.")

    def test_05_a_conflicting_result_id_cannot_resolve_silently(self):
        """The loader may fail explicitly or preserve both distinct, qualified sources."""
        with tempfile.TemporaryDirectory() as folder:
            for stage, tool in [("novelty", "literature_search"), ("ruled_out", "test")]:
                record = synthetic_result("R0001", tool).model_dump()
                (Path(folder) / (stage + ".json")).write_text(json.dumps({"results": [record]}), encoding="utf-8")
            try:
                with pytest.warns(RuntimeWarning, match="R0001"):
                    _, results = present.load_run(Path(folder))
                self.assertNotIn("R0001", results)
            except ValueError as exc:
                self.assertIn("R0001", str(exc))
                return
            self.assertEqual(
                {r["tool"] for r in results.values()},
                {"literature_search", "test"},
                "The loader silently kept just one of two distinct results.",
            )

    def test_06_preserve_the_underlying_result_of_an_answer_check(self):
        """Reproduce the in-place result append performed by the real thread loop."""
        runner = object.__new__(Runner)
        runner._findings = lambda ctx: (None, [], "")
        runner.toolbox = lambda findings: SimpleNamespace(has_cells=True)

        def run_synthetic_thread(ctx, questions, results, *args, **kwargs):
            results.append(synthetic_result("R0001", "compute"))
            questions.append(
                SimpleNamespace(text="Compare A with B", status="answered", answer="A exceeds B.", result_ids=["R0001"])
            )
            return questions, results, []

        runner._thread_loop = run_synthetic_thread
        out, _ = runner._run_answer_checks({}, {"answers": [{"tests": ["Compare A with B"]}]}, {})
        self.assertIn(
            ("R0001", "compute"), [(r.id, r.tool) for r in out], "The summary survived but its measurement did not."
        )


def test_only_observations_traceable_to_their_own_sources_survive():
    sources = {"R0001": "Rate 12 percent", "F0002": "Rate 2 percent"}
    reasons = [
        {"text": "Rate 2 percent.", "ids": ["R0001"]},
        {"text": "An unsupported difference."},
        {"text": "A reported difference.", "ids": ["LAB"]},
        {"text": "Rate 2 percent in F2."},
        {"text": "Rate 12 percent.", "ids": "R1"},
        {"text": "Rate 2 percent.", "ids": ["R0003"]},
    ]
    reply = {"answers": [{"answer": "A leads.", "why": reasons}]}
    rows, _, objections = investigate.check_question_answers(
        reply, "Rate 12 percent and 2 percent", {*sources, "R0003"}, sources=sources
    )
    assert rows[0]["why"] == [
        {"text": "Rate 2 percent in F2.", "ids": ["F0002"]},
        {"text": "Rate 12 percent.", "ids": ["R0001"]},
    ]
    assert sum("reason dropped" in o for o in objections) == 4


def test_inconclusive_revision_does_not_erase_a_call_or_hide_the_missing_update():
    first = {"answers": [{"question": "Which leads?", "answer": "A leads, although the timing is unclear."}]}
    revised = {"answers": [{"question": "Which leads?", "answer": "Insufficient evidence."}]}
    shown, objections = investigate.revised_reply(first, revised, ["R0009"])
    assert shown == first and any("R0009" in o for o in objections)
    tied = {
        "answers": [
            {"answer": "First place remains open between A and B.", "cheapest_test": "Compare the timing of A and B."}
        ]
    }
    rows, _, objections = investigate.check_question_answers(tied, "", set(), first_open=True)
    assert rows[0]["cheapest_test"] and not any("hedges" in o for o in objections)


def test_one_sided_tests_and_conflicting_assessments_cannot_combine_into_a_win():
    better = {"circuit": 2, "outcome": "supports"}
    worse = {"circuit": 1, "outcome": "against"}
    neutral = {"circuit": 1, "outcome": "neutral"}
    readout = [
        {"test": "T1", "bears_on": [better]},
        {"test": "T2", "bears_on": [neutral]},
        {"test": "T3", "bears_on": [better, worse]},
        {"test": "T4", "bears_on": [better, neutral, {**neutral, "outcome": "supports"}]},
        {"test": "T5", "bears_on": [better, {**neutral, "uncontrolled": True}]},
    ]
    circuits = [{"rank": 1}, {"rank": 2}]
    assert not investigate.splitting_tests(readout)
    assert not investigate.regrade_order([2, 1], circuits, readout)[0]
    readout.append({"test": "T6", "bears_on": [better, neutral]})
    assert investigate.splitting_tests(readout) == {"T6"}
    assert investigate.regrade_order([2, 1], circuits, readout)[0] == {2: 1, 1: 2}


def test_new_checks_start_after_both_late_search_stages_and_reject_ambiguous_inputs():
    runner = object.__new__(Runner)
    earlier = synthetic_result("R0007", "lookup").model_dump()
    later = synthetic_result("R0011", "literature_search").model_dump()
    ctx = {"experiment": {"results": [earlier]}, "therapy": {"results": [earlier]}, "novelty": {"results": [later]}}
    prior = runner._prior_results(ctx)
    assert [r.id for r in prior] == ["R0007", "R0011"]
    runner._findings = lambda ctx: (None, [], "")
    runner.toolbox = lambda findings: SimpleNamespace(
        has_cells=True, run=lambda call, rid: synthetic_result(rid, call.tool)
    )
    out, _ = runner._run_answer_checks(ctx, {"answers": [{"checks": ["GENE@line"]}]}, {r.id: r for r in prior})
    assert [r.id for r in out] == ["R0012"]
    ctx["ruled_out"] = {"results": [{**later, "tool": "compute"}]}
    with pytest.raises(ValueError, match="R0011"):
        runner._prior_results(ctx)


def test_duplicate_copies_of_the_same_source_remain_citable(tmp_path):
    record = synthetic_result("R0001", "compute").model_dump()
    for stage in ("investigate", "chase"):
        (tmp_path / f"{stage}.json").write_text(json.dumps({"results": [record]}))
    _, results = present.load_run(tmp_path)
    assert results == {"R0001": record}
