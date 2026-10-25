"""Stage 7a (dry-lab completion): collecting unrun analyses, checking the triage and read-out, and keeping lab work
off questions the data already answered."""

from mechanist import investigate as inv
from mechanist.records import Question, ToolResult

CIRCUITS = [{"rank": 1, "title": "T-cell lymphotoxin builds the niche",
             "summary": "T cells induce the stroma. T-cell lymphotoxin has not been shown higher than the comparator.",
             "edges": [{"source": "T cell", "target": "Fibroblast", "via": "LTB → LTBR",
                        "note": "The decisive unrun test is a partial correlation of fibroblast CXCL13 on T-cell LTB."}]}]
MS = [{"id": "M1", "text": "T cell -> Fibroblast via LTB", "circuits": [1], "kind": "edge"}]


def test_candidates_come_from_every_place_a_test_was_named():
    q_yes = Question(id="Q07", text="Is LTB higher?", decisive_observation="T-cell LTB per sample vs comparator",
                     observable_here="yes", conclusion="none")
    q_no = Question(id="Q08", text="Spatial?", decisive_observation="contact in tissue", observable_here="no")
    cards = [{"rank": 1, "cards": [{"step": 3, "must_hold": "The ILC1 source is untested, not excluded."}]}]
    gates = {"the circuits": [{"demands": [{"kind": "relation", "text": "Run the partial correlation of CXCL13 on LTB."}]}],
             "the chase": [{"demands": 4}]}  # the chase stores a count, not a list
    cs = inv.unrun_candidates(CIRCUITS, MS, [q_yes, q_no], gates, cards)
    sources = [c["source"] for c in cs]
    assert sources[0] == "missing link M1" and cs[0]["m"] == "M1"
    assert any(s.startswith("question Q07") for s in sources) and not any("Q08" in s for s in sources)
    assert sum(s == "circuit 1" for s in sources) == 2  # the summary and the edge note both name an unrun test
    assert any("step card 3" in s for s in sources) and any(s.startswith("PI demand") for s in sources)
    assert [c["id"] for c in cs] == [f"C{i:02d}" for i in range(1, len(cs) + 1)]


def test_triage_must_account_for_every_candidate():
    cs = inv.unrun_candidates(CIRCUITS, MS, [Question(id="Q07", text="x", decisive_observation="T-cell LTB vs comparator",
                                                      observable_here="yes")], {}, [])
    q7 = next(c["id"] for c in cs if "Q07" in c["source"])
    ans = {"tests": [{"text": "Compare T-cell LTB per sample, sarcoid vs comparator", "covers": ["C01", "C99"],
                      "circuits": [1, 9], "kind": "specificity"}],
           "answered": [{"id": "C03", "ids": ["R404"]}],  # cites no result that exists: it must be run
           "not_in_data": [{"id": q7, "why": "needs protein"}]}
    tri, objs = inv.check_triage(ans, cs, {"R1"}, {"M1"}, {1})
    t = tri["tests"][0]
    assert t["id"] == "T01" and t["covers"] == ["C01"] and t["m_ids"] == ["M1"] and t["circuits"] == [1]
    assert tri["answered"] == [] and any("cites no result" in o for o in objs)
    assert any("marked observable in this dataset" in o for o in objs)  # waved off despite the investigator
    assert tri["unaccounted"] == ["C03", "C04"] and any("not accounted for" in o for o in objs)


def test_readout_keeps_only_numbers_its_results_hold():
    tests = [{"id": "T01", "text": "LTB in T cells", "m_ids": ["M1"], "question_id": "Q09"}]
    q = Question(id="Q09", text="LTB", answer="Sarcoid median 58.2% vs 35.9%.", result_ids=["R7"])
    r = ToolResult(id="R7", tool="gene_profile", args={}, ok=True, summary="LTB: 58.2% sarcoid, 35.9% comparator")
    items = [{"test": "T01", "verdict": "settled", "finding": "T-cell LTB is 58.2% vs 35.9%. It is 99.9% in B cells.",
              "bears_on": [{"circuit": 1, "outcome": "supports", "why": "higher"}, {"circuit": 5, "outcome": "against"}]}]
    out, objs = inv.check_drylab_summary(items, tests, {"Q09": q}, {"R7": r}, {1})
    a = out[0]
    assert a["finding"] == "T-cell LTB is 58.2% vs 35.9%." and a["ids"] == ["R7"] and a["tests"] == ["M1"]
    assert a["bears_on"] == [{"circuit": 1, "outcome": "supports", "why": "higher"}] and a["verdict"] == "settled"
    assert any("numbers not in its results" in o for o in objs)
    assert inv.settled_links({"readout": out}) == {"M1": "T01"}


def test_lab_work_cannot_re_ask_what_the_data_answered():
    exps = [{"title": "Stain LTB", "tests": ["M1", "M2"]},
            {"title": "Spatial contact", "tests": ["M1"], "beyond_data": "where the cells meet, at protein level"},
            {"title": "Only M1", "tests": ["M1"]}]
    out, objs = inv.strip_settled(exps, {"M1": "T01"})
    assert [e["title"] for e in out] == ["Stain LTB", "Spatial contact"]
    assert out[0]["tests"] == ["M2"] and out[1]["tests"] == ["M1"]
    assert len(objs) == 2 and "dropped" in objs[1].text


def test_regrade_follows_the_tests_under_code_rules():
    circuits = [{"rank": 1, "title": "T", "summary": "LTB induces the niche. The decisive test has not been run.",
                 "edges": [{"source": "T cell", "target": "Fibroblast", "via": "LTB", "status": "likely", "note": "n"},
                           {"source": "B cell", "target": "Myeloid", "via": "TNF", "status": "speculative", "note": "m"}]}]
    readout = [{"test": "T01", "verdict": "settled", "finding": "Partial rho -0.03 once T-cell fraction is held.",
                "ids": ["R9"], "tests": ["M1"], "bears_on": [{"circuit": 1, "outcome": "against", "why": ""}]},
               {"test": "T02", "verdict": "not settled", "finding": "", "ids": [], "tests": [],
                "bears_on": [{"circuit": 1, "outcome": "supports", "why": ""}]}]
    ans = {"circuits": [{"rank": 1, "summary": "LTB tracks the niche only through T-cell abundance (rho -0.03). "
                                               "It is 99.9% certain.",
                         "edges": [{"index": 1, "status": "speculative", "note": "co-abundance only", "tests": ["T01"]},
                                   {"index": 2, "status": "observed", "note": "x", "tests": ["T02"]},
                                   {"index": 3, "status": "observed", "tests": ["T01"]}]},
                        {"rank": 9, "edges": []}]}
    new, _changes, objs = inv.check_regrade(ans, circuits, readout)
    e1, e2 = new[0]["edges"]
    assert e1["status"] == "speculative" and e1["note"].startswith("Dry-lab T01: co-abundance only")
    assert e1["note_before_drylab"] == "n" and e1["drylab"]["from"] == "likely"
    assert e2["status"] == "likely"  # 'observed' needs a test that settled it in its favour
    assert new[0]["summary"] == "LTB tracks the niche only through T-cell abundance (rho -0.03)."
    assert circuits[0]["edges"][0]["status"] == "likely"  # the input is not changed in place
    assert any("no edge 3" in o for o in objs) and any("No circuit 9" in o for o in objs)
    assert any("numbers not in the tests" in o for o in objs)
    ctx = inv.apply_regrade({"circuits": {"circuits": circuits}, "drylab": {"circuits": new}})
    assert ctx["circuits"]["circuits"] is new and ctx["circuits"]["circuits_before_drylab"] is circuits
    assert inv.apply_regrade(ctx)["circuits"]["circuits"] is new  # applied once


def test_against_cannot_raise_an_edge():
    circuits = [{"rank": 1, "edges": [{"source": "A", "target": "B", "via": "X", "status": "speculative"}]}]
    readout = [{"test": "T01", "verdict": "settled", "finding": "", "ids": ["R1"], "tests": [],
                "bears_on": [{"circuit": 1, "outcome": "against", "why": ""}]}]
    new, _c, objs = inv.check_regrade({"circuits": [{"rank": 1, "edges": [
        {"index": 1, "status": "likely", "tests": ["T01"]}]}]}, circuits, readout)
    assert new[0]["edges"][0]["status"] == "speculative" and any("cannot raise" in o for o in objs)
