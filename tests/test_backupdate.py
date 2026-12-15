"""Back-update (scripts/backupdate.py): which lane a published study takes, and versions made by a code update."""

import importlib.util
import json
from pathlib import Path

import pytest

from mechanist import stage_versions as sv
from mechanist import versions


def _bu(home: Path, monkeypatch):
    monkeypatch.setenv("MECHANIST_HOME", str(home))
    spec = importlib.util.spec_from_file_location("bu", Path(__file__).parents[1] / "scripts" / "backupdate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _study(home: Path, pid: str, name: str, stages: dict, site: int | None = None, cfg: str = "mode: multi\nworkflow: staged\n"):
    site = sv.SITE_VERSION if site is None else site  # a page built by the current builder unless a test says otherwise
    run = home / "runs" / name
    run.mkdir(parents=True)
    (run / "config.yaml").write_text(f"study: {pid}\n{cfg}")
    (run / "state.json").write_text(json.dumps({s: {"status": "complete", **({"stage_version": v} if v else {})}
                                                for s, v in stages.items()}))
    (run / "site").mkdir()
    (run / "site" / "build.json").write_text(json.dumps({"site_version": site}))
    pub = home / "runs" / "published" / pid
    pub.mkdir(parents=True)
    (pub / "plan.json").write_text(json.dumps({"run": name}))
    return run


BEFORE = ["load", "findings", "dossier", "check", "panel", "generate", "candidates", "verify_r0", "scout",
          "investigate", "synthesize", "critique", "chase", "revise", "circuits", "cards", "experiment", "therapy"]


def test_lanes(tmp_path, monkeypatch):
    monkeypatch.setattr(sv, "STAGE_VERSIONS", {"novelty": 2})
    monkeypatch.setattr(sv, "SITE_VERSION", 3)
    # an old run: no drylab, no novelty, no linkage (predates it), nothing recorded -> review + auto
    _study(tmp_path, "p001", "p001_run", {s: None for s in BEFORE})
    # dry-lab done, novelty at version 2, page built by an older builder -> site only
    _study(tmp_path, "p002", "p002_run", {**{s: None for s in BEFORE}, "drylab": None, "novelty": 2, "ruled_out": None}, site=2)
    # everything current
    _study(tmp_path, "p003", "p003_run", {**{s: None for s in BEFORE}, "drylab": None, "novelty": 2, "ruled_out": None}, site=3)
    # not the staged workflow
    _study(tmp_path, "p004", "p004_run", {"load": None}, cfg="mode: single\n")
    bu = _bu(tmp_path, monkeypatch)
    p = {x["study"]: x for x in (bu.plan_study(s) for s in ("p001", "p002", "p003", "p004"))}
    assert p["p001"]["lane"] == "review+auto"
    assert p["p001"]["auto"] == ["novelty", "ruled_out"]  # only what is behind, from the first stage behind
    assert p["p001"]["review"][0] == "drylab" and "novelty" in p["p001"]["review"]
    assert "linkage" not in p["p001"]["behind"]  # an early stage the run predates is not a code update
    assert p["p002"]["lane"] == "site" and p["p003"]["lane"] == "up to date" and p["p004"]["lane"] == "none"


def test_auto_reruns_from_the_first_stage_behind(tmp_path, monkeypatch):
    monkeypatch.setattr(sv, "STAGE_VERSIONS", {"therapy": 2})
    _study(tmp_path, "p001", "p001_run", {**{s: None for s in BEFORE}, "drylab": None, "novelty": None, "ruled_out": None})
    bu = _bu(tmp_path, monkeypatch)
    p = bu.plan_study("p001")
    assert p["lane"] == "auto" and p["auto"] == ["therapy", "novelty", "ruled_out"] and "review" not in p


def test_a_waiting_candidate_is_not_made_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(sv, "STAGE_VERSIONS", {"drylab": 2})
    _study(tmp_path, "p001", "p001_run", {**{s: None for s in BEFORE}, "drylab": None, "novelty": None, "ruled_out": None})
    bu = _bu(tmp_path, monkeypatch)
    bu.log("p001", lane="review", state="pending", folder="p001_run.v2")
    p = bu.plan_study("p001")
    assert "review" not in p and p["waiting"] == "p001_run.v2" and bu.waiting("p001")["folder"] == "p001_run.v2"
    bu.log("p001", lane="review", state="rejected", folder="p001_run.v2")
    assert bu.waiting("p001") is None


def test_update_versions_and_pending_candidates(tmp_path):
    root = tmp_path / "runs" / "p001_run"
    root.mkdir(parents=True)
    _built_here(root)
    auto = versions.make_update(root, "Mechanist update abc: novelty", {"lane": "auto", "stages": ["novelty"]})
    cand = versions.make_update(auto, "Mechanist update abc: drylab", {"lane": "review", "stages": ["drylab"]})
    assert auto.name == "p001_run.v2" and cand.name == "p001_run.v3"
    assert json.loads((cand / "version.json").read_text())["parent"] == "p001_run.v2"
    assert [v["version"] for v in versions.family(root)] == [1, 2]  # the waiting candidate is not listed
    assert [v["version"] for v in versions.family(root, pending=True)] == [1, 2, 3]
    nxt = versions.make_update(auto, "again", {"lane": "auto"})
    assert nxt.name == "p001_run.v4"  # numbering counts the waiting candidate


def test_hook_only_acts_on_main():
    text = (Path(__file__).parents[1] / "githooks" / "backupdate.sh").read_text()
    assert '= "main" ] || exit 0' in text and "&" in text  # never on a branch; never makes git wait


if __name__ == "__main__":
    pytest.main([__file__])


def test_a_rolled_back_update_is_held_until_the_version_moves(tmp_path, monkeypatch):
    monkeypatch.setattr(sv, "STAGE_VERSIONS", {"novelty": 2})
    _study(tmp_path, "p001", "p001_run", {**{s: None for s in BEFORE}, "drylab": None, "novelty": None, "ruled_out": None})
    bu = _bu(tmp_path, monkeypatch)
    bu.log("p001", lane="auto", state="rolled back", folder="p001_run.v2", hold={"novelty": 2})
    p = bu.plan_study("p001")
    assert p["lane"] == "up to date" and p["held"] == {"novelty": 2}
    monkeypatch.setattr(sv, "STAGE_VERSIONS", {"novelty": 3})  # a newer change to the stage: offered again
    assert bu.plan_study("p001")["auto"] == ["novelty", "ruled_out"]


def _built_here(run):
    """A stand-in run built by this code: its code.json names the running tree (SPEC S7)."""
    from mechanist import code_stamp
    (run / "code.json").write_text(json.dumps(code_stamp()))


def test_each_stages_number_is_where_it_was_last_set():
    """S5 (second cold review of the whole branch, 4 Dec: a stage's number could move with no test failing). The
    number is what a published study's output is compared with: one that moves by accident reruns every published
    study behind it, or leaves a study that is behind as it is. The table is kept here as well, so that a number
    moves only together with this test, in the commit that changes what the stage produces. It asks for the second
    edit and no more: it cannot tell a bump that was forgotten, and every bump edits it, the ones
    `stage_versions.py` says are owed at the merge included."""
    assert sv.STAGE_VERSIONS == {
        "findings": 3, "novelty": 5, "panel": 3, "generate": 3, "single": 3,
        "candidates": 5, "scout": 4, "investigate": 7, "synthesize": 4, "critique": 4,
        "chase": 8, "revise": 5, "circuits": 8, "drylab": 8, "experiment": 6,
        "ruled_out": 34, "dossier": 4, "check": 5, "linkage": 4, "therapy": 5,
        "refine": 6, "load": 2, "report": 2,
    }
