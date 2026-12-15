"""Phases 2-3 (docs/REDESIGN.md, EX1-EX7): explanations per puzzle, backward, checked by code, debated, judged."""

import json
from types import SimpleNamespace

from mechanist import explain


class TagLLM:
    """Replies by tag: the first rule whose text is in the tag answers; unknown tags get {}."""

    def __init__(self, *rules):
        self.rules, self.tags = list(rules), []

    def complete(self, tag, system, user):
        self.tags.append(tag)
        return json.dumps(next((r for k, r in self.rules if k in tag), {}))


def _toolbox():
    """Three groups of three samples. Fibroblasts (100 per sample): in the disease OBS is on in 30 cells, with REC,
    FP1 and FP2 on in the same cells; elsewhere OBS and the footprint are off and REC is on in 5. Neutrophils (50) make
    LIG only in the disease. Macrophages (50) make LIG2 equally everywhere. BG0-BG29 are on at random in 30% of all
    cells (the background a footprint is compared with). FM1 and FM2 mark every fibroblast."""
    from types import SimpleNamespace

    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    rng = np.random.default_rng(1)
    genes = ["OBS", "REC", "FP1", "FP2", "LIG", "LIG2"] + [f"BG{i}" for i in range(30)] + ["FM1", "FM2"]
    groups = {"Dis": ["D1", "D2", "D3"], "Other": ["O1", "O2", "O3"], "Norm": ["N1", "N2", "N3"]}
    obs, rows = [], []
    for g, ss in groups.items():
        dis = g == "Dis"
        for s in ss:
            for lin, n in (("Fibroblast", 100), ("Neutrophil", 50), ("Macrophage", 50)):
                for i in range(n):
                    obs.append({"sample": s, "group": g, "lineage": lin, "state": lin.lower()})
                    on = lin == "Fibroblast" and dis and i < 30
                    r = [int(on), int(on or (lin == "Fibroblast" and i >= 95)), int(on and i < 25), int(on and i < 25),
                         int(lin == "Neutrophil" and dis and i < 20), int(lin == "Macrophage" and i < 10)]
                    rows.append(r + list((rng.random(30) < 0.3).astype(int)) + [int(lin == "Fibroblast")] * 2)
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    ds = SimpleNamespace(study="pX", groups=groups, reference_group="Norm")
    return Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="Dis")


OBS = {"id": "X01", "gene": "OBS", "cell": "Fibroblast", "text": "Fibroblast OBS up in Dis"}


def _e(i, signal, sender, receptor=("REC",), footprint=("FP1", "FP2"), pmid="", bridge=(), explains=()):
    return {"id": f"E{i}", "title": f"{signal} from {sender}", "proposers": ["tissue"], "signal": [signal],
            "sender": sender, "sender_in_data": True, "receptor": list(receptor), "route": "", "starter": "early",
            "known": {"pmid": pmid, "bridge": list(bridge)}, "footprint": list(footprint), "early_pmid": "",
            "explains": list(explains), "predicts": "", "criteria": {}}


def test_a_gene_raised_or_lost_in_a_cell_type_is_explained_but_not_a_change_in_makeup():
    diffs = {"X01": {"id": "X01", "gene": "OBS", "lineage": "Fibroblast", "direction": "up", "by": "fold", "text": "t"},
             "X02": {"id": "X02", "gene": "HSP", "lineage": "Neutrophil", "direction": "down", "by": "gap", "text": "t"},
             "X03": {"id": "X03", "gene": "B cell", "lineage": "", "direction": "up", "by": "composition", "text": "t"}}
    assert explain.observation({"from": ["X01"]}, diffs)["gene"] == "OBS"
    assert explain.observation({"from": ["X02"]}, diffs)["direction"] == "down"
    assert explain.observation({"from": ["X03"]}, diffs) is None
    assert explain.observation({"from": []}, diffs) is None  # the submitter's question


def test_proposals_are_made_apart_merged_by_signal_and_sender_and_capped():
    one = {"explanations": [{"title": "a", "signal": ["LIG"], "sender": "neutrophils", "receptor": "REC"},
                            {"title": "b", "signal": "LIG2", "sender": "Macrophage", "receptor": ["REC"]},
                            {"title": "c", "signal": "OTHER", "sender": "Macrophage"}]}
    llm = TagLLM(("propose", one))
    es = explain.propose(llm, "t", "case", ["Fibroblast", "Macrophage", "Neutrophil"], workers=1)
    assert sorted(t.rsplit(":", 1)[1] for t in llm.tags) == sorted(explain.MEMBERS)  # one call each, none shared
    assert [(e["signal"], e["sender"]) for e in es] == [(["LIG"], "Neutrophil"), (["LIG2"], "Macrophage")]
    assert es[0]["proposers"] == list(explain.MEMBERS)  # same signal, same sender: one explanation, every proposer
    assert es[0]["sender_in_data"]


def test_the_sender_check_reads_beyond_every_other_group_and_names_other_senders():
    tb = _toolbox()
    groups, counts = tb._groups(), explain._counts(tb)
    good = explain.check_sender(tb, _e(1, "LIG", "Neutrophil"), groups, "Dis", counts)
    assert good["reading"] == "met" and "D1 40.0% of 50" in good["basis"]
    flat = explain.check_sender(tb, _e(2, "LIG2", "Macrophage"), groups, "Dis", counts)
    assert flat["reading"] == "not met"
    wrong = explain.check_sender(tb, _e(3, "LIG", "Macrophage"), groups, "Dis", counts)
    assert wrong["reading"] == "not met" and "also Neutrophil beyond" in wrong["basis"]
    missing = explain.check_sender(tb, _e(4, "NOPE", "Macrophage"), groups, "Dis", counts)
    assert missing["reading"] == "not checked" and "not in the single-cell object" in missing["basis"]


def test_the_receptor_is_read_on_the_responding_cells_against_the_others():
    tb = _toolbox()
    r = explain.check_receptor(tb, _e(1, "LIG", "Neutrophil"), OBS, tb._groups(), "Dis")
    assert r["reading"] == "met" and "100% of 30" in r["basis"]
    none = explain.check_receptor(tb, _e(1, "LIG", "Neutrophil", receptor=("LIG2",)), OBS, tb._groups(), "Dis")
    assert none["reading"] == "not met"


def test_the_footprint_must_beat_random_genes_in_the_same_cells():
    tb = _toolbox()
    fp = explain.check_footprint(tb, _e(1, "LIG", "Neutrophil"), OBS, tb._groups(), "Dis")
    assert fp["reading"] == "met" and set(fp["genes"]) == {"FP1", "FP2"}
    bg = explain.check_footprint(tb, _e(1, "LIG", "Neutrophil", footprint=("BG1", "BG2")), OBS, tb._groups(), "Dis")
    assert bg["reading"] == "not met"
    assert explain.check_footprint(tb, _e(1, "LIG", "Neutrophil", footprint=()), OBS, tb._groups(),
                                   "Dis")["reading"] == "not checked"


def test_standard_checks_fill_every_criterion_and_mark_early_as_judgment():
    tb = _toolbox()
    es = [_e(1, "LIG", "Neutrophil", explains=("P2", "P9"))]
    explain.standard_checks(tb, es, OBS, {"P2", "P3"})
    c = es[0]["criteria"]
    assert {k for k in explain.CRITERIA if k != "known"} <= set(c)
    assert c["early"]["reading"] == "judgment" and c["explains"]["basis"] == "also explains P2"  # P9 is not a puzzle
    assert c["link"]["reading"] in explain.READINGS


def _search(table):
    def search(q, n=5, **kw):
        key = q + (" <=" + str(kw["until"]) if kw.get("until") else "")
        return "", {"papers": [{"pmid": p, "title": f"{q} paper", "quotes": []} for p in table.get(key, [])]}
    return search


def test_a_pmid_counts_only_if_retrieved_for_that_step_and_a_bridge_needs_every_step():
    es = [_e(1, "LIG", "Neutrophil", pmid="111111"), _e(2, "LIG2", "Macrophage", pmid="999999"),
          _e(3, "LIG", "Macrophage", bridge=[{"from": "LIG", "to": "TF", "pmid": "333333"},
                                             {"from": "TF", "to": "OBS", "pmid": "444444"}])]
    search = _search({"LIG OBS": ["111111"], "LIG2 OBS": [], "LIG TF": ["333333"], "TF OBS": ["444444"]})
    reply = {"explanations": [{"id": "E1", "direct": "111111"}, {"id": "E2", "direct": "999999"},
                              {"id": "E3", "direct": None, "bridge": [{"step": 1, "pmid": "333333"},
                                                                       {"step": 2, "pmid": "444444"}]}]}
    explain.literature(TagLLM(("literature", reply)), "t", es, OBS, [], search)
    assert [e["criteria"]["known"]["reading"] for e in es] == ["met", "not met", "partly"]
    assert es[0]["known"]["verified"] == "111111" and es[1]["known"]["verified"] == ""


def test_the_rival_has_a_different_starter():
    a = _e(1, "LIG", "Neutrophil")
    same = _e(2, "LIG", "Neutrophil")
    other = _e(3, "LIG2", "Macrophage")
    a["criteria"] = {"sender": {"reading": "met"}, "known": {"reading": "met"}}
    same["criteria"] = {"sender": {"reading": "met"}}
    other["criteria"] = {"receptor": {"reading": "partly"}}
    lead, rival = explain.head_to_head([other, same, a])
    assert (lead["id"], rival["id"]) == ("E1", "E3")


def test_a_search_a_debate_member_asks_for_keeps_five_papers():
    """E13 (a). A member is shown the tools' names, not their descriptions, so the 8 a description promises is not
    promised to it: its search with no number keeps the 5 papers it has had; a number it gives is kept."""
    from types import SimpleNamespace
    ran = []
    tb = SimpleNamespace(run=lambda call, rid: ran.append((call.tool, call.args)) or SimpleNamespace(
        id=rid, tool=call.tool, ok=True, summary="2 matching abstracts in all; 2 shown", caveats=[]))
    lead, rival = _e(1, "LIG", "Neutrophil"), _e(2, "LIG2", "Macrophage")
    for e in (lead, rival):
        e["criteria"] = {k: {"reading": "not checked", "basis": "", "by": "code"} for k in explain.CRITERIA}
    ask = {"kind": "check", "text": "Is it published?", "check": {"tool": "literature_search", "why": "w"}}
    replies = [("debate:1:clinician", {**ask, "check": {**ask["check"], "args": {"query": "LIG neutrophil"}}}),
               ("debate:1:immunologist", {**ask, "check": {**ask["check"], "args": {"query": "LIG2", "n": 8}}})]
    explain.debate(TagLLM(*replies), "t", tb, [lead, rival], lead, rival, "case", rounds=1)
    assert ran == [("literature_search", {"query": "LIG neutrophil", "n": 5}),
                   ("literature_search", {"query": "LIG2", "n": 8})]


def test_the_debate_posts_only_changes_results_and_checks():
    tb = _toolbox()
    lead, rival = _e(1, "LIG", "Neutrophil"), _e(2, "LIG2", "Macrophage")
    lead["papers"], rival["papers"] = ["111111"], []
    for e in (lead, rival):
        e["criteria"] = {k: {"reading": "not checked", "basis": "", "by": "code"} for k in explain.CRITERIA}
    replies = [("debate:1:clinician", {"kind": "pass", "text": "I agree with the lead."}),
               ("debate:1:immunologist", {"kind": "check", "text": "Is LIG in neutrophils?",
                                          "check": {"tool": "covary", "args": {"a": "LIG@Neutrophil", "b": "OBS@Fibroblast"}, "why": "w"}}),
               ("debate:1:tissue", {"kind": "reading", "text": "C1 shows it", "explanation": "E1",
                                    "criterion": "sender", "reading": "met", "evidence": ["C1"]}),
               ("debate:1:outsider", {"kind": "reading", "text": "trust me", "explanation": "E2",
                                      "criterion": "known", "reading": "met", "evidence": ["PMID 555555"]}),
               ("debate:2:clinician", {"kind": "check", "text": "x", "check": {"tool": "compute", "args": {}}}),
               ("debate:2:immunologist", {"kind": "result", "text": "PMID 111111 shows it", "evidence": ["111111"]})]
    posted, dropped, cards = explain.debate(TagLLM(*replies), "t", tb, [lead, rival], lead, rival, "case", rounds=2)
    assert [(p["speaker"], p["kind"]) for p in posted] == [("immunologist", "check"), ("tissue", "reading"),
                                                           ("clinician", "check"), ("immunologist", "result")]
    assert cards[0]["ok"] and "LIG" in cards[0]["summary"]
    assert not cards[1]["ok"] and "not run" in cards[1]["summary"]  # agent-written code is not a standard check here
    assert lead["debate_readings"][0]["to"] == "met" and "debate_readings" not in rival  # PMID 555555 was not retrieved
    assert {d["speaker"] for d in dropped if d["round"] == 1} == {"clinician", "outsider"}


def test_the_judge_must_name_the_criterion_it_overrides():
    a, b = _e(1, "LIG", "Neutrophil"), _e(2, "LIG2", "Macrophage")
    a["criteria"] = {"sender": {"reading": "met"}, "receptor": {"reading": "met"}}
    b["criteria"] = {"sender": {"reading": "not met"}}
    silent = {"ranking": ["E2", "E1", "E7"], "lead": "E2", "rival": "E1", "why": "I like it"}
    v = explain.judge(TagLLM(("judge", silent)), "t", "case", [a, b], a, b, [], [])
    assert v["ranking"] == ["E2", "E1"] and v["unstated_overrides"] == ["E2 above E1"]
    said = dict(silent, overrides=[{"explanation": "E2", "criterion": "sender", "why": "dropout in macrophages"},
                                   {"explanation": "E2", "criterion": "vibes", "why": "x"}])
    v = explain.judge(TagLLM(("judge", said)), "t", "case", [a, b], a, b, [], [])
    assert v["unstated_overrides"] == [] and [o["criterion"] for o in v["overrides"]] == ["sender"]


def test_one_puzzle_end_to_end_on_synthetic_cells():
    tb = _toolbox()
    prop = {"explanations": [{"title": "neutrophil LIG", "signal": ["LIG"], "sender": "Neutrophil",
                              "receptor": ["REC"], "footprint": ["FP1", "FP2"], "known": {"pmid": "111111"}},
                             {"title": "macrophage LIG2", "signal": ["LIG2"], "sender": "Macrophage",
                              "receptor": ["REC"], "footprint": ["BG3"]}]}
    llm = TagLLM(("propose", prop), ("literature", {"explanations": [{"id": "E1", "direct": "111111"}]}),
                 ("judge", {"ranking": ["E1", "E2"], "lead": "E1", "rival": "E2", "why": "w"}))
    puzzle = {"id": "P1", "why": "Why do Dis fibroblasts make OBS?", "from": ["X01"]}
    out = explain.explain_puzzle(llm, "t", tb, puzzle, OBS, [puzzle], _search({"LIG OBS": ["111111"]}), "Dis", "",
                                 rounds=1, workers=1)
    assert out["case"]["screen_error"]  # no knowledge base in the synthetic toolbox: said, not hidden
    e1, e2 = out["explanations"]
    assert e1["score"] > e2["score"] and out["provisional"] == {"lead": "E1", "rival": "E2"}
    assert out["judgment"]["lead"] == "E1" and out["judgment"]["unstated_overrides"] == []
    assert all(d["why_dropped"] for d in out["dropped"])  # the debate replies were empty: nothing posted


def test_a_link_seen_only_across_the_group_contrast_is_partly():
    tb = _toolbox()
    r = explain.check_link(tb, _e(1, "LIG", "Neutrophil"), OBS)
    assert r["rho"] >= 0.5 and r["reading"] == "partly" and "only across the group contrast" in r["basis"]


def test_a_link_that_follows_how_many_sender_cells_there_are_is_partly():
    class Fake:
        cells = SimpleNamespace(gene_names=["LIG", "OBS"])

        def covary(self, a, b, control=None):
            if control:
                return "", {"partial_all": (9, 0.05, 0.9)}, []
            if a.startswith("lineage:"):
                return "", {"rho_all": 0.9}, []
            return "", {"rho_all": 0.85, "rho_within": {"Other": 0.6}, "null": {"frac": 0.03}}, []
    r = explain.check_link(Fake(), _e(1, "LIG", "Bcell"), OBS)
    assert r["reading"] == "partly" and "follows sender abundance" in r["basis"] and r["partial_rho"] == 0.05

    class Own(Fake):
        def covary(self, a, b, control=None):
            return ("", {"rho_all": 0.1}, []) if a.startswith("lineage:") else super().covary(a, b, control)
    assert explain.check_link(Own(), _e(1, "LIG", "Bcell"), OBS)["reading"] == "met"


def test_screen_candidates_nobody_proposed_are_checked_too():
    proposed = [_e(1, "LIG", "Neutrophil")]
    screen = {"candidates": [
        {"ligand": "LIG", "sender": "Neutrophil", "kind": "paracrine", "receptor_on_cell": True, "receptors": ["REC"]},
        {"ligand": "TNF", "sender": "Macrophage", "kind": "paracrine", "receptor_on_cell": True,
         "receptors": ["TNFRSF1A", "TNFRSF1B (low)"]},
        {"ligand": "COL1A1", "sender": "Fibroblast", "kind": "matrix", "receptor_on_cell": True, "receptors": ["X"]},
        {"ligand": "IL1B", "sender": "Macrophage", "kind": "paracrine", "receptor_on_cell": False, "receptors": []},
        {"ligand": "IL1A", "sender": "Macrophage", "kind": "paracrine", "receptor_on_cell": True,
         "receptors": ["IL1R1"]}]}
    got = explain.screen_candidates(screen, proposed, cap=5)
    assert [(e["id"], e["signal"], e["receptor"], e["proposers"]) for e in got] == [
        ("E2", ["TNF"], ["TNFRSF1A"], ["screen"]), ("E3", ["IL1A"], ["IL1R1"], ["screen"])]
    assert len(explain.screen_candidates(screen, proposed, cap=1)) == 1
    assert explain.screen_candidates(None, proposed) == []


def test_check_arguments_are_taken_in_the_forms_agents_send():
    assert explain._args("coexpression", {"genes_b": "NFKB2, RELB"})["genes_b"] == ["NFKB2", "RELB"]
    a = explain._args("covary", {"gene_a": "LIG", "lineage_a": "Neutrophil", "gene_b": "OBS", "lineage_b": "Fib"})
    assert a == {"a": "LIG@Neutrophil", "b": "OBS@Fib"}
    for b in ({"gene": "OBS", "lineage": "Fib"}, {"target": "OBS", "target_lineage": "Fib"},
              {"target_gene": "OBS", "target_lineage": "Fib"}):
        assert explain._args("covary", {"ligand": "LIG", "sender": "Neutrophil", **b}) == {"a": "LIG@Neutrophil",
                                                                                           "b": "OBS@Fib"}


def test_the_cells_own_ligands_take_few_screen_places():
    own = [{"ligand": f"W{i}", "sender": "Fibroblast", "kind": "autocrine", "receptor_on_cell": True,
            "receptors": ["R"]} for i in range(6)]
    other = [{"ligand": "TNF", "sender": "Macrophage", "kind": "paracrine", "receptor_on_cell": True, "receptors": ["R"]}]
    got = explain.screen_candidates({"candidates": own + other}, [])
    assert [e["signal"][0] for e in got] == ["TNF", "W0", "W1", "W2"]


def _mixed_toolbox(switched: bool):
    """'Bcell' clusters: in the disease all 60 cells per sample carry the markers M1 and M2; elsewhere only 10 of 60
    do, the rest are other cells (no markers). OBS is on in 50% of true cells everywhere (switched=False: the cluster's
    makeup is the whole difference) or only in the disease's true cells (switched=True)."""
    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    genes = ["OBS", "M1", "M2", "T1", "T2"]
    groups = {"Dis": ["D1", "D2", "D3"], "Other": ["O1", "O2", "O3"], "Norm": ["N1", "N2", "N3"]}
    obs, rows = [], []
    for g, ss in groups.items():
        for s in ss:
            for i in range(60):
                true = g == "Dis" or i < 10
                obs.append({"sample": s, "group": g, "lineage": "Bcell", "state": "b"})
                on = true and i % 2 == 0 and (g == "Dis" or not switched)
                rows.append([int(on), int(true), int(true), 0, 0])
            for i in range(60):
                obs.append({"sample": s, "group": g, "lineage": "Tcell", "state": "t"})
                rows.append([0, 0, 0, 1, 1])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    ds = SimpleNamespace(study="pX", groups=groups, reference_group="Norm")
    return Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="Dis")


def test_a_difference_made_by_what_the_cluster_is_made_of_fails_its_premise():
    o = {"id": "X01", "gene": "OBS", "cell": "Bcell", "text": "t"}
    r = explain.premise(_mixed_toolbox(switched=False), o)
    assert r["reading"] == "fails" and "what the cluster is made of" in r["basis"]
    r = explain.premise(_mixed_toolbox(switched=True), o)
    assert r["reading"] == "questionable" and "mostly other cells" in r["basis"]
    assert explain.premise(_toolbox(), OBS)["reading"] == "holds"


def test_the_judge_rules_a_premise_out_only_on_cards_that_ran():
    a, b = _e(1, "LIG", "Neutrophil"), _e(2, "LIG2", "Macrophage")
    cards = [{"id": "C1", "tool": "covary", "ok": True, "summary": "s"},
             {"id": "C2", "tool": "covary", "ok": False, "summary": "s"}]
    said = {"premise": {"verdict": "fails", "why": "cluster", "evidence": ["C1"]}, "ranking": ["E1", "E2"]}
    assert explain.judge(TagLLM(("judge", said)), "t", "c", [a, b], a, b, [], cards)["premise"]["verdict"] == "fails"
    bare = dict(said, premise={"verdict": "fails", "why": "cluster", "evidence": ["C2", "C9"]})
    v = explain.judge(TagLLM(("judge", bare)), "t", "c", [a, b], a, b, [], cards)["premise"]
    assert v["verdict"] == "holds" and "unsupported" in v


def test_sex_linked_genes_never_mark_a_lineage():
    """XIST on in every fibroblast (all donors female in that lineage's samples) is as specific as FM1, yet it marks
    the donors, not the cell type."""
    from types import SimpleNamespace

    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    genes = ["FM1", "FM2", "XIST", "NM1", "NM2"]
    obs, rows = [], []
    for s in ("S1", "S2"):
        for lin in ("Fibroblast", "Neutrophil"):
            for _ in range(40):
                obs.append({"sample": s, "group": "G", "lineage": lin, "state": lin.lower()})
                f = int(lin == "Fibroblast")
                rows.append([f, f, f, 1 - f, 1 - f])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    ds = SimpleNamespace(study="pX", groups={"G": ["S1", "S2"]}, reference_group="G")
    tb = Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="G")
    fib = {genes[j] for j in tb._lineage_markers()["Fibroblast"]}
    assert fib == {"FM1", "FM2"}


def test_a_receptor_route_shown_for_one_ligand_counts_partly_for_every_ligand_of_that_receptor():
    es = [_e(1, "LIG", "Neutrophil", receptor=("REC",)), _e(2, "LIG2", "Macrophage", receptor=("REC",)),
          _e(3, "LIG3", "Macrophage", receptor=("OTHER",))]
    es[1]["signal"] = ["OSM", "LIG2"]  # every signal gene is searched, not only the first
    search = _search({"LIG OBS": ["111111"], "REC OBS": ["222222"]})
    reply = {"explanations": [{"id": "E1", "direct": "111111"}, {"id": "E2", "route": "111111"},
                              {"id": "E3", "route": "222222"}]}
    llm = TagLLM(("literature", reply))
    explain.literature(llm, "t", es, OBS, [], search)
    assert [st["query"] for st in es[1]["lit_steps"]] == ["OSM OBS", "LIG2 OBS", "REC OBS"]
    assert [e["criteria"]["known"]["reading"] for e in es] == ["met", "partly", "not met"]  # 222222: REC, not OTHER
    assert "REC signalling" in es[1]["criteria"]["known"]["basis"] and es[1]["known"]["route_verified"] == "111111"


def test_signal_and_route_steps_also_search_older_work_by_protein_name():
    es = [_e(1, "LIG", "Neutrophil", receptor=("REC",))]
    search = _search({"LIG OBS": ["111111"], "LIG OBS <=2016": ["111111", "200000"]})
    explain.literature(TagLLM(("literature", {"explanations": [{"id": "E1", "direct": "200000"}]})), "t", es, OBS, [],
                       search)
    assert [p["pmid"] for p in es[0]["lit_steps"][0]["papers"]] == ["111111", "200000"]  # merged, no duplicate
    assert es[0]["criteria"]["known"]["reading"] == "met"


def test_a_bridge_step_written_as_prose_is_searched_by_its_symbols_in_both_windows():
    step = {"from": "LIG (made by neutrophils in early lesions)", "to": "RECA/ADAP -> NF-κB activation in fibro",
            "pmid": "333333"}
    assert explain._step_query(step) == "LIG RECA ADAP"
    assert explain._step_query({"from": "inflammatory fibroblast state", "to": "OBS", "pmid": ""}) \
        == "inflammatory fibroblast OBS"
    es = [_e(1, "LIG", "Neutrophil", bridge=[step])]
    search = _search({"LIG RECA ADAP <=2016": ["333333"]})
    explain.literature(TagLLM(("literature", {"explanations": [{"id": "E1", "direct": None,
                                                                "bridge": [{"step": 1, "pmid": "333333"}]}]})),
                       "t", es, OBS, [], search)
    assert es[0]["lit_steps"][-1]["papers"][0]["pmid"] == "333333"
    assert es[0]["known"]["bridge_verified"] == ["333333"]


def test_a_receptor_route_read_once_counts_for_every_explanation_through_that_receptor():
    es = [_e(1, "LIG", "Neutrophil", receptor=("REC",)), _e(2, "LIG2", "B cell", receptor=("REC",)),
          _e(3, "LIG3", "Macrophage", receptor=("OTHER",))]
    search = _search({"REC OBS": ["555555"], "OTHER OBS": ["666666"]})
    reply = {"explanations": [{"id": "E1"}, {"id": "E2"}, {"id": "E3"}],
             "routes": [{"receptor": "REC", "pmid": "555555"}, {"receptor": "OTHER", "pmid": "555555"}]}
    explain.literature(TagLLM(("literature", reply)), "t", es, OBS, [], search)
    assert [e["criteria"]["known"]["reading"] for e in es] == ["partly", "partly", "not met"]  # 555555 not OTHER's
    assert es[1]["known"]["route_verified"] == "555555"


def test_a_route_paper_found_under_a_sibling_receptors_query_still_counts():
    es = [_e(1, "LIG", "Neutrophil", receptor=("REC", "SIB")), _e(2, "LIG2", "B cell", receptor=("REC",))]
    search = _search({"SIB OBS": ["777777"]})
    reply = {"explanations": [{"id": "E1"}, {"id": "E2"}], "routes": [{"receptor": "REC", "pmid": 777777}]}
    explain.literature(TagLLM(("literature", reply)), "t", es, OBS, [], search)
    assert [e["criteria"]["known"]["reading"] for e in es] == ["partly", "partly"]


def test_each_signal_of_a_bundle_is_also_checked_alone_from_the_same_sender():
    one = {"explanations": [{"title": "pair", "signal": ["LIG", "LIG2"], "sender": "Neutrophil", "receptor": "REC",
                             "known": {"pmid": "123456", "bridge": [{"from": "LIG", "to": "TF", "pmid": ""}]}},
                            {"title": "single", "signal": ["LIG2"], "sender": "Neutrophil", "receptor": "REC"}]}
    es = explain.propose(TagLLM(("propose", one)), "t", "case", ["Neutrophil"], workers=1)
    assert sorted(("+".join(e["signal"]), len(e["proposers"])) for e in es) == [
        ("LIG", 4), ("LIG+LIG2", 4), ("LIG2", 4)]  # LIG2 alone was proposed already: merged, not duplicated
    alone = next(e for e in es if e["signal"] == ["LIG"])
    assert alone["alone_from"] == ["LIG", "LIG2"] and alone["known"] == {"pmid": "123456", "bridge": []}
    assert [e["id"] for e in es] == ["E1", "E2", "E3"]


def test_signal_fields_keep_hyphenated_symbols_and_drop_prose():
    assert explain._genes(["HLA-DRA", "HLA-A", "CD86"]) == ["HLA-DRA", "HLA-A", "CD86"]
    assert explain._genes(["WIF1 (loss; a cause rather than a ligand)", "WNT ligands (e.g. WNT2, WNT5A)"]) == \
        ["WIF1", "WNT", "WNT2", "WNT5A"]
    assert explain._genes("TNF/IL1B") == ["TNF", "IL1B"] and explain._genes("LTBR (and TNFRSF1A)") == ["LTBR", "TNFRSF1A"]
    assert explain._genes(["tgfb1"]) == ["TGFB1"]


# ---- losses and pathways -----------------------------------------------------------------------------------------
def _loss_toolbox():
    """Three groups of three samples. Fibroblasts (100 per sample) carry LOSS in 4-8 cells in the disease and 35-45
    elsewhere, FPL1 and FPL2 in the same cells; half carry RREC everywhere; FM1 and FM2 mark every fibroblast.
    Neutrophils (50) make REP only in the disease; macrophages (50) make IND in 20 cells outside the disease and 2 in
    it. BG0-BG29 are on at random."""
    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    rng = np.random.default_rng(2)
    genes = ["LOSS", "RREC", "FPL1", "FPL2", "REP", "IND"] + [f"BG{i}" for i in range(30)] + ["FM1", "FM2"]
    groups = {"Dis": ["D1", "D2", "D3"], "Other": ["O1", "O2", "O3"], "Norm": ["N1", "N2", "N3"]}
    keep = {"D1": 4, "D2": 6, "D3": 8, "O1": 35, "O2": 40, "O3": 45, "N1": 36, "N2": 41, "N3": 44}
    obs, rows = [], []
    for g, ss in groups.items():
        dis = g == "Dis"
        for s in ss:
            for lin, n in (("Fibroblast", 100), ("Neutrophil", 50), ("Macrophage", 50)):
                for i in range(n):
                    obs.append({"sample": s, "group": g, "lineage": lin, "state": lin.lower()})
                    fib = lin == "Fibroblast"
                    on = fib and i < keep[s]
                    r = [int(on), int(fib and i % 2 == 0), int(on), int(on), int(lin == "Neutrophil" and dis and i < 20),
                         int(lin == "Macrophage" and i < (2 if dis else 20))]
                    rows.append(r + list((rng.random(30) < 0.3).astype(int)) + [int(fib)] * 2)
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    ds = SimpleNamespace(study="pX", groups=groups, reference_group="Norm")
    return Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="Dis")


LOSS = {"id": "X02", "gene": "LOSS", "cell": "Fibroblast", "text": "Fibroblast LOSS down in Dis", "direction": "down"}


def _le(i, signal, sender, effect, receptor=("RREC",), footprint=("FPL1", "FPL2")):
    return {**_e(i, signal, sender, receptor, footprint), "kind": "signal", "effect": effect}


def test_a_cause_moves_with_a_gene_it_induces_and_against_one_it_represses():
    assert explain.route_direction({"effect": "induces"}, OBS) == ("up", 1)
    assert explain.route_direction({"effect": "represses"}, OBS) == ("down", -1)
    assert explain.route_direction({"effect": "induces"}, LOSS) == ("down", 1)
    assert explain.route_direction({"effect": "represses"}, LOSS) == ("up", -1)


def test_a_loss_is_beyond_when_every_disease_sample_is_below_every_other():
    groups = {"Dis": ["a", "b"], "Ref": ["c", "d"]}
    vals = {"a": 2.0, "b": 3.0, "c": 30.0, "d": 40.0}
    assert explain.separation(vals, groups, "Dis", "down") == "beyond"
    assert explain.separation(vals, groups, "Dis", "up") == "not raised"
    assert explain.separation({**vals, "b": 35.0}, groups, "Dis", "down") == "raised"  # lower on average only
    assert explain.separation({**vals, "b": 80.0}, groups, "Dis", "down") == "not raised"


def test_a_loss_is_explained_by_a_raised_repressor_or_a_withdrawn_inducer():
    tb = _loss_toolbox()
    es = [_le(1, "REP", "Neutrophil", "represses"), _le(2, "IND", "Macrophage", "induces"),
          _le(3, "REP", "Neutrophil", "induces")]
    explain.standard_checks(tb, es, LOSS, set())
    rep, ind, wrong = es
    assert rep["criteria"]["sender"]["reading"] == "met"  # raised in the disease
    assert ind["criteria"]["sender"]["reading"] == "met" and "lowered" in ind["criteria"]["sender"]["basis"]
    assert wrong["criteria"]["sender"]["reading"] == "not met"  # an inducer of a loss raised: the wrong way
    assert rep["checks"]["link"]["rho"] < -0.5 and rep["criteria"]["link"]["reading"] != "not met"
    assert ind["checks"]["link"]["rho"] > 0.5 and ind["criteria"]["link"]["reading"] != "not met"
    assert wrong["criteria"]["link"]["reading"] == "not met"


def test_for_a_loss_receptor_and_footprint_are_read_per_disease_sample():
    tb = _loss_toolbox()
    e = _le(1, "REP", "Neutrophil", "represses")
    groups = tb._groups()
    r = explain.check_receptor(tb, e, LOSS, groups, "Dis")
    assert r["reading"] == "met" and "% of Fibroblast cells in Dis" in r["basis"]
    f = explain.check_footprint(tb, e, LOSS, groups, "Dis")
    assert f["reading"] == "met" and "lowered" in f["basis"]
    assert explain.check_footprint(tb, {**e, "footprint": ["BG0", "BG1"]}, LOSS, groups, "Dis")["reading"] != "met"


def test_a_loss_premise_holds_when_the_comparators_true_cells_carry_the_gene_more():
    assert explain.premise(_loss_toolbox(), LOSS)["reading"] == "holds"


def test_a_pathway_explanation_names_a_scorable_pathway_in_the_responding_cells():
    resolve = lambda n: "PROGENy JAK-STAT targets" if "jak" in n.lower() else None  # noqa: E731
    e = explain._norm({"kind": "pathway", "pathway": "JAK-STAT", "effect": "represses", "upstream": ["IFNG"],
                       "upstream_sender": "T cell", "receptor": ["IFNGR1"], "title": "t", "footprint": ["FPL1"]},
                      "tissue", ["Fibroblast", "T cell"], cell="Fibroblast", resolve=resolve)
    assert e["kind"] == "pathway" and e["effect"] == "represses" and e["pathway"] == "PROGENy JAK-STAT targets"
    assert e["signal"] == ["JAK-STAT"] and e["sender"] == "Fibroblast" and e["upstream"] == ["IFNG"]
    unknown = explain._norm({"kind": "pathway", "pathway": "Made-up", "title": "t"}, "tissue", ["Fibroblast"],
                            cell="Fibroblast", resolve=resolve)
    assert unknown["pathway"] == "" and unknown["signal"] == ["Made-up"]
    assert explain._norm({"kind": "pathway", "title": "t"}, "tissue", ["Fibroblast"], cell="Fibroblast") is None


def test_a_pathways_activity_is_its_sender_criterion_and_its_own_target_caps_the_link():
    tb = _loss_toolbox()
    act = {"D1": 3.0, "D2": 2.5, "D3": 2.0, "O1": 0.0, "O2": -0.5, "O3": -1.0, "N1": -0.2, "N2": -0.8, "N3": -1.2}
    tb._score_feature = lambda name, lin: dict(act)
    tb._target_genes = lambda name: ["LOSS"]
    e = {**_le(1, "JAK-STAT", "Fibroblast", "represses", receptor=()), "kind": "pathway",
         "pathway": "PROGENy JAK-STAT targets", "upstream": [], "upstream_sender": ""}
    explain.standard_checks(tb, [e], LOSS, set())
    assert e["criteria"]["sender"]["reading"] == "met" and "JAK-STAT activity in Fibroblast" in e["checks"]["sender"]["basis"]
    assert e["checks"]["link"]["rho"] < -0.5
    assert e["criteria"]["link"]["reading"] == "partly" and "circular" in e["criteria"]["link"]["basis"]
    assert "JAK-STAT activity in the responding cells represses" in explain.table_text([e])
    unscored = explain.check_activity(tb, {**e, "pathway": "", "pathway_asked": "Made-up"}, LOSS, tb._groups(), "Dis")
    assert unscored["reading"] == "not checked"


def test_a_name_that_is_both_a_pathway_and_a_tf_means_the_pathway():
    from mechanist.tools import Toolbox
    names = ["TF NFKB targets", "PROGENy NFkB targets", "TF TOX targets"]
    resolve = lambda n: Toolbox._resolve_set(None, n, names)  # noqa: E731
    one = lambda raw: explain._norm({"kind": "pathway", "pathway": raw, "title": "t"}, "m", ["T cell"],  # noqa: E731
                                    cell="T cell", resolve=resolve)["pathway"]
    assert one("NFkB") == "PROGENy NFkB targets" and one("TF NFKB") == "TF NFKB targets"
    assert one("TOX") == "TF TOX targets"


def test_a_pathway_moving_against_its_claim_is_said():
    tb = _loss_toolbox()
    tb._score_feature = lambda name, lin: {"D1": 3.0, "D2": 2.5, "D3": 2.0, "O1": 0.0, "O2": -0.5, "O3": -1.0,
                                           "N1": -0.2, "N2": -0.8, "N3": -1.2}
    e = {"pathway": "PROGENy JAK-STAT targets", "pathway_asked": "JAK-STAT"}
    r = explain.check_activity(tb, e, LOSS, tb._groups(), "Dis", "down")  # claimed withdrawn; it is raised
    assert r["reading"] == "not met" and r["reversed"] and "opposite of the claim" in r["basis"]
    assert not explain.check_activity(tb, e, LOSS, tb._groups(), "Dis", "up")["reversed"]
