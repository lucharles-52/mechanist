"""One evidence policy in every stage that judges evidence (agents.EVIDENCE_POLICY, 2026-10-31): a negative result from
this data lowers rank only with a positive control for that claim; only bench results or a retrieved paper reject, set
aside or rule out; a controlled negative changes the ranking the later stages read."""

import types

from mechanist import agents, present, synthesis
from mechanist import investigate as inv
from mechanist.records import Question, ToolResult
from mechanist.runner import RunConfig, Runner


def _res(rid, tool="pathway_footprint", summary="footprint", papers=None):
    return ToolResult(id=rid, tool=tool, args={}, ok=True, summary=summary, data={"papers": papers} if papers else {})


RESULTS = {"R0001": _res("R0001", summary="NF-kB footprint flat in fibroblasts"),
           "R0002": _res("R0002", summary="NF-kB footprint high in macrophages"),
           "R0003": _res("R0003", tool="literature_search", summary='PMID 1 (2020) A study.\n  "blocking X did not change Y"',
                         papers=[{"pmid": "1", "year": "2020", "title": "A study.",
                                  "quotes": ["blocking X did not change Y"]}]),
           "R0004": _res("R0004", tool="gene_profile", summary="TNF detected in macrophages of both patients")}
THREAD = ["R0001", "R0002", "R0004"]
# the footprint detects NF-kB where TNF is known to act; that TNF acts there rests on another result (R0004)
CTL = {"id": "R0002", "shows": "NF-kB footprint high in macrophages", "known_by": "R0004"}


def test_a_data_only_rejection_is_not_distinguished_or_weakened_with_a_control():
    assert inv.evidence_verdict("rejected", "data", {}, THREAD, RESULTS)[0] == "not_distinguished"
    v, basis, control, note = inv.evidence_verdict("rejected", "data", CTL, THREAD, RESULTS)
    assert (v, basis, control["id"], control["known_by"]) == ("weakened", "data", "R0002", "R0004")
    assert "this data alone" in note
    assert inv.evidence_verdict("weakened", "data", CTL, THREAD, RESULTS)[:2] == ("weakened", "data")
    assert inv.evidence_verdict("weakened", "data", {**CTL, "id": "R2"}, THREAD, RESULTS)[2]["id"] == "R0002"


def test_a_control_must_be_this_claims_own_and_not_vouch_for_itself():
    def why(control, thread=THREAD):
        v, _b, _c, note = inv.evidence_verdict("weakened", "data", control, thread, RESULTS)
        return v, note
    v, note = why({**CTL, "known_by": "R0002"})  # the footprint cannot prove its own control
    assert v == "not_distinguished" and "circular" in note
    assert why(CTL, thread=["R0001", "R0004"])[0] == "not_distinguished"  # a control the thread did not run
    assert why("R0002")[0] == "not_distinguished"  # an id alone does not say what it shows or how we know
    assert why({**CTL, "shows": ""})[0] == "not_distinguished"
    assert why({**CTL, "known_by": "bench"})[0] == "not_distinguished"  # no bench results given
    assert inv.evidence_verdict("weakened", "data", {**CTL, "known_by": "bench"}, THREAD, RESULTS,
                                lab="TNF induces NF-kB in our macrophages")[0] == "weakened"


def test_only_bench_results_or_a_retrieved_paper_reject():
    assert inv.evidence_verdict("rejected", "literature", {}, ["R0001", "R0003"], RESULTS,
                                quote="blocking X did not change Y")[:2] == ("rejected", "literature")
    assert inv.evidence_verdict("rejected", "literature", {}, ["R0001"], RESULTS)[0] == "not_distinguished"
    assert inv.evidence_verdict("rejected", "bench", {}, ["R0001"], RESULTS, lab="X alone does nothing",
                                quote="X alone does nothing")[0] == "rejected"
    v, *_, note = inv.evidence_verdict("rejected", "bench", {}, ["R0001"], RESULTS, lab="")
    assert v == "not_distinguished" and "gave none" in note
    assert inv.evidence_verdict("supported", "", {}, [], RESULTS) == ("supported", "", {}, "")
    assert inv.evidence_verdict("nonsense", "", {}, [], RESULTS)[0] == "untested"


def test_thread_verdicts_are_read_under_the_policy():
    q = Question(id="Q1", text="Why do fibroblasts make CXCL13?", cells=["Fibroblast"], genes=["CXCL13"],
                 result_ids=THREAD)
    stub = types.SimpleNamespace(cfg=RunConfig(study="pX", disease="X"))
    answers = [{"question_id": "Q1", "status": "partial", "answer": "Footprint flat in fibroblasts (R0001).",
                "answer_ids": ["R0001"], "conclusion": "observed",
                "candidates": [{"ligand": "TNFSF14", "sender": "Neutrophil", "verdict": "rejected", "basis": "data"},
                               {"ligand": "TNF", "sender": "Macrophage", "verdict": "rejected", "basis": "data",
                                "control": CTL},
                               {"ligand": "OSM", "verdict": "supported"}],
                "roles": [{"cell": "Fibroblast", "role": "organizer", "verdict": "weakened"}]}]
    objs = Runner._apply_answers(stub, [q], answers, list(RESULTS.values()))
    got = {c.ligand: (c.verdict, c.given, c.control.get("id")) for c in q.candidates}
    assert got == {"TNFSF14": ("not_distinguished", "rejected", None), "TNF": ("weakened", "rejected", "R0002"),
                   "OSM": ("supported", "", None)}
    assert q.roles[0].verdict == "not_distinguished" and q.roles[0].given == "weakened"
    assert sum("EVIDENCE_POLICY" in o.text for o in objs) == 3


def test_leaving_a_ledger_link_out_needs_a_reason_that_is_not_an_uncontrolled_negative():
    known = {"R0001", "R0002", "R0003", "R0004"}
    acc = [{"link": "L1", "verdict": "contradicted", "ids": ["R0001"], "reason": "footprint flat"},
           {"link": "L2", "verdict": "contradicted", "ids": ["R0003"], "reason": "a paper says no",
            "quote": "blocking X did not change Y"},
           {"link": "L3", "verdict": "contradicted", "ids": ["R0001"], "basis": "bench", "reason": "our bench says no",
            "quote": "X does not induce Y"},
           {"link": "L4", "verdict": "set_aside", "ids": ["R0001"], "reason": "the footprint is flat in fibroblasts"},
           {"link": "L5", "verdict": "set_aside", "basis": "editorial", "reason": "belongs to the keratinocyte arm"},
           {"link": "L6", "verdict": "set_aside", "basis": "data", "ids": ["R0001"], "control": CTL,
            "reason": "flat where the footprint is known to work"}]
    objs = inv.check_accounting(acc, ["L1", "L2", "L3", "L4", "L5", "L6"], known, {"R0003"}, lab="X does not induce Y",
                                results=RESULTS)
    assert [a["verdict"] for a in acc] == ["set_aside", "contradicted", "contradicted", "set_aside", "set_aside",
                                           "set_aside"]
    assert acc[0]["given"] == "contradicted" and acc[0]["reason"].startswith("Argued against in this data only")
    flagged = sorted({o.text.split()[2] for o in objs if "EVIDENCE_POLICY" in o.text and "set aside on" in o.text})
    assert flagged == ["L1", "L4"]  # uncontrolled negatives; the editorial and the controlled set-asides stand
    assert acc[5]["control"]["id"] == "R0002" and acc[3]["control"] == {}


def test_a_dry_lab_test_against_a_circuit_needs_a_positive_control():
    tests = [{"id": "T01", "text": "footprint", "m_ids": [], "question_id": "Q9"}]
    q = Question(id="Q9", text="footprint", answer="flat", result_ids=THREAD)
    items = [{"test": "T01", "verdict": "settled", "finding": "flat",
              "bears_on": [{"circuit": 1, "outcome": "against"}, {"circuit": 2, "outcome": "supports"}]}]
    out, objs = inv.check_drylab_summary(items, tests, {"Q9": q}, RESULTS, {1, 2})
    assert [b["outcome"] for b in out[0]["bears_on"]] == ["neutral", "supports"] and out[0]["control"] == {}
    assert any("no positive control" in o for o in objs)
    assert not inv.splitting_tests(out) and not inv.regrade_order([2, 1], CIRCUITS, out)[0]
    out, _ = inv.check_drylab_summary([{**items[0], "control": {**CTL, "known_by": "R0002"}}], tests, {"Q9": q},
                                      RESULTS, {1, 2})
    assert out[0]["bears_on"][0]["outcome"] == "neutral"  # circular control
    out, _ = inv.check_drylab_summary([{**items[0], "control": CTL}], tests, {"Q9": q}, RESULTS, {1, 2})
    assert [b["outcome"] for b in out[0]["bears_on"]] == ["against", "supports"] and out[0]["control"]["id"] == "R0002"
    assert inv.splitting_tests(out) == {"T01"}


CIRCUITS = [{"rank": 1, "title": "Neutrophil LIGHT drives fibroblast CXCL13",
             "edges": [{"source": "Neutrophil", "target": "Fibroblast", "via": "TNFSF14 → LTBR", "status": "likely"}]},
            {"rank": 2, "title": "Macrophage IL-1 drives fibroblast CXCL13",
             "edges": [{"source": "Macrophage", "target": "Fibroblast", "via": "IL1B → IL1R1", "status": "likely"}]}]


def _readout(control):
    return [{"test": "T01", "verdict": "settled", "finding": "", "ids": ["R0001"], "tests": [], "strength": "direct",
             "control": control, "bears_on": [{"circuit": 1, "outcome": "against" if control else "neutral", "why": ""},
                                              {"circuit": 2, "outcome": "neutral", "why": ""}]}]


def test_a_controlled_negative_changes_the_ranking_the_later_stages_read():
    """The same circuits and observations twice: without a control the analyst's re-rank is refused; with an
    informative control it stands, the circuits are renumbered, and the experiments, treatments, novelty and the answer
    (which read the circuits through apply_regrade) see the new order."""
    ans = {"circuits": [{"rank": 1, "edges": [{"index": 1, "status": "speculative", "note": "flat", "tests": ["T01"]}]}],
           "order": [2, 1]}
    new, changes, objs = inv.check_regrade(ans, CIRCUITS, _readout({}))
    assert [c["title"][:12] for c in new] == ["Neutrophil L", "Macrophage I"] and "the order stands" in objs[-1]
    assert not any(c.get("rank_to") for c in changes)

    readout = _readout(CTL)
    new, changes, objs = inv.check_regrade(ans, CIRCUITS, readout)
    assert [(c["rank"], c["rank_before_drylab"], c["title"][:12]) for c in new] == [(1, 2, "Macrophage I"),
                                                                                 (2, 1, "Neutrophil L")]
    assert new[1]["edges"][0]["status"] == "likely"  # the edge keeps its grade; the circuit loses its place
    moves = {c["rank_from"]: (c["rank_to"], c["tests"]) for c in changes if c.get("rank_to")}
    assert moves == {1: (2, ["T01"]), 2: (1, ["T01"])}
    edge = next(c for c in changes if c.get("edge") == 1)
    assert edge["circuit"] == 1 and edge["rank_now"] == 2
    renum = inv.renumber_readout(readout, new)
    assert [(b["circuit"], b["circuit_before_drylab"]) for b in renum[0]["bears_on"]] == [(2, 1), (1, 2)]
    ctx = inv.apply_regrade({"circuits": {"circuits": CIRCUITS}, "drylab": {"circuits": new}})
    assert ctx["circuits"]["circuits"][0]["title"].startswith("Macrophage")
    assert ctx["circuits"]["circuits_before_drylab"][0]["title"].startswith("Neutrophil")


def test_a_rerank_needs_a_test_for_every_swap():
    supports_two = [{"test": "T02", "bears_on": [{"circuit": 2, "outcome": "supports"}, {"circuit": 1, "outcome": "neutral"}]}]
    assert inv.regrade_order([2, 1], CIRCUITS, supports_two)[0] == {1: 2, 2: 1}  # support for one and not the other
    supports_both = [{"test": "T03", "bears_on": [{"circuit": 2, "outcome": "supports"}, {"circuit": 1, "outcome": "supports"}]}]
    assert inv.regrade_order([2, 1], CIRCUITS, supports_both)[0] == {}
    assert inv.regrade_order([2, 2], CIRCUITS, supports_two)[0] == {}  # not every circuit once
    assert inv.regrade_order([], CIRCUITS, supports_two) == ({}, [], [])


def test_a_controlled_test_against_an_edge_is_recorded_and_the_edge_keeps_its_grade():
    ans = {"circuits": [{"rank": 1, "edges": [{"index": 1, "status": "speculative", "note": "flat", "tests": ["T01"]}]}]}
    new, changes, _o = inv.check_regrade(ans, CIRCUITS[:1], _readout(CTL))
    e = new[0]["edges"][0]
    assert e["status"] == "likely" and changes[0]["against_controlled"] == ["T01"]
    assert "a controlled test argues against it" in e["note"]


def test_ruled_out_reads_a_controlled_data_negative_as_weakened():
    items = [{"id": "N01", "kind": "inducer", "claim": "TNF from Neutrophil as the signal behind: x", "recorded": "rejected",
              "source": "question Q1", "reason": "", "ids": [], "cell": "", "question_id": ""}]
    res = {"R0051": _res("R0051", summary="TNF 3.4% vs 6.8%"), "R0052": _res("R0052", summary="footprint high in macrophages"),
           "R0053": _res("R0053", tool="gene_profile", summary="TNF detected in macrophages")}
    tests = [{"what": "TNF footprint in fibroblasts", "result": "flat", "ids": ["R0051", "R0052", "R0053"]}]
    ctl = {"id": "R0052", "shows": "footprint high in macrophages", "known_by": "R0053"}
    mk = lambda **kw: {"id": "N01", "verdict": "ruled_out", "test_kind": "direct", "standing": "set_aside",
                       "tests": tests, "because": "Flat.", **kw}
    out, objs = inv.check_ruled_out([mk(control=ctl)], items, {}, res)
    assert (out[0]["verdict"], out[0]["control"]["id"], out[0]["standing"]) == ("weakened", "R0052", "candidate")
    out, _ = inv.check_ruled_out([mk()], items, {}, res)
    assert out[0]["verdict"] == "not_shown"
    out, _ = inv.check_ruled_out([mk(control={**ctl, "known_by": "R0052"})], items, {}, res)
    assert out[0]["verdict"] == "not_shown"  # circular
    out, objs = inv.check_ruled_out([mk(verdict="weakened")], items, {}, res)
    assert out[0]["verdict"] == "not_shown" and any("no positive control" in o for o in objs)
    assert inv.NEGATIVE_VERDICTS[:2] == ("ruled_out", "weakened")


def test_ruled_out_takes_no_paper_as_the_positive_control():
    """E2. The control is a test that ran in these data: a retrieved paper measured nothing here, so a negative whose
    control is one moves nothing. A paper may still say how we know the signal acts there (the third part)."""
    items = [{"id": "N01", "kind": "inducer", "claim": "TNF from Neutrophil as the signal behind: x", "recorded": "rejected",
              "source": "question Q1", "reason": "", "ids": [], "cell": "", "question_id": ""}]
    res = {"R0051": _res("R0051", summary="TNF 3.4% vs 6.8%"), "R0052": _res("R0052", summary="footprint high in macrophages"),
           "R0054": _res("R0054", tool="literature_search", summary="TNF acts on dermal fibroblasts (a retrieved paper)")}
    tests = [{"what": "TNF footprint in fibroblasts", "result": "flat", "ids": ["R0051", "R0052", "R0054"]}]
    mk = lambda ctl: {"id": "N01", "verdict": "weakened", "test_kind": "direct", "standing": "candidate",
                      "tests": tests, "because": "Flat.", "control": ctl}
    paper = {"id": "R0054", "shows": "a TNF response in dermal fibroblasts", "known_by": "R0052"}
    out, objs = inv.check_ruled_out([mk(paper)], items, {}, res)
    assert (out[0]["verdict"], out[0]["control"]) == ("not_shown", {})
    assert any("its positive control R0054 is a paper, not a test run in these data" in o for o in objs)
    vouched = {"id": "R0052", "shows": "footprint high in macrophages", "known_by": "R0054"}
    out, objs = inv.check_ruled_out([mk(vouched)], items, {}, res)
    assert (out[0]["verdict"], out[0]["control"]["known_by"]) == ("weakened", "R0054") and not objs
    # the same for a "ruled out" that rests on a test in the data: with a paper as its control it reads "not shown"
    out, _ = inv.check_ruled_out([{**mk(paper), "verdict": "ruled_out"}], items, {}, res)
    assert out[0]["verdict"] == "not_shown"


def test_every_stage_that_judges_evidence_reads_the_same_policy():
    rule = "POSITIVE CONTROL"
    for name in ("METHOD", "GATE_SYSTEM", "CRITIC2_SYSTEM", "SYNTH_SYSTEM", "CIRCUIT_SYSTEM", "NEGATIVE_EVIDENCE"):
        assert rule in getattr(agents, name), name
    for name in ("DRYLAB_TRIAGE_SYSTEM", "DRYLAB_SUMMARY_SYSTEM", "RULED_OUT_SYSTEM", "ANSWER_SYSTEM", "DRYLAB_REGRADE_SYSTEM"):
        assert rule in getattr(agents, name), name
    assert "circular" in agents.EVIDENCE_POLICY and "not significant" in agents.EVIDENCE_POLICY
    assert "positive control" in synthesis.RANK_RULE
    assert '"order"' in agents.DRYLAB_REGRADE_SYSTEM and '"editorial"' in agents.CIRCUIT_SYSTEM
    assert "(1) a perturbation" in agents.BEST_GUESS and "How relevant" in agents.BEST_GUESS
    assert "Rejecting candidates is a result" not in agents.METHOD
    agents.THREAD_SYSTEM.format(steps=8, method=agents.METHOD)  # the shared text adds no stray braces
    agents.CIRCUIT_SYSTEM.format(steps=8)


def test_best_guess_bars_are_longer_for_stronger_evidence():
    html = present._guess_chart([{"step": "S", "candidates": [{"explanation": "perturbation", "evidence_rung": 1},
                                                              {"explanation": "plausible", "evidence_rung": 5}]}])
    widths = [int(w) for w in __import__("re").findall(r"width:(\d+)%", html)]
    assert widths[0] > widths[1]


def test_a_dry_lab_control_known_at_the_bench_counts_when_the_bench_note_exists():
    # the cold review of ship (16 Nov 2026): the dry-lab read-out checked its control without the bench note, so a
    # control "known_by": "bench" never counted, whatever the researcher had given
    tests = [{"id": "T01", "text": "footprint", "m_ids": [], "question_id": "Q9"}]
    q = Question(id="Q9", text="footprint", answer="flat", result_ids=THREAD)
    item = {"test": "T01", "verdict": "settled", "finding": "flat", "control": {**CTL, "known_by": "bench"},
            "bears_on": [{"circuit": 1, "outcome": "against"}]}
    out, objs = inv.check_drylab_summary([item], tests, {"Q9": q}, RESULTS, {1})
    assert out[0]["bears_on"][0]["outcome"] == "neutral" and any("gave none" in o for o in objs)
    out, _ = inv.check_drylab_summary([item], tests, {"Q9": q}, RESULTS, {1}, lab="TNF raises the footprint in macrophages")
    assert out[0]["bears_on"][0]["outcome"] == "against" and out[0]["control"]["known_by"] == "bench"
