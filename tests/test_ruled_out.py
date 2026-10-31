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
        {"id": "N02", "verdict": "ruled_out", "because": "Partial rho is 0.04 in 9 donors. It was 0.73 elsewhere.",
         "tests": [{"what": "B fraction vs CHIT1 controlling T", "result": "partial rho 0.04", "ids": ["R50", "R999"]}],
         "power": "9 donors with >=50 B cells.", "instead": "co-infiltrate", "would_revive": "spatial adjacency"},
        {"id": "N01", "verdict": "ruled out", "because": "The findings point the other way.", "tests": []},
        {"id": "N04", "verdict": "reinstated", "because": "Partial r 0.04 under over-control.",
         "tests": [{"what": "redo without T control", "result": "rho 0.51", "ids": ["R5418"]}]},
        {"id": "N77", "verdict": "ruled_out"}]
    out, objs = inv.check_ruled_out(entries, items, qmap, res)
    by = {e["id"]: e for e in out}
    assert by["N02"]["verdict"] == "ruled_out" and by["N02"]["because"] == "Partial rho is 0.04 in 9 donors."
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


def test_every_entry_makes_a_call_and_a_set_of_toss_ups_is_objected_to():
    items = inv.negatives(_ctx())
    res = {"R50": _res("R50", "partial rho 0.04")}
    mk = lambda i, p: {"id": i, "verdict": "not_shown", "p": p, "because": "Underpowered."}
    out, objs = inv.check_ruled_out([mk("N01", "20%"), mk("N02", 0.45), mk("N03", 55), mk("N04", None)], items, {}, res)
    assert [o["p"] for o in out] == [0.2, 0.45, 0.55, None]
    assert any("N04" in o and "no probability" in o for o in objs) and not any("no_commitment" in o for o in objs)
    _out, objs = inv.check_ruled_out([mk("N01", 0.5), mk("N02", 0.45), mk("N03", 0.6)], items, {}, res)
    assert any(o.startswith("no_commitment") for o in objs)


def test_the_answer_commits_and_its_reasons_must_be_in_the_material():
    src = "B-cell fraction vs CHIT1 partial rho 0.04 (n=21); CD86 14.8% vs 14.1%"
    ans = [{"question": "Do B cells recruit macrophages?", "answer": "No: they sit beside them as bystanders.", "p": 0.7,
            "why": [{"text": "Controlling T cells, B-cell share does not track CHIT1 (partial rho 0.04, n=21).", "ids": ["R5418", "R9"]},
                    {"text": "Effect size 0.62 in another cohort.", "ids": []}],
            "against": "Raw rho 0.36.", "kill": "B-cell depletion disperses macrophages.", "cheapest_test": "Ighm-/- Qdot lung"},
           {"question": "Do granulomas sustain TLS?", "answer": "The data cannot say.", "p": 0.5, "why": []}]
    out, _new, objs = inv.check_question_answers({"answers": ans}, src, {"R5418"})
    assert out[0]["p"] == 0.7 and out[0]["why"] == [{"text": "Controlling T cells, B-cell share does not track CHIT1 (partial rho 0.04, n=21).",
                                                     "ids": ["R5418"]}]
    assert any("A1" in o and "dropped" in o for o in objs) and any(o.startswith("no_commitment: A2") for o in objs)
    assert "The submitter's question was not answered." in inv.check_question_answers({"answers": []}, src, set())[2]


def test_the_report_leads_with_the_answer_and_states_each_call():
    ctx = {"ruled_out": {"answers": [{"id": "A1", "question": "Do B cells recruit macrophages?", "answer": "No.", "p": 0.7,
                                      "why": [{"text": "partial rho 0.04", "ids": ["R5418"]}], "against": "raw rho 0.36",
                                      "kill": "depletion disperses macrophages", "cheapest_test": "Ighm-/-"}]}}
    md = "\n".join(report.answer_section(ctx))
    assert md.startswith("## Our answer") and "**No.** (70% sure)" in md and "1. partial rho 0.04 (R5418)" in md
    assert "- **We are wrong if:** depletion disperses macrophages" in md
    assert report.lean(0.2) == "we think not (20%)" and report.lean(0.5) == "a toss-up (50%)" and report.lean(None) == "no call made"


def test_whats_new_and_answers_carry_a_contrast_with_the_comparator_and_normal_skin():
    src = "CXCL13+/CCL19+ fibroblasts 2.24% sarcoid vs 0.43% granulomatous; nonlesional 0.1%"
    reply = {"answers": [{"question": "q", "answer": "No.", "p": 0.7, "why": [],
                          "contrast": [{"measure": "B-cell share", "disease": "12%", "comparator": "13%", "normal": ""}]}],
             "whats_new": [{"claim": "T-cell lymphotoxin turns fibroblasts into the follicular stroma that houses B cells.",
                            "novelty": "new in disease", "why_new": "TLS were thought to be B-cell led.", "p": "75%",
                            "contrast": [{"measure": "CXCL13+/CCL19+ fibroblasts", "disease": "2.24%",
                                          "comparator": "0.43%", "normal": "0.1%", "ids": ["R0001", "R0009"]},
                                         {"measure": "made up", "disease": "9.9%", "comparator": "1%", "normal": ""}],
                            "kill": "LTBR blockade leaves CXCL13 unchanged", "cheapest_test": "LTBR-Ig on fibroblasts"},
                           {"claim": "Something at 88%", "novelty": "new"}]}
    ans, new, objs = inv.check_question_answers(reply, src, {"R0001"})
    assert ans[0]["contrast"] == []  # 12% and 13% are not in the material: the row is dropped, and that is said
    assert any("A1" in o and "no contrast" in o for o in objs)
    assert [w["id"] for w in new] == ["W1"] and new[0]["novelty"] == "new_in_disease" and new[0]["p"] == 0.75
    assert new[0]["contrast"] == [{"measure": "CXCL13+/CCL19+ fibroblasts", "disease": "2.24%", "comparator": "0.43%",
                                   "normal": "0.1%", "plain": "", "ids": ["R0001"]}]
    assert any("W1" in o and "made up" in o for o in objs) and any("W2: claim dropped" in o for o in objs)
    md = "\n".join(report.answer_section({"load": {"groups": {"Sarcoidosis": [], "Granulomatous": [], "Nonlesional": []},
                                                    "reference_group": "Nonlesional"},
                                           "ruled_out": {"answers": [], "whats_new": new}}))
    assert md.startswith("## What's new") and "| Measure | Sarcoidosis | Granulomatous | Nonlesional | Results |" in md
    assert "| CXCL13+/CCL19+ fibroblasts | 2.24% | 0.43% | 0.1% | R0001 |" in md and "*new in this disease* (75% sure)" in md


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
                     {"what": "no id", "result": "0.86%", "ids": ["R9999"]}], "p": 0.65},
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
