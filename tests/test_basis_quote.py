"""SPEC E3: a verdict that rests on bench results or on a paper copies the passage it rests on, and code finds that
passage in the bench note or in a paper the claim's own thread retrieved. A passage that is not there (p043, 11 Nov
2026: "literature shows no efficacy" for rituximab, which no retrieved abstract said) leaves a test in this data,
which never rejects."""

from mechanist import investigate as inv
from mechanist.records import ToolResult


def _res(rid, tool, summary):
    return ToolResult(id=rid, tool=tool, args={}, ok=True, summary=summary)


# made-up abstracts in the shape literature_search returns (PMID line, then verbatim sentences)
PAPER = ('Europe PMC, query \'rituximab sarcoidosis\' - 2 matching abstracts in all; 2 shown. Quotes are verbatim:\n'
         'PMID 2 (2014) Rituximab in refractory sarcoidosis.\n'
         '  "Five of ten patients improved in lung function after rituximab."\n'
         'PMID 3 (2019) Blocking X in fibroblasts.\n'
         '  "Blocking X in dermal fibroblasts did not change Y secretion."')
RESULTS = {"R0001": _res("R0001", "gene_profile", "MS4A1 detected in 3 of 12 samples"),
           "R0002": _res("R0002", "literature_search", PAPER),
           "R0003": _res("R0003", "literature_search", 'PMID 4 (2020) Another study.\n  "Depleting B cells had no effect on Z."')}
THREAD = ["R0001", "R0002"]
LAB = "TNF plus LIGHT induces CXCL13 in dermal fibroblasts. IL-1 alone does not induce CXCL13 in these cells."


def verdict(basis, quote, thread=THREAD, lab="", v="rejected"):
    out, _basis, _control, note = inv.evidence_verdict(v, basis, {}, thread, RESULTS, lab, quote)
    return out, note


def test_a_literature_rejection_stands_on_a_passage_its_thread_retrieved():
    assert verdict("literature", "Blocking X in dermal fibroblasts did not change Y secretion.") == ("rejected", "")
    # the model's copy may differ in case, spacing and quote marks, and may carry the PMID
    assert verdict("literature", 'PMID 3: "blocking X in dermal  fibroblasts did not change Y secretion"')[0] == "rejected"


def test_a_passage_no_retrieved_paper_holds_does_not_reject():
    v, note = verdict("literature", "Rituximab showed no efficacy in sarcoidosis.")  # the p043 claim
    assert v == "not_distinguished" and "not in a paper" in note
    v, note = verdict("literature", "")
    assert v == "not_distinguished" and "quotes no passage" in note
    # a paper another thread retrieved is not this claim's evidence
    assert verdict("literature", "Depleting B cells had no effect on Z.")[0] == "not_distinguished"
    assert verdict("literature", "Depleting B cells had no effect on Z.", thread=["R0001", "R0003"])[0] == "rejected"


def test_a_few_words_are_not_a_passage():
    assert verdict("literature", "did not change")[0] == "not_distinguished"
    assert verdict("literature", "rituximab")[0] == "not_distinguished"


def test_a_bench_rejection_stands_on_a_passage_of_the_bench_note():
    assert verdict("bench", "IL-1 alone does not induce CXCL13 in these cells", lab=LAB) == ("rejected", "")
    v, note = verdict("bench", "IL-17 does not induce CXCL13 in fibroblasts", lab=LAB)
    assert v == "not_distinguished" and "not in the bench note" in note
    v, note = verdict("bench", "", lab=LAB)
    assert v == "not_distinguished" and "quotes no passage" in note
    v, note = verdict("bench", "IL-1 alone does not induce CXCL13 in these cells", lab="")
    assert v == "not_distinguished" and "gave none" in note


def test_weakened_on_a_paper_needs_the_passage_too():
    # "weakened" without a positive control stood whenever any paper was in the thread: it needs the passage as well
    assert verdict("literature", "Blocking X in dermal fibroblasts did not change Y secretion.", v="weakened")[0] == "weakened"
    assert verdict("literature", "Rituximab showed no efficacy in sarcoidosis.", v="weakened")[0] == "not_distinguished"


ITEM = {"id": "N01", "kind": "candidate", "claim": "B cells drive the granuloma", "recorded": "rejected",
        "source": "investigate", "question_id": "", "ids": ["R0001", "R0002"], "reason": "papers argue against it"}


def readout(test_kind, quote, lab=""):
    entry = {"id": "N01", "verdict": "ruled_out", "test_kind": test_kind, "standing": "set_aside", "quote": quote,
             "because": "A trial argues against it.",
             "tests": [{"what": "trial of rituximab", "result": "no response reported", "ids": ["R0002"]}]}
    out, objs = inv.check_ruled_out([entry], [ITEM], {}, RESULTS, lab=lab)
    return out[0]["verdict"], out[0]["standing"], " ".join(objs)


def test_the_read_out_rules_out_only_on_a_passage_that_exists():
    assert readout("literature", "Blocking X in dermal fibroblasts did not change Y secretion.")[:2] == ("ruled_out", "set_aside")
    v, standing, objs = readout("literature", "Rituximab showed no efficacy in sarcoidosis.")
    assert (v, standing) == ("not_shown", "candidate") and "not in a paper" in objs
    v, standing, objs = readout("literature", "")
    assert (v, standing) == ("not_shown", "candidate") and "quotes no passage" in objs
    assert readout("bench", "IL-1 alone does not induce CXCL13 in these cells", lab=LAB)[:2] == ("ruled_out", "set_aside")
    v, standing, objs = readout("bench", "B cells are dispensable in our model", lab=LAB)
    assert (v, standing) == ("not_shown", "candidate") and "not in the bench note" in objs


def test_a_ledger_link_is_contradicted_only_on_a_passage_that_exists():
    known = {"R0001", "R0002", "R0003"}
    acc = [{"link": "L1", "verdict": "contradicted", "basis": "literature", "ids": ["R0002"], "reason": "a paper says no",
            "quote": "Blocking X in dermal fibroblasts did not change Y secretion."},
           {"link": "L2", "verdict": "contradicted", "basis": "literature", "ids": ["R0002"], "reason": "no efficacy",
            "quote": "Rituximab showed no efficacy in sarcoidosis."},
           {"link": "L3", "verdict": "contradicted", "basis": "bench", "ids": [], "reason": "our bench says no",
            "quote": "IL-1 alone does not induce CXCL13 in these cells"},
           {"link": "L4", "verdict": "contradicted", "basis": "bench", "ids": [], "reason": "our bench says no"}]
    objs = inv.check_accounting(acc, ["L1", "L2", "L3", "L4"], known, {"R0002", "R0003"}, lab=LAB, results=RESULTS)
    assert [a["verdict"] for a in acc] == ["contradicted", "set_aside", "contradicted", "set_aside"]
    text = " ".join(o.text for o in objs)
    assert "L2" in text and "not in a paper" in text and "L4" in text and "quotes no passage" in text
