from mechanist import investigate as inv
from mechanist import report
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
