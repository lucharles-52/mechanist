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
    """Both draws come back unusable in the same way, so their retries are the same request: only the draw tells
    them apart. A retry that forgot its draw would read draw 0's retry back from the cache."""
    b = _Scripted(["not json", '{"a": 1}', "not json", '{"a": 2}'])
    llm = LoggedLLM(b, tmp_path)
    assert agents.role_readout(llm, "t", "s", "u") == {"a": 1}
    assert agents.role_readout(llm, "t", "s", "u", draw=1) == {"a": 2}  # draw 1's retry is a new reply too
    assert b.sent == 4
    again = LoggedLLM(b, tmp_path)  # a resumed run reads each draw's retry back
    assert [agents.role_readout(again, "t", "s", "u", draw=n) for n in (0, 1)] == [{"a": 1}, {"a": 2}] and b.sent == 4


def test_a_saved_reply_is_never_found_half_written(tmp_path, monkeypatch):
    """L4. Threads write and read the same cache: the reply goes to a file of its own and is renamed into place."""
    import pathlib
    llm = LoggedLLM(_Scripted(["reply 1"]), tmp_path)
    seen, real = [], pathlib.Path.write_text

    def spy(self, text, *a, **kw):
        seen.append(self)
        return real(self, text, *a, **kw)
    monkeypatch.setattr(pathlib.Path, "write_text", spy)
    import os
    moved, rename = [], os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (moved.append((str(a), str(b))), rename(a, b))[1])
    assert llm.complete("t", "s", "u") == "reply 1"
    cache = tmp_path / "llm_cache"
    kept = [f for f in cache.iterdir()]
    assert len(kept) == 1 and kept[0].suffix == ".json" and json.loads(kept[0].read_text())["response"] == "reply 1"
    assert not any(f.parent == cache and f.suffix == ".json" for f in seen)  # never written in place
    assert len(moved) == 1 and moved[0][1] == str(kept[0]) and moved[0][0] != moved[0][1]  # renamed into place, once


def test_a_write_up_whose_rows_are_no_list_is_asked_for_again_and_then_not_used(tmp_path):
    """A4 (second cold review of the whole branch, 4 Dec: the check could go with no test failing). A reader's reply
    is read row by row, and a write-up that could not be read is counted as one. Rows given as anything but a list
    cannot be read: the write-up is asked for once more (the JSON helper's one retry), and when that reply has no
    list either it is not used (None), so no text or object is handed on as its rows. SPEC says "anything but a
    list is no reply" of the seating reply (A2); for the readers' rows the form is the code's."""
    for sub in ("one", "two"):
        (tmp_path / sub).mkdir()
    b = _Scripted(['{"readings": "none found"}', '{"readings": [{"key": "SEAT1"}]}'])
    assert agents.role_readout(LoggedLLM(b, tmp_path / "one"), "t", "s", "u", key="readings") == [{"key": "SEAT1"}]
    assert b.sent == 2
    b = _Scripted(['{"readings": {"key": "SEAT1"}}', '{"rows": []}'])
    assert agents.role_readout(LoggedLLM(b, tmp_path / "two"), "t", "s", "u", key="readings") is None and b.sent == 2
