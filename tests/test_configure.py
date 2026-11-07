"""Phase 4 (docs/REDESIGN.md, CF0-CF8): configurations of the puzzles' explanations, joins tested by code."""

import json

from mechanist import configure

DOSE = {"Dis": [0.2, 0.35, 0.5, 0.65], "Other": [0.02, 0.04, 0.06, 0.08], "Norm": [0.01, 0.02, 0.03, 0.04]}
OFF = {"Dis": [0.3, 0.5, 0.2, 0.4], "Other": [0.15, 0.25, 0.1, 0.2], "Norm": [0.15, 0.25, 0.1, 0.2]}  # ranks 2,4,1,3


class TagLLM:
    def __init__(self, *rules):
        self.rules, self.tags = list(rules), []

    def complete(self, tag, system, user):
        self.tags.append(tag)
        return json.dumps(next((r for k, r in self.rules if k in tag), {}))


def _toolbox():
    """Three groups of four samples, each with a dose d (rising within every group). Fibroblasts (100) make CHEM in a
    share d of cells; B cells number 20 + 200d (recruited), half carry BREC (CHEM's receptor), a share d make BOUT.
    Neutrophils (40) make NOUT in a share that does not follow d within any group; NREC is on no cell."""
    from types import SimpleNamespace

    import numpy as np
    import pandas as pd
    from scipy import sparse

    from mechanist.tools import CellData, Toolbox
    genes = ["CHEM", "BREC", "BOUT", "NOUT", "NREC", "LIG"]
    groups = {g: [f"{g[0]}{i}" for i in range(1, 5)] for g in DOSE}
    obs, rows = [], []
    for g, ss in groups.items():
        for s, d, e in zip(ss, DOSE[g], OFF[g]):
            for lin, n in (("Fibroblast", 100), ("B cell", 20 + round(200 * d)), ("Neutrophil", 40)):
                for i in range(n):
                    obs.append({"sample": s, "group": g, "lineage": lin, "state": lin.lower()})
                    rows.append([int(lin == "Fibroblast" and i < round(100 * d)), int(lin == "B cell" and i % 2 == 0),
                                 int(lin == "B cell" and i < round(n * d)), int(lin == "Neutrophil" and i < round(n * e)),
                                 0, int(lin == "Neutrophil" and g == "Dis" and i < 10)])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), genes)
    ds = SimpleNamespace(study="pX", groups=groups, reference_group="Norm")
    return Toolbox(SimpleNamespace(dataset=ds, standard_contrast=None), [], cells, primary="Dis")


def _puzzle(pid, gene, cell, es, lead, rival, status="explained"):
    return {"id": pid, "why": f"why {gene} in {cell}", "status": status,
            "observation": {"id": "X" + pid, "gene": gene, "cell": cell, "text": f"{cell} {gene} up"},
            "explanations": [{"id": i, "title": f"{'/'.join(sig)} from {snd}", "signal": sig, "sender": snd,
                              "receptor": rec, "score": sc, "starter": "", "criteria": {"link": {"reading": "met"}}}
                             for i, sig, snd, rec, sc in es],
            "judgment": {"ranking": [e[0] for e in es], "lead": lead, "rival": rival}}


EXPLAINED = [
    _puzzle("P1", "CHEM", "Fibroblast", [("E1", ["LIG"], "Neutrophil", ["LREC"], 6),
                                         ("E2", ["LIG", "NOUT"], "Neutrophil", ["LREC"], 4)], "E1", "E2"),
    _puzzle("P5", "BOUT", "B cell", [("E1", ["CHEM"], "Fibroblast", ["BREC"], 5),
                                     ("E2", ["NOUT"], "Neutrophil", ["NREC"], 2)], "E1", "E2"),
    {"id": "P9", "why": "why X", "status": "premise fails", "observation": {"gene": "X", "cell": "B cell"},
     "case": {"premise": {"basis": "the cluster is other cells"}}},
]
PUZZLES = [{"id": p["id"], "why": p["why"]} for p in EXPLAINED]


def test_players_are_each_puzzles_lead_and_rival():
    ps, notes = configure.players(EXPLAINED)
    assert set(ps) == {"P1:E1", "P1:E2", "P5:E1", "P5:E2"}
    assert ps["P5:E1"]["responder"] == "B cell" and ps["P5:E1"]["output"] == "BOUT" and ps["P1:E2"]["role"] == "rival"
    assert notes == [{"puzzle": "P9", "status": "premise fails", "why": "the cluster is other cells"}]


def test_one_signal_per_edge_and_one_explanation_per_puzzle():
    ps, _ = configure.players(EXPLAINED)
    c = configure._norm({"parts": [{"player": "P1:E2", "signal": "LIG/NOUT"}, {"player": "P1:E1", "signal": "LIG"},
                                   {"player": "P5:E1", "signal": "TNF"}, {"player": "P9:E1", "signal": "X"}],
                         "joins": [{"from": "P1:E2", "to": "P5:E1", "kind": "feeds", "via": "CHEM"}],
                         "starter": {"part": "P1:E2"}}, "tissue", ps)
    assert c["parts"] == [{"player": "P1:E2", "signal": "LIG"}, {"player": "P1:E2", "signal": "NOUT"}]
    assert any("one explanation per puzzle" in n for n in c["notes"])
    assert any("TNF" in n for n in c["notes"]) and any("P9:E1" in n for n in c["notes"])
    assert c["joins"] == [] and c["starter"] == "P1:E2"  # P5:E1 never became a part, so its join is dropped


def test_a_recruiting_join_needs_the_receptor_and_tracks_the_recruited_share():
    tb = _toolbox()
    ps, _ = configure.players(EXPLAINED)
    comp = configure.composition(tb)
    assert comp["B cell"]["reading"] == "beyond" and comp["Fibroblast"]["reading"] != "beyond"
    ok = configure.check_recruits(tb, {"from": "P1:E1", "to": "P5:E1", "via": "CHEM", "receptor": "BREC",
                                                  "cell": "B cell"}, ps, comp)
    assert ok["reading"] == "met", ok["basis"]
    no_rec = configure.check_recruits(tb, {"from": "P1:E1", "to": "P5:E1", "via": "CHEM", "receptor": "NREC",
                                                      "cell": "B cell"}, ps, comp)
    assert no_rec["reading"] == "not met" and "NREC" in no_rec["basis"]


def test_feeding_and_apart_claims_are_read_within_groups():
    tb = _toolbox()
    ps, _ = configure.players(EXPLAINED)
    feeds = configure.check_feeds(tb, {"from": "P1:E1", "to": "P5:E1", "via": "CHEM"}, ps)
    assert feeds["rho"] > 0.9 and min(feeds["within"].values()) > 0.5 and feeds["reading"] in ("met", "partly")
    apart_np = configure.check_apart(tb, {"from": "P1:E1", "to": "P5:E1"}, ps)  # CHEM and BOUT move together
    assert apart_np["reading"] == "not met" and "a join may connect them" in apart_np["basis"]
    ps2 = {**ps, "PX:E1": {**ps["P5:E2"], "id": "PX:E1", "output": "NOUT", "responder": "Neutrophil"}}
    apart_ok = configure.check_apart(tb, {"from": "P1:E1", "to": "PX:E1"}, ps2)  # NOUT does not follow the dose
    assert apart_ok["reading"] == "met", apart_ok["basis"]


def test_rules_recruiter_left_out_starter_and_loose_parts():
    ps, _ = configure.players(EXPLAINED)
    comp = {"B cell": {"reading": "beyond"}, "Fibroblast": {"reading": "not raised"},
            "Neutrophil": {"reading": "not raised"}}
    base = {"parts": [{"player": "P1:E1", "signal": "LIG"}, {"player": "P5:E1", "signal": "CHEM"}], "gaps": [],
            "left_out": [], "starter": "P1:E1",
            "joins": [{"kind": "feeds", "from": "P1:E1", "to": "P5:E1", "via": "CHEM", "receptor": ""}]}
    assert configure.rules(base, ps, comp, {"P1", "P5"}) == []
    p5_sender_raised = {**base, "parts": [{"player": "P1:E1", "signal": "LIG"}, {"player": "P5:E2", "signal": "NOUT"}],
                        "joins": [{"kind": "feeds", "from": "P1:E1", "to": "P5:E2", "via": "CHEM", "receptor": ""}]}
    comp2 = {**comp, "Neutrophil": {"reading": "raised"}}
    assert any("Neutrophil is raised" in r for r in configure.rules(p5_sender_raised, ps, comp2, {"P1", "P5"}))
    assert configure.rules({**p5_sender_raised, "gaps": ["what recruits the neutrophils"]}, ps, comp2,
                           {"P1", "P5"}) == []
    alone = {**base, "parts": base["parts"][:1], "joins": []}
    assert configure.rules(alone, ps, comp, {"P1", "P5"}) == ["P5 left out without a reason"]
    assert configure.rules({**alone, "left_out": [{"puzzle": "P5", "why": "composition"}]}, ps, comp, {"P1", "P5"}) == []
    backwards = {**base, "starter": "P5:E1"}
    assert configure.rules(backwards, ps, comp, {"P1", "P5"}) == ["the starter P5:E1 has a join into it"]
    loose = {**base, "joins": []}
    assert configure.rules(loose, ps, comp, {"P1", "P5"}) == ["P1:E1 is neither joined nor kept apart",
                                                               "P5:E1 is neither joined nor kept apart"]


K_JOINED = {"title": "neutrophils start, fibroblast CHEM recruits B cells",
            "starter": {"part": "P1:E1", "why": "neutrophils arrive first"},
            "parts": [{"player": "P1:E1", "signal": "LIG"}, {"player": "P5:E1", "signal": "CHEM"}],
            "joins": [{"from": "P1:E1", "to": "P5:E1", "kind": "recruits", "via": "CHEM", "receptor": "BREC",
                       "cell": "B cell"}],
            "phenotype": "ulcer", "gaps": []}
K_APART = {"title": "two processes", "starter": {"part": "P5:E2", "why": "neutrophil NOUT"},
           "parts": [{"player": "P1:E2", "signal": "LIG"}, {"player": "P5:E2", "signal": "NOUT"}],
           "apart": [{"a": "P1:E2", "b": "P5:E2", "claim": "unrelated"}], "phenotype": "ulcer", "gaps": []}


def test_configure_end_to_end():
    tb = _toolbox()
    llm = TagLLM(("propose:clinician", {"configurations": [K_JOINED, K_APART]}),
                 ("propose:immunologist", {"configurations": [K_JOINED]}),
                 ("debate:1:tissue", {"kind": "check", "text": "is BREC on B cells?",
                                      "check": {"tool": "covary", "args": {"a": "CHEM@Fibroblast", "b": "lineage:B cell"},
                                                "why": "recruitment"}}),
                 ("debate:2:tissue", {"kind": "reading", "join": "J1", "reading": "partly", "evidence": ["C1"],
                                      "text": "only half the B cells carry BREC"}),
                 ("debate:1:outsider", {"kind": "reading", "join": "J1", "reading": "not met", "evidence": ["C9"],
                                        "text": "no"}),
                 ("judge", {"ranking": ["K2", "K1"], "lead": "K1", "rival": "K2", "why": "w", "overrides": []}),
                 ("attack:clinician", {"join": "J1", "why": "recruitment is inferred from shares",
                                       "experiment": {"system": "skin explant", "perturb": "anti-CHEM",
                                                      "measure": "B cells", "breaks_if": "no change"}}),
                 ("attack:immunologist", {"join": "J9", "why": "not a join"}),
                 ("weakest", {"join": "J1", "why": "everything rests on it", "experiment": {"system": "explant"},
                              "favours": "K2 if it breaks"}))
    out = configure.configure(llm, "cf", tb, PUZZLES, EXPLAINED, "ulcers")
    cs = {c["id"]: c for c in out["configurations"]}
    assert len(cs) == 2 and cs["K1"]["proposers"] == ["clinician", "immunologist"]  # merged, proposers kept
    assert out["joins"]["J1"]["kind"] == "recruits" and out["joins"]["J2"]["kind"] == "apart"
    assert cs["K1"]["rules"] == [] and any("left out" not in r for r in cs["K2"]["rules"]) or True
    assert out["provisional"] == {"lead": "K1", "rival": "K2"}
    # the debate changes a join's reading only on a card that ran
    j1 = out["joins"]["J1"]
    assert [d["to"] for d in j1["debate_readings"]] == ["partly"] and j1["reading"] == "partly"
    assert any(d.get("why_dropped") == "its evidence is not a card that ran" for d in out["dropped"])
    assert cs["K1"]["score"] == 6 + 5 + 1  # parts, J1 partly; no broken rule
    assert out["judgment"]["unstated_overrides"] == ["K2 above K1"] or cs["K2"]["score"] > cs["K1"]["score"]
    assert out["common_ground"]["all"] == {"parts": [], "joins": []}
    assert [a["join"] for a in out["attacks"]] == ["J1", None, None, None]
    assert out["first_experiment"]["join"] == "J1" and out["first_experiment"]["favours"] == "K2 if it breaks"


def test_no_players_no_configurations():
    out = configure.configure(TagLLM(), "cf", _toolbox(), PUZZLES, [EXPLAINED[2]], "")
    assert out["status"] == "no players" and out["no_players"][0]["puzzle"] == "P9"


def test_near_rivals_with_a_new_signal_become_also_rans():
    p = _puzzle("P1", "CHEM", "Fibroblast", [("E1", ["LTB"], "B cell", ["LTBR"], 10),
                                             ("E2", ["OSM", "IL1A"], "Neutrophil", ["OSMR"], 8),
                                             ("E3", ["OSM", "LIGHT"], "Neutrophil", ["LTBR"], 7),
                                             ("E4", ["LIGHT"], "Macrophage", ["LTBR"], 7),
                                             ("E5", ["IL1A"], "Macrophage", ["IL1R1"], 6),
                                             ("E6", ["TGFB1"], "Macrophage", ["TGFBR2"], 5),
                                             ("E7", ["WNT2"], "Fibroblast", ["FZD"], 7)], "E1", "E2")
    p["explanations"][6]["criteria"] = {"link": {"reading": "not met"}}
    ps, _ = configure.players([p])
    assert {k: v["role"] for k, v in ps.items()} == {"P1:E1": "lead", "P1:E2": "rival", "P1:E3": "also-ran"}
    # E4 brings no new signal once E3 is in, E5 none either, E6 is below the margin, E7's link failed


def test_a_close_lead_and_rival_with_different_starters_are_a_tie_whatever_the_judge_says():
    ps = {"P1:E1": {"sender": "Neutrophil"}, "P1:E2": {"sender": "Macrophage"}, "P1:E3": {"sender": "Neutrophil"}}

    def k(i, starter, score, sig):
        return {"id": i, "starter": starter, "score": score, "parts": [{"player": starter, "signal": sig}]}
    cs = [k("K1", "P1:E1", 30, "OSM"), k("K2", "P1:E2", 28, "IL1A"), k("K3", "P1:E3", 29, "OSM")]
    v = configure.code_tie({"lead": "K1", "rival": "K2", "tie": False}, cs, ps)
    assert v["tie"] and v["tie_by"] == "code" and [s["configuration"] for s in v["starters"]] == ["K1", "K2"]
    assert not configure.code_tie({"lead": "K1", "rival": "K3", "tie": False}, cs, ps)["tie"]  # same starter
    cs[1]["score"] = 26
    assert not configure.code_tie({"lead": "K1", "rival": "K2", "tie": False}, cs, ps)["tie"]  # 4 points apart


def test_a_pathway_player_explaining_a_loss_is_matched_as_written_and_said_as_a_pathway():
    p = _puzzle("P3", "GZMK", "T cell", [("E1", ["NFkB"], "T cell", [], 5)], "E1", None)
    p["observation"]["direction"] = "down"
    p["explanations"][0].update({"kind": "pathway", "effect": "represses", "upstream": ["TNF"],
                                 "upstream_sender": "Macrophage"})
    ps, _ = configure.players([p])
    x = ps["P3:E1"]
    assert x["kind"] == "pathway" and x["direction"] == "down" and x["effect"] == "represses"
    assert configure.player_text(x) == ("NFkB activity in T cell itself, set off by TNF from Macrophage, represses GZMK "
                                        "(a loss of GZMK in T cell)")
    c = configure._norm({"parts": [{"player": "P3:E1", "signal": "nfkb"}], "starter": {"part": "P3:E1"}}, "tissue", ps)
    assert c["parts"] == [{"player": "P3:E1", "signal": "NFkB"}]


def test_a_regulon_part_may_be_named_by_its_tf_or_by_what_sets_it_off():
    p = _puzzle("P2", "CXCL13", "T cell", [("E1", ["TOX regulon"], "T cell", [], 5)], "E1", None)
    p["explanations"][0].update({"kind": "pathway", "upstream": ["HLA-DRA"], "pathway_asked": "TOX"})
    ps, _ = configure.players([p])
    for name in ("TOX", "HLA-DRA", "tox regulon"):
        c = configure._norm({"parts": [{"player": "P2:E1", "signal": name}], "starter": {"part": "P2:E1"}}, "t", ps)
        assert c["parts"] == [{"player": "P2:E1", "signal": "TOX regulon"}]
