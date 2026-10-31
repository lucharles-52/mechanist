"""The relay's direct route to the portal (scripts/live.py, Direct): it posts only the conference turns the portal
lacks, carries the scientist's messages back into the run's inbox once, and refuses to send its token in clear or
from a file others can read. A local stand-in for the portal's ingest route answers."""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("relay_live", ROOT / "scripts" / "live.py")
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)


class Portal(BaseHTTPRequestHandler):
    turns: ClassVar[list] = []
    posts: ClassVar[list] = []
    messages: ClassVar[list] = [{"seq": 1, "file": "20261031T120000Z-ab12cd", "kind": "question", "text": "Is LIGHT up?",
                 "to": "analyst", "by": "lab@x.edu", "at": "2026-10-31T12:00:00+00:00"}]

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer s3cret"
        Portal.posts.append(body)
        Portal.turns = Portal.turns[: body["from"]] + body["turns"]
        out = json.dumps({"have": len(Portal.turns), "watching": True,
                          "messages": [m for m in Portal.messages if m["seq"] > body["inbox_after"]]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def _run(tmp_path, n):
    run = tmp_path / "p033_conference_M1"
    run.mkdir()
    (run / "conference.yaml").write_text("question: q\nsource: s\n")
    (run / "conference.jsonl").write_text("".join(json.dumps({"id": f"T{i:03d}"}) + "\n" for i in range(1, n + 1)))
    (run / "conference_state.json").write_text(json.dumps({"ranking": ["E1"]}))
    return run


def _token(tmp_path, mode=0o600):
    t = tmp_path / "token"
    t.write_text("s3cret\n")
    t.chmod(mode)
    return t


def test_direct_route_sends_what_the_portal_lacks_and_takes_messages_once(tmp_path):
    srv = HTTPServer(("127.0.0.1", 0), Portal)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        run = _run(tmp_path, 3)
        d = relay.Direct(run, "p033", {"url": f"http://127.0.0.1:{srv.server_port}", "token_file": str(_token(tmp_path))})
        assert d.send(running=True) == 1
        msg = json.loads((run / "inbox" / "20261031T120000Z-ab12cd.json").read_text())
        assert msg["to"] == "analyst" and msg["text"] == "Is LIGHT up?" and (run / ".watching").exists()
        assert [t["id"] for t in Portal.turns] == ["T001", "T002", "T003"] and "state" in Portal.posts[0]
        with (run / "conference.jsonl").open("a") as fh:
            fh.write(json.dumps({"id": "T004"}) + "\n")
        assert d.send(running=True) == 0  # the message is not delivered twice
        assert Portal.posts[1]["from"] == 3 and [t["id"] for t in Portal.posts[1]["turns"]] == ["T004"]
        assert "state" not in Portal.posts[1]  # unchanged since the last post
        assert Portal.posts[1]["inbox_after"] == 1
    finally:
        srv.shutdown()


def test_direct_route_refuses_clear_text_and_an_open_token(tmp_path):
    run = _run(tmp_path, 1)
    with pytest.raises(ValueError, match="https"):
        relay.Direct(run, "p033", {"url": "http://128.91.208.166", "token_file": str(_token(tmp_path))})
    with pytest.raises(ValueError, match="chmod 600"):
        relay.Direct(run, "p033", {"url": "https://portal", "token_file": str(_token(tmp_path, 0o644))})


def test_only_a_conference_with_a_configured_portal_takes_the_direct_route(tmp_path, monkeypatch):
    run = _run(tmp_path, 1)
    monkeypatch.setattr(relay, "PORTAL", tmp_path / "missing.json")
    assert relay.direct_route(run, "p033") is None
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"url": "https://portal", "token_file": str(_token(tmp_path))}))
    monkeypatch.setattr(relay, "PORTAL", cfg)
    assert relay.direct_route(run, "p033") is not None
    (run / "conference.yaml").unlink()
    assert relay.direct_route(run, "p033") is None
