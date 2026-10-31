"""The relay between a running run and the portal (docs/LIVE.md), through Box, and for a case conference also
directly over HTTPS (docs/REBUILD.md, section 4a).

    python3 scripts/live.py relay runs/<run> [--every 30] [--watch PID]   # beside the run, in its Slurm job
    python3 scripts/live.py status runs/<run>                              # the live picture, printed

Every pass: messages the portal left in box:.../inbox/mechanist_chat/<run>/ are copied into runs/<run>/inbox/ (the run
registers, answers and delivers them) and moved to inbox/processed/; then the live picture (stages, the latest
reasoning, the conversation) goes to box:.../status/mechanist_live/<study>__<run>.json, where the portal reads it.
With --watch the relay ends, after a last pass, when that process (the run) has ended. Standard library and yaml only
(the system python runs it). A failed pass is logged and retried; it never touches the run.

The direct route (a compute node reaches the portal over HTTPS, not over SSH; nothing connects into the cluster): when
the run is a conference (runs/<run>/conference.yaml) and ~/.config/mechanist/portal.json names the portal
({"url": "https://...", "token_file": "...", "ca": "<the portal's root certificate>"}), every --direct-every seconds
the relay posts the conference turns the portal does not have yet, the live comparison and who is speaking, and the
reply carries the scientist's new messages, which go to runs/<run>/inbox/ like Box's. Box stays the slower route.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlparse

MECH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MECH / "src"))
from mechanist import live  # noqa: E402

BOX = os.environ.get("BOX_ROOT", "box:CL Analysis Portal")
PORTAL = Path(os.environ.get("MECHANIST_PORTAL", "~/.config/mechanist/portal.json")).expanduser()
CHUNK = 60  # turns per post (the portal takes at most 2 MB a post)


def rclone_bin() -> str:
    found = shutil.which("rclone") or os.environ.get("RCLONE_BIN")
    if found:
        return found
    hits = sorted(glob.glob("/vast/parcc/spack/sw/apps/*/rclone-*/bin/rclone"))
    return hits[-1] if hits else "rclone"


def rclone(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([rclone_bin(), *args], capture_output=True, text=True, timeout=120)


def study_of(run: Path) -> str:
    """The run's study, from the config.yaml the run writes when it starts; "" until that file exists and names one."""
    import yaml
    try:
        return str((yaml.safe_load((run / "config.yaml").read_text()) or {}).get("study") or "")
    except (OSError, yaml.YAMLError):
        return ""


def pull(run: Path) -> int:
    """Copy new messages for this run from Box into runs/<run>/inbox/; return how many."""
    remote = f"{BOX}/inbox/mechanist_chat/{run.name}"
    r = rclone("lsjson", "--files-only", remote)
    if r.returncode:
        return 0  # no folder yet: nobody has written
    n = 0
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (run / "inbox").mkdir(exist_ok=True)
    for f in json.loads(r.stdout or "[]"):
        name = f["Name"]
        if not name.endswith(".json") or name.endswith(".portal.json"):
            continue
        dest = run / "inbox" / name
        if not dest.exists():
            tmp = run / "inbox" / f".{name}.part"
            if rclone("copyto", f"{remote}/{name}", str(tmp)).returncode:
                continue
            os.replace(tmp, dest)
            n += 1
        for x in (name, name[:-5] + ".portal.json"):
            rclone("moveto", f"{remote}/{x}", f"{BOX}/inbox/processed/{stamp}/mechanist_chat/{run.name}/{x}")
    return n


def push(run: Path, study: str, running: bool) -> bool:
    data = live.status(run, study, running=running)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(data, fh, ensure_ascii=False)
    try:
        return rclone("copyto", fh.name, f"{BOX}/status/mechanist_live/{study}__{run.name}.json").returncode == 0
    finally:
        os.unlink(fh.name)


class Direct:
    """The direct route to the portal for one conference run: post what it lacks, take the scientist's messages."""

    def __init__(self, run: Path, study: str, settings: dict):
        url = str(settings["url"]).rstrip("/")
        host = urlparse(url).hostname or ""
        if not url.startswith("https://") and host not in ("127.0.0.1", "localhost"):
            raise ValueError("the portal's address must be https:// (the token must not travel in clear)")
        token_file = Path(str(settings["token_file"])).expanduser()
        if token_file.stat().st_mode & 0o077:
            raise ValueError(f"{token_file} is readable by others: chmod 600 it")
        self.token = token_file.read_text().strip()
        self.url = f"{url}/api/mechanist/ingest/{quote(study)}/{quote(run.name)}"
        self.ctx = ssl.create_default_context(cafile=str(Path(settings["ca"]).expanduser())) if settings.get("ca") else None
        self.run = run
        self.have: int | None = None  # turns the portal holds (from its last reply)
        self.state_sha = ""
        self.cursor = run / ".portal_inbox"

    def _turns(self) -> list[dict]:
        p = self.run / "conference.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []

    @staticmethod
    def _read(p: Path) -> dict:
        try:
            return json.loads(p.read_text())
        except (OSError, ValueError):
            return {}

    def send(self, running: bool) -> int:
        """One pass: returns the number of new messages from the scientist written to the inbox."""
        turns = self._turns()
        start = min(self.have if self.have is not None else 0, len(turns))
        state = self._read(self.run / "conference_state.json")
        sha = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
        after = int(self.cursor.read_text() or 0) if self.cursor.exists() else 0
        body = {"total": len(turns), "from": start, "turns": turns[start:start + CHUNK], "running": running,
                "now": self._read(self.run / "conference_now.json"), "inbox_after": after,
                **({"state": state} if sha != self.state_sha or self.have is None else {})}
        req = urllib.request.Request(self.url, data=json.dumps(body, ensure_ascii=False).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {self.token}",
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20, context=self.ctx) as resp:
            got = json.loads(resp.read() or b"{}")
        self.have = int(got.get("have") or 0)
        self.state_sha = sha
        if got.get("watching"):
            (self.run / ".watching").touch()
        n = 0
        (self.run / "inbox").mkdir(exist_ok=True)
        for m in got.get("messages") or []:
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(m.get("file") or ""))[:80]
            if not name:
                continue
            dest = self.run / "inbox" / f"{name}.json"
            if not dest.exists():
                tmp = dest.with_name(f".{dest.name}.part")
                tmp.write_text(json.dumps({k: m.get(k) for k in ("kind", "text", "source", "by", "at", "to",
                                                                  "reply_to")}, ensure_ascii=False))
                os.replace(tmp, dest)
                n += 1
            after = max(after, int(m.get("seq") or 0))
        self.cursor.write_text(str(after))
        return n


def direct_route(run: Path, study: str) -> Direct | None:
    """The direct route when this run is a conference and the portal is configured; else None (Box only)."""
    if not (run / "conference.yaml").exists() or not PORTAL.exists() or not study:
        return None
    return Direct(run, study, json.loads(PORTAL.read_text()))


def alive(pid: int | None) -> bool:
    if not pid:
        return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def relay(run: Path, every: float, watch: int | None, direct_every: float = 2.0) -> None:
    # The relay starts beside the run, usually before the run has written its config.yaml. The live file is named
    # <study>__<run>.json and the portal finds a study's runs by that prefix, so the study is read again every pass
    # until it is known, and nothing is pushed under an empty one (2026-10-26: every live file so far was "__<run>").
    study = ""
    direct: Direct | None = None
    refused = False  # the portal settings could not be used (logged once; Box carries on)
    last_box = 0.0
    failing = False
    while True:
        up = alive(watch)
        study = study or study_of(run)
        if direct is None and study and not refused:
            try:
                direct = direct_route(run, study)
            except (OSError, ValueError, KeyError) as exc:
                refused = True
                print(f"relay {run.name}: no direct route ({str(exc)[:200]}); Box only", flush=True)
        if direct is not None:
            try:
                got = direct.send(running=up)
                if got or failing:
                    print(f"{dt.datetime.now():%H:%M:%S} relay {run.name}: direct route up; {got} new message(s)",
                          flush=True)
                failing = False
            except (OSError, ValueError, urllib.error.URLError) as exc:
                if not failing:
                    print(f"relay {run.name}: direct post failed ({str(exc)[:200]}); retrying", flush=True)
                failing = True
        # a conference is shown only on its own page, from the direct route: its record is not a pipeline run's live
        # picture, so it is not pushed to Box as one
        if (time.time() - last_box >= every or not up) and not (run / "conference.yaml").exists():
            last_box = time.time()
            try:
                got = pull(run)
                ok = push(run, study, running=up) if study else False
                if got or not ok:
                    print(f"{dt.datetime.now():%H:%M:%S} relay {run.name}: {got} new message(s); status "
                          f"{'sent' if ok else 'NOT sent' + ('' if study else ' (no study yet: config.yaml not written)')}",
                          flush=True)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                print(f"relay {run.name}: pass failed ({str(exc)[:200]}); retrying", flush=True)
        if not up:
            return
        time.sleep(direct_every if direct is not None else every)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=["relay", "status"])
    ap.add_argument("run", type=Path)
    ap.add_argument("--every", type=float, default=30)
    ap.add_argument("--watch", type=int, help="end after this process ends")
    ap.add_argument("--direct-every", type=float, default=2.0, help="seconds between posts on the direct route")
    a = ap.parse_args()
    run = a.run.resolve()
    if a.what == "status":
        print(json.dumps(live.status(run, study_of(run)), indent=1, ensure_ascii=False))
    else:
        relay(run, a.every, a.watch, a.direct_every)


if __name__ == "__main__":
    main()
