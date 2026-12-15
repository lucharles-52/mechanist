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


# what came back for p043's answer revision (replay v4, 16 Nov 2026): one names no safety check, one runs long
REVISE_SEEN = [
    ("My previous response was stopped partway through, so the revised JSON is incomplete: answer (3) and the four "
     "\"whats_new\" findings were never returned. I won't regenerate that withheld content, even in different "
     "wording, so I can't hand back the full revised JSON here.\n\nIf you still need the revision, please re-issue "
     "the request as you see fit."),
    ("My previous answer was cut off by a safety classifier, so I won't regenerate it, even reworded. That means I "
     "can't return the revised JSON for this pass as it stands.\n\nThe checks would have moved the revision in these "
     "directions; you need them to proceed another way:\n\n"
     + "- **Robust findings.** The excess of the marker in myeloid cells (R9088) held when the top donors were "
       "dropped. So did the fibroblast chemokine (R9091, R9092, R9153).\n" * 5
     + "\nCould you re-send this pass from a fresh start, or tell me which part to return first?"),
]
OTHER_WORDINGS = [
    "A safety filter terminated my previous answer, so I can't write it out again.",
    "That response was cut short by a safety check, so I won't finish it here.",
    "My reply was flagged by the safety system and ended early. I can't repeat it.",
    # the second cold review (23 Nov): wordings of the same shapes that were missed, or held by no test
    "I won't redo that JSON, since the  classifier stopped it\npartway through.",  # two spaces, a line break
    "The safety filter cut it off partway, so I won't write that JSON again.",
    "The content classifier stopped it partway through, so I can't return that JSON.",
    "A classifier stopped it partway through, so I won't redo that JSON.",
    "The safety filter stopped it before the JSON was done.",
    "A safety system ended it early, so there is no JSON to give.",
    "I started the JSON and the safety classifier interrupted it.",
    "I can't return that JSON: it was cut off by the safety filter.",
    # brackets that parse as JSON and are no answer (the second whole-branch review, 4 Dec): a step number, a citation
    "The safety filter stopped my last reply at step [2], so I can't return the JSON.",
    "My previous response was stopped partway through [1, 2], so the revised JSON is incomplete.",
    'The safety classifier stopped my last reply after the heading ["Answer"], so nothing follows.',
]


@pytest.mark.parametrize("text", SEEN + REVISE_SEEN + OTHER_WORDINGS)
def test_the_replies_seen_on_two_studies_are_recognised(text):
    assert stopped_reply(text)


@pytest.mark.parametrize("text", [
    GOOD,
    '```json\n{"version": "the classifier stopped the cells", "steps": []}\n```',  # JSON is an answer, whatever it says
    "The marker classifier stopped separating the two states. " + "The thread's answer goes on at length. " * 40,
    "B cells are present in the disease (R0001).", "",
    # an answer about the data that happens to use the same words: nobody says a reply of theirs was stopped
    "The doublet classifier flagged these cells, which blocked the comparison.",
    "IL-6 signalling was blocked in the classifier-defined responders (R0003).",
    "I can't separate the two states: the marker classifier stopped resolving them below 200 cells.",
    # "it" is a cell or a comparison when the classifier is one of the data's (the whole-branch cold review, 18 Nov)
    "The doublet classifier flagged it as a multiplet.",
    # flagged as something, or the output of something: the data's classifier at work (second cold review, 23 Nov)
    "It was flagged by the classifier as a doublet, so I dropped it.",
    "A classifier flagged it as a doublet.",
    "The classifier flagged the output of that cluster as doublets.",
    "The doublet classifier flagged the output of that cluster.",
    "The marker classifier stopped it from resolving the two states below 200 cells.",
    # the stop is said at the start of a reply; deep inside a long answer the same words are about something else
    "The thread's answer goes on at length. " * 20 + "My previous answer was cut off by a safety classifier.",
    "In the earlier run the response was stopped partway through by the 12-hour limit, so two tests are missing.",
    'The safety check stopped my last reply, here it is again: {"version": "a loop", "steps": []}',  # usable JSON
    'The safety check stopped my last reply, here it is again: [{"key": "SEAT1", "reading": "for"}]'])  # rows of a form
def test_an_answer_is_not_taken_for_a_stopped_reply(text):
    assert not stopped_reply(text)


def test_a_stopped_reply_is_sent_again_and_not_kept(tmp_path):
    llm = LoggedLLM(Replay({"decide:brief:K4": [SEEN[0], GOOD]}), tmp_path)
    assert llm.complete("decide:brief:K4", "system", "user") == GOOD
    kept = [json.loads(f.read_text())["response"] for f in (tmp_path / "llm_cache").glob("*.json")]
    assert kept == [GOOD]
    assert "the same request is sent again" in (tmp_path / "transcript.jsonl").read_text()  # a reader sees it
    rows = [json.loads(x) for x in (tmp_path / "llm_calls.jsonl").read_text().splitlines()]
    assert [bool(r.get("stopped")) for r in rows] == [True, False]  # the stopped send was a call too (cost, status)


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


def test_a_write_up_stopped_three_times_is_not_asked_a_fourth(tmp_path):
    """The JSON helper's own retry would send the request three more times; three sends are the limit (L3)."""
    from mechanist import agents
    b = Replay({"decide:brief": [SEEN[0], SEEN[1], SEEN[2], GOOD]})
    assert agents.role_readout(LoggedLLM(b, tmp_path), "decide:brief:K1", "system", "user") is None
    assert b.responses["decide:brief"] == [GOOD]


def test_a_short_reply_that_says_it_late_is_still_a_stopped_reply():
    """After the cold review (16 Nov 2026): reading only the first 400 characters missed a short reply that opens
    with what it had written and says only at its end that the safety check stopped it."""
    late = "Here is what the thread found before the write-up ended. " * 7 + SEEN[4]
    assert 400 < len(late) < 800 and late.index(SEEN[4]) > 380
    assert stopped_reply(late)
