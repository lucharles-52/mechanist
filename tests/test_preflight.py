import json
from pathlib import Path

import pytest
import yaml

from mechanist import preflight
from mechanist.findings import FindingsConfig
from mechanist.llm import LLMConfig, Replay
from mechanist.runner import RunConfig, Runner

ROOT = Path(__file__).parents[1]


def _kb(path: Path, missing: tuple[str, ...] = ()) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    for name, cols in preflight.KB_TABLES.items():
        if name not in missing:
            (path / name).write_text(",".join(cols) + "\n" + ",".join("1" for _ in cols) + "\n")
    return path


def _cfg(projects, kb, **kw):
    return RunConfig(study="p033", adapter="p033", disease="PG", projects_root=str(projects), knowledge=True,
                     literature=False, scout=False, kb_dir=str(kb), lab_tables=True,
                     findings=FindingsConfig(expression_source="none"), llm=LLMConfig(backend="replay"), **kw)


def test_a_missing_knowledge_table_is_a_problem_and_a_full_set_is_recorded(tmp_path):
    cfg = RunConfig(study="pX", disease="X", projects_root=str(tmp_path), knowledge=True, literature=False)
    rec = preflight.check(cfg, _kb(tmp_path / "kb", missing=("lr_consensus.csv",)), ["load"])
    assert not rec["ok"] and any("lr_consensus.csv" in p and "build_kb.py" in p for p in rec["problems"])
    rec = preflight.check(cfg, _kb(tmp_path / "kb2"), ["load"])
    assert rec["ok"] and set(rec["knowledge"]) == set(preflight.KB_TABLES)
    assert all(len(v["sha256"]) == 64 and v["bytes"] > 0 for v in rec["knowledge"].values())
    assert rec["config"]["study"] == "pX" and rec["model"]["backend"] and rec["code"]["version"]


def test_the_classic_workflow_and_the_old_merge_are_warnings(tmp_path):
    cfg = RunConfig(study="pX", disease="X", projects_root=str(tmp_path), knowledge=False, literature=False)
    assert any("not 'staged'" in w for w in preflight.check(cfg, tmp_path, [])["warnings"])
    cfg = RunConfig(study="pX", disease="X", projects_root=str(tmp_path), knowledge=False, literature=False,
                    workflow="staged")
    assert any("before 0.4" in w for w in preflight.check(cfg, tmp_path, [])["warnings"])
    cfg = RunConfig(study="pX", disease="X", projects_root=str(tmp_path / "nowhere"), knowledge=False, literature=False)
    assert any("projects_root" in p for p in preflight.check(cfg, tmp_path, [])["problems"])


def test_a_run_without_its_knowledge_base_stops_before_any_model_call(projects, tmp_path):
    run_dir = tmp_path / "runs" / "r"
    with pytest.raises(preflight.PreflightError, match="collectri.csv"):
        Runner(_cfg(projects, _kb(tmp_path / "kb", missing=("collectri.csv",))), run_dir,
               llm_backend=Replay({})).run(stop_after="findings")
    rec = json.loads((run_dir / "preflight.json").read_text())
    assert not rec["ok"] and not (run_dir / "load.json").exists() and not (run_dir / "llm_calls.jsonl").exists()


def test_a_run_records_its_study_files_once_loaded(projects, tmp_path):
    run_dir = tmp_path / "runs" / "ok"
    Runner(_cfg(projects, _kb(tmp_path / "kb")), run_dir, llm_backend=Replay({})).run(stop_after="load")
    rec = json.loads((run_dir / "preflight.json").read_text())
    assert rec["ok"] and rec["dataset"]["study"] == "p033"
    assert rec["dataset"]["files"] and all(len(f["sha256"]) == 64 for f in rec["dataset"]["files"])


def test_the_template_runs_with_the_portal_settings():
    base = yaml.safe_load((ROOT / "configs" / "request_base_claude.yaml").read_text())
    template = yaml.safe_load((ROOT / "configs" / "skinpipe_template.yaml").read_text())
    differ = {k: (template.get(k), v) for k, v in base.items() if k != "llm" and template.get(k) != v}
    assert not differ, f"the template's run settings differ from request_base_claude.yaml: {differ}"
    assert template["llm"]["backend"] == "openai_compat" and template["llm"]["external_ok"] is False  # AGENTS.md
    RunConfig.model_validate(template)


def test_a_table_without_the_columns_the_code_reads_is_a_problem(tmp_path):
    cfg = RunConfig(study="pX", disease="X", projects_root=str(tmp_path), knowledge=True, literature=True)
    kb = _kb(tmp_path / "kb")
    (kb / "lr_consensus.csv").write_text("source,target\nA,B\n")
    (kb / "progeny.csv").write_text("source,target,weight\n")
    rec = preflight.check(cfg, kb, [])
    assert any("lr_consensus.csv lacks the columns ligand, receptor" in p for p in rec["problems"])
    assert any("progeny.csv has no rows" in p for p in rec["problems"])
    assert (kb / "lit_cache").is_dir() and not any("lit_cache" in p for p in rec["problems"])  # created, not missing


def test_a_frozen_copy_has_an_identity_beyond_its_commit(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    _kb(tmp_path / "kb")
    one = preflight.tree_identity(tmp_path)
    (tmp_path / "src" / "a.py").write_text("x = 2\n")  # an uncommitted edit changes the identity
    two = preflight.tree_identity(tmp_path)
    assert one["tree_sha256"] != two["tree_sha256"] and one["kb"] == two["kb"] and set(one["kb"]) == set(preflight.KB_TABLES)
