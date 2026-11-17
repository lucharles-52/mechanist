"""L4: a fresh draw of the same request has its own place in the cache (docs/SPEC.md)."""

import hashlib
import json

from mechanist import agents
from mechanist.llm import LoggedLLM


class _Scripted:
    """A backend that answers each send with the next reply of its list."""

    name = "scripted"

    def __init__(self, replies):
        self.replies, self.sent = list(replies), 0

    def complete(self, tag, system, user, temperature=None):
        self.sent += 1
        return self.replies[self.sent - 1], {}

    def chat(self, tag, messages, temperature=None):
        return self.complete(tag, "", "", temperature)


def test_a_draw_is_a_new_reply_and_a_resumed_run_reads_each_draw_back(tmp_path):
    b = _Scripted(["reply 1", "reply 2", "reply 3"])
    llm = LoggedLLM(b, tmp_path)
    assert llm.complete("t", "s", "u") == "reply 1"
    assert llm.complete("t", "s", "u") == "reply 1"  # the same request again: from the cache
    assert llm.complete("t", "s", "u", draw=1) == "reply 2"  # draw 1 of it: asked anew
    assert llm.complete("t", "s", "u", draw=2) == "reply 3"
    again = LoggedLLM(b, tmp_path)  # a resumed run
    assert [again.complete("t", "s", "u", draw=n) for n in (0, 1, 2)] == ["reply 1", "reply 2", "reply 3"]
    assert b.sent == 3
    # draw 0 is kept where the request always was, so a cache written before this rule is still read
    key = hashlib.sha256(json.dumps(["scripted", "s", "u"]).encode()).hexdigest()
    assert json.loads((tmp_path / "llm_cache" / f"{key}.json").read_text())["response"] == "reply 1"


def test_the_json_helper_asks_for_the_same_draw_when_it_retries(tmp_path):
    b = _Scripted(['{"a": 1}', "not json", '{"a": 2}'])
    llm = LoggedLLM(b, tmp_path)
    assert agents.role_readout(llm, "t", "s", "u") == {"a": 1}
    assert agents.role_readout(llm, "t", "s", "u", draw=1) == {"a": 2}  # draw 1 came back unusable; its retry is new too
    assert b.sent == 3
