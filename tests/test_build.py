"""SPEC S7: one build, one code tree. A run, and every run it was built from, names the same tree."""

import json

import pytest

from mechanist import build


def _run(path, tree=None, source=None, dirty=False, stages=None):
    path.mkdir(parents=True)
    stamp = {"version": "x", "commit": "abc", "dirty": dirty}
    if tree is not None:
        stamp["tree"] = tree
    (path / "code.json").write_text(json.dumps(stamp))
    if source is not None:
        (path / "events.jsonl").write_text(json.dumps({"stage": "x", "action": "inputs", "source": str(source)}) + "\n")
    if stages is not None:
        (path / "state.json").write_text(json.dumps({s: {"status": "complete", "tree": t} for s, t in stages.items()}))
    return path


def test_a_run_and_its_sources_name_their_trees(tmp_path):
    parent = _run(tmp_path / "parent", tree="A")
    child = _run(tmp_path / "child", tree="A", source=parent)
    assert build.trees(child) == {"A": ["child", "parent"]}
    assert build.problem(child) == ""


def test_a_chain_of_two_trees_is_a_mixed_build(tmp_path):
    parent = _run(tmp_path / "parent", tree="B")
    child = _run(tmp_path / "child", tree="A", source=parent)
    assert "more than one code tree" in build.problem(child)


def test_stages_of_one_run_made_by_two_trees_are_mixed(tmp_path):
    run = _run(tmp_path / "r", tree="A", stages={"load": "B", "findings": "A"})
    assert "more than one code tree" in build.problem(run)


def test_a_run_from_before_the_rule_has_no_tree_and_is_not_clean(tmp_path):
    run = _run(tmp_path / "old")
    assert "no code tree" in build.problem(run)


def test_a_dirty_tree_is_not_clean(tmp_path):
    run = _run(tmp_path / "r", tree="A", dirty=True)
    assert "uncommitted" in build.problem(run)


def test_a_source_from_another_tree_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "_TREE", "A")
    with pytest.raises(build.MixedBuild):
        build.require_same(_run(tmp_path / "b", tree="B"))
    with pytest.raises(build.MixedBuild):
        build.require_same(_run(tmp_path / "none"))
    build.require_same(_run(tmp_path / "a", tree="A"))  # the same tree: accepted


def test_the_code_stamp_names_the_tree(monkeypatch):
    from mechanist import code_stamp
    monkeypatch.setattr(build, "_TREE", "A")
    assert code_stamp()["tree"] == "A"


def test_the_site_builder_refuses_a_mixed_build(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("bs", Path(__file__).parents[1] / "scripts" / "build_site.py")
    bs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bs)
    parent = _run(tmp_path / "runs" / "parent", tree="B")
    child = _run(tmp_path / "runs" / "child", tree="A", source=parent)
    with pytest.raises(SystemExit, match="more than one code tree"):
        bs.build(child, portal=False, human=False)


def test_a_resumed_old_run_with_some_unstamped_stages_is_not_clean(tmp_path, monkeypatch):
    # a run from before the rule, resumed on new code and stopped midway: new code.json, two stages re-stamped, the
    # later stage files still the old code's (cold review, 16 Nov 2026)
    run = _run(tmp_path / "r", tree="A", stages={"load": "A", "findings": "A", "circuits": None, "report": ""})
    assert build.trees(run) == {"": ["r"], "A": ["r"]}
    # the site builder refuses on "more than one code tree"; "made before SPEC S7" is only for a run with no tree at all
    why = build.problem(run)
    assert "more than one code tree" in why and "no tree recorded" in why and "before SPEC S7" not in why
    old = _run(tmp_path / "old", stages={"load": None, "circuits": None})
    assert "before SPEC S7" in build.problem(old) and "more than one" not in build.problem(old)
    monkeypatch.setattr(build, "_TREE", "A")
    with pytest.raises(build.MixedBuild):
        build.require_same(run)
