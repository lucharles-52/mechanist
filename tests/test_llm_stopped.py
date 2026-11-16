"""SPEC L3: a reply the safety filter stopped part-way is not the model's answer."""
import json

import pytest

from mechanist.llm import LoggedLLM, Replay, stopped_reply

# what the CLI handed back for the advocates' briefs of p064 (K2) and p043 (K4), 16 Nov 2026
SEEN = [
    ("A safety check stopped my last reply before the JSON was finished, so I can't regenerate that write-up. "
     "You're welcome to send a different request about this thread."),
    ("I won't redo that JSON, since the classifier stopped it partway through. I can help with another part of the "
     "K4 analysis, or with a differently scoped summary of the thread, if you tell me what you need."),
    ("That response was cut off by a safety check, so I'll stop here instead of rewriting it.\n\nI can't finish the "
     "K2 JSON summary in this turn."),
    ("A safety classifier stopped my last reply before it was complete, so the K2 JSON write-up did not come through, "
     "and I won't produce that content again in any form."),
    "The safety classifier stopped my previous reply, so I won't regenerate that JSON or a reworded version of it.",
    "My previous answer was stopped by a safety classifier, so I can't give that write-up again in any wording.",
]
GOOD = json.dumps({"version": "a loop", "steps": [], "data_for": [], "bridge": "", "prediction": "p", "test": "t"})


@pytest.mark.parametrize("text", SEEN)
def test_the_replies_seen_on_two_studies_are_recognised(text):
    assert stopped_reply(text)


@pytest.mark.parametrize("text", [
    GOOD,
    '```json\n{"version": "the classifier stopped the cells", "steps": []}\n```',  # JSON is an answer, whatever it says
    "The marker classifier stopped separating the two states. " + "The thread's answer goes on at length. " * 40,
    "B cells are present in the disease (R0001).", ""])
def test_an_answer_is_not_taken_for_a_stopped_reply(text):
    assert not stopped_reply(text)


def test_a_stopped_reply_is_sent_again_and_not_kept(tmp_path):
    llm = LoggedLLM(Replay({"decide:brief:K4": [SEEN[0], GOOD]}), tmp_path)
    assert llm.complete("decide:brief:K4", "system", "user") == GOOD
    kept = [json.loads(f.read_text())["response"] for f in (tmp_path / "llm_cache").glob("*.json")]
    assert kept == [GOOD]
    assert "stopped" in (tmp_path / "transcript.jsonl").read_text()  # a reader of the run sees it happened


def test_one_kept_by_an_earlier_run_is_not_reused(tmp_path):
    old = LoggedLLM(Replay({"x": SEEN[3]}), tmp_path)  # three sends, all stopped: nothing kept
    assert stopped_reply(old.complete("x", "system", "user"))
    assert not list((tmp_path / "llm_cache").glob("*.json"))
    # a file an earlier version of the code did keep
    real = LoggedLLM(Replay({"x": GOOD}), tmp_path)
    real.complete("x", "system", "user")
    hit = next((tmp_path / "llm_cache").glob("*.json"))
    hit.write_text(json.dumps({**json.loads(hit.read_text()), "response": SEEN[0]}))
    again = LoggedLLM(Replay({"x": GOOD}), tmp_path)
    assert again.complete("x", "system", "user") == GOOD
    assert json.loads(hit.read_text())["response"] == GOOD


def test_three_stopped_sends_and_the_call_gives_up(tmp_path):
    b = Replay({"x": [SEEN[0], SEEN[1], SEEN[2], GOOD]})
    assert stopped_reply(LoggedLLM(b, tmp_path).complete("x", "system", "user"))
    assert b.responses["x"] == [GOOD]  # three were sent, not four
