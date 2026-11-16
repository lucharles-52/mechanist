"""The thread tool loop: replies in the model's own tool-call markup, and replies that cannot be used."""

import json
import types

from mechanist import agents

INVOKE = ('<invoke name="compute">\n<parameter name="purpose">Neutrophil QC per sample</parameter>\n'
          '<parameter name="code">\nprint(obs.shape)\n</parameter>\n</invoke>')
ANSWER = json.dumps({"answer": {"status": "answered", "answer": "done"}})


class FakeLLM:
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []

    def chat(self, tag, messages):
        self.seen.append([dict(m) for m in messages])
        return self.replies.pop(0)


def _execute(calls):
    def run(tool, args):
        calls.append((tool, args))
        return types.SimpleNamespace(id="R1", ok=True, summary="(1, 2)", caveats=[])
    return run


def test_a_tool_call_in_invoke_markup_is_run_and_kept_as_json():
    llm, calls = FakeLLM([INVOKE, ANSWER]), []
    answer, steps = agents.run_thread(llm, "t:Q1", "sys", "user", _execute(calls), max_steps=4)
    assert calls == [("compute", {"code": "print(obs.shape)"})]
    assert steps[0]["thought"] == "Neutrophil QC per sample"
    assert answer["answer"] == "done"
    said = llm.seen[1][2]["content"]  # what the next request shows as the model's own turn
    assert "<invoke" not in said and json.loads(said)["tool"] == "compute"


def test_an_unusable_reply_goes_back_without_its_runaway_tail():
    # round f p033 replicate 2: an unclosed <invoke> then thousands of blank lines and stray </invoke>; sent back
    # as the model's turn, Sonnet and Opus refused the request ([reasoning_extraction]) every time
    runaway = '<invoke name="compute">\n<parameter name="code">\nx = 1' + "\n" * 3000 + "</invoke>\n\n" * 40
    llm, calls = FakeLLM([runaway, ANSWER]), []
    agents.run_thread(llm, "t:Q1", "sys", "user", _execute(calls), max_steps=4)
    assert calls == []  # its parameter never closes: not a complete call, so no tool runs
    said, asked = llm.seen[1][2]["content"], llm.seen[1][3]["content"]
    assert said.startswith("(reply not in the JSON form") and "x = 1" in said  # its opening words, no markup
    assert len(said) < 600 and "\n\n\n" not in said and "<invoke" not in said
    assert asked.startswith("Your last reply could not be used")
