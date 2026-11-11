"""SPEC L2: a thread step the safety filter refuses ends that thread, not the run.

The backends report a refusal as RefusalError. run_thread sends the refused step once more with any tool-call markup
left in the model's earlier turns replaced; refused again, only that thread ends. Every other error still raises.
"""

import io
import json
import types

import pytest

from mechanist import agents, llm
from mechanist.llm import LoggedLLM, RefusalError

# the CLI's words when a p064 check-stage step was refused (job 10442303, 11 Nov 2026)
CLI_REFUSAL = ("API Error: Sonnet 5.5's safeguards flagged this message (https://www.anthropic.com/legal/aup). This "
               "sometimes happens with safe, normal conversations. Claude Code can't respond to this message with "
               "Sonnet 5.5.")
ANSWER = json.dumps({"answer": {"status": "answered", "answer": "done"}})
CALL = json.dumps({"purpose": "QC", "tool": "compute", "args": {"code": "x = 1"}})
CALL2 = json.dumps({"purpose": "more QC", "tool": "compute", "args": {"code": "x = 2"}})
# a usable JSON call followed by a runaway, unclosed tool-call tag: L1 cannot read it as a call, so the reply stays in
# the history as written
CALL_WITH_MARKUP = CALL + '\n<invoke name="compute">\n<parameter name="code">\nx = 1' + "\n" * 50
TAG = "check2:Q09"


class Backend:
    """A backend that follows a script: a string is the reply, an exception is raised."""

    name = "fake"

    def __init__(self, script):
        self.script, self.seen = list(script), []

    def chat(self, tag, messages, temperature=None):
        self.seen.append((tag, [dict(m) for m in messages]))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item, {}


def _thread(backend, run_dir):
    calls = []

    def execute(tool, args):
        calls.append((tool, args))
        return types.SimpleNamespace(id=f"R{len(calls)}", ok=True, summary="(1, 2)", caveats=[])
    return agents.run_thread(LoggedLLM(backend, run_dir), TAG, "sys", "user", execute, max_steps=4)


def _markup(messages) -> bool:
    return any("<invoke" in str(m["content"]) for m in messages)


def _notes(run_dir) -> list[str]:
    rows = [json.loads(x) for x in (run_dir / "transcript.jsonl").read_text().splitlines()]
    return [r["text"] for r in rows if r.get("kind") == "note"]


def test_a_refused_step_is_sent_once_more_without_the_markup_and_the_thread_goes_on(tmp_path):
    b = Backend([CALL_WITH_MARKUP, RefusalError(CLI_REFUSAL), CALL2, ANSWER])
    answer, steps = _thread(b, tmp_path)
    assert answer == {"status": "answered", "answer": "done"}
    assert [t for t, _ in b.seen] == [f"{TAG}:s0", f"{TAG}:s1", f"{TAG}:s1", f"{TAG}:s2"]
    refused, retry, after = b.seen[1][1], b.seen[2][1], b.seen[3][1]
    assert _markup(refused)  # the fixture did leave markup in the history
    assert not _markup(retry) and len(retry) == len(refused)  # the turn is replaced, not dropped
    assert not _markup(after)  # the thread goes on from the cleaned history
    assert not any(s.get("refused") for s in steps)


def test_refused_again_only_this_thread_ends_and_the_transcript_says_so(tmp_path):
    b = Backend([CALL_WITH_MARKUP, RefusalError(CLI_REFUSAL), RefusalError(CLI_REFUSAL)])
    answer, steps = _thread(b, tmp_path)
    assert answer is None
    assert len(b.seen) == 3  # one retry, no more
    assert [bool(s.get("refused")) for s in steps] == [False, True, False]
    assert steps[-1].get("no_answer")
    notes = _notes(tmp_path)
    assert len(notes) == 2 and all(f"{TAG}:s1" in n and "refused" in n for n in notes)


def test_a_refusal_with_no_markup_to_take_out_ends_the_thread_without_a_retry(tmp_path):
    b = Backend([CALL, RefusalError(CLI_REFUSAL)])
    answer, steps = _thread(b, tmp_path)
    assert answer is None and len(b.seen) == 2
    assert [bool(s.get("refused")) for s in steps] == [False, True, False]


@pytest.mark.parametrize("error", ["claude CLI failed (1): You've hit your limit · resets 7:45pm",
                                   "Anthropic API HTTP 400: Your credit balance is too low",
                                   "Anthropic API unreachable: timed out"])
def test_every_other_error_still_stops_the_run(tmp_path, error):
    with pytest.raises(RuntimeError, match="limit|credit|unreachable") as first:
        _thread(Backend([CALL, RuntimeError(error)]), tmp_path / "a")
    with pytest.raises(RuntimeError, match="limit|credit|unreachable") as retry:  # the retry's own failure too
        _thread(Backend([CALL_WITH_MARKUP, RefusalError(CLI_REFUSAL), RuntimeError(error)]), tmp_path / "b")
    assert not isinstance(first.value, RefusalError) and not isinstance(retry.value, RefusalError)


def test_the_cli_reports_a_refusal_as_refusal_error_and_no_account_rests(tmp_path, monkeypatch):
    from mechanist import pool
    fake = tmp_path / "claude"  # the CLI as it answered on p064: an error result, exit 1
    fake.write_text("#!/usr/bin/env python3\nimport json, os, sys\nsys.stdin.read()\n"
                    "print(json.dumps({'type': 'result', 'is_error': True, 'result': os.environ['FAKE_RESULT']}))\n"
                    "sys.exit(1)\n")
    fake.chmod(0o755)
    monkeypatch.setenv("FAKE_RESULT", CLI_REFUSAL)
    monkeypatch.setattr("shutil.which", lambda name: str(fake))
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("MECHANIST_POOL_DIR", str(tmp_path / "pool"))
    (tmp_path / ".config" / "claude").mkdir(parents=True)
    (tmp_path / ".config" / "claude" / "oauth_token").write_text("x")
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
    cfg = llm.LLMConfig(backend="claude", model="opus", thread_model="sonnet", external_ok=True,
                        accounts=["subscription"])
    with pytest.raises(RefusalError, match="safeguards flagged"):  # the CLI's own words stay in the error
        llm.ClaudeCLI(cfg).chat(f"{TAG}:s1", msgs)
    accounts = llm.ClaudeAccounts(cfg)
    switches = []
    accounts.on_switch = switches.append
    with pytest.raises(RefusalError):  # a refusal is not an account running out
        accounts.chat(f"{TAG}:s1", msgs)
    assert switches == [] and not pool.resting("subscription")


def test_the_api_reports_a_refusal_as_refusal_error(monkeypatch):
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=None: Resp(json.dumps(
        {"content": [], "usage": {"input_tokens": 10, "output_tokens": 0}, "stop_reason": "refusal"}).encode()))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    b = llm.AnthropicAPI(llm.LLMConfig(backend="anthropic", model="opus", thread_model="sonnet", external_ok=True))
    with pytest.raises(RefusalError, match="refused"):
        b.chat(f"{TAG}:s1", [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}])
