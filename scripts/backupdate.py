"""Bring every published study up to date when Mechanist's main branch changes (docs/BACKUPDATE.md).

    backupdate.py plan [--only p033]          what each published study needs (no changes)
    backupdate.py queue [--reason TEXT]       submit one Slurm job if anything is behind (the git hook calls this)
    backupdate.py run [--only p033]           carry out the plan (inside the job)
    backupdate.py status                      each study: what it was built with, pending candidates, recent updates
    backupdate.py approve p033                publish a candidate that waits for review
    backupdate.py reject p033                 set a waiting candidate aside
    backupdate.py rollback p033               undo the study's newest update (republish what was there before)

Each stage's output records the version of the stage's code that made it (mechanist/stage_versions.py). A study is
behind on a stage when its published run has an older version, or never had the stage. Then:
- site: only the page builder changed: the page is rebuilt and republished (automatic);
- auto: only stages that work from the circuits without changing them are behind: they are rerun in a new version of
  the study, labelled as a code update, built and published (automatic; the previous version stays, for rollback);
- review: a stage that makes or changes the circuits is behind: the same, but the new version waits as a candidate
  until `approve` (or `reject`).
Every step is logged in runs/updates/<study>.jsonl.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]  # this code: the checkout, or the job's frozen copy of it
sys.path.insert(0, str(CODE / "src"))
sys.path.insert(0, str(CODE / "scripts"))
from mechanist import stage_versions as sv
from mechanist import versions

HOME = Path(os.environ.get("MECHANIST_HOME") or CODE)  # the checkout that holds runs/ and publishes
RUNS = HOME / "runs"
LEDGER = RUNS / "updates"
ASIDE = RUNS / "_rolled_back"
JOB = "mechanist-backupdate"
CACHE_FILES = ("analyses.html", "analyses.json", "humanized_v3.json", "humanized_retry.json", "humanized_fix.json",
               "humanize_calls", "plain_circuits_v2.json", "plain_calls")


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def log(pid: str, **rec) -> dict:
    LEDGER.mkdir(parents=True, exist_ok=True)
    rec = {"time": now(), "study": pid, **rec}
    with (LEDGER / f"{pid}.jsonl").open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def ledger(pid: str) -> list[dict]:
    p = LEDGER / f"{pid}.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HOME, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def published_run(pid: str) -> Path | None:
    """The run folder the study's page shows (runs/published/<pid>/plan.json)."""
    plan = RUNS / "published" / pid / "plan.json"
    if not plan.is_file():
        return None
    name = json.loads(plan.read_text()).get("run")
    hits = [RUNS / str(name)] + [HOME.parent / d / "runs" / str(name) for d in ("mechanist-experiments",)]
    return next((h for h in hits if h.is_dir()), None)


def chain(run: Path) -> list[Path]:
    from publish_site import chain as _chain
    return _chain(run)


def workflow(run: Path) -> list[str]:
    """The stages this run's workflow has today (the staged workflow with its optional stages as configured)."""
    import yaml

    from mechanist.runner import STAGES
    cfg = yaml.safe_load((run / "config.yaml").read_text()) or {}
    if (cfg.get("mode") or "multi") != "multi" or (cfg.get("workflow") or "") != "staged":
        return []
    out = list(STAGES["staged"])
    if cfg.get("max_revisions") == 0:
        out = [s for s in out if s not in ("critique", "chase", "revise")]
    for flag in ("novelty", "drylab", "ruled_out"):
        if cfg.get(flag) is False:
            out = [s for s in out if s != flag]
    return [s for s in out if s != "report"]


def site_version(run: Path) -> int:
    """The page builder version that made the run's page; a page from before pages were stamped counts as 1."""
    b = run / "site" / "build.json"
    try:
        return int(json.loads(b.read_text()).get("site_version") or 1) if b.exists() else 1
    except ValueError:
        return 1


def plan_study(pid: str) -> dict:
    run = published_run(pid)
    if run is None:
        return {"study": pid, "lane": "none", "why": "no published run found"}
    stages = workflow(run)
    if not stages:
        return {"study": pid, "run": run.name, "lane": "none", "why": "not a staged multi-agent run"}
    have = sv.recorded(chain(run), stages)
    cut = stages.index("circuits") if "circuits" in stages else len(stages)
    for s in stages[: cut + 1]:  # a run from before an early stage existed is not behind on it: its circuits stand
        if have[s] == 0:
            have[s] = sv.version_of(s)
    want = {s: sv.version_of(s) for s in stages}
    held = holds(pid)  # an update rolled back or rejected is not redone until the stage's version moves again
    behind = [s for s in stages if have[s] < want[s] and held.get(s, 0) < want[s]]
    review = [s for s in behind if s in sv.CIRCUIT_STAGES]
    auto = [s for s in behind if s not in sv.CIRCUIT_STAGES]
    out = {"study": pid, "run": run.name, "behind": {s: [have[s], want[s]] for s in behind},
           "held": {s: v for s, v in held.items() if have.get(s, v) < v},
           "site": [site_version(run), sv.SITE_VERSION]}
    pend = [e for e in ledger(pid) if e.get("state") == "pending"]
    if auto:
        i = stages.index(auto[0])
        out["auto"] = [s for s in stages[i:] if s not in sv.CIRCUIT_STAGES]
    if review and not pend:
        out["review"] = stages[stages.index(review[0]):]
    elif review:
        out["waiting"] = pend[-1].get("folder")
    if not auto and not out.get("review") and site_version(run) < sv.SITE_VERSION:
        out["rebuild_site"] = True
    out["lane"] = ("review+auto" if auto and out.get("review") else "auto" if auto else "review" if out.get("review")
                   else "site" if out.get("rebuild_site") else "up to date")
    return out


def holds(pid: str) -> dict[str, int]:
    """Stage versions the scientists turned down for this study (rolled back or rejected updates), newest wins."""
    out: dict[str, int] = {}
    for r in ledger(pid):
        if r.get("state") in ("rolled back", "rejected"):
            out.update({k: int(v) for k, v in (r.get("hold") or {}).items()})
    return out


def update_versions(folder: Path) -> dict:
    try:
        return dict((json.loads((folder / "version.json").read_text()).get("update") or {}).get("stage_versions") or {})
    except (OSError, ValueError):
        return {}


def studies(only: list[str] | None) -> list[str]:
    pub = RUNS / "published"
    ids = sorted(p.name for p in pub.iterdir() if p.is_dir() and not p.name.startswith("_")) if pub.is_dir() else []
    return [p for p in ids if not only or p in only]


def cmd_plan(a) -> list[dict]:
    plans = [plan_study(p) for p in studies(a.only)]
    if getattr(a, "json", False):
        print(json.dumps(plans, indent=1))
    else:
        for p in plans:
            extra = (f" held back (rolled back or rejected): {p['held']}" if p.get("held") else "") + (
                f" auto: {','.join(p['auto'])}" if p.get("auto") else "") + (
                f" review: {','.join(p['review'])}" if p.get("review") else "") + (
                f" (candidate waiting: {p['waiting']})" if p.get("waiting") else "") + (
                f" {p.get('why', '')}" if p.get("why") else "")
            print(f"{p['study']:6} {p['lane']:12} {p.get('run', '')}{extra}")
    return plans


# ---- doing the work (inside the Slurm job) -------------------------------------------------------------------------
def sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=kw.pop("check", False), **kw)


def build_and_publish(folder: Path, publish: bool) -> None:
    py = sys.executable
    sh([py, str(CODE / "scripts" / "build_analyses.py"), str(folder)])  # the data queries re-run (needs the cells)
    r = sh([py, str(CODE / "scripts" / "build_site.py"), str(folder), "--portal"])
    if r.returncode:
        raise RuntimeError(f"site build failed for {folder.name}")
    if publish:
        r = sh([sys.executable, str(HOME / "scripts" / "publish_site.py"), str(folder)])
        if r.returncode:
            raise RuntimeError(f"publish failed for {folder.name}")


def new_version(parent: Path, lane: str, stages: list[str], plan: dict) -> Path:
    label = f"Mechanist update {commit()}: " + ", ".join(stages)
    folder = versions.make_update(parent, label[:120], {
        "lane": lane, "stages": stages, "commit": commit(), "behind": plan.get("behind"),
        "stage_versions": {s: sv.version_of(s) for s in stages}, "site_version": sv.SITE_VERSION})
    (folder / "site").mkdir(exist_ok=True)
    for f in CACHE_FILES:  # the analyses page and the prose already rewritten for the parent: reused, not redone
        src = parent / "site" / f
        if src.is_dir():
            shutil.copytree(src, folder / "site" / f, dirs_exist_ok=True)
        elif src.exists():
            shutil.copy2(src, folder / "site" / f)
    return folder


def rerun(parent: Path, stages: list[str], folder: Path) -> None:
    r = sh([sys.executable, str(CODE / "scripts" / "run_stage.py"), "--from", str(parent), "--stage", ",".join(stages),
            "--out", str(folder), "--config", str(parent / "config.yaml")])
    if r.returncode:
        raise RuntimeError(f"run_stage failed ({r.returncode})")


def apply(pid: str) -> list[dict]:
    """One study's plan: the automatic update first (published), then the review candidate on top of it."""
    p = plan_study(pid)
    done = []
    try:
        if p.get("rebuild_site"):
            run = published_run(pid)
            build_and_publish(run, publish=True)
            done.append(log(pid, lane="site", state="published", folder=run.name, commit=commit(),
                            backup=latest_backup(pid)))
        if p.get("auto"):
            parent = published_run(pid)
            folder = new_version(parent, "auto", p["auto"], p)
            log(pid, lane="auto", state="running", folder=folder.name, stages=p["auto"], commit=commit())
            rerun(parent, p["auto"], folder)
            build_and_publish(folder, publish=True)
            done.append(log(pid, lane="auto", state="published", folder=folder.name, parent=parent.name,
                            stages=p["auto"], commit=commit()))
        if p.get("review"):
            parent = published_run(pid)
            folder = new_version(parent, "review", p["review"], p)
            log(pid, lane="review", state="running", folder=folder.name, stages=p["review"], commit=commit())
            rerun(parent, p["review"], folder)
            build_and_publish(folder, publish=False)
            done.append(log(pid, lane="review", state="pending", folder=folder.name, parent=parent.name,
                            stages=p["review"], commit=commit(),
                            preview=str(folder / "site" / "index.html")))
    except Exception as exc:  # noqa: BLE001 - one study's failure never stops the others
        done.append(log(pid, lane=p.get("lane"), state="failed", error=str(exc)[-500:], commit=commit()))
    return done


def cmd_run(a) -> int:
    failed = 0
    for pid in studies(a.only):
        for rec in apply(pid):
            print(json.dumps(rec), flush=True)
            failed += rec.get("state") == "failed"
    return 1 if failed else 0


def latest_backup(pid: str) -> str:
    b = sorted((RUNS / "published" / "_previous").glob(f"{pid}_*"))
    return b[-1].name if b else ""


# ---- queueing (the git hook) ---------------------------------------------------------------------------------------
def queued() -> bool:
    r = subprocess.run(["squeue", "-h", "-u", os.environ.get("USER", ""), "-n", JOB, "-o", "%i"], capture_output=True,
                       text=True, check=False)
    return bool(r.stdout.strip())


def job_script(attempt: int) -> str:
    snap = RUNS / "slurm" / f"code_backupdate_{commit()}"
    uv = HOME.parent / "Projects" / ".cl_analysis" / "llm" / "bin" / "uv"
    logs = LEDGER / "jobs"
    logs.mkdir(parents=True, exist_ok=True)
    return f"""#!/bin/bash -l
#SBATCH -J {JOB}
#SBATCH -p genoa-lrg-mem
#SBATCH -c 16
#SBATCH -t 2-00:00:00
#SBATCH --dependency=singleton
#SBATCH -o {logs}/backupdate_%j.out
set -uo pipefail
export PATH="$HOME/.local/bin:{uv.parent}:$PATH" UV_CACHE_DIR="{HOME.parent}/Projects/.cl_analysis/llm/runtime/cache/uv"
unset ANTHROPIC_API_KEY MECHANIST_USE_API_KEY CLAUDE_CODE_OAUTH_TOKEN
export MECHANIST_HOME="{HOME}"
SNAP="{snap}"
if [ ! -f "$SNAP/.frozen" ]; then  # the code as main was when the update was queued, for the whole job
  mkdir -p "$SNAP" && rsync -a --exclude runs --exclude .venv --exclude __pycache__ --exclude kb/lit_cache "{HOME}/" "$SNAP/"
  ( cd "{HOME}" && echo "$(git rev-parse --short HEAD)" ) > "$SNAP/.commit"; date > "$SNAP/.frozen"
fi
cd "$SNAP"
"{uv}" run --frozen --extra cells python scripts/backupdate.py run
rc=$?
# a study that failed (often an account usage limit) is tried again in 30 minutes, up to 24 times
if [ $rc -ne 0 ] && [ {attempt} -lt 24 ]; then
  cd "{HOME}" && python3 scripts/backupdate.py queue --attempt {attempt + 1} --later
fi
"""


def cmd_queue(a) -> int:
    plans = [plan_study(p) for p in studies(None)]
    work = [p for p in plans if p["lane"] not in ("up to date", "none")]
    if not work:
        print(f"{now()} nothing to update ({a.reason or 'manual'})")
        return 0
    if queued():
        print(f"{now()} an update job is already queued; it will read the newest plan when it starts")
        return 0
    sb = LEDGER / "jobs" / f"backupdate_{commit()}_{a.attempt}.sbatch"
    sb.parent.mkdir(parents=True, exist_ok=True)
    sb.write_text(job_script(a.attempt))
    cmd = ["sbatch", "--parsable"] + (["--begin=now+30minutes"] if a.later else []) + [str(sb)]
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    print(f"{now()} queued {r.stdout.strip() or r.stderr.strip()[-300:]} for "
          + ", ".join(f"{p['study']} ({p['lane']})" for p in work) + f" [{a.reason or 'manual'}]")
    return r.returncode


# ---- review and rollback -------------------------------------------------------------------------------------------
def set_aside(folder: Path) -> Path:
    ASIDE.mkdir(parents=True, exist_ok=True)
    dest = ASIDE / f"{folder.name}__{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    shutil.move(str(folder), str(dest))
    return dest


def waiting(pid: str) -> dict | None:
    recs = ledger(pid)
    last = {}
    for r in recs:
        if r.get("folder"):
            last[r["folder"]] = r
    pend = [r for r in last.values() if r.get("state") == "pending"]
    return pend[-1] if pend else None


def cmd_approve(a) -> int:
    rec = waiting(a.study)
    if rec is None:
        raise SystemExit(f"{a.study}: no candidate waiting for review")
    folder = RUNS / rec["folder"]
    vj = folder / "version.json"
    v = json.loads(vj.read_text())
    v.pop("pending", None)
    vj.write_text(json.dumps(v, indent=1, ensure_ascii=False))
    py = CODE / ".venv" / "bin" / "python"
    sh([str(py if py.exists() else sys.executable), str(CODE / "scripts" / "build_site.py"), str(folder), "--portal"],
       check=True)  # rebuilt so its own page lists it among the versions
    sh([sys.executable, str(HOME / "scripts" / "publish_site.py"), str(folder)], check=True)
    log(a.study, lane="review", state="published", folder=folder.name, approved=True, commit=rec.get("commit"))
    return 0


def cmd_reject(a) -> int:
    rec = waiting(a.study)
    if rec is None:
        raise SystemExit(f"{a.study}: no candidate waiting for review")
    hold = update_versions(RUNS / rec["folder"])
    dest = set_aside(RUNS / rec["folder"])
    log(a.study, lane="review", state="rejected", folder=rec["folder"], moved_to=str(dest), hold=hold)
    return 0


def cmd_rollback(a) -> int:
    """Undo the newest published update of a study: a new version is set aside and the version before it is
    republished; a site rebuild is undone by restoring the publish backup taken just before it."""
    pubs = [r for r in ledger(a.study) if r.get("state") == "published"]
    undone = {r.get("folder") + str(r.get("time")) for r in ledger(a.study) if r.get("state") == "rolled back"}
    pubs = [r for r in pubs if (r.get("folder") or "") + str(r.get("time")) not in undone]
    if not pubs:
        raise SystemExit(f"{a.study}: no published update to roll back")
    last = pubs[-1]
    hold: dict = {}
    if last["lane"] == "site":
        from publish_site import restore
        restore(a.study, RUNS / "published" / "_previous" / last["backup"])
    else:
        folder = RUNS / last["folder"]
        hold = update_versions(folder)
        parent = RUNS / json.loads((folder / "version.json").read_text())["parent"]
        set_aside(folder)
        shutil.rmtree(RUNS / "published" / a.study / f"v{versions.number(folder)}", ignore_errors=True)
        sh([sys.executable, str(HOME / "scripts" / "publish_site.py"), str(parent)], check=True)
    log(a.study, lane=last["lane"], state="rolled back", folder=last["folder"], undid_time=last["time"], hold=hold)
    print(f"{a.study}: rolled back {last['lane']} update {last['folder']}")
    return 0


def cmd_status(a) -> int:
    for pid in studies(a.only):
        p = plan_study(pid)
        recs = ledger(pid)
        w = waiting(pid)
        print(f"{pid:6} {p['lane']:12} page: {p.get('run', '-')}" + (f"  WAITING FOR REVIEW: {w['folder']}" if w else ""))
        for r in recs[-3:]:
            print(f"         {r['time']} {r.get('lane')} {r.get('state')} {r.get('folder', '')} {r.get('error', '')[:80]}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run", "status"):
        s = sub.add_parser(name)
        s.add_argument("--only", nargs="*")
        if name == "plan":
            s.add_argument("--json", action="store_true")
    q = sub.add_parser("queue")
    q.add_argument("--reason", default="")
    q.add_argument("--attempt", type=int, default=1)
    q.add_argument("--later", action="store_true")
    for name in ("approve", "reject", "rollback"):
        sub.add_parser(name).add_argument("study")
    a = ap.parse_args()
    fn = {"plan": cmd_plan, "run": cmd_run, "status": cmd_status, "queue": cmd_queue, "approve": cmd_approve,
          "reject": cmd_reject, "rollback": cmd_rollback}[a.cmd]
    r = fn(a)
    sys.exit(r if isinstance(r, int) else 0)


if __name__ == "__main__":
    main()
