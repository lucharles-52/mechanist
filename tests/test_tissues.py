"""SPEC I4: several tissues in one run. Each tissue is loaded, scanned and tested against its own reference; the
model stages see all tissues at once. Synthetic data only: the p033-shaped study twice, the second copy relabelled
as blood with a Healthy reference."""

import json

import pytest
from conftest import make_cells

from mechanist import runner as runner_mod
from mechanist.adapters import p033
from mechanist.findings import FindingsConfig, digest_line
from mechanist.llm import LLMConfig, Replay
from mechanist.records import Finding, ToolCall
from mechanist.runner import RunConfig, Runner


def _relabel(s, names: dict[str, str]):
    ds = s.dataset
    ds.groups = {names.get(g, g): v for g, v in ds.groups.items()}
    ds.reference_group = names.get(ds.reference_group, ds.reference_group)
    if s.standard_contrast:
        s.standard_contrast = tuple(names.get(g, g) for g in s.standard_contrast)
    for t in s.tables.values():
        for col in ("case", "reference", "condition", "group"):
            if col in t.df:
                t.df[col] = t.df[col].replace(names)
    return s


def _resample(s, suffix: str):
    """Give every sample a tissue suffix, as real skin and blood samples have names of their own."""
    if not suffix:
        return s
    s.dataset.groups = {g: [x + suffix for x in v] for g, v in s.dataset.groups.items()}
    for t in s.tables.values():
        if "sample" in t.df:
            t.df["sample"] = t.df["sample"].astype(str) + suffix
    return s


def fake_load(projects_root, study="p033", lab_tables=False, primary=None, rename=None, suffix=""):
    s = p033.load(projects_root, study, lab_tables=lab_tables)
    return _resample(_relabel(s, rename or {}), suffix)


def blood_cells():
    c = make_cells()
    obs = c.obs.copy()
    obs["group"] = obs["group"].replace({"Control": "Healthy"})
    obs["sample"] = obs["sample"].astype(str) + "_B"
    return type(c).from_frame(obs, c.X, list(c.gene_names))


@pytest.fixture
def two(monkeypatch):
    monkeypatch.setitem(runner_mod.ADAPTERS, "fake", fake_load)


def _cfg(projects, **kw):
    return RunConfig(study="p033", adapter="fake", disease="PG", projects_root=str(projects), mode="multi",
                     disease_phenotype="neutrophilic ulcer", investigation="rounds", knowledge=False, literature=False,
                     scout=False, panel=[], lab_tables=True, findings=FindingsConfig(expression_source="none"),
                     llm=LLMConfig(backend="replay"),
                     tissues={"skin": {}, "blood": {"adapter_options": {"rename": {"Control": "Healthy"}, "suffix": "_B"}}}, **kw)


def _runner(projects, tmp_path):
    return Runner(_cfg(projects), tmp_path / "runs" / "t", llm_backend=Replay({}),
                  cells={"skin": make_cells(), "blood": blood_cells()})


def test_each_tissue_is_loaded_and_scanned_against_its_own_reference(two, projects, tmp_path):
    run_dir = _runner(projects, tmp_path).run(stop_after="findings")
    load = json.loads((run_dir / "load.json").read_text())
    assert load["tissues"]["skin"]["reference_group"] == "Control"
    assert load["tissues"]["blood"]["reference_group"] == "Healthy"
    assert load["reference_group"] == "Control"  # the first tissue stays the top-level record (old readers)
    fs = [Finding.model_validate(f) for f in json.loads((run_dir / "findings.json").read_text())["findings"]]
    by = {t: [f for f in fs if f.tissue == t] for t in ("skin", "blood")}
    assert by["skin"] and by["blood"] and len(fs) == len(by["skin"]) + len(by["blood"])
    assert {f.reference for f in by["blood"]} <= {"Healthy", "Sweet"}  # never the skin reference
    assert {f.reference for f in by["skin"]} <= {"Control", "Sweet"}
    assert len({f.id for f in fs}) == len(fs)  # ids unique across tissues
    assert "[blood]" in digest_line(by["blood"][0]) and "[skin]" in digest_line(by["skin"][0])


def test_one_tissue_findings_carry_no_tag(projects, tmp_path):
    from conftest import findings as _  # noqa: F401 - the fixture module is importable

    from mechanist.findings import build_findings
    fs = build_findings(p033.load(projects, lab_tables=True), FindingsConfig(), lab_tables=True, primary="PG")
    assert all(f.tissue is None for f in fs) and "[" not in digest_line(fs[0]).split("|")[1]


def test_a_tool_call_without_a_tissue_runs_in_every_tissue(two, projects, tmp_path):
    r = _runner(projects, tmp_path)
    ctx = {}
    r.run(stop_after="findings")
    ctx = {k: json.loads((r.dir / f"{k}.json").read_text()) for k in ("load", "findings")}
    _, fs, _ = r._findings(ctx)
    tb = r.toolbox(fs)
    both = tb.run(ToolCall(tool="gene_profile", args={"gene": "CXCL13", "lineage": "Fibroblast"}), "R1")
    assert both.ok and "[skin]" in both.summary and "[blood]" in both.summary
    skin, blood = both.summary.split("[blood]")
    assert "Control" in skin and "Healthy" not in skin and "Healthy" in blood and "Control" not in blood
    assert set(both.data["by_tissue"]) == {"skin", "blood"}
    one = tb.run(ToolCall(tool="gene_profile", args={"gene": "CXCL13", "lineage": "Fibroblast", "tissue": "blood"}),
                 "R2")
    assert one.ok and one.summary.startswith("[blood]") and "[skin]" not in one.summary
    bad = tb.run(ToolCall(tool="gene_profile", args={"gene": "CXCL13", "tissue": "liver"}), "R3")
    assert not bad.ok and "skin" in bad.summary and "blood" in bad.summary
    assert "tissue" in tb.catalog_text()


def test_the_model_sees_every_tissue_and_the_within_tissue_rule(two, projects, tmp_path):
    r = _runner(projects, tmp_path)
    r.run(stop_after="findings")
    ctx = {k: json.loads((r.dir / f"{k}.json").read_text()) for k in ("load", "findings")}
    _, _, context = r._findings(ctx)
    assert "Tissue skin" in context and "Tissue blood" in context
    assert "Reference group: Healthy" in context and "Reference group: Control" in context
    assert "within one tissue" in context and "[blood]" in context


def test_tissues_and_top_level_adapter_options_do_not_mix(projects):
    with pytest.raises(ValueError, match="tissues"):
        RunConfig(study="p033", disease="PG", adapter_options={"reference": "x"}, tissues={"skin": {}})


def test_the_disease_must_be_a_group_in_every_tissue(two, projects, tmp_path):
    cfg = _cfg(projects).model_copy(update={"tissues": {"skin": {}, "blood": {"adapter_options": {
        "rename": {"PG": "Other"}}}}})
    with pytest.raises(ValueError, match="blood"):
        Runner(cfg, tmp_path / "runs" / "x", llm_backend=Replay({})).run(stop_after="findings")


def test_a_two_tissue_run_goes_end_to_end(two, projects, tmp_path):
    from test_runner import _replay

    from mechanist.findings import build_findings
    skin = build_findings(p033.load(projects, lab_tables=True), FindingsConfig(expression_source="none"),
                          lab_tables=True, primary="PG")
    cfg = _cfg(projects).model_copy(update={"investigate_rounds": 4})
    run_dir = Runner(cfg, tmp_path / "runs" / "e", llm_backend=Replay(_replay(skin)),
                     cells={"skin": make_cells(), "blood": blood_cells()}).run()
    assert (run_dir / "report.md").exists()
    res = json.loads((run_dir / "chase.json").read_text())["results"]
    assert any("[blood]" in r["summary"] and "[skin]" in r["summary"] for r in res)


def test_candidates_and_sample_ids_cover_every_tissue(two, projects, tmp_path):
    r = _runner(projects, tmp_path)
    r.run(stop_after="findings")
    load = json.loads((r.dir / "load.json").read_text())
    load["tissues"]["blood"]["groups"]["Leukaemia"] = ["L1"]  # a comparator only blood has
    assert r._candidates({"load": load}) == ["Sweet", "Leukaemia"]
    assert "C1" in r._sample_ids()


def test_report_names_each_tissues_groups_and_reference():
    from mechanist import report
    load = {"groups": {"PG": ["P1"], "Control": ["C1"]}, "reference_group": "Control",
            "tissues": {"skin": {"groups": {"PG": ["P1"], "Sweet": ["S1"], "Control": ["C1"]}, "reference_group": "Control"},
                        "blood": {"groups": {"PG": ["P2"], "Healthy": ["H1"]}, "reference_group": "Healthy"}}}
    d, c, n = report._groups({"load": load}, "PG")
    assert (d, c, n) == ("PG", "Sweet (skin)", "Control (skin) / Healthy (blood)")


def test_portal_names_read_the_first_tissue():
    from mechanist import versions
    cfg = RunConfig(study="p033", disease="PG", tissues={
        "skin": {"adapter_options": {"groups": {"Skin PG": "PG", "NL": "Control"}, "reference": "Control",
                                     "compartment": "all_cells"}},
        "blood": {"adapter_options": {"groups": {"Blood PG": "PG", "HC": "Healthy"}, "reference": "Healthy"}}})
    assert versions.portal_names(cfg) == {"compartment": "all_cells", "group": "Skin PG", "reference": "NL"}


def test_page_groups_are_ordered_and_tagged_per_tissue():
    from mechanist import report
    one = {"groups": {"Control": ["C1"], "PG": ["P1"], "Sweet": ["S1"]}, "reference_group": "Control"}
    assert report.page_groups(one, "PG") == ({"PG": ["P1"], "Sweet": ["S1"], "Control": ["C1"]}, {})
    two = {**one, "tissues": {"skin": one, "blood": {"groups": {"Healthy": ["H1"], "PG": ["P2"]},
                                                      "reference_group": "Healthy"}}}
    flat, by = report.page_groups(two, "PG")
    assert list(flat) == ["PG (skin)", "Sweet (skin)", "Control (skin)", "PG (blood)", "Healthy (blood)"]
    assert by["blood"] == {"PG": ["P2"], "Healthy": ["H1"]} and list(by["skin"]) == ["PG", "Sweet", "Control"]


def test_circuit_strips_compare_within_their_own_tissue():
    from mechanist import present
    res = {"R1": {"data": {"by_tissue": {"skin": {"IL1B": {"Myeloid": {"p1": 9.0, "c1": 1.0}}},
                                         "blood": {"IL1B": {"Myeloid": {"p2": 2.0, "h1": 5.0}}}}}}}
    vals = present.panel_data(res)[("R1", "IL1B", "Myeloid")]
    assert vals == {"p1": 9.0, "c1": 1.0, "p2": 2.0, "h1": 5.0}
    orders = {"skin": [("PG", ["p1"]), ("Control", ["c1"])], "blood": [("PG", ["p2"]), ("Healthy", ["h1"])]}
    t, g = present.tissue_of({"p2": 2.0, "h1": 5.0}, orders)
    assert t == "blood" and present.holds_in({"p2": 2.0, "h1": 5.0}, g) == ["p2"]
    assert present.tissue_of(vals, {None: orders["skin"]})[0] is None


def test_a_sample_name_in_two_tissues_stops_the_run(two, projects, tmp_path):
    cfg = _cfg(projects).model_copy(update={"tissues": {"skin": {}, "blood": {"adapter_options": {"rename": {"Control": "Healthy"}}}}})
    r = Runner(cfg, tmp_path / "runs" / "t", llm_backend=Replay({}), cells={"skin": make_cells(), "blood": make_cells()})
    with pytest.raises(ValueError, match="each tissue needs its own sample names"):
        r.run(stop_after="load")


def test_upstream_chain_closes_inside_one_tissue_with_its_own_groups():
    """SPEC I4: a data call run in every tissue returns {"by_tissue": ...}; the chain gate reads each tissue's part
    against that tissue's own groups, and a receptor seen in one tissue with a ligand seen in the other is no chain."""
    from mechanist import investigate as inv
    from mechanist.records import ToolResult
    tissues = {"skin": {"groups": {"PG": ["P1", "P2"], "Control": ["C1", "C2"]}, "reference": "Control"},
               "blood": {"groups": {"PG": ["P1_B", "P2_B"], "Healthy": ["H1_B", "H2_B"]}, "reference": "Healthy"}}
    know = [ToolResult(id="R1", tool="known_regulators", args={"gene": "CXCL13"}, ok=True, summary="",
                       data={"activating_tfs": ["NFKB2"]}),
            ToolResult(id="R2", tool="receptor_paths", args={"tf": "NFKB2"}, ok=True, summary="",
                       data={"routes": [{"receptor": "LTBR", "ligands": ["LTB"]}]})]
    # LTBR on fibroblasts: in skin only; LTB differs from the reference: in blood only
    rec = ToolResult(id="R3", tool="gene_profile", args={"gene": "LTBR", "lineage": "Fibroblast"}, ok=True,
                     summary="", data={"by_tissue": {
                         "skin": {"Fibroblast": {"P1": 58, "P2": 46, "C1": 20, "C2": 30}},
                         "blood": {"Fibroblast": {}}}})
    lig = ToolResult(id="R4", tool="gene_profile", args={"gene": "LTB"}, ok=True, summary="", data={"by_tissue": {
        "skin": {"B cell": {"P1": 5, "P2": 30, "C1": 10, "C2": 20}},
        "blood": {"B cell": {"P1_B": 60, "P2_B": 70, "H1_B": 5, "H2_B": 9}}}})
    st = inv.chain_status("CXCL13", know + [rec, lig], "Fibroblast", case="PG", tissues=tissues)
    assert st["steps"]["receptor_on_cell"] and not st["complete"] and st["tissue"] == "skin"
    # the skin ligand differs too: now the chain closes in skin
    lig2 = ToolResult(id="R5", tool="gene_profile", args={"gene": "LTB", "tissue": "skin"}, ok=True, summary="",
                      data={"B cell": {"P1": 50, "P2": 60, "C1": 10, "C2": 20}})
    st = inv.chain_status("CXCL13", know + [rec, lig, lig2], "Fibroblast", case="PG", tissues=tissues)
    assert st["complete"] and st["tissue"] == "skin" and st["ligands_profiled"] == ["LTB"]
    # the same results read the old flat way (one tissue's groups, by_tissue left wrapped) find no receptor at all
    flat = inv.chain_status("CXCL13", know + [rec, lig, lig2], "Fibroblast", case="PG", **tissues["skin"])
    assert not flat["steps"]["receptor_on_cell"]


def test_verifier_judges_specificity_inside_each_tissue():
    """SPEC I4: a blood comparator never makes a skin step unspecific, and a step backed by a direct disease-vs-
    comparator finding in one tissue lacks no evidence."""
    from mechanist.records import Dataset, Finding, Hypothesis, Step
    from mechanist.verify import verifier_objections, verify

    def f(i, tissue, case, ref):
        return Finding(id=i, kind="de", study="t", source_file="x", row_key=i, case=case, reference=ref,
                       cell_type="Macrophage", feature="SPP1", genes=["SPP1"], direction="up", effect=1.0,
                       effect_label="log2FC", n_case=3, n_reference=3, review_status="reviewed", tissue=tissue)
    ds = {"skin": Dataset(study="t", adapter="x", groups={"NXG": ["a"], "Sarc": ["b"], "Ref": ["c"]},
                          reference_group="Ref", files=[], review_status="reviewed"),
          "blood": Dataset(study="t", adapter="x", groups={"NXG": ["a_B"], "Sarc": ["b_B"], "Healthy": ["c_B"]},
                           reference_group="Healthy", files=[], review_status="reviewed")}
    fs = [f("F1", "skin", "NXG", "Ref"), f("F2", "skin", "NXG", "Sarc"),  # skin: direct, not shared
          f("F3", "blood", "Sarc", "Healthy")]                            # blood: sarcoid shares the rise
    h = Hypothesis(id="H1", title="t", disease="NXG", specific_to_disease=True,
                   steps=[Step(id="H1.S1", source_cell="Macrophage", mediator="SPP1", genes=["SPP1"],
                               finding_ids=["F1"])])
    objs = verifier_objections(h, verify(h, fs), fs, ds)
    kinds = [(o.kind, o.text) for o in objs if o.kind in ("not_specific", "missing_evidence")]
    assert kinds == [("not_specific", "[blood] The same change is present in Sarc vs Healthy.")]
    # the old way (skin's groups for every finding): the blood sarcoid finding is missed entirely
    old = verifier_objections(h, verify(h, fs), fs, ds["skin"])
    assert not any(o.kind == "not_specific" for o in old)


def test_tissue_names_must_be_lowercase_and_given_options():
    import pytest

    from mechanist.runner import RunConfig
    base = {"study": "pX", "adapter": "skinpipe", "disease": "PG"}
    with pytest.raises(ValueError, match="lowercase"):
        RunConfig(**base, tissues={"Skin": {"adapter_options": {"reference": "Control"}}})
    with pytest.raises(ValueError):  # an empty `skin:` in YAML is None, not a tissue
        RunConfig(**base, tissues={"skin": None})


def test_tissue_context_keeps_a_question_that_says_study():
    from mechanist.agents import tissues_context
    from mechanist.records import Dataset
    q = "Study the foam cells: why are they angrier?"
    ds = Dataset(study="pX", adapter="x", groups={"PG": ["a"], "Control": ["c"]}, reference_group="Control",
                 files=[], review_status="reviewed", question=q)
    text = tissues_context({"skin": (ds, [], {}), "blood": (ds, [], {})})
    assert q in text and text.count(q) == 1
