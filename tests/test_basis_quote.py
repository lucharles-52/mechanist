"""SPEC E3: a verdict that rests on bench results or on a paper copies the passage it rests on, and code finds that
passage in the bench note or in a paper the claim's own thread retrieved. A passage that is not there (p043, 11 Nov
2026: "literature shows no efficacy" for rituximab, which no retrieved abstract said) leaves a test in this data,
which never rejects."""

from mechanist import investigate as inv
from mechanist.records import ToolResult


def _res(rid, tool, summary, data=None):
    return ToolResult(id=rid, tool=tool, args={}, ok=True, summary=summary, data=data or {})


def _lit(rid, query, papers):
    """A literature result in the shape knowledge.Literature.search returns: the header carries the model's own query,
    then one "PMID n (year) title" line per paper with its verbatim sentences; data["papers"] holds the same."""
    lines = [f"PMID {pmid} ({year}) {title}" + "".join(f'\n  "{q}"' for q in quotes) for pmid, year, title, quotes in papers]
    text = (f"Europe PMC, query '{query}' \u2014 {len(papers)} matching abstracts in all; {len(papers)} shown (other "
            f"studies, not this one). Quotes are verbatim from abstracts:\n" + ("\n".join(lines) or "no matching papers"))
    data = {"query": query, "hits": len(papers),
            "papers": [{"pmid": pmid, "year": year, "title": title, "quotes": quotes} for pmid, year, title, quotes in papers]}
    return _res(rid, "literature_search", text, data)


# made-up abstracts
RESULTS = {"R0001": _res("R0001", "gene_profile", "MS4A1 detected in 3 of 12 samples"),
           "R0002": _lit("R0002", "rituximab sarcoidosis", [
               ("2", "2014", "Rituximab in refractory sarcoidosis.",
                ["Five of ten patients improved in lung function after rituximab.",
                 "Rituximab was effective in patients with refractory sarcoidosis."]),
               ("3", "2019", "Blocking X in fibroblasts.",
                ["Blocking X in dermal fibroblasts did not change Y secretion.",
                 "Na\u00efve anti-CD20 treated cells made 1,250 pg/ml IFN-\u03b3 and TNF-\u03b1 did not reduce granuloma burden."])]),
           "R0003": _lit("R0003", "B cell depletion Z", [("4", "2020", "Another study.", ["Depleting B cells had no effect on Z."])]),
           # a search that found nothing: its header still carries the model's own words
           "R0004": _lit("R0004", "rituximab shows no efficacy in sarcoidosis", [])}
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


def test_a_search_that_found_no_paper_rejects_nothing():
    # the cold review (16 Nov 2026): the quote was matched against the whole search text, whose header holds the
    # model's own query and the hit count, so an empty search licensed the rejection it was meant to stop
    empty = ["R0001", "R0004"]
    v, note = verdict("literature", "rituximab shows no efficacy in sarcoidosis", thread=empty)
    assert v == "not_distinguished" and "no paper" in note
    assert verdict("literature", "0 matching abstracts in all; 0 shown", thread=empty)[0] == "not_distinguished"
    # nor do the header or a title of a search that did find papers
    assert verdict("literature", "other studies, not this one")[0] == "not_distinguished"
    assert verdict("literature", "2 matching abstracts in all; 2 shown")[0] == "not_distinguished"
    assert verdict("literature", "Rituximab in refractory sarcoidosis")[0] == "not_distinguished"  # a title


def test_parts_joined_by_dots_are_each_a_passage_of_one_paper_in_order():
    ok = lambda q: inv.basis_quote("literature", q, THREAD, RESULTS)[0]
    assert ok("Five of ten patients improved ... Rituximab was effective in patients")
    assert not ok("Rituximab was ... not ... effective in patients with refractory sarcoidosis")  # a stitched "not"
    assert not ok("Rituximab was effective in patients ... did not reduce granuloma burden")  # two papers
    assert not ok("Rituximab was effective in patients ... Five of ten patients improved")  # out of order


def test_what_a_model_puts_around_or_inside_an_honest_quote_does_not_fail_it():
    ok = lambda q: inv.basis_quote("literature", q, THREAD, RESULTS)[0]
    s = "Blocking X in dermal fibroblasts did not change Y secretion."
    for q in (f"{s} (PMID 3)", f"[R0002] {s}", f"R0002, PMID 3: {s}", f'The abstract states: "{s}"',
              f"PMID 3 (2019) Blocking X in fibroblasts: \u201c{s}\u201d"):
        assert ok(q), q
    assert ok("Naive antiCD20 treated cells made 1250 pg/ml IFN-gamma and TNF-alpha did not reduce granuloma burden")
    assert not ok('The abstract states that "blocking X" had no effect on Y secretion in fibroblasts')


def test_a_verdict_whose_passage_is_missing_is_labelled_a_test_in_this_data():
    ctl = {"id": "R0001", "shows": "MS4A1 high in tonsil B cells", "known_by": "R0002"}
    v, basis, _c, _n = inv.evidence_verdict("rejected", "literature", ctl, THREAD, RESULTS, "", "Rituximab showed no efficacy.")
    assert (v, basis) == ("weakened", "data")
    assert inv.evidence_verdict("weakened", "literature", ctl, THREAD, RESULTS, "", "Rituximab showed no efficacy.")[1] == "data"


def test_weakened_on_a_paper_needs_the_passage_too():
    # "weakened" without a positive control stood whenever any paper was in the thread: it needs the passage as well
    assert verdict("literature", "Blocking X in dermal fibroblasts did not change Y secretion.", v="weakened")[0] == "weakened"
    assert verdict("literature", "Rituximab showed no efficacy in sarcoidosis.", v="weakened")[0] == "not_distinguished"


ITEM = {"id": "N01", "kind": "candidate", "claim": "B cells drive the granuloma", "recorded": "rejected",
        "source": "investigate", "question_id": "", "ids": ["R0001", "R0002"], "reason": "papers argue against it"}


def readout(test_kind, quote, lab="", ids=("R0002",)):
    entry = {"id": "N01", "verdict": "ruled_out", "test_kind": test_kind, "standing": "set_aside", "quote": quote,
             "because": "A trial argues against it.",
             "tests": [{"what": "trial of rituximab", "result": "no response reported", "ids": list(ids)}]}
    out, objs = inv.check_ruled_out([entry], [ITEM], {}, RESULTS, lab=lab)
    return out[0]["verdict"], out[0]["standing"], " ".join(objs)


def test_the_read_out_rules_out_only_on_a_passage_that_exists():
    assert readout("literature", "Blocking X in dermal fibroblasts did not change Y secretion.")[:2] == ("ruled_out", "set_aside")
    v, standing, objs = readout("literature", "Rituximab showed no efficacy in sarcoidosis.")
    assert (v, standing) == ("not_shown", "candidate") and "not in a paper" in objs
    v, standing, objs = readout("literature", "")
    assert (v, standing) == ("not_shown", "candidate") and "quotes no passage" in objs
    assert readout("bench", "IL-1 alone does not induce CXCL13 in these cells", lab=LAB)[:2] == ("ruled_out", "set_aside")
    v, standing, objs = readout("literature", "rituximab shows no efficacy in sarcoidosis", ids=["R0004"])
    assert (v, standing) == ("not_shown", "candidate") and "no paper" in objs


def test_the_read_out_keeps_weakened_on_a_passage_and_the_passage_itself():
    # the thread check lets "weakened" stand on a quoted passage; the read-out read the same verdict as "not shown"
    s = "Blocking X in dermal fibroblasts did not change Y secretion."
    entry = {"id": "N01", "verdict": "weakened", "test_kind": "literature", "quote": s, "because": "A paper argues against it.",
             "tests": [{"what": "paper", "result": "no change reported", "ids": ["R0002"]}]}
    out, _ = inv.check_ruled_out([entry], [ITEM], {}, RESULTS)
    assert (out[0]["verdict"], out[0]["standing"], out[0]["quote"]) == ("weakened", "candidate", s)
    out, _ = inv.check_ruled_out([{**entry, "quote": "Rituximab showed no efficacy."}], [ITEM], {}, RESULTS)
    assert (out[0]["verdict"], out[0]["quote"]) == ("not_shown", "")
    v, standing, objs = readout("bench", "B cells are dispensable in our model", lab=LAB)
    assert (v, standing) == ("not_shown", "candidate") and "not in the bench note" in objs


def test_a_ledger_link_is_contradicted_only_on_a_passage_that_exists():
    known = {"R0001", "R0002", "R0003"}
    s = "Blocking X in dermal fibroblasts did not change Y secretion."
    acc = [{"link": "L1", "verdict": "contradicted", "basis": "literature", "ids": ["R0002"], "reason": "a paper says no",
            "quote": s},
           {"link": "L2", "verdict": "contradicted", "basis": "literature", "ids": ["R0002"], "reason": "no efficacy",
            "quote": "Rituximab showed no efficacy in sarcoidosis."},
           {"link": "L3", "verdict": "contradicted", "basis": "bench", "ids": [], "reason": "our bench says no",
            "quote": "IL-1 alone does not induce CXCL13 in these cells"},
           {"link": "L4", "verdict": "contradicted", "basis": "bench", "ids": [], "reason": "our bench says no"}]
    objs = inv.check_accounting(acc, ["L1", "L2", "L3", "L4"], known, {"R0002", "R0003"}, lab=LAB, results=RESULTS)
    assert [a["verdict"] for a in acc] == ["contradicted", "set_aside", "contradicted", "set_aside"]
    text = " ".join(o.text for o in objs)
    assert "L2" in text and "not in a paper" in text and "L4" in text and "quotes no passage" in text
    # a bench contradiction that stands has no R id to give: nothing is objected to for L1 or L3
    assert not [o.text for o in objs if "L1" in o.text or "L3" in o.text]


def _ledger(entry, lab=""):
    acc = [dict(entry, link="L1")]
    objs = inv.check_accounting(acc, ["L1"], {"R0001", "R0002"}, {"R0002"}, lab=lab, results=RESULTS)
    return acc[0], " ".join(o.text for o in objs)


def test_a_link_set_aside_on_a_paper_or_the_bench_needs_the_passage_too():
    # after "contradicted" is refused, the cheapest reply is the same exclusion under another word
    _a, text = _ledger({"verdict": "set_aside", "basis": "literature", "ids": [], "reason": "the literature shows no efficacy for it"})
    assert "set aside on the literature" in text and "Use it in a circuit" in text
    _a, text = _ledger({"verdict": "set_aside", "basis": "bench", "ids": [], "reason": "our bench argues against this step"})
    assert "set aside on bench results" in text and "gave none" in text
    _a, text = _ledger({"verdict": "set_aside", "basis": "literature", "ids": ["R0002"], "reason": "a paper tested it and saw nothing",
                       "quote": "Blocking X in dermal fibroblasts did not change Y secretion."})
    assert text == ""
    _a, text = _ledger({"verdict": "set_aside", "basis": "editorial", "reason": "belongs to the keratinocyte arm"})
    assert text == ""


def test_a_ledger_link_called_bench_stands_on_a_cited_paper_when_no_bench_note_was_given():
    a, text = _ledger({"verdict": "contradicted", "basis": "bench", "ids": ["R0002"], "reason": "tested",
                       "quote": "Blocking X in dermal fibroblasts did not change Y secretion."})
    assert a["verdict"] == "contradicted" and text == ""


def test_the_ledger_check_without_the_results_lets_no_paper_contradict():
    acc = [{"link": "L1", "verdict": "contradicted", "basis": "literature", "ids": ["R0002"], "reason": "a paper says no",
            "quote": "Blocking X in dermal fibroblasts did not change Y secretion."}]
    inv.check_accounting(acc, ["L1"], {"R0001", "R0002"}, {"R0002"})
    assert acc[0]["verdict"] == "set_aside"


def test_a_found_passage_is_given_in_the_words_of_the_text_it_was_found_in():
    """E3, E11. `basis_quote` finds a passage whatever its case, spacing, punctuation and Greek spelling. What is
    then printed as the source's words is the source's: the words of the text from the first the passage touches to
    the last. A part that is not in the text gives nothing."""
    note = "We added TNF-&alpha; (10 ng/ml) to   fibroblasts; CXCL13 rose 2.5-fold in 1,250 cells. Anti-CD20 removed it."
    assert inv.found_passages("added tnf-alpha (10 ng/mL) to fibroblasts", note) == ["added TNF-α (10 ng/ml) to fibroblasts"]
    assert inv.found_passages("CXCL13 rose 25-fold in 1250 cells", note) == ["CXCL13 rose 2.5-fold in 1,250 cells"]
    assert inv.found_passages("XCL13 rose 2.5-fold in 1,250 cell", note) == ["CXCL13 rose 2.5-fold in 1,250 cells"]
    assert inv.found_passages("We added TNF-α ... antiCD20 removed it", note) == ["We added TNF-α", "Anti-CD20 removed it"]
    assert inv.found_passages('R0001: "CXCL13 rose 2.5-fold in 1,250 cells." (PMID 1)', note) == [
        "CXCL13 rose 2.5-fold in 1,250 cells"]
    assert inv.found_passages("CXCL13 fell 2.5-fold in 1,250 cells", note) == []
    assert inv.found_passages("Anti-CD20 removed it ... We added TNF-α", note) == []  # the parts follow each other
    assert inv.found_passages("", note) == [] and inv.found_passages("CXCL13 rose", "") == [] and inv.found_passages(None, None) == []
    # within the cap a passage is cut at a word
    long = " ".join(f"word{n}" for n in range(300))
    got = inv.found_passages(long, long, cap=40)
    assert got == ["word0 word1 word2 word3 word4 word5"]
    assert inv.found_passages(long, long) == [" ".join(f"word{n}" for n in range(113))]  # 793 characters; one more is 801
