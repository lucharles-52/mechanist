"""Synthetic tests of the intersection of the two formerly separate features."""

import json

import pytest
import test_decide_stage as decision_tests
import test_tissues as tissue_tests
from test_tissues import two  # noqa: F401

from mechanist import agents
from mechanist.runner import FP_DEFAULTS


def test_fingerprint_union():
    assert FP_DEFAULTS["tissues"] == {}
    for name in ["decide", "decide_reads", "decide_confirm", "decide_contenders"]:
        assert name in FP_DEFAULTS


@pytest.mark.usefixtures("two")
@pytest.mark.parametrize("decision_on", [False, True])
def test_multi_tissue_answer_has_right_evidence(projects, tmp_path, monkeypatch, decision_on):
    r = tissue_tests._runner(projects, tmp_path)
    r.cfg.guidance = decision_tests.QUESTION
    r.run(stop_after="findings")
    ctx = {k: json.loads((r.dir / f"{k}.json").read_text()) for k in ("load", "findings")}
    dec = {}
    if decision_on:
        r2, c2 = decision_tests._runner(projects, tmp_path / "adjudication", decision_tests._replay())
        dec, _, _ = r2._decide(c2, decision_tests.CIRCS, decision_tests.ENTRIES, {}, [])
        assert dec["leader"] == "SEAT3"
    seen = []

    def intercept(llm, tag, user, *args, **kwargs):
        seen.append(user)
        return {"answers": [], "whats_new": []}

    monkeypatch.setattr(agents, "answer_question", intercept)
    r._answer_question(ctx, decision_tests.CIRCS, decision_tests.ENTRIES, {}, dec)
    assert len(seen) == 1
    assert ("THE DECISION" in seen[0]) == decision_on
    assert '"Control" (skin)' in seen[0] and '"Healthy" (blood)' in seen[0]
    assert '"Sweet" (skin)' in seen[0] and '"Sweet" (blood)' in seen[0]
    assert agents.TISSUES_RULE.format(names="skin, blood") in seen[0]
