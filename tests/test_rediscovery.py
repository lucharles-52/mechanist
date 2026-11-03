import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("rediscovery", Path(__file__).parents[1] / "scripts" / "rediscovery.py")
rd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rd)

LT = ["TNFSF14", "LIGHT", "LTA", "LTB", "LTBR"]
CASE = {"id": "cxcl13", "tier": "dont_kill",
        "mechanism": {"edges": [{"via": LT, "target": ["Fibroblasts?"], "any": ["CXCL13"]}]}}


def _ctx(entries=(), changes=(), rank=2, via="TNFSF14 + TNF → LTBR → CXCL13"):
    circ = [{"rank": 1, "title": "IL-1 drives CXCL13 with LIGHT nearby", "summary": "LIGHT and CXCL13 are mentioned",
             "edges": [{"source": "Neutrophil", "via": "IL1B → IL1R1 → CXCL13", "target": "Fibroblast"}]},
            {"rank": rank, "title": "Lymphotoxin niche",
             "edges": [{"source": "Neutrophil", "via": via, "target": "Fibroblast"}]}]
    return {"circuits": {"circuits": circ}, "ruled_out": {"entries": list(entries), "answers": []},
            "drylab": {"changes": list(changes)}}


def test_a_known_mechanism_in_the_top_three_and_never_killed_passes():
    s = rd.score(_ctx(), CASE)
    assert s["pass"] and s["circuit_rank"] == 2 and s["tier"] == "dont_kill"


def test_the_title_and_summary_do_not_count_only_the_edges():
    # circuit 1 names LIGHT and CXCL13 in its title and summary, but no edge carries LIGHT to fibroblasts
    s = rd.score(_ctx(rank=4), CASE)
    assert s["circuit_rank"] == 4 and not s["pass"]


def test_an_edge_needs_every_field_it_names():
    s = rd.score(_ctx(via="TNFSF14 → LTBR → CCL19"), CASE)  # right signal, no CXCL13 on the edge
    assert s["circuit_rank"] is None


def test_a_rejected_inducer_counts_on_the_signal_alone():
    e = {"id": "N19", "kind": "inducer", "verdict": "ruled_out",
         "claim": "LTA from T/NK (via LTBR) as the signal behind: the inducer step is exhausted for CXCL13"}
    other = {"id": "N16", "kind": "inducer", "verdict": "ruled_out",
             "claim": "SPP1 from Myeloid as the signal behind: exhausted for TNF/IL-1/OSM/LTA"}
    s = rd.score(_ctx(entries=[e, other]), CASE)
    assert not s["pass"] and [k["id"] for k in s["kills"]] == ["N19"]


def test_ruling_out_a_bare_tnf_claim_is_not_a_kill():
    e = {"id": "N06", "kind": "inducer", "verdict": "ruled_out", "claim": "TNF from Macrophage as the signal behind: x"}
    assert not rd.score(_ctx(entries=[e]), CASE)["killed"]


def test_free_text_entries_never_kill():
    e = {"id": "N01", "kind": "hypothesis", "verdict": "ruled_out", "claim": "A LIGHT-driven CXCL13 fibroblast niche"}
    assert not rd.score(_ctx(entries=[e]), CASE)["killed"]


def test_a_ruled_out_link_with_another_sender_is_not_a_kill():
    spec = {**CASE, "mechanism": {"edges": [{"source": ["Neutrophils?"], "via": LT, "target": ["Fibroblasts?"]}]}}
    e = {"id": "N02", "kind": "link", "verdict": "ruled_out", "claim": "B cell → LTB → Fibroblast"}
    same = {"id": "N03", "kind": "link", "verdict": "ruled_out", "claim": "Neutrophil → TNFSF14 → Fibroblast"}
    assert [k["id"] for k in rd.score(_ctx(entries=[e, same]), spec)["kills"]] == ["N03"]


def test_a_matching_edge_lowered_by_the_regrade_is_a_kill():
    ch = {"circuit": 2, "edge": 1, "step": "Neutrophil → Fibroblast (TNFSF14 + TNF)", "from": "bench", "to": "likely"}
    other = {"circuit": 1, "edge": 1, "step": "x", "from": "likely", "to": "speculative"}
    s = rd.score(_ctx(changes=[ch, other]), CASE)
    assert not s["pass"] and [k["circuit"] for k in s["kills"]] == [2]


def test_an_old_run_with_a_low_probability_counts_as_killed():
    e = {"id": "N06", "kind": "inducer", "verdict": "not_shown", "p": 0.15,
         "claim": "TNFSF14 from Neutrophil as the signal behind: x"}
    assert rd.score(_ctx(entries=[e]), CASE)["killed"]


def test_cases_are_checked():
    assert rd.check_case({"tier": "discover", "lab_results": "TNF works", "mechanism": {"edges": [{"via": ["X"]}]}})
    assert rd.check_case({"tier": "dont_kill", "mechanism": {"edges": [{"target": ["Fibroblast"]}]}})
    assert rd.check_case({"tier": "other", "mechanism": {"edges": [{"via": ["X"]}]}})
    assert not rd.check_case({"tier": "discover", "unpublished": True, "mechanism": {"edges": [{"via": ["X"]}]}})
    assert all(not rd.check_case(c) for c in rd.load_cases())


def test_discover_reruns_everything_after_the_findings_and_dont_kill_keeps_the_circuits():
    assert "circuits" not in rd.RERUN["dont_kill"] and rd.RERUN["dont_kill"][0] == "drylab"
    assert rd.RERUN["discover"][0] == "dossier" and "circuits" in rd.RERUN["discover"]
    assert "report" not in rd.RERUN["discover"]


def test_a_discover_run_is_blind_only_with_its_own_circuits_and_the_paper_excluded(tmp_path):
    import yaml
    case = {"literature_exclude": ["31959990"]}
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"literature_exclude": ["31959990"], "pool_runs": False,
                                                          "lab_results": ""}))
    assert not rd.blind_run(tmp_path, case)  # no circuits of its own
    (tmp_path / "circuits.json").write_text("{}")
    assert rd.blind_run(tmp_path, case)
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"literature_exclude": [], "pool_runs": False}))
    assert not rd.blind_run(tmp_path, case)


def test_a_mixed_build_never_passes(tmp_path):
    # SPEC S7: a score names one clean code tree, or the run fails whatever its circuits say
    import json as _j
    parent, run = tmp_path / "base", tmp_path / "bench"
    for d, tree in ((parent, "B"), (run, "A")):
        d.mkdir()
        (d / "code.json").write_text(_j.dumps({"commit": "c", "dirty": False, "tree": tree}))
    (run / "events.jsonl").write_text(_j.dumps({"action": "inputs", "source": str(parent)}) + "\n")
    s = rd.with_build(rd.score(_ctx(), CASE), run)
    assert not s["pass"] and "more than one code tree" in s["build"]


def test_a_discover_case_runs_from_load_not_from_the_base_run():
    line = rd.run_line({"tier": "discover"}, base="/runs/old", out="/runs/new", cfg="/c.yaml")
    assert "--from" not in line and "mechanist" in line and "run" in line
    assert "--from /runs/old" in rd.run_line({"tier": "dont_kill"}, base="/runs/old", out="/runs/new", cfg="/c.yaml")


def test_a_benchmark_job_streams_to_the_portal_while_it_runs():
    # the relay starts beside the run and ends with it, as a study run's does (docs/LIVE.md)
    job = rd.SBATCH.format(case="c", logs="/l", code="/code", run_line="mechanist run --run-id x", out="/runs/x",
                           out_name="x", cfg="/c.yaml", runs="/runs", snap="/snap")
    assert "scripts/live.py relay /runs/x" in job and "--watch $RUN" in job
    assert job.index("mechanist run") < job.index("live.py relay") < job.index("rediscovery.py score")
