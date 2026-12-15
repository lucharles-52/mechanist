import pandas as pd

from mechanist.records import ToolCall
from mechanist.tools import Toolbox


def _run(tb, tool, **args):
    return tb.run(ToolCall(tool=tool, args=args), "R0001")


def test_lineage_share_reports_per_sample_agreement(study, findings, cells):
    r = _run(Toolbox(study, findings, cells), "lineage_share", lineage="B cell")
    assert r.ok and "P1 54.5%" in r.summary and "all PG > all Control" in r.summary
    assert set(r.data["pct"]) == {"P1", "P2", "S1", "S2", "S3", "C1", "C2", "C3", "C4"}


def test_state_composition_and_markers(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    r = _run(tb, "state_composition", lineage="B cell")
    assert "Activated HLA-II+ B cell: PG: P1 100.0%" in r.summary
    m = _run(tb, "state_markers", state="Activated HLA-II+ B cell", n=3)
    assert m.ok and m.data["genes"][0] == "HLA-DRA"


def test_coexpression_detects_shared_program(study, findings, cells):
    r = _run(Toolbox(study, findings, cells), "coexpression", lineage="Fibroblast", genes_a=["CXCL13"],
             genes_b=["CXCL1"])
    assert r.ok and abs(r.data["P1"]["ratio"] - 2.0) < 1e-9
    assert "C1" in r.data and r.data["C1"]["pct_both"] == 0


def test_gene_profile_includes_pipeline_de(study, findings, cells):
    r = _run(Toolbox(study, findings, cells), "gene_profile", gene="CXCL13")
    assert "Fibroblast: PG: P1 40.0%" in r.summary and "Pipeline DE" in r.summary


def test_covary_and_table_tools(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    c = _run(tb, "covary", a="CXCL13@Fibroblast", b="lineage:B cell")
    assert c.ok and c.data["rho_all"] > 0.5
    pc = _run(tb, "covary", a="CXCL13@Fibroblast", b="lineage:B cell", control="lineage:Fibroblast")
    assert pc.ok and "holding lineage:Fibroblast constant" in pc.summary and pc.data["control"] == ["lineage:Fibroblast"]
    assert pc.data["partial_all"] is None or -1 <= pc.data["partial_all"][1] <= 1
    s = _run(tb, "incoming_signals", lineage="Fibroblast")
    assert s.ok and "IL1B->IL1R1" in s.summary
    f = _run(tb, "find_findings", query="CXCL13")
    assert f.ok and f.data["ids"]


def test_tool_errors_are_results_not_exceptions(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    assert not _run(tb, "gene_profile", gene="NOTAGENE").ok
    assert not _run(tb, "state_composition", lineage="Astrocyte").ok
    assert not _run(tb, "no_such_tool").ok
    assert not _run(tb, "gene_profile", wrong_arg=1).ok


def test_catalog_hides_cell_tools_without_cells(study, findings):
    study.cells = None
    text = Toolbox(study, findings).catalog_text()
    assert "incoming_signals" in text and "coexpression" not in text


def test_ligand_targets_checks_receptors_missing_from_liana(study, findings, cells):
    r = _run(Toolbox(study, findings, cells), "ligand_targets", ligand="CXCL1", receptors=["CXCR2"])
    assert r.ok and "no pairs scored" in r.summary and "Not paired with CXCL1" in r.summary
    assert "NOT exhaustive" in r.summary and "WHO EXPRESSES THE LIGAND" in r.summary


def test_incoming_signals_hides_matrix_ligands(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    study.tables["communication"].df.loc[0, "ligand"] = "COL1A1"
    study.tables["communication"].df.loc[0, "target"] = "Fibroblast"
    assert "COL1A1" not in _run(tb, "incoming_signals", lineage="Fibroblast").summary
    assert "COL1A1" in _run(tb, "incoming_signals", lineage="Fibroblast", include_matrix=True).summary


def test_gene_tools_accept_gene_lists(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    r = _run(tb, "gene_profile", gene=["CXCL13", "NOTAGENE", "CXCL1"], lineage="Fibroblast")
    assert r.ok and set(r.data) == {"CXCL13", "CXCL1"} and "NOTAGENE" in r.summary
    assert _run(tb, "gene_by_state", gene=["CXCL13", "CXCL1"], lineage="Fibroblast").ok
    assert not _run(tb, "gene_profile", gene=["NOTAGENE"]).ok


def test_any_tool_exception_becomes_a_failed_result(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    r = _run(tb, "ligand_targets", ligand=["CXCL13", "IL1B"])
    assert r.ok and "CXCL13" in r.summary and "IL1B" in r.summary
    tb.tools["gene_profile"].fn = lambda **kw: 1 / 0
    r = _run(tb, "gene_profile", gene="CXCL13")
    assert not r.ok and "ZeroDivisionError" in r.summary


def _mini_kb(tmp_path):
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "lr_consensus.csv").write_text("ligand,receptor\nCXCL13,CXCR5\nLTA_LTB,LTBR\nTNFSF14,LTBR\nTNF,TRAF2\n")
    (kb / "collectri.csv").write_text("source,target,weight\nRELB,CXCL13,1\nNFKB2,CXCL13,1\n")
    (kb / "progeny.csv").write_text("source,target,weight\nNFkB,CXCL13,2.5\n")
    (kb / "membrane_receptors.csv").write_text("gene,n_resources\nLTBR,20\nCXCR5,20\n")
    (kb / "omnipath_signaling.csv").write_text(
        "source,target,stimulation,inhibition,n_refs\nLTBR,MAP3K14,True,False,5\nMAP3K14,NFKB2,True,False,9\n"
        "TRAF2,MAP3K14,True,False,30\nNFKB2,RELB,True,False,3\n")
    return kb


def test_receptor_paths_and_consensus_receptors(study, findings, cells, tmp_path):
    from mechanist.knowledge import KnowledgeBase
    tb = Toolbox(study, findings, cells, kb=KnowledgeBase(_mini_kb(tmp_path)))
    r = _run(tb, "receptor_paths", tf="RELB")
    assert r.ok and r.data["routes"][0]["path"] == ["LTBR", "MAP3K14", "NFKB2", "RELB"]
    assert r.data["routes"][0]["ligands"] == ["LTA_LTB", "TNFSF14"]
    assert all(x["receptor"] != "TRAF2" for x in r.data["routes"])  # adaptors are not receptors
    t = _run(tb, "ligand_targets", ligand="CXCL13")
    assert t.ok and "Known receptors of CXCL13 (curated consensus resource): CXCR5" in t.summary
    assert "NOT exhaustive" not in t.summary


def test_truncation_is_explicit_and_names_hidden_genes():
    from mechanist.agents import clip
    text = "\n".join(["% of cells expressing DLL1:", "x" * 50, "% of cells expressing LTB:", "B cell: PG: P1 67.6%"])
    out = clip(text, 70)
    assert "TRUNCATED" in out and "LTB" in out.split("TRUNCATED")[1] and "67.6" not in out
    assert clip(text, 10_000) == text
    # ranked list items cut off are named, as LIGHT should have been on p033 (fifth of 34 senders, past the cut)
    screen = "\n".join(["A. Signals from OTHER cell types (5):"] + [f"- {g} from Macrophage → LTBR: PG 5.6% | Sweet max 3.3%"
                                                                    for g in ("LTB", "OSM", "TGFB1", "TGM2", "TNFSF14")])
    out = clip(screen, 120)
    assert "TNFSF14 from Macrophage" in out.split("TRUNCATED")[1]


def test_multi_gene_profile_is_compact(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    r = _run(tb, "gene_profile", gene=["CXCL13", "COL1A1"])
    assert r.ok and "COL1A1" in r.summary and "CXCL13" in r.summary
    single = _run(tb, "gene_profile", gene="COL1A1")
    assert "top 3 lineages" not in single.summary  # single-gene calls keep every lineage


def test_gene_lists_are_capped(study, findings, cells):
    r = _run(Toolbox(study, findings, cells), "gene_profile", gene=["CXCL13"] * 7)
    assert not r.ok and "at most 6" in r.summary and "upstream_screen" in r.summary


def test_upstream_screen_keeps_what_the_data_supports(study, findings, tmp_path):
    """CXCL13 <- NFKB2 <- LTBR on fibroblasts; LTB from B cells separates PG; TNFSF14 does not; EGFR is absent."""
    import numpy as np
    from conftest import GROUPS
    from scipy import sparse

    from mechanist.knowledge import KnowledgeBase
    from mechanist.tools import CellData
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "lr_consensus.csv").write_text("ligand,receptor\nLTB,LTBR\nTNFSF14,LTBR\nEGF,EGFR\nCOL1A1,LTBR\n")
    (kb / "collectri.csv").write_text("source,target,weight\nNFKB2,CXCL13,1\nMISSINGTF,CXCL13,1\n")
    (kb / "progeny.csv").write_text("source,target,weight\n")
    (kb / "membrane_receptors.csv").write_text("gene,n_resources\nLTBR,20\nEGFR,20\n")
    (kb / "omnipath_signaling.csv").write_text(
        "source,target,stimulation,inhibition,n_refs\nLTBR,MAP3K14,True,False,5\nMAP3K14,NFKB2,True,False,9\n"
        "EGFR,MAP3K14,True,False,3\n")
    genes = ["CXCL13", "NFKB2", "LTBR", "EGFR", "LTB", "TNFSF14", "COL1A1"]
    obs, rows = [], []
    for g, ss in GROUPS.items():
        for s in ss:
            pg = g == "PG"
            for i in range(40):
                obs.append({"sample": s, "group": g, "lineage": "Fibroblast", "state": "fib"})
                rows.append([int(pg and i < 20), 1, int(i < (24 if pg else 8)), 0, 0, int(i < 4), int(pg or i < 2)])
            for i in range(40):
                obs.append({"sample": s, "group": g, "lineage": "B cell", "state": "b"})
                rows.append([0, 0, 0, 0, int(i < (28 if pg else 2)), int(i < 4), 0])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    tb = Toolbox(study, findings, cells, kb=KnowledgeBase(kb))
    r = _run(tb, "upstream_screen", gene="CXCL13", cell="Fibroblast")
    assert r.ok, r.summary
    d = r.data
    assert d["tfs_expressed"] == ["NFKB2"] and d["receptors_on_cell"] == ["LTBR"] and "EGFR" in d["receptors_off_cell"]
    kinds = {c["ligand"]: (c["sender"], c["kind"]) for c in d["candidates"]}
    assert kinds["LTB"] == ("B cell", "paracrine") and kinds["COL1A1"][1] == "matrix"
    assert "TNFSF14" in d["ligands_without_difference"]
    assert r.summary.index("LTB from B cell") < r.summary.index("COL1A1")
    # the candidates come before the long route lists, so a thread that sees only the first part still sees them
    assert r.summary.index("Candidate senders, ranked") < r.summary.index("LTB from B cell") < r.summary.index("Routes.")
    assert "LTB@B cell" in r.summary.split("\n")[1]
    no = _run(tb, "upstream_screen", gene="NFKB2", cell="Fibroblast")  # same in every group: nothing to explain
    assert no.ok and no.data["premise"] is False and "PREMISE FAILS" in no.summary
    p = _run(tb, "receptor_paths", tf="NFKB2", cell="Fibroblast")
    assert p.ok and "Not expressed on Fibroblast (ruled out): EGFR" in p.summary


def _contam_cells(b_cells_express_g: bool):
    import numpy as np
    from conftest import GROUPS
    from scipy import sparse

    from mechanist.tools import CellData
    genes = ["G", "COL1A1", "DCN", "MS4A1", "CD79A", "BANK1"]
    obs, rows = [], []
    for g, ss in GROUPS.items():
        for s in ss:
            for i in range(60):  # fibroblasts 0-14: G+ and carrying B-cell RNA; 15-19: G+ and clean
                obs.append({"sample": s, "group": g, "lineage": "Fibroblast", "state": "fib",
                            "doublet_score": 0.3 if i < 15 else 0.05})
                b = 1 if i < 15 else 0
                rows.append([int(i < 20), 1, 1, b, b, 0])
            for i in range(40):
                obs.append({"sample": s, "group": g, "lineage": "B cell", "state": "b", "doublet_score": 0.05})
                rows.append([int(b_cells_express_g), 0, 0, 1, 1, 1])
    return CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)


def test_contamination_explains_a_signal_only_if_the_foreign_cells_make_the_gene(study, findings):
    r = _run(Toolbox(study, findings, _contam_cells(True)), "contamination_check", gene="G", lineage="Fibroblast")
    assert r.ok, r.summary
    assert "CAN EXPLAIN PART OF THE SIGNAL in 2 of 2" in r.summary
    assert "33% of all Fibroblast cells and 11% of those without" in r.summary
    # same foreign markers, but B cells do not express G: the markers cannot explain the G signal
    r = _run(Toolbox(study, findings, _contam_cells(False)), "contamination_check", gene="G", lineage="Fibroblast")
    assert "CANNOT EXPLAIN" in r.summary and not r.data["case_flags"]


def test_coexpression_says_when_a_ratio_is_chance(study, findings, cells):
    r = _run(Toolbox(study, findings, cells), "coexpression", lineage="Fibroblast", genes_a=["COL1A1"],
             genes_b=["CXCL13"])
    assert r.ok and "about chance" in r.summary and "does NOT support a link" in r.summary
    both = _run(Toolbox(study, findings, cells), "coexpression", lineage="Fibroblast", genes_a=["CXCL13"],
                genes_b=["CXCL1"])
    assert "ENRICHED" in both.summary and "above chance in every sample" in both.summary


def test_list_arguments_are_accepted(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    r = _run(tb, "lineage_share", lineage=["B cell", "Fibroblast"])
    assert r.ok and "B cell as %" in r.summary and "Fibroblast as %" in r.summary
    c = _run(tb, "covary", a="CXCL13@Fibroblast", b=["CXCL1@Fibroblast", "MS4A1@B cell"])
    assert c.ok and c.summary.count("Spearman") == 2


def test_subset_contrast_scores_targets_in_expressing_vs_other_cells_of_the_same_sample(study, findings, tmp_path):
    """G+ cells carry the targets of TF 'T' (not of 'U'); the score is higher in G+ cells within every sample."""
    import numpy as np
    from conftest import GROUPS
    from scipy import sparse

    from mechanist.knowledge import KnowledgeBase
    from mechanist.tools import CellData
    kb = tmp_path / "kb"
    kb.mkdir()
    targets = [f"T{i}" for i in range(12)]
    others = [f"U{i}" for i in range(12)]
    (kb / "collectri.csv").write_text("source,target,weight\n" + "".join(f"TF1,{t},1\n" for t in targets)
                                      + "".join(f"TF2,{u},1\n" for u in others))
    (kb / "progeny.csv").write_text("source,target,weight\n")
    (kb / "lr_consensus.csv").write_text("ligand,receptor\n")
    genes = ["G", *targets, *others]
    obs, rows = [], []
    for g, ss in GROUPS.items():
        for s in ss:
            for i in range(60):
                pos = i < 30
                obs.append({"sample": s, "group": g, "lineage": "Fibroblast", "state": "fib" if i % 2 else "fib2"})
                rows.append([5 if pos else 0, *[(8 if pos else 2)] * 12, *[4] * 12])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    tb = Toolbox(study, findings, cells, kb=KnowledgeBase(kb))
    r = _run(tb, "subset_contrast", lineage="Fibroblast", gene="G", sets=["TF1", "TF2"])
    assert r.ok, r.summary
    sc = {s: d["scores"] for s, d in r.data["samples"].items()}
    assert all(v["TF TF1 targets"] > 0 for v in sc.values()) and all(v["TF TF1 targets"] > v["TF TF2 targets"]
                                                                       for v in sc.values())
    st = _run(tb, "subset_contrast", lineage="Fibroblast", gene="G", state="fib", sets="TF1")
    assert st.ok and "state 'fib'" in st.summary



def test_compute_runs_a_snippet_isolated_and_registers_its_result(study, findings, cells):
    import shutil

    import pytest
    if not shutil.which("bwrap"):
        pytest.skip("bubblewrap not installed")
    from mechanist.records import ToolCall
    tb = Toolbox(study, findings, cells)
    code = "m = mask(lineage='B cell')\nresult = round(float(m.mean()) * 100, 1)\nprint('B share', result)"
    ok = tb.run(ToolCall(tool="compute", args={"code": code, "purpose": "B share"}), "R0100")
    assert ok.ok and "B share" in ok.summary and ok.data["code"] == code and isinstance(ok.data["result"], float)
    net = tb.run(ToolCall(tool="compute", args={"code": "import socket\nsocket.create_connection(('8.8.8.8', 53), 3)"}),
                 "R0101")
    assert not net.ok  # no network inside the sandbox
    assert not tb.run(ToolCall(tool="compute", args={"code": "x = 1\n" * 2000}), "R0102").ok  # too long


def test_overlapping_groups_get_a_rank_test_when_large_enough():
    import pandas as pd

    from mechanist.tools import _agreement
    samples = pd.DataFrame({"sample": [f"c{i}" for i in range(6)] + [f"r{i}" for i in range(6)] + ["s0", "s1"],
                            "group": ["Case"] * 6 + ["Ref"] * 6 + ["Small"] * 2})
    vals = {**{f"c{i}": v for i, v in enumerate([58, 60, 66, 40, 70, 55])},
            **{f"r{i}": v for i, v in enumerate([36, 20, 45, 61, 30, 25])}, "s0": 50.0, "s1": 52.0}
    text = _agreement(vals, samples, ["Case", "Ref", "Small"])
    assert text.startswith("Case overlaps Ref (rank test: median 59 vs 33, p=")
    assert text.endswith("Case overlaps Small")  # two samples: the overlap is reported, but no rank test


def test_compute_can_import_the_analysis_stack_and_sees_sample_metadata(study, findings, cells):
    import shutil

    import pytest
    if not shutil.which("bwrap"):
        pytest.skip("bubblewrap not installed")
    from mechanist.records import ToolCall
    tb = Toolbox(study, findings, cells)
    code = ("import scanpy, sklearn, statsmodels.api, pingouin, decoupler, gseapy, pydeseq2, liana, networkx, umap\n"
            "result = sorted(samples.index.tolist())[:2]\nprint('stack ok', len(samples))")
    r = tb.run(ToolCall(tool="compute", args={"code": code, "purpose": "imports"}), "R0110")
    assert r.ok and "stack ok" in r.summary, r.summary


def test_sample_metadata_and_stratified_profiles(study, findings, cells):
    import numpy as np

    from mechanist.records import ToolCall
    from mechanist.tools import CellData
    obs = cells.obs.copy()
    plat = {s: ("nuc" if i % 2 else "cell") for i, s in enumerate(sorted(obs["sample"].unique()))}
    obs["platform"] = obs["sample"].map(plat)
    obs["per_cell_noise"] = np.arange(len(obs)).astype(str)  # not constant within a sample: left out
    c2 = CellData.from_frame(obs, cells.X, list(cells.gene_names))
    assert "platform" in c2.sample_meta.columns and "per_cell_noise" not in c2.sample_meta.columns
    tb = Toolbox(study, findings, c2)
    m = tb.run(ToolCall(tool="sample_metadata", args={}), "R0120")
    assert m.ok and "platform" in m.summary
    g = tb.run(ToolCall(tool="gene_profile", args={"gene": "CXCL13", "lineage": "Fibroblast", "stratify": "platform"}),
               "R0121")
    assert g.ok and "within platform=cell" in g.summary and "within platform=nuc" in g.summary
    bad = tb.run(ToolCall(tool="gene_profile", args={"gene": "CXCL13", "stratify": "chemistry"}), "R0122")
    assert not bad.ok and "columns: platform" in bad.summary


def test_tools_run_instead_of_refusing(study, findings, cells, tmp_path):
    from mechanist.knowledge import Literature
    from mechanist.records import ToolCall
    tb = Toolbox(study, findings, cells)
    run = lambda tool, **a: tb.run(ToolCall(tool=tool, args=a), "R0200")
    # another tool name, another argument name
    assert run("state_share", lineage="Fibroblast").ok
    assert run("gene_profile", gene1="CXCL13", cell_type="Fibroblast").ok
    # a list where one feature was expected
    cv = run("covary", a=["CXCL13@Fibroblast", "lineage:Fibroblast"], b="lineage:B cell")
    assert cv.ok and set(cv.data) == {"CXCL13@Fibroblast", "lineage:Fibroblast"}
    # a gene-defined group of cells, not a named state
    sm = run("state_markers", state="CXCL13+@Fibroblast")
    assert sm.ok and sm.summary.startswith("CXCL13+ (Fibroblast) vs other Fibroblast cells")
    # punctuation in a literature query is cleaned, a study identifier still refused
    lit = Literature(tmp_path, {"pg4l"}, fetch=lambda url: {"hitCount": 0, "resultList": {"result": []}})
    assert lit.check_query("CXCL13 (fibroblast), 'TLS': review?") == "CXCL13 fibroblast TLS review"
    assert len(lit.check_query(" ".join(f"w{i}" for i in range(30))).split()) == 16
    import pytest

    from mechanist.knowledge import KnowledgeError
    with pytest.raises(KnowledgeError):
        lit.check_query("CXCL13 in PG4L")


def test_per_cell_annotations_label_and_compare_cells(study, findings, cells):
    import numpy as np
    import pandas as pd

    from mechanist.records import ToolCall
    from mechanist.tools import CellData
    c2 = CellData.from_frame(cells.obs.copy(), cells.X, list(cells.gene_names))
    ids = c2.obs.index.astype(str)
    fib = (c2.obs["lineage"] == "Fibroblast").to_numpy()
    call = np.where(fib & (np.arange(len(ids)) % 2 == 0), "tumour", np.where(fib, "non-tumour", "non-tumour"))
    added = c2.annotate(pd.DataFrame({"cell": ids, "cnv_call": call, "cnv_p": np.where(call == "tumour", 0.99, 0.01)}),
                        "cnv_numbat.tsv")
    assert added == ["cnv_call", "cnv_p"] and c2.annotations["cnv_call"]["cells"] == len(ids)
    tb = Toolbox(study, findings, c2)
    run = lambda tool, **a: tb.run(ToolCall(tool=tool, args=a), "R0300")
    lst = run("cell_annotations")
    assert lst.ok and "cnv_call" in lst.summary and "tumour" in lst.summary
    g = run("annotation_contrast", column="cnv_call", a="tumour", b="non-tumour", lineage="Fibroblast", gene="CXCL13",
            min_cells=5)
    assert g.ok and "CXCL13" in g.summary and "vs" in g.summary, g.summary
    gw = run("annotation_contrast", column="cnv_call", a="tumour", lineage="Fibroblast", min_cells=5)
    assert gw.ok and "Higher in tumour in every sample" in gw.summary, gw.summary
    sm = run("state_markers", state="cnv_call=tumour@Fibroblast")
    assert sm.ok and sm.summary.startswith("cnv_call=tumour (Fibroblast)")
    assert not run("annotation_contrast", column="nope", a="x").ok
    import pytest
    with pytest.raises(ValueError):  # a table whose ids match no cell is refused, not silently empty
        c2.annotate(pd.DataFrame({"cell": ["zz1", "zz2"], "x": [1, 2]}), "bad.tsv")


def test_robustness_drops_the_top_donors_and_leaves_each_one_out(study, findings, cells):
    import dataclasses

    import numpy as np
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    assert not _run(Toolbox(study, findings, cells), "robustness", feature="CXCL13@Fibroblast").ok  # 2 PG samples: too few
    # 6 PG samples: two with a large CXCL13+CXCL1 share, four with a modest one; Sweet and Control near zero
    share = {"P1": 40, "P2": 30, "P3": 8, "P4": 6, "P5": 6, "P6": 4, "S1": 0, "S2": 1, "S3": 0, "S4": 1,
             "C1": 0, "C2": 0, "C3": 0, "C4": 0}
    obs, rows = [], []
    for smp, k in share.items():
        g = {"P": "PG", "S": "Sweet", "C": "Control"}[smp[0]]
        for i in range(50):
            obs.append({"sample": smp, "group": g, "lineage": "Fibroblast", "state": "fibroblast"})
            rows.append([1 if i < k else 0, 1 if i < k // 2 else 0, 0, 0, 1])
    cd = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, float)),
                             ["CXCL13", "CXCL1", "MS4A1", "HLA-DRA", "COL1A1"])
    ds = study.dataset.model_copy(update={"groups": {"PG": ["P1", "P2", "P3", "P4", "P5", "P6"],
                                                     "Sweet": ["S1", "S2", "S3", "S4"], "Control": ["C1", "C2", "C3", "C4"]}})
    tb = Toolbox(dataclasses.replace(study, dataset=ds), findings, cd)
    r = _run(tb, "robustness", feature="CXCL13&CXCL1@Fibroblast")
    assert r.ok, r.summary
    assert "Without P1, P2:" in r.summary and r.data["dropped"] == ["P1", "P2"]
    assert r.data["above_max"]["Sweet"] == 6 and r.data["loo"]["Sweet"]["max"] < 0.05
    assert "highest first: P1 40.00, P2 30.00" in r.summary
    named = _run(tb, "robustness", feature="CXCL13@Fibroblast", drop=["P3"])
    assert named.ok and named.data["dropped"] == ["P3"]


def test_inducer_threads_see_every_signal_the_disease_raises():
    """On p033 neutrophil LIGHT was found in one thread and never seen by the threads asking what induces CXCL13."""
    from types import SimpleNamespace

    from mechanist import investigate as inv
    from mechanist.records import Question

    def f(gene, cell, pattern, role="role: ligand", direction="up"):  # the fields raised_signals reads
        return SimpleNamespace(case="PG", cell_type=cell, feature=gene, direction=direction,
                               labels=[f"pattern: {pattern}", role])
    fs = [f("TNFSF14", "Neutrophil", "PG also beyond Control"), f("TNFSF14", "Macrophage", "PG-specific (also beyond Sweet)"),
          f("IL1B", "Macrophage", "PG vs Control only (Sweet overlap one or both)"),
          f("COL1A1", "Fibroblast", "PG-specific (also beyond Sweet)"), f("OSM", "Neutrophil", "PG also beyond Control",
                                                                          direction="down")]
    tb = SimpleNamespace(findings=fs)
    tb.raised_ligands = lambda d: Toolbox.raised_ligands(tb, d)
    assert tb.raised_ligands("PG") == {"TNFSF14": ["Neutrophil", "Macrophage"]}
    txt = Toolbox.raised_signals(tb, "PG")
    assert "TNFSF14 (Neutrophil, Macrophage)" in txt
    assert "IL1B" not in txt and "COL1A1" not in txt and "OSM" not in txt  # not beyond every comparator; matrix; down
    assert inv.asks_upstream(Question(id="Q1", text="What induces fibroblast CXCL13?", kind="relation"))
    assert inv.asks_upstream(Question(id="Q2", text="anything", kind="upstream"))
    assert not inv.asks_upstream(Question(id="Q3", text="Which fibroblast states are present?", kind="function"))


def test_a_tool_given_no_value_does_what_its_description_says(study, findings):
    """E13 (a). The description is all a model is told about a tool, so a default it states is the default of the
    function behind it. literature_search stated n=8 and returned 5 papers, from the first commit to 30 Nov 2026."""
    import ast
    import inspect
    import re
    import types
    stub = types.SimpleNamespace(has_signalling=True)  # every tool offered; the lookups are never called
    tb = Toolbox(study, findings, kb=stub, literature=stub, trials=stub, opentargets=stub)
    assert set(tb.tools) == {t.name for t in tb._catalog()} and len(tb.tools) == 29  # none left out by a switch
    wrong = []
    for name, tool in tb.tools.items():
        real = inspect.signature(tool.fn).parameters
        for part in filter(None, (p.strip() for p in tool.args.split(","))):
            arg = re.match(r"\w+", part).group(0)
            if arg not in real:
                wrong.append(f"{name}: no argument {arg}")
            elif "=" in part and ast.literal_eval(part.split("=", 1)[1].strip()) != real[arg].default:
                wrong.append(f"{name}: states {part}, the function has {real[arg].default!r}")
    assert wrong == []


def test_a_literature_search_given_no_number_shows_eight_papers(study, findings, tmp_path):
    """E13 (a). With no number, the number the description gives; a search that names its number gets that one."""
    from urllib.parse import parse_qs, urlparse

    from mechanist.knowledge import Literature
    asked = []

    def fetch(url):  # as Europe PMC answers: as many papers as the page asks for
        size = int(parse_qs(urlparse(url).query)["pageSize"][0])
        asked.append(size)
        return {"hitCount": 40, "resultList": {"result": [
            {"pmid": str(1000 + i), "pubYear": "2024", "title": f"Paper {i}",
             "abstractText": f"Alpha signalling was raised in stroma in cohort {i}. Blocking alpha lowered beta."}
            for i in range(size)]}}
    tb = Toolbox(study, findings, literature=Literature(tmp_path, set(), fetch=fetch))
    r = tb.run(ToolCall(tool="literature_search", args={"query": "alpha stroma"}), "R0001")
    assert r.ok and asked == [8] and [p["pmid"] for p in r.data["papers"]] == [str(1000 + i) for i in range(8)]
    assert "40 matching abstracts in all; 8 shown" in r.summary
    r = tb.run(ToolCall(tool="literature_search", args={"query": "alpha stroma", "n": 3}), "R0002")
    assert asked == [8, 3] and len(r.data["papers"]) == 3
    r = tb.run(ToolCall(tool="pubmed", args={"query": "alpha stroma"}), "R0003")  # another name for the same tool
    assert r.tool == "literature_search" and len(r.data["papers"]) == 8  # recorded as the search it is, so E13 (b)
    # one number: the function under the tool has no default of its own for a caller to fall back on
    import inspect
    assert inspect.signature(Literature.search).parameters["n"].default is inspect.Parameter.empty


def test_a_long_search_as_the_tool_writes_it_is_cut_between_its_papers(study, findings, tmp_path):
    """E13 (b). The cut for a search that is too long reads the tool's own text: each paper starts on a line "PMID
    <number>". Twelve abstracts with no full stop (one sentence each, about 2,400 characters) make a search of some
    29,000: a reader is shown the first four papers whole and the other eight by name."""
    from mechanist import agents
    from mechanist.knowledge import Literature

    def fetch(url):
        return {"hitCount": 40, "resultList": {"result": [
            {"pmid": str(1000 + i), "pubYear": "2024", "title": f"Paper {i}",
             "abstractText": "Alpha was raised in stroma and " * 78 + f"this is outcome-{i:02d}"} for i in range(12)]}}
    tb = Toolbox(study, findings, literature=Literature(tmp_path, set(), fetch=fetch))
    r = tb.run(ToolCall(tool="literature_search", args={"query": "alpha stroma", "n": 12}), "R0001")
    assert r.ok and len(r.data["papers"]) == 12 and 28000 < len(r.summary) < 31000
    assert all(f"outcome-{i:02d}" in r.summary for i in range(12))  # the tool itself returns every paper whole
    read = agents.shown(r.tool, r.summary, 3500)
    assert [f"outcome-{i:02d}" in read for i in range(12)] == [True] * 4 + [False] * 8
    note = read[read.index("[NOT SHOWN"):]
    assert "8 of the 12 papers this search returned" in note and "fewer genes" not in read
    assert all(f"PMID {1000 + i}" in note for i in range(4, 12)) and "PMID 1003" not in note
