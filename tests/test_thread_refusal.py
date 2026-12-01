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


def _thread(backend, run_dir, **kw):
    calls = []

    def execute(tool, args):
        calls.append((tool, args))
        return types.SimpleNamespace(id=f"R{len(calls)}", tool=tool, ok=True, summary="(1, 2)", caveats=[])
    return agents.run_thread(LoggedLLM(backend, run_dir), TAG, "sys", "user", execute, max_steps=4,
                             refusal_ends_thread=True, **kw)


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


def test_a_refusal_after_the_review_gives_no_answer(tmp_path):
    # the review questioned the first answer; the thread never replied to it, so that answer is not used
    b = Backend([ANSWER, RefusalError(CLI_REFUSAL)])
    answer, steps = _thread(b, tmp_path, review=lambda a: "Your verdict rests on no discriminating test.")
    assert answer is None and len(b.seen) == 2
    assert [bool(s.get("review")) for s in steps] == [False, True, False, False]
    assert steps[2].get("refused") and steps[3].get("no_answer")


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


MSGS = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]


def _fake_cli(tmp_path, monkeypatch, result: str) -> llm.LLMConfig:
    """A `claude` that answers every call as the CLI did on p064: an error result with these words, exit 1."""
    fake = tmp_path / "claude"
    fake.write_text("#!/usr/bin/env python3\nimport json, os, sys\nsys.stdin.read()\n"
                    "print(json.dumps({'type': 'result', 'is_error': True, 'result': os.environ['FAKE_RESULT']}))\n"
                    "sys.exit(1)\n")
    fake.chmod(0o755)
    monkeypatch.setenv("FAKE_RESULT", result)
    monkeypatch.setattr("shutil.which", lambda name: str(fake))
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("MECHANIST_POOL_DIR", str(tmp_path / "pool"))
    (tmp_path / ".config" / "claude").mkdir(parents=True)
    (tmp_path / ".config" / "claude" / "oauth_token").write_text("x")
    return llm.LLMConfig(backend="claude", model="opus", thread_model="sonnet", external_ok=True,
                         accounts=["subscription"])


@pytest.mark.parametrize("result", ["You've hit your limit · resets 7:45pm", "Credit balance is too low",
                                    "API Error: 500 Internal server error", "Not logged in · Please run /login"])
def test_the_cli_reports_every_other_failure_as_a_plain_error(tmp_path, monkeypatch, result):
    cfg = _fake_cli(tmp_path, monkeypatch, result)
    with pytest.raises(RuntimeError) as err:
        llm.ClaudeCLI(cfg).chat(f"{TAG}:s1", MSGS)
    assert not isinstance(err.value, RefusalError)


def test_the_cli_reports_a_refusal_as_refusal_error_and_no_account_rests(tmp_path, monkeypatch):
    from mechanist import pool
    cfg = _fake_cli(tmp_path, monkeypatch, CLI_REFUSAL)
    with pytest.raises(RefusalError, match="safeguards"):  # the error, and so the transcript note, names the cause
        llm.ClaudeCLI(cfg).chat(f"{TAG}:s1", MSGS)
    accounts = llm.ClaudeAccounts(cfg)
    switches = []
    accounts.on_switch = switches.append
    with pytest.raises(RefusalError):  # a refusal is not an account running out
        accounts.chat(f"{TAG}:s1", MSGS)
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


def test_by_default_a_refusal_the_retry_does_not_clear_stops_the_run(tmp_path):
    # a stage whose output is one thread (dossier, circuits, experiment, refine, therapy, novelty) would otherwise be
    # saved complete and empty, and later runs would skip it
    b = Backend([CALL_WITH_MARKUP, RefusalError(CLI_REFUSAL), RefusalError(CLI_REFUSAL)])
    execute = lambda tool, args: types.SimpleNamespace(id="R1", tool=tool, ok=True, summary="(1, 2)", caveats=[])
    with pytest.raises(RefusalError, match="safeguards flagged"):
        agents.run_thread(LoggedLLM(b, tmp_path), TAG, "sys", "user", execute, max_steps=4)
    assert len(b.seen) == 3  # the retry without the markup was still sent


class Refusing(llm.Replay):
    """The replay backend, but every step of the threads whose tag starts with `refused` is refused."""

    def __init__(self, responses, refused):
        super().__init__(responses)
        self.refused = refused

    def chat(self, tag, messages, temperature=None):
        if tag.startswith(self.refused):
            raise RefusalError(CLI_REFUSAL)
        return super().chat(tag, messages, temperature)


def test_a_refused_investigation_thread_ends_its_question_and_the_run_goes_on(projects, findings, tmp_path):
    from conftest import make_cells
    from test_runner import _cfg, _thread_replay

    from mechanist.runner import Runner
    cfg = _cfg(projects).model_copy(update={"investigation": "threads", "thread_rounds": 2, "threads_per_round": 2,
                                            "thread_steps": 3, "thread_workers": 2, "critic_questions": 1})
    run_dir = tmp_path / "runs" / "t"
    Runner(cfg, run_dir, llm_backend=Refusing(_thread_replay(findings), "investigate:Q01:"), cells=make_cells()).run()
    qs = {q["id"]: q for q in json.loads((run_dir / "chase.json").read_text())["questions"]}
    assert qs["Q01"]["status"] == "partial" and "safety filter" in qs["Q01"]["answer"]
    assert qs["Q01"]["steps"][0].get("refused")
    assert qs["Q02"]["status"] == "answered"  # the other thread of that round
    assert any("investigate:Q01:s0" in n and "refused" in n for n in _notes(run_dir))


def test_a_refused_single_thread_stage_stops_the_run_and_is_not_saved(projects, tmp_path):
    from test_runner import _cfg

    from mechanist.runner import Runner
    cfg = _cfg(projects).model_copy(update={"investigation": "threads", "workflow": "staged", "dossier_steps": 3})
    run_dir = tmp_path / "runs" / "staged"
    gate = json.dumps({"verdict": "pass", "assessment": "a", "new_tests": 0, "new_testable_predictions": 0,
                       "demands": []})  # the gate would pass the empty dossier
    with pytest.raises(RefusalError, match="safeguards flagged"):
        Runner(cfg, run_dir, llm_backend=Refusing({"dossier:gate1": gate}, "dossier:r1:")).run(stop_after="dossier")
    assert not (run_dir / "dossier.json").exists()
