from mechanist import investigate as inv
from mechanist import present, report
from mechanist.records import Candidate, Question, RoleVerdict, ToolResult


def _res(rid, summary):
    return ToolResult(id=rid, tool="covary", args={}, ok=True, summary=summary)


def _ctx():
    q = Question(id="Q12", kind="function", text="What are B cells doing?", cells=["B cell"], status="answered",
                 result_ids=["R10"], genes=["LTB"],
                 roles=[RoleVerdict(cell="B cell", role="organizer", state="TLS-like", verdict="rejected",
                                    reason="no ligand above the comparator"),
                        RoleVerdict(cell="B cell", role="antigen presentation", verdict="supported")])
    q.candidates = [Candidate(ligand="TNF", sender="T cell", receptor="TNFRSF1A", verdict="rejected",
                              reason="no NF-kB footprint"),
                    Candidate(ligand="MIF", sender="B cell", verdict="weakened")]  # soft: not collected
    return {
        "candidates": {"hypotheses": [
            {"id": "H1", "title": "B cells recruit macrophages", "summary": "B-cell TNF recruits CHIT1 macrophages"},
            {"id": "H2", "title": "Fibroblasts organize the aggregate"},
            {"id": "H6", "title": "Ambient RNA", "non_mechanistic": True}]},
        "verify_r0": [
            {"hypothesis_id": "H1", "verification": {"status": "rejected", "steps": [{"contradicting_finding_ids": ["F0007"]}]}},
            {"hypothesis_id": "H2", "verification": {"status": "partial", "steps": []}},
            {"hypothesis_id": "H6", "verification": {"status": "rejected", "steps": []}}],
        "chase": {"questions": [q.model_dump()]},
        "revise": {"synthesis": {
            "links": [{"source": "T cell", "mediator": "IFNG", "target": "Myeloid"},
                      {"source": "B cell", "mediator": "TNF/MIF", "target": "Myeloid"}],
            "alternatives": [{"rank": 2, "title": "B cells act below detection", "confidence": "low",
                              "evidence_against": ["Partial correlation 0.04 (R5418)", "No ligand above comparator (R5196)"]}]}},
        "circuits": {"attempts": [{"accounting": [{"link": "L2", "verdict": "set_aside", "reason": "collapses under T control",
                                                   "ids": ["R5418"]},
                                                  {"link": "L1", "verdict": "used"}]},
                                  {"accounting": [{"link": "L2", "verdict": "contradicted", "reason": "no ligand", "ids": ["R5196"]}]}]},
        "drylab": {"readout": [{"test": "T02", "question": "Does fibroblast CXCL13 track B-cell LTB?", "ids": ["R20"],
                                "finding": "No", "bears_on": [{"circuit": 2, "outcome": "against", "why": "T-coupled"}]}]},
    }


def test_negatives_collects_every_rejection_once_most_direct_first():
    items = inv.negatives(_ctx())
    assert [(i["id"], i["kind"]) for i in items] == [
        ("N01", "hypothesis"), ("N02", "role"), ("N03", "link"), ("N04", "alternative"), ("N05", "test"), ("N06", "inducer")]
    h, role, link = items[0], items[1], items[2]
    assert h["claim"] == "B cells recruit macrophages" and h["ids"] == ["F0007"]  # the artifact alternative is not one
    assert role["claim"] == "B cell cells act as organizer (TLS-like)" and role["source"] == "question Q12"
    assert link["claim"] == "B cell → TNF/MIF → Myeloid" and link["recorded"].startswith("contradicted")  # worst wins
    assert items[3]["ids"] == ["R5418", "R5196"]
    assert items[5]["claim"] == "TNF from T cell (via TNFRSF1A) as the signal behind: What are B cells doing?"
    assert len(inv.negatives(_ctx(), cap=2)) == 2


def test_a_rejection_needs_a_test_and_its_numbers_must_be_in_the_results():
    items = inv.negatives(_ctx())
    for it in items:
        it["question_id"] = "Q40" if it["id"] == "N02" else ""
    qmap = {"Q40": Question(id="Q40", text="stress test", result_ids=["R50"], answer="see results")}
    res = {"R50": _res("R50", "B-cell fraction vs CHIT1: partial rho 0.04 (n=9 donors with >=50 B cells)"),
           "R5418": _res("R5418", "partial r 0.04")}
    entries = [
        {"id": "N02", "verdict": "ruled_out", "test_kind": "direct",
         "because": "Partial rho is 0.04 in 9 donors. It was 0.73 elsewhere.",
         "tests": [{"what": "B fraction vs CHIT1 controlling T", "result": "partial rho 0.04", "ids": ["R50", "R999"]}],
         "power": "9 donors with >=50 B cells.", "instead": "co-infiltrate", "would_revive": "spatial adjacency"},
        {"id": "N01", "verdict": "ruled out", "because": "The findings point the other way.", "tests": []},
        {"id": "N04", "verdict": "reinstated", "because": "Partial r 0.04 under over-control.",
         "tests": [{"what": "redo without T control", "result": "rho 0.51", "ids": ["R5418"]}]},
        {"id": "N77", "verdict": "ruled_out"}]
    out, objs = inv.check_ruled_out(entries, items, qmap, res)
    by = {e["id"]: e for e in out}
    # a direct test in this data does not rule out: only bench results or the literature do
    assert by["N02"]["verdict"] == "not_shown" and by["N02"]["because"] == "Partial rho is 0.04 in 9 donors."
    assert by["N02"]["tests"][0]["ids"] == ["R50"] and by["N02"]["power"] == "9 donors with >=50 B cells."
    assert by["N01"]["verdict"] == "not_shown"  # 'ruled out' with no test in the data reads 'not shown'
    assert by["N04"]["verdict"] == "reinstated" and by["N04"]["tests"] == []  # 0.51 is in no result: the row is dropped
    assert "N77" not in by
    assert any("N01" in o and "not shown" in o for o in objs) and any("N03" in o for o in objs)


def test_report_groups_rejections_by_what_the_stress_test_left():
    items = inv.negatives(_ctx())
    entries = [{"id": "N01", "kind": "hypothesis", "claim": items[0]["claim"], "recorded": "rejected", "source": "H1",
                "verdict": "not_shown", "because": "Underpowered.", "tests": [], "power": "3 donors.", "instead": "",
                "would_revive": "spatial data", "question_id": "Q40"}]
    md = "\n".join(report.ruled_out_section({"ruled_out": {"items": items, "entries": entries, "objections": ["x"]}}))
    assert "## Ruled out, and why" in md and "### Not shown either way (1)" in md and "### Ruled out" not in md
    assert "**N01. B cells recruit macrophages**" in md and "- **Could the data have shown it:** 3 donors." in md
    assert "### Not stress-tested" in md and "N02." in md
    assert report.ruled_out_section({}) == []


def test_no_test_in_the_data_rules_out_and_the_claim_stays_a_candidate():
    items = inv.negatives(_ctx())
    res = {"R50": _res("R50", "partial rho 0.04"), "R51": _res("R51", "TNF 3.4% vs Sweet 6.8%")}
    test = [{"what": "TNF in neutrophils", "result": "lower than in Sweet", "ids": ["R51"]}]
    mk = lambda i, kind, st: {"id": i, "verdict": "ruled_out", "test_kind": kind, "standing": st, "tests": test,
                              "because": "Not above the comparator."}
    out, objs = inv.check_ruled_out([mk("N01", "specificity_only", "set_aside"), mk("N02", "direct", "set_aside"),
                                     mk("N03", "over controlled", "")], items, {}, res)
    assert [(o["verdict"], o["test_kind"], o["standing"]) for o in out] == [
        ("not_shown", "specificity_only", "candidate"), ("not_shown", "direct", "candidate"),
        ("not_shown", "over_controlled", "candidate")]
    assert any("N02" in o and "test in this data (direct)" in o for o in objs)
    assert not any("no_commitment" in o or "probability" in o for o in objs)


def test_only_bench_results_or_a_retrieved_paper_rule_out():
    items = inv.negatives(_ctx())
    res = {"R51": _res("R51", "TNF 3.4% vs Sweet 6.8%"),
           "R60": ToolResult(id="R60", tool="literature_search", args={}, ok=True,
                             summary='PMID 123 (2021) A trial.\n  "TNF blockade did not reduce the lesion"',
                             data={"papers": [{"pmid": "123", "year": "2021", "title": "A trial.",
                                               "quotes": ["TNF blockade did not reduce the lesion"]}]})}
    data = [{"what": "TNF in neutrophils", "result": "lower than in Sweet", "ids": ["R51"]}]
    paper = [{"what": "TNF blockade in patients", "result": "did not reduce the lesion", "ids": ["R60"]}]
    mk = lambda i, kind, tests: {"id": i, "verdict": "ruled_out", "test_kind": kind, "standing": "set_aside",
                                 "tests": tests, "because": "Argued against.",
                                 "quote": {"literature": "TNF blockade did not reduce the lesion",
                                           "bench": "TNF alone does not induce it in our fibroblasts"}[kind]}
    entries = [mk("N01", "bench", data), mk("N02", "literature", paper), mk("N03", "literature", data)]
    out, objs = inv.check_ruled_out(entries, items, {}, res, lab="")
    assert [(o["verdict"], o["standing"]) for o in out] == [
        ("not_shown", "candidate"), ("ruled_out", "set_aside"), ("not_shown", "candidate")]
    assert any("N01" in o and "gave none" in o for o in objs) and any("N03" in o and "retrieved paper" in o for o in objs)
    out, _o = inv.check_ruled_out(entries[:1], items, {}, res, lab="TNF alone does not induce it in our fibroblasts.")
    assert (out[0]["verdict"], out[0]["test_kind"], out[0]["standing"]) == ("ruled_out", "bench", "set_aside")


def test_a_sentence_citing_an_id_the_run_lacks_is_dropped():
    items = inv.negatives(_ctx())
    res = {"R50": _res("R50", "partial rho 0.04")}
    out, objs = inv.check_ruled_out([{"id": "N01", "verdict": "not_shown", "test_kind": "correlational",
                                      "because": "No coupling (R50). The interferon score is flat (R5322)."}],
                                    items, {}, res)
    assert out[0]["because"] == "No coupling (R50)." and any("ids not in its results" in o for o in objs)


def test_the_answer_bets_ranks_runners_up_and_its_reasons_must_be_in_the_material():
    src = "B-cell fraction vs CHIT1 partial rho 0.04 (n=21); CD86 14.8% vs 14.1%"
    ans = [{"question": "Do B cells recruit macrophages?", "answer": "Yes, through TNF and LIGHT.",
            "why_first": "Known to work at the bench.",
            "runners_up": [{"answer": "IL-1 and OSM", "why_lower": "No literature.", "splits": "IL-1b vs TNF+LIGHT"}],
            "why": [{"text": "Controlling T cells, B-cell share does not track CHIT1 (partial rho 0.04, n=21).", "ids": ["R5418", "R9"]},
                    {"text": "Effect size 0.62 in another cohort.", "ids": []},
                    {"text": "It holds in R7777.", "ids": []}],
            "against": "Raw rho 0.36.", "kill": "B-cell depletion disperses macrophages.", "cheapest_test": "Ighm-/- Qdot lung"},
           {"question": "Do granulomas sustain TLS?", "answer": "The data cannot say.", "why": []}]
    out, _new, objs = inv.check_question_answers({"answers": ans}, src, {"R5418"})
    assert "p" not in out[0] and out[0]["why_first"] == "Known to work at the bench."
    assert out[0]["runners_up"] == [{"answer": "IL-1 and OSM", "why_lower": "No literature.", "splits": "IL-1b vs TNF+LIGHT"}]
    assert out[0]["why"] == [{"text": "Controlling T cells, B-cell share does not track CHIT1 (partial rho 0.04, n=21).",
                              "ids": ["R5418"]}]  # 0.62 is not in the material; R7777 is not in the run
    assert out[0]["against"] == ""  # 0.36 is not in the material
    assert any("A2 hedges" in o for o in objs) and any("A2 names no runner-up" in o for o in objs)
    assert not any("A1 names no runner-up" in o for o in objs)
    assert "The submitter's question was not answered." in inv.check_question_answers({"answers": []}, src, set())[2]


def test_the_report_leads_with_the_answer_and_states_each_call():
    ctx = {"ruled_out": {"answers": [{"id": "A1", "question": "Do B cells recruit macrophages?", "answer": "No.",
                                      "why_first": "A direct test argues against it.",
                                      "runners_up": [{"answer": "Yes, via LTB", "why_lower": "weaker", "splits": "LTBR-Ig"}],
                                      "why": [{"text": "partial rho 0.04", "ids": ["R5418"]}], "against": "raw rho 0.36",
                                      "kill": "depletion disperses macrophages", "cheapest_test": "Ighm-/-"}]}}
    md = "\n".join(report.answer_section(ctx))
    assert md.startswith("## Our answer") and "**No.**\n\nA direct test argues against it." in md and "% sure" not in md
    assert "1. partial rho 0.04 (R5418)" in md and "Next in line:" in md
    assert "1. Yes, via LTB weaker Test that splits it from our answer: LTBR-Ig" in md
    assert "- **We are wrong if:** depletion disperses macrophages" in md
    assert report.lean({"standing": "candidate"}) == "still a candidate" and report.lean({}) == "no call made"


def test_whats_new_and_answers_carry_a_contrast_with_the_comparator_and_normal_skin():
    src = "CXCL13+/CCL19+ fibroblasts 2.24% sarcoid vs 0.43% granulomatous; nonlesional 0.1%"
    reply = {"answers": [{"question": "q", "answer": "No.", "why": [],
                          "contrast": [{"measure": "B-cell share", "disease": "12%", "comparator": "13%", "normal": ""}]}],
             "whats_new": [{"claim": "T-cell lymphotoxin turns fibroblasts into the follicular stroma that houses B cells.",
                            "novelty": "new in disease", "why_new": "TLS were thought to be B-cell led.",
                            "contrast": [{"measure": "CXCL13+/CCL19+ fibroblasts", "disease": "2.24%",
                                          "comparator": "0.43%", "normal": "0.1%", "ids": ["R0001", "R0009"]},
                                         {"measure": "made up", "disease": "9.9%", "comparator": "1%", "normal": ""}],
                            "kill": "LTBR blockade leaves CXCL13 unchanged", "cheapest_test": "LTBR-Ig on fibroblasts"},
                           {"claim": "Something at 88%", "novelty": "new"}]}
    ans, new, objs = inv.check_question_answers(reply, src, {"R0001"})
    assert ans[0]["contrast"] == []  # 12% and 13% are not in the material: the row is dropped, and that is said
    assert any("A1" in o and "no contrast" in o for o in objs)
    assert [w["id"] for w in new] == ["W1"] and new[0]["novelty"] == "new_in_disease" and "p" not in new[0]
    assert new[0]["contrast"] == [{"measure": "CXCL13+/CCL19+ fibroblasts", "disease": "2.24%", "comparator": "0.43%",
                                   "normal": "0.1%", "plain": "", "ids": ["R0001"]}]
    assert any("W1" in o and "made up" in o for o in objs) and any("W2: claim dropped" in o for o in objs)
    md = "\n".join(report.answer_section({"load": {"groups": {"Sarcoidosis": [], "Granulomatous": [], "Nonlesional": []},
                                                    "reference_group": "Nonlesional"},
                                           "ruled_out": {"answers": [], "whats_new": new}}))
    assert md.startswith("## What's new") and "| Measure | Sarcoidosis | Granulomatous | Nonlesional | Results |" in md
    assert "| CXCL13+/CCL19+ fibroblasts | 2.24% | 0.43% | 0.1% | R0001 |" in md and "*new in this disease*. TLS" in md


def test_findings_say_what_kind_they_are_and_explain_themselves_in_plain_words():
    src = "partial rho +0.04 sarcoid, +0.49 granulomatous; without SarPat17, SarPat19 0.86% vs 0.08% p=0.005"
    reply = {"answers": [], "whats_new": [
        {"claim": "B cells do not pull macrophages into sarcoid granulomas.", "kind": "negative", "novelty": "new_in_disease",
         "expected": "If they did, patients with more B cells would have more CHIT1 macrophages.",
         "observed": "They do not: +0.04 in sarcoid, against +0.49 in the other granulomas. Effect size 0.9 elsewhere.",
         "so": "The B-cell link seen in other granulomas is absent in sarcoid.",
         "contrast": [{"measure": "B cells vs CHIT1 macrophages", "disease": "+0.04", "comparator": "+0.49", "normal": "",
                       "plain": "In sarcoid, more B cells do not come with more CHIT1 macrophages; elsewhere they do."}],
         "checked": [{"what": "drop the two top donors", "result": "0.86% vs 0.08% (p=0.005) without SarPat17, SarPat19",
                      "ids": ["R0007"]}, {"what": "made up", "result": "p=0.0001", "ids": ["R0007"]},
                     {"what": "no id", "result": "0.86%", "ids": ["R9999"]}]},
        {"claim": "A lead.", "kind": "hunch"}]}
    _a, new, objs = inv.check_question_answers(reply, src, {"R0007"})
    w = new[0]
    assert w["kind"] == "negative" and w["expected"].startswith("If they did")
    assert w["observed"] == "They do not: +0.04 in sarcoid, against +0.49 in the other granulomas."  # 0.9 is not in the material
    assert w["contrast"][0]["plain"].startswith("In sarcoid, more B cells")
    assert w["checked"] == [{"what": "drop the two top donors", "result": "0.86% vs 0.08% (p=0.005) without SarPat17, SarPat19",
                             "ids": ["R0007"]}]
    assert new[1]["kind"] == "exploratory" and any("W2: no kind" in o for o in objs)


def test_contrast_columns_follow_the_run_disease_not_the_first_group_name():
    # the adapter stores groups in name order (p043: Granulomatous, Nonlesional, Sarcoidosis); the disease column
    # must be the run's disease, or the sarcoid value sits under a "Granulomatous" head
    ctx = {"load": {"groups": {"Granulomatous": ["G1"], "Nonlesional": ["N1"], "Sarcoidosis": ["S1"]},
                    "reference_group": "Nonlesional"},
           "ruled_out": {"answers": [], "whats_new": [
               {"id": "W1", "claim": "c", "novelty": "new", "why_new": "w", "contrast": [{"measure": "Fibroblast CXCL13", "disease": "2.24%",
                                                         "comparator": "0.43%", "normal": "0.37%", "ids": ["R1"]}]}]}}
    md = "\n".join(report.answer_section(ctx, "Sarcoidosis"))
    assert "| Measure | Sarcoidosis | Granulomatous | Nonlesional | Results |" in md
    assert [g for g, _ in present.groups(ctx, "Sarcoidosis")] == ["Sarcoidosis", "Granulomatous", "Nonlesional"]


def test_an_answer_keeps_its_first_two_runners_up():
    """R1 (second cold review of the whole branch, 4 Dec: the cap could move with no test failing). The answer's
    form asks for the next one or two answers, in order (the two is the form's; R1 keeps the runners-up and gives no
    number). Of three given the first two are kept, in their order; a row with no answer is no runner-up and takes
    neither place."""
    def runner(answer):
        return {"answer": answer, "why_lower": "No literature.", "splits": "a blockade at the bench"}
    ans = [{"question": "Do B cells recruit macrophages?", "answer": "Yes, through TNF and LIGHT.",
            "why_first": "Known to work at the bench.", "why": [],
            "runners_up": [runner("The myeloid loop"), {"answer": " ", "why_lower": "x"}, "no row",
                           runner("The stromal relay"), runner("The T cell loop")]}]
    out, _new, objs = inv.check_question_answers({"answers": ans}, "", set())
    assert out[0]["runners_up"] == [runner("The myeloid loop"), runner("The stromal relay")]
    assert not any("names no runner-up" in o for o in objs)


def test_bench_readout_leads_with_question_and_next_comparison_even_with_other_findings():
    reply = {"answers": [{"question": "Which leads?", "answer": "First place remains open between A and B.",
                          "why": [{"text": "Both rose in the first group.", "ids": ["R0001"]}],
                          "cheapest_test": "Compare timing. A predicts an earlier rise. B predicts a later one.",
                          "kill": "The ordering reverses.", "runners_up": [{"answer": "B", "splits": "Timing"}]}],
             "whats_new": [{"claim": "A separate finding.", "kind": "positive", "novelty": "new"}]}
    answers, new, _ = inv.check_question_answers(reply, "", {"R0001"}, first_open=True)
    ctx = {"ruled_out": {"answers": answers, "whats_new": new, "decision": {"order": []}}}
    md = "\n".join(report.answer_section(ctx))
    assert md.startswith("## Our answer")
    assert md.index("Both rose") < md.index("Compare timing") < md.index("Competing explanations") < md.index("## What's new")
    assert md.count("Compare timing") == 1 and "Next in line" not in md
