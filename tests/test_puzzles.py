"""Phase 1 (docs/REDESIGN.md, PZ1-PZ5): the run's puzzles, from the data's differences read against the field's account."""

import json

from mechanist import puzzles


def _row(lineage, gene, ref, per_sample, direction="up", kind="expression"):
    return {"kind": kind, "case": "PG", "reference": ref, "cell_type": lineage, "feature": gene, "direction": direction,
            "separated": True, "per_sample": per_sample, "effect_label": "log2 ratio of mean CPM per sample"}


ROWS = [_row("Fibroblast", "CXCL13", "Sweet", {"PG4L": 101.6, "PGB": 92.2, "S1": 4.7, "S2": 0.0}),
        _row("Fibroblast", "CXCL13", "Control", {"PG4L": 101.6, "PGB": 92.2, "C1": 0.3, "C2": 1.0}),
        _row("Fibroblast", "CXCL5", "Sweet", {"PG4L": 50.0, "PGB": 40.0, "S1": 2.0, "S2": 3.0}),
        _row("Fibroblast", "CXCL5", "Control", {"PG4L": 50.0, "PGB": 40.0, "C1": 0.0, "C2": 0.1}),
        _row("Neutrophil", "S100A8", "Sweet", {"PG4L": 900.0, "PGB": 800.0, "S1": 300.0, "S2": 200.0}),
        _row("Neutrophil", "S100A8", "Control", {"PG4L": 900.0, "PGB": 800.0, "C1": 10.0, "C2": 20.0})]
STRIKING = [{"lineage": "Fibroblast", "gene": "CXCL13", "direction": "up", "gap": 6.3},
            {"lineage": "Fibroblast", "gene": "CXCL5", "direction": "up", "gap": 4.2},
            {"lineage": "Neutrophil", "gene": "S100A8", "direction": "up", "gap": 3.0}]
ITEMS = [("D01", "Defining features", "Neutrophils fill the lesion; S100A8/A9 is raised and driven by IL-1 and TNF."),
         ("D02", "Mediators and genes", "CXCL5 is raised in PG skin.")]
MISSING = [{"text": "IL-36 is not raised in PG keratinocytes here.", "question_ids": ["Q04"]}]


class FakeLLM:
    """Replies in order; the last one repeats."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def complete(self, tag, system, user):
        self.seen.append(user)
        return json.dumps(self.replies[min(len(self.seen), len(self.replies)) - 1])


GROUPS = {"PG": ["PG4L", "PGB"], "Sweet": ["S1", "S2"], "Control": ["C1", "C2"]}


def _diffs():
    return puzzles.differences(STRIKING, ROWS, "PG", GROUPS)


def test_a_difference_is_shown_with_disease_comparator_and_normal_per_sample():
    x = _diffs()[0]
    assert x["id"] == "X01" and (x["lineage"], x["gene"]) == ("Fibroblast", "CXCL13")
    for part in ("PG", "Sweet", "Control", "PG4L 101.6", "S1 4.7", "C1 0.3"):
        assert part in x["text"]


def test_samples_are_labelled_by_their_group_even_with_one_comparison_row():
    one = [_row("Neutrophil", "HSPA1A", "Sweet", {"PG4L": 607.0, "PGB": 441.6, "S1": 4515.6, "S2": 4315.8}, "down")]
    x = puzzles.differences([{"lineage": "Neutrophil", "gene": "HSPA1A", "direction": "down", "gap": 30.0}], one,
                            "PG", GROUPS)[0]
    assert "PG PG4L 607.0, PGB 441.6; Sweet S1 4515.6, S2 4315.8" in x["text"]
    assert "beyond every Sweet and Control sample" in x["text"]  # striking puts it beyond every other group


def test_a_difference_without_findings_rows_says_so_and_keeps_its_gap():
    x = puzzles.differences([{"lineage": "Neutrophil", "gene": "VIM", "direction": "down", "gap": 12.5}], [], "PG",
                            GROUPS)[0]
    assert "VIM down in PG" in x["text"] and "12.5" in x["text"] and "not in the findings scan" in x["text"]


REPLY = {"differences": [{"id": "X01", "known": None, "cause_known": None},
                         {"id": "X02", "known": "D02", "cause_known": None},
                         {"id": "X03", "known": "D01", "cause_known": "D01"}],
         "missing": [{"id": "M01", "kind": "limit", "why": "two PG samples, few keratinocytes"}],
         "puzzles": [{"why": "Why do PG fibroblasts, but not Sweet's, make CXCL13?", "from": ["X01"]},
                     {"why": "Why are PG neutrophils S100A8-high?", "from": ["X03"]},
                     {"why": "Why is fibroblast CXCL5 raised?", "from": ["X02", "X99"]},
                     {"why": "Why is something invented?", "from": ["X77"]}]}


def test_the_class_follows_checked_citations_and_an_invented_id_counts_as_none():
    reply = json.loads(json.dumps(REPLY))
    reply["differences"][0]["known"] = "D42"  # no such dossier item
    out = puzzles.frame(FakeLLM(reply), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "")
    cls = {x["id"]: x["class"] for x in out["differences"]}
    assert cls == {"X01": "surprise", "X02": "open", "X03": "affirmation"}
    assert out["differences"][0]["known"] is None


def test_affirmations_and_invented_sources_never_become_puzzles():
    out = puzzles.frame(FakeLLM(REPLY), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "")
    ps = out["puzzles"]
    assert [p["why"] for p in ps] == ["Why do PG fibroblasts, but not Sweet's, make CXCL13?",
                                      "Why is fibroblast CXCL5 raised?"]
    assert [p["id"] for p in ps] == ["P1", "P2"] and ps[1]["from"] == ["X02"]
    assert ps[0]["class"] == "surprise" and ps[1]["class"] == "open"
    assert out["missing"] == [{"id": "M01", "text": MISSING[0]["text"], "kind": "limit",
                               "why": "two PG samples, few keratinocytes"}]


def test_a_puzzle_is_one_observation_with_context_from_the_same_cells_only():
    reply = json.loads(json.dumps(REPLY))
    reply["puzzles"] = [{"why": "Why do PG fibroblasts make CXCL13?", "from": ["X01", "X02", "X03", "X99"]}]
    p = puzzles.frame(FakeLLM(reply), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "")["puzzles"][0]
    assert p["from"] == ["X01"] and p["context"] == ["X02"]  # X03 is in neutrophils, X99 does not exist


def test_a_question_that_does_not_name_its_observation_is_dropped():
    # run 1 on p033 asked "why do PG lesions build a B-cell follicle program?" from fibroblast CXCL13: the framing
    # already leaned to B cells
    reply = json.loads(json.dumps(REPLY))
    reply["puzzles"] = [{"why": "Why do PG lesions build a B-cell follicle program?", "from": ["X01"]},
                        {"why": "Why do PG fibroblasts make CXCL5?", "from": ["X02"]}]
    ps = puzzles.frame(FakeLLM(reply), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "")["puzzles"]
    assert [p["from"] for p in ps] == [["X02"]]


def test_the_submitters_question_comes_first_and_the_puzzles_serve_it():
    q = "What drives the ulcer's undermined border?"
    llm = FakeLLM(REPLY)
    out = puzzles.frame(llm, "t", _diffs(), ITEMS, MISSING, "PG phenotype", q)
    assert out["puzzles"][0] == {"id": "P1", "why": q, "from": [], "class": "question"}
    assert [p["id"] for p in out["puzzles"]] == ["P1", "P2", "P3"]
    assert q in llm.seen[0] and "D01" in llm.seen[0] and "M01" in llm.seen[0] and "X01" in llm.seen[0]


def test_no_more_than_five_puzzles_are_kept():
    reply = json.loads(json.dumps(REPLY))
    reply["puzzles"] = [{"why": f"Why CXCL13, reading {i}?", "from": ["X01"]} for i in range(8)]
    out = puzzles.frame(FakeLLM(reply), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "")
    assert len(out["puzzles"]) == 5


def _switch_toolbox():
    """Fibroblasts in three groups of three samples, 100 cells each. BROAD: 80% of disease cells against 40% elsewhere
    (the largest gap). SWITCH: 25% against none elsewhere (a smaller gap, the largest fold): on p033 fibroblast
    CXCL13 (29-43% in PG, 0-3% in Sweet and normal) ranked 16th by gap and was cut."""
    from types import SimpleNamespace

    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    groups = {"Dis": ["D1", "D2", "D3"], "Other": ["O1", "O2", "O3"], "Norm": ["N1", "N2", "N3"]}
    obs, rows = [], []
    for g, ss in groups.items():
        dis = g == "Dis"
        for s in ss:
            for i in range(100):
                obs.append({"sample": s, "group": g, "lineage": "Fibroblast", "state": "fib"})
                rows.append([int(i < (80 if dis else 40)), int(dis and i < 25), int(i < 20)])
            for i in range(50):
                obs.append({"sample": s, "group": g, "lineage": "B cell", "state": "b"})
                rows.append([0, 0, int(i < 10)])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)),
                                ["BROAD", "SWITCH", "FLAT"])
    ds = SimpleNamespace(study="pX", groups=groups, reference_group="Norm")
    return Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="Dis")


def test_a_gene_switched_on_only_in_the_disease_is_kept_beside_the_largest_gaps():
    tb = _switch_toolbox()
    assert [x["gene"] for x in tb.striking(per_lineage=1)] == ["BROAD"]  # the coverage check's ranking, unchanged
    got = [(x["gene"], x.get("by")) for x in tb.striking(per_lineage=1, by_fold=1)]
    assert got == [("BROAD", "gap"), ("SWITCH", "fold")]


PAPERS = {"CXCL13": [{"pmid": "111", "title": "CXCL13 in pyoderma gangrenosum lesions", "quotes": ["CXCL13 is raised."]}],
          "CXCL5": [{"pmid": "222", "title": "IL-1 induces CXCL5 in PG fibroblasts", "quotes": ["IL-1 drives CXCL5."]}],
          "S100A8": []}


def _search(seen):
    def search(query, n=5):
        seen.append(query)
        gene = query.split()[0]
        return "", {"query": query, "papers": PAPERS.get(gene, []), "hits": len(PAPERS.get(gene, []))}
    return search


FRAME = {"differences": [{"id": "X01"}, {"id": "X02"}, {"id": "X03"}], "missing": [],
         "disease_terms": ["pyoderma gangrenosum"],
         "puzzles": [{"why": "Why do PG fibroblasts make CXCL13?", "from": ["X01"]},
                     {"why": "Why do PG fibroblasts make CXCL5?", "from": ["X02"]},
                     {"why": "Why are PG neutrophils S100A8-high?", "from": ["X03"]}]}


def test_known_needs_a_paper_retrieved_for_that_observation():
    judge = {"candidates": [{"id": "X01", "known": "111", "cause_known": None},
                            {"id": "X02", "known": "999", "cause_known": None},  # not retrieved for X02
                            {"id": "X03", "known": None, "cause_known": None}]}
    queries = []
    out = puzzles.frame(FakeLLM(FRAME, judge), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "",
                        search=_search(queries))
    cls = {x["id"]: (x["class"], x["known"]) for x in out["differences"]}
    assert cls["X01"] == ("open", "PMID 111") and cls["X02"] == ("surprise", None)
    assert queries == ["CXCL13 pyoderma gangrenosum", "CXCL5 pyoderma gangrenosum", "S100A8 pyoderma gangrenosum"]
    assert out["disease_terms"] == ["pyoderma gangrenosum"]
    assert [p["from"] for p in out["puzzles"]] == [["X01"], ["X02"], ["X03"]]
    assert out["puzzles"][0]["papers"] == ["111"]


def test_a_candidate_the_literature_already_explains_is_dropped():
    judge = {"candidates": [{"id": "X01", "known": None, "cause_known": None},
                            {"id": "X02", "known": "222", "cause_known": "222"},
                            {"id": "X03", "known": None, "cause_known": None}]}
    out = puzzles.frame(FakeLLM(FRAME, judge), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "",
                        search=_search([]))
    assert {x["id"]: x["class"] for x in out["differences"]}["X02"] == "affirmation"
    assert [p["from"] for p in out["puzzles"]] == [["X01"], ["X03"]]


def test_the_configured_disease_terms_win_over_the_models():
    queries = []
    puzzles.frame(FakeLLM(FRAME, {"candidates": []}), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "",
                  search=_search(queries), disease_terms=["neutrophilic dermatosis"])
    assert queries[0] == "CXCL13 neutrophilic dermatosis"


def test_a_search_that_did_not_run_or_failed_says_so():
    # run 4 on p033 read the wrong Toolbox attribute: no search ran, and every candidate looked like "no papers"
    out = puzzles.frame(FakeLLM(FRAME), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "")
    assert out["literature"] == "not searched"

    def broken(query, n=5):
        raise OSError("network down")
    out = puzzles.frame(FakeLLM(FRAME, {"candidates": []}), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "",
                        search=broken)
    assert out["literature"] == "searched" and out["puzzles"][0]["search_error"] == "OSError: network down"


def _program_toolbox(members: int = 3):
    """Fibroblasts, 100 per sample in three groups of three. ANCH and M1..Mk are on in the same 30 cells of every
    disease sample and off elsewhere (a program). IND is raised in the disease but in other cells. SHARED is on in the
    anchor's cells but equally in the comparator's (not a difference). LOW is only in anchor cells, but in 5 of 30."""
    from types import SimpleNamespace

    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    groups = {"Dis": ["D1", "D2", "D3"], "Other": ["O1", "O2", "O3"], "Norm": ["N1", "N2", "N3"]}
    genes = ["ANCH"] + [f"M{k}" for k in range(1, members + 1)] + ["IND", "SHARED", "LOW", "FLAT"]
    obs, rows = [], []
    for g, ss in groups.items():
        dis = g == "Dis"
        for s in ss:
            for i in range(100):
                on = dis and i < 30
                obs.append({"sample": s, "group": g, "lineage": "Fibroblast", "state": "fib"})
                rows.append([int(on)] * (members + 1) + [int(dis and 60 <= i < 90), int(i < 30), int(dis and i < 5),
                                                         int(i % 5 == 0)])
            for i in range(50):
                obs.append({"sample": s, "group": g, "lineage": "B cell", "state": "b"})
                rows.append([0] * (members + 4) + [int(i < 10)])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    ds = SimpleNamespace(study="pX", groups=groups, reference_group="Norm")
    return Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="Dis")


def test_a_program_is_genes_raised_in_the_same_cells_as_the_anchor():
    p = _program_toolbox().program_around("Fibroblast", "ANCH")
    # IND: other cells; SHARED: not beyond the comparator; LOW: in only a sixth of the anchor's cells
    assert p["members"] == ["M1", "M2", "M3"] and p["partners"] == []
    assert set(p["enrichment"]["M1"]) == {"D1", "D2", "D3"} and min(p["enrichment"]["M1"].values()) >= 2.0


def test_fewer_than_three_members_is_no_program_but_the_partners_stay():
    # the observed/expected ratio is capped at 1 / (share of anchor cells): on p033 CXCL13 is in 42.5% of PG4L
    # fibroblasts, so no partner could reach 2x; enrichment (anchor-positive vs anchor-negative cells) has no cap
    p = _program_toolbox(members=2).program_around("Fibroblast", "ANCH")
    assert p["members"] == [] and p["partners"] == ["M1", "M2"]


def test_a_strong_program_becomes_the_puzzle_in_fixed_words():
    def programs(lineage, gene):
        return ({"members": ["FDCSP", "CCL19", "LTB"], "partners": []} if gene == "CXCL13" else
                {"members": [], "partners": ["CXCL1"]})
    reply = json.loads(json.dumps(REPLY))
    reply["puzzles"] = [{"why": "Why do PG fibroblasts make CXCL13, a B-cell follicle chemokine?", "from": ["X01"]},
                        {"why": "Why do PG fibroblasts make CXCL5?", "from": ["X02"]}]
    ps = puzzles.frame(FakeLLM(reply), "t", _diffs(), ITEMS, MISSING, "PG phenotype", "", programs=programs,
                       disease="PG", others=["Sweet", "Control"])["puzzles"]
    assert ps[0]["why"] == ("Why do PG Fibroblast cells switch on CXCL13 together with FDCSP, CCL19 and LTB in the "
                            "same cells, when Sweet and Control Fibroblast cells do not?")
    assert ps[0]["program"] == ["CXCL13", "FDCSP", "CCL19", "LTB"] and ps[0]["asked"].endswith("chemokine?")
    assert ps[1]["why"] == "Why do PG fibroblasts make CXCL5?" and "program" not in ps[1]
    assert ps[1]["partners"] == ["CXCL1"]  # below the bar: shown beside the puzzle, not made into it
