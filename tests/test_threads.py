"""The thread tool loop: replies in the model's own tool-call markup, and replies that cannot be used."""

import json
import types

from mechanist import agents

INVOKE = ('<invoke name="compute">\n<parameter name="purpose">Neutrophil QC per sample</parameter>\n'
          '<parameter name="code">\nprint(obs.shape)\n</parameter>\n</invoke>')
ANSWER = json.dumps({"answer": {"status": "answered", "answer": "done"}})


class FakeLLM:
    def __init__(self, replies):
        self.replies, self.seen = list(replies), []

    def chat(self, tag, messages):
        self.seen.append([dict(m) for m in messages])
        return self.replies.pop(0)


def _execute(calls):
    def run(tool, args):
        calls.append((tool, args))
        return types.SimpleNamespace(id="R1", tool=tool, ok=True, summary="(1, 2)", caveats=[])
    return run


def test_a_tool_call_in_invoke_markup_is_run_and_kept_as_json():
    llm, calls = FakeLLM([INVOKE, ANSWER]), []
    answer, steps = agents.run_thread(llm, "t:Q1", "sys", "user", _execute(calls), max_steps=4)
    assert calls == [("compute", {"code": "print(obs.shape)"})]
    assert steps[0]["thought"] == "Neutrophil QC per sample"
    assert answer["answer"] == "done"
    said = llm.seen[1][2]["content"]  # what the next request shows as the model's own turn
    assert "<invoke" not in said and json.loads(said)["tool"] == "compute"


def test_an_unusable_reply_goes_back_without_its_runaway_tail():
    # round f p033 replicate 2: an unclosed <invoke> then thousands of blank lines and stray </invoke>; sent back
    # as the model's turn, Sonnet and Opus refused the request ([reasoning_extraction]) every time
    runaway = '<invoke name="compute">\n<parameter name="code">\nx = 1' + "\n" * 3000 + "</invoke>\n\n" * 40
    llm, calls = FakeLLM([runaway, ANSWER]), []
    agents.run_thread(llm, "t:Q1", "sys", "user", _execute(calls), max_steps=4)
    assert calls == []  # its parameter never closes: not a complete call, so no tool runs
    said, asked = llm.seen[1][2]["content"], llm.seen[1][3]["content"]
    assert said.startswith("(reply not in the JSON form") and "x = 1" in said  # its opening words, no markup
    assert len(said) < 600 and "\n\n\n" not in said and "<invoke" not in said
    assert asked.startswith("Your last reply could not be used")


# the text of a literature search as the tool writes it: a first line, then each paper's line and two sentences
SEARCH = ("Europe PMC, query 'alpha stroma' — 161 matching abstracts in all; 12 shown (other studies, not this one). "
          "Quotes are verbatim from abstracts:\n" + "\n".join(
              f'PMID {1000 + i} (2024) Paper {i} on alpha in stroma\n'
              f'  "{"Alpha was measured in the stroma of every patient of this cohort. " * 6}"\n'
              f'  "Outcome {i}: the patients responded."' for i in range(12)))


def _as_the_thread_reads(asked, ran=None, text=SEARCH):
    """What the step after a tool call is shown of that call's result. `ran` is the tool the result says ran."""
    llm = FakeLLM([json.dumps({"tool": asked, "args": {"query": "alpha stroma"}}), ANSWER])
    agents.run_thread(llm, "t:Q1", "sys", "user", lambda t, a: types.SimpleNamespace(
        id="R1", tool=ran or t, ok=True, summary=text, caveats=[]), max_steps=4)
    return llm.seen[1][3]["content"]


def _long_search(extra=45):
    """SEARCH with a long sentence that has no full stop in every paper (about 2,150 characters a paper)."""
    head, *papers = SEARCH.split("\nPMID ")
    papers = ["PMID " + p.replace("Outcome", "A sentence with no stop that runs on " * extra + "Outcome") for p in papers]
    return "\n".join([head, *papers]), papers


def test_a_thread_reads_every_paper_of_a_literature_search():
    """E13 (b). The text of a search is not cut at the limit for other results (3,500 characters): the thread reads
    its last paper. Any other result of that length is still cut, and says so."""
    assert 5500 < len(SEARCH) < 7000  # as long as the longest saved search (6,918)
    shown = _as_the_thread_reads("literature_search")
    assert "Outcome 11: the patients responded." in shown and "TRUNCATED" not in shown
    cut = _as_the_thread_reads("gene_profile")
    assert "Outcome 0: the patients responded." in cut and "Outcome 11" not in cut and "TRUNCATED" in cut
    # a search asked for under another name ("pubmed" runs literature_search) is read whole: the result says what ran
    assert "Outcome 11: the patients responded." in _as_the_thread_reads("pubmed", ran="literature_search")


def test_a_search_too_long_to_read_whole_is_cut_between_papers_and_names_the_rest():
    """E13 (b). The tool bounds how many papers a search returns (12) and how many sentences of each (2), not how long
    a sentence is: an abstract with no full stop is one sentence. Past 12,000 characters a search is cut between two
    papers, in the thread and in the write-up, and the papers not shown are named as found."""
    long, papers = _long_search()
    assert len(papers) == 12 and 25000 < len(long) < 27000
    for read in (_as_the_thread_reads("literature_search", text=long),
                 agents.role_results([("R1", "literature_search", long)], cap=3500, room=50000)):
        assert len(read) < 12000 + 600
        whole = [p in read for p in papers]
        assert whole == [True] * 5 + [False] * 7  # the first five whole (about 2,150 characters each), no part of a sixth
        note = read[read.index("[NOT SHOWN"):]
        assert "7 of the 12 papers this search returned" in note and "do not treat it as absent" in note
        assert all(f"PMID {1000 + i}" in note for i in range(5, 12)) and "PMID 1004" not in note
        assert "fewer genes" not in read  # the line for tables is not the line for a search
    assert _as_the_thread_reads("literature_search").count("PMID ") == 12  # under the limit: whole, as above


def test_the_limit_for_one_search_at_its_edges():
    """E13 (b). A search of exactly the limit is read whole; one character more and its last paper is named, not
    shown. The cut stops at the first paper that does not fit: a short paper after it is named with the rest, not
    shown out of its place."""
    head, *papers = SEARCH.split("\nPMID ")
    papers = ["PMID " + p for p in papers]
    at = SEARCH + "x" * (agents.SEARCH_CAP - len(SEARCH))  # the last paper's last sentence runs up to the limit
    assert len(at) == 12000 and agents.shown("literature_search", at, 3500) == at
    over = agents.shown("literature_search", at + "x", 3500)
    assert all(p in over for p in papers[:11]) and "Outcome 11" not in over
    assert "1 of the 12 papers this search returned (PMID 1011)" in over and "do not treat it as absent" in over
    big = papers[3].replace("Outcome", "A sentence with no stop that runs on " * 320 + "Outcome")  # 12,000 by itself
    read = agents.shown("literature_search", "\n".join([head, *papers[:3], big, *papers[4:]]), 3500)
    assert all(p in read for p in papers[:3]) and "Outcome 3:" not in read
    assert "Outcome 4:" not in read  # it would fit, and a reader would take it for the fourth paper found
    note = read[read.index("[NOT SHOWN"):]
    assert "9 of the 12 papers this search returned" in note and all(f"PMID {1000 + i}" in note for i in range(3, 12))


def test_a_run_that_reads_more_of_every_result_reads_as_much_of_a_search():
    """E13 (b). The limit for one search is never below the limit a run sets for every result (thread_result_cap,
    3,500 unless a run sets it): where a run lets a thread read 20,000 characters of a table, a search is read as far,
    and still cut between two papers."""
    long, papers = _long_search()
    read = agents.shown("literature_search", long, 20000)
    assert [p in read for p in papers] == [True] * 9 + [False] * 3  # nine whole papers in 20,000, as five in 12,000
    assert "3 of the 12 papers this search returned (PMID 1009, PMID 1010, PMID 1011)" in read
    assert agents.shown("literature_search", long, 30000) == long == agents.shown("gene_profile", long, 30000)


def test_a_digest_for_a_second_reader_cuts_a_search_as_before():
    """E13, not in the rule: where code digests results for another reader (results_text: the scout's read, a
    synthesis, an open question's data), a search is cut at that reader's limit as any result is, and says so."""
    r = types.SimpleNamespace(id="R1", tool="literature_search", args={"query": "alpha stroma"}, ok=True, summary=SEARCH,
                              caveats=[])
    out = agents.results_text([r], cap=4000)
    assert "Outcome 0: the patients responded." in out and "Outcome 11" not in out and "TRUNCATED" in out
