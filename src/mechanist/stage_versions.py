"""What each stage's code is at, so published studies can be brought up to date when main changes (docs/BACKUPDATE.md).

Bump a stage's number in the same commit that changes what the stage produces (its prompt, its checks, the tools it
uses in a way that changes answers); bump SITE_VERSION when the page builder or template changes what a page shows.
A study's published run records, per stage, the number its output was made with (state.json "stage_version"; an
output from before this file counts as 1, a stage the run never had as 0). scripts/backupdate.py compares the two and
reruns what is behind:

- stages in CIRCUIT_STAGES set or change the circuits; a study behind on one of them gets a candidate that waits for
  review before it is published;
- every other stage works from the circuits without changing them, and is rerun and published automatically, with
  the earlier version kept for rollback;
- a page built with an older SITE_VERSION is rebuilt and republished automatically.
"""

from __future__ import annotations

import json
from pathlib import Path

STAGE_VERSIONS: dict[str, int] = {
    # 2: the per-sample scan follows the design's sample minimum: an index patient's one sample is compared with every
    # reference sample (it was skipped, so p061 had no findings at all); cohort output is unchanged (2026-11-02)
    "findings": 2,
    # 2: recent work judged by the paper's year; question ids count as evidence (2026-10-25)
    "novelty": 2,
    # 2: cell roles (what a population is doing: state and job) in hypotheses and circuits; the function question is
    # settled only by its chain (states, changes against the comparators, program, competing roles judged) (2026-10-26)
    **{s: 2 for s in ("panel", "generate", "single", "candidates", "scout", "investigate", "synthesize", "critique",
                      "chase", "revise", "circuits")},
    # 2: no test in this data lowers an edge or rules a link out (with one or two disease samples only bench results
    # or the literature do); support on weak tests is labelled; no probabilities, the answer is a bet with ranked
    # runners-up; an answer in the data never removes lab work; the researcher's lab results are bench evidence; the
    # dry-lab gate stops when no test splits two circuits (2026-10-31)
    **{s: 2 for s in ("drylab", "experiment", "ruled_out")},
    # chase 3, circuits 3, refine 2: the PI loop stops when the ranking stops changing (stop_rule "rank"), not when the
    # PI stops naming new tests (2026-10-31; superseded below)
    # one evidence policy in every stage that judges evidence (agents.EVIDENCE_POLICY): a negative from this data lowers
    # rank only with a positive control for that claim (id, shows, known_by; not circular), and only bench results or
    # a paper reject or rule out; thread verdicts, the ledger's "contradicted" and data set-asides, the dry-lab
    # "against" and ruled out's "weakened" checked by code; the dry lab may re-rank the circuits where tests justify
    # every swap; the best-guess ladder puts a perturbation first and weighs relevance apart; the upstream screen lists
    # its candidate senders first (all senders per ligand) and inducer threads see every signal the disease raises
    # (2026-10-31)
    **{s: 2 for s in ("dossier", "check", "linkage", "therapy")},
    **{s: 3 for s in ("candidates", "investigate", "synthesize", "critique", "revise", "drylab", "experiment",
                      "novelty", "ruled_out", "refine")},
    # (chase and circuits were 4 here, superseded below)
    # studies with many patients get a donor-aware difference account (groups that differ as a whole, and changes
    # carried by a subset of patients, carry-over from other cell types left out); lineage_changes and the coverage
    # check use it too. The circuits stage also draws a wired arm's named signalling step (the drawing redesign,
    # dbace3f) (2026-10-31)
    **{s: 3 for s in ("check",)}, **{s: 4 for s in ("investigate", "drylab", "ruled_out")},
    # (chase and circuits were 5 here, superseded below)
    # 3: lineage markers leave out sex-linked genes (XIST was a "B cell" marker in p033), so cell-type targets change;
    # contamination_check and upstream_screen use the same markers (2026-11-05)
    "therapy": 3,
    # SPEC E3's quote rule: a rejection, a "weakened" without a control, a ledger link contradicted or set aside on
    # bench or literature, and a "ruled out" stand only on a passage code finds in the bench note or in one retrieved
    # paper's abstract sentences; prompts no longer order a demotion on a check in this data or on absence of reports
    # (ANSWER_REVISE, LINKAGE_WEIGHT, METHOD, CANDIDATES, the thread review); the dry-lab control sees the bench note
    # (2026-11-16)
    "candidates": 4, "scout": 3, "investigate": 5, "chase": 6, "circuits": 6, "drylab": 5,
    "refine": 4, "experiment": 4,
    # 6: the decision before the answer (SPEC A): contenders seated, an advocate per contender, three readers, every
    # pair decided by the PI in both orders, the challenger's test of the leader; the answer is written from that
    # order (2026-11-16). 7: after the cold review: a passage's ground is the source it was found in; "shared with the
    # comparator" is never a test against; the challenger's result needs a result of its own thread; a re-ask that
    # decides nothing leaves the earlier reply; the roles' sentences keep only numbers their material holds; the
    # revision of the answer keeps the decided order (2026-11-16). 8: the findings of this run count as its data in a
    # role's write-up, and a role may use an earlier result its thread's answer cites (2026-11-16). 9: a contender
    # whose advocate's write-up could not be read is not heard and not ranked (it used to lose every pair); a reply
    # the safety filter stopped part-way is sent again (SPEC L3) (2026-11-16). 10: after the second cold review: an
    # advocate whose brief says nothing is not heard either; with fewer than two heard the answer and the report say
    # that no order was decided; the challenger is shown only the contenders heard; a finding is never a positive
    # control (2026-11-16). 11: an answer whose revision after the checks could not be read says so; two more
    # wordings of a stopped reply are recognised, also when the reply runs long (2026-11-16). 12: what the reader is
    # shown: text keeps whole sentences within its limit (answers were cut at 600 characters, mid-sentence; SPEC Q7);
    # the answer's material names mechanisms in words, never by seat label (Q8); a seated entry records its place in
    # the order and the first-placed one shows no "supported instead" (A8) (2026-11-16). 13: after the third cold
    # review: seat labels are SEAT1.. (K1 to K5 were read as seats, so keratins were renamed in the answer's
    # material), named in one pass and in ranges; a sentence does not end at "Dr.", an initial or a list number, and
    # every text that loses sentences says so; a revision replaces the first answer only where it holds an answer
    # that can be shown, and a question it left out keeps its first answer; an entry keeps its "instead" (the report
    # leaves it out for first place) and never carries the place of an earlier decision; a short reply that says
    # late that it was stopped is sent again (2026-11-16). 14: a text the model wrote as a list of its sentences is
    # read as those sentences joined (one revised answer was shown as bracketed lists; a role's text of that shape
    # was dropped) (SPEC Q7, 2026-11-16). 15: a role's write-up is shown each result as far as its thread was (it
    # saw 900 characters of 3,500); each reader's thread is written up three times and a reading that counts in any
    # is kept; the pair at the top is asked again and the decision says whether first place is firm or the top two
    # are not separated, which the answer, the entries and the report then say (SPEC A3, A4, A7, A8, L4, 2026-11-17).
    # 16 (cold review of 15): a reply that could not be read is no asking of first place, and neither is a confirming
    # reply that repeats an earlier one word for word; with nothing confirmed the decision says nothing about first
    # place; askings won on argument alone are counted where first place is shown; a write-up that could not be read
    # and a reading that does not count are said whichever write-up they came from; a result too long for a
    # write-up's room no longer pushes out later ones that fit (SPEC A3, A4, A6, A7, L4, 2026-11-17)
    # 17: an advocate's write-up that cannot be used is asked for again (up to decide_reads); while a seated mechanism
    # was not heard first place is open, and nothing calls it firm (SPEC A3, A7, L4, 2026-11-17).
    # 18 (cold review of 17): a write-up is judged usable on what is left once checked; a PI reply that names neither
    # of the two gave no choice and is left out (17 counted it as an asking nobody won); open and not separated
    # together name no single first; an unreadable challenger write-up is said as that (SPEC A1, A3, A7, L4, 2026-11-17)
    # 19 (cold review of 18): a PI reply that names one of the two off the form ("Mechanism 1", 1.0) is a choice (18
    # dropped it, which could drop a vote for the rival and leave first place "firm"); a step whose wording was
    # dropped is no step, so such a brief is asked for again; open with nothing said of the top pair "lists" the
    # first; a challenge that was not made is said in the answer's material and the report, with the reason, and an
    # unreadable challenger write-up is saved as that (SPEC A3, A5, A7, L4, 2026-11-18)
    # 20 (cold review of the whole branch, `git diff ship..roles`): when no pair is won no order is decided (the
    # seating order was given as the order, with a leader and a challenge), also after the challenger's test; level
    # on pairs won, the one that won their own pair is ahead; "shared with the comparator" is no ground against a
    # mechanism on any basis; a positive control is a test that ran in these data; the seating is asked for
    # whenever a mechanism stands (also with no circuit), asked again when it cannot be read, and a mechanism it
    # left out, or fewer than two seated, is said; the PI is shown no seat label and the challenger's test in
    # words; a dropped sentence leaves no piece of itself (answer, entries, decision) and a decision too long for
    # the answer's prompt is cut between lines and said; "first place remains open" is no hedge; a reworded
    # question keeps its revised answer and the one left out keeps its first; a text written as a list is never
    # printed as one; "the doublet classifier flagged it" is no stopped reply; the revision is told that an order
    # stands only when one was decided
    # (SPEC A2, A3, A6, A7, A8, Q7, L3, 2026-11-23)
    # 21 (cold review of 20, `git diff 00ad1a1..484c85a`): a retrieved paper is no positive control in the read-out
    # (the entry reads "not shown"); mechanisms level on pairs won are ordered by the pairs among them until these
    # order no further, and what is still level holds one place and is marked as level (three or more level at the
    # top: the top pair is not asked again and nothing is said of first place); the decision's own counts are a
    # source for the answer's number check; the challenger's test is said with the mechanism named, and a pair lost
    # after it is said; a seating "same as" that names no seated circuit merges nothing and is said ("rank 2" is
    # read); "first place remains open" is no hedge only where the decision left first place unsettled; a revised
    # question or finding takes a first-pass one's place only when they share half of the shorter one's words
    # (SPEC A2, A5, A7, E2, Q7, L3, 2026-11-23)
    # 22: the bench result comes first as a rule: between a mechanism that a reader's reading supports by the lab's
    # bench result and one that none does, the PI's choice of the second stands only on evidence against the first
    # that the PI named and the material carries; otherwise the asking goes to the first, with the PI's choice and
    # reason kept beside it and said in the report, the log and the answer's material. Every result of the
    # challenger's test needs its positive control to count, whichever way it went. The answer's writer is shown
    # what the clinician found in papers (its readings for a mechanism, each with the passage found), and a treatment
    # that such a passage reports patients responding to is the first treatment candidate; "none found" and "the
    # clinician gave no reading" are told apart. A reply the rule decided takes no standing reply's place on no
    # basis, or against the same choice standing on evidence against the bench-backed mechanism
    # (SPEC E11, A5, A6, A7, Q9, 2026-11-24; the last two sentences from the cold review of that day)
    # 23: what the writer is shown of the clinician's papers is its readings for or against a mechanism (a passage
    # under a reading against can report a response), and "none found" is said only when the clinician read every
    # seated mechanism and quoted nothing from a paper that could not be found; otherwise the run says that it
    # cannot say, and why. The writer is told what to say when passages are listed and none reports a response, that
    # a failed treatment is no response, and how to write an asking of the bench rule in a pair below the top. A
    # split pair says in which asking the PI chose what, and a missing reason of the PI is said as missing, not as
    # "not given". The fixes of the first review (2e0a210) changed what 22 produced without a new number: no run was
    # made on 2a5977f or 2e0a210, so 22 names no saved output (SPEC E11, Q9, 2026-11-24, the second cold review)
    # 24: under "What was found in papers" the writer is also shown each step that an advocate gave as a clinical
    # response and whose passage was found (a response the clinician read as silent stood in a brief only, and the
    # writer was told that none was found); a gap (no seated mechanism named, a mechanism not read, a reading that
    # rests on nothing that could be found, whatever kind it was given as) is said beside listed lines too; a pair
    # below the top that the bench rule decided in one asking says what the PI chose in the other; a "flip" of the PI
    # that the number check dropped is said as missing (SPEC E11, Q9, 2026-11-24, the third cold review). 23 was
    # committed (d512bfb) and never frozen or run.
    # 25: the listing for the answer's writer holds every passage the clinician quoted in any write-up and code found in
    # a paper, also one quoted under a reading of "silent" (it was hidden, on a saved run of the study the rule was
    # written for); the decision keeps what its readers quoted ("quoted"); a clinical step whose passage was not found
    # is a gap; "none quoted" says what the roles quoted, not that a search was made; the top pair's line speaks of its
    # first two askings once the pair was asked again; the decision's text has 25,000 characters of room in the answer's
    # prompt, 20,000 before the listing grew (SPEC A4, A7, E11, Q9, 2026-11-24, the fourth cold review). 24 was
    # committed (fbdd15b) and never frozen or run.
    # 26: a passage listed once names on its line every other mechanism it was quoted under and how it was read there
    # ("also quoted as ..."); a passage beside any reading that does not rest on it (silent, or on these data; whatever
    # ground is named; one text or a list) is looked up, and one not found is said in the objections; what a write-up
    # cited with a passage the decision keeps for the writer is a source for the answer's number check; a split top
    # pair speaks of its first two askings only where first place counted a further one (SPEC A4, A7, E11, Q9,
    # 2026-11-24, the fifth cold review). 25 was committed (b82851a) and never frozen or run.
    # 27: a bench result is true for what was seen and weighed for what it means here. With a reading that rests on
    # the bench note, the reader's write-up says the system the result was seen in, its design (removed, added, seen
    # together) and what it does not show in this disease. Code keeps them only where the passage is in the note,
    # drops a statement with a number the note does not state (a number written against its unit is read: "24h" states
    # 24), with a result the run lacks or not written as the form asks, and records what it dropped and why (said in
    # the objections, for every write-up); a reading without them counts as before, and the bench rule holds for it; a
    # reading that keeps none takes them from a later write-up of the same sentence of the note. Nothing calls first
    # place firm: the decision and the report say how the askings went and what first place rests on (the bases kept
    # in the askings in which the PI named the first, the askings the bench rule gave it counted apart, and, with the
    # bench note among these, what each reader that read it for the first or against the second said it leaves open,
    # with the passage, written out by code), and the answer's writer is told to say it and to commit all the same.
    # The order changes nowhere; the record's "firm" keeps its one meaning, every asking went to the first. The
    # numbers the bench note states may stand in the answer: they are a source for its number check (SPEC E12, Q10,
    # 2026-11-25; reworked after two cold reviews, 2026-11-30).
    # the bench note is tied to its mechanism once, at seating, before any role argues: the seating call says for each
    # result of the note which one mechanism it shows a step of (a circuit, a standing mechanism, or none), word for
    # word, and is made whenever the run has a bench note and two circuits sit, also with no standing mechanism. Code
    # makes a tie only where the sentence is in the note and the mechanism sits or still stands, one sentence to one
    # mechanism, and says each tie it did not make and when none was made. A mechanism is bench-backed when the seating
    # tied a result to it or a reader read the note for it (either; until now a reader alone), so a reader that files
    # the note under another mechanism no longer disarms the bench rule. The decision keeps the ties with each seated
    # mechanism; the PI's material says "Bench-backed:" in a line code writes; the decision's text, the answer's
    # material and the report say which mechanism the bench result supports and who tied it; "What first place rests
    # on" also gives a reader's statements kept on a tied sentence under another mechanism (SPEC E11, A2, E12;
    # 2026-11-30).
    # 29: a literature search shows what it found. With no number it returns the 8 its description gives (5 until
    # now, while the description said 8); the text of a search is not cut at the limit for other results (3,500
    # characters), in the thread that ran it and in its role's write-up, so every paper it returned is read (SPEC E13,
    # A3, 2026-11-30); past 12,000 characters a search is cut between two papers and the rest are named. The threads of
    # twelve other stages run through the same code (dossier, check, investigate, chase, linkage, revise, circuits,
    # refine, drylab, experiment, therapy, novelty): their numbers do not move here, short of S5 and said so in E13,
    # and are owed at the merge (the user's decision there). A conference's check threads read a search the same way
    # and have no number. The scout and the debates are shown the papers they were shown before.
    # 30: the findings of the second whole-branch review that the rules already covered (2026-12-07). Four texts
    # shown to a role end at a sentence and say how many sentences are left out, where they were cut with no word of
    # it: the seating call's summaries and reasons, a write-up's thread answer, and the seated mechanism's summary
    # that every role is shown (SPEC A2, A3, C5, Q7). A role's own text in the decision still keeps whole sentences
    # within its limit with nothing said (Q7). Rows the forms did not expect are read or said, never dropped in
    # silence: a second row for an entry at seating and for a mechanism and aspect in a reader's write-up keeps the
    # first and is named in an objection; ids in one string (when ids are all it holds) or in lower case are read; a
    # reading that is no word of the form is kept as silent and named; a basis the PI wrote in one string is read as
    # its names, and one off the list or written as a record leaves its reason (A2, A4, A6). The challenger's positive
    # control may be any test in its material, and its numbers are checked against that material (A5). A revised
    # answer takes the place of one first-pass answer and no more (A7). "This run cannot say whether one is reported"
    # is no hedge where the decision says so (A7, Q9). Three sentences say what happened: no advocate gave "a passage
    # found in a paper" as a clinical response (Q9); a reader whose reading of the bench note has no found passage, in
    # any write-up, is named where the line said no reader read the result (E12); the sentence beside an entry's
    # place says what its verdict rests on, a passage only where the entry keeps one (A8). The comparator reader's
    # prompt names no number of groups (A4). A role's results of exactly 120,000 characters fit (A3). The stop
    # notice's reading (JSON counts as an answer only as an object or a list holding one, L3) is the LLM layer's and
    # holds for every stage's one-off calls: no other number moves.
    # 31: four rules worded and approved on 2026-12-09, each for a case the second whole-branch review found the
    # rules silent on. At a level top no mechanism leads: the challenger still tests the first-listed, its prompt and
    # its write-up's prompt say which mechanisms are level with it, every text that reports the test says they were
    # level when it ran, and such a decision saves no leader (SPEC A5). A curated lookup (`known_regulators`,
    # `known_pairs`, `receptor_paths`, `gene_diseases`) measured nothing in this study: it grounds no "data for" and
    # no reading from these data and is no positive control, and may say how we know the signal acts there; a search
    # of this run's findings is data for a reading and never a control (A3). A result or finding that a brief or a
    # reading cites from outside its role's material counts as before, and an objection names the id and the role
    # (A3). Of two level at the top, the one named in every asking of first place is first and is listed first,
    # whichever was listed first, once first place was asked again (A7). The four are built on written replies; the
    # nine runs of the sixth re-take were made on 29 and none was run again on 30 or 31.
    "ruled_out": 31,
}
STAGE_VERSIONS.update({
    # 2026-12-15. Combine the tissue-aware runner with the decision trial. Includes the shared paper handling
    # deferred under E13.
    "load": 2, "findings": 3, "dossier": 3, "check": 4, "investigate": 6,
    "chase": 7, "linkage": 3, "revise": 4, "circuits": 7, "refine": 5,
    "drylab": 6, "experiment": 5, "therapy": 4, "novelty": 4, "ruled_out": 32,
})
STAGE_VERSIONS.update({
    # 2026-12-15. Review the premise and sequence of events, give one working explanation or state a genuine
    # tie, and predict the next result.
    "dossier": 4, "check": 5, "panel": 3, "generate": 3, "single": 3,
    "candidates": 5, "scout": 4, "investigate": 7, "synthesize": 4, "critique": 4,
    "chase": 8, "linkage": 4, "revise": 5, "circuits": 8, "refine": 6,
    "drylab": 7, "experiment": 6, "therapy": 5, "novelty": 5, "ruled_out": 33,
})
STAGE_VERSIONS.update({
    # 2026-12-15. Only a matched test can change rank. Preserve answer-check data and resolve sources before
    # publishing reasons.
    "drylab": 8, "ruled_out": 34,
})
# 2026-12-15. Lead with the answer and next test before the full audit trail.
STAGE_VERSIONS["report"] = 2
SITE_VERSION = 9  # 9: visible next test, falsifier and comparison without implying a winner.
# 8: distinguish legacy result collisions instead of resolving by file order.
# 7: tissue comparisons, figure layer, language checks and decision display.
# 6: contrast tables and group order follow the run's disease (fix-group-order, 2026-10-30). 5: circuit figures on a clock face, refuted steps not drawn, signal-only labels, nothing highlighted on open, named JAK-STAT steps drawn; cards follow their steps after a redraw (2026-10-31). 4: "argued against here" in Ruled out; best-guess bars run the right way (2026-10-31). 3: answers show the bet and the runners-up, no "% sure" (2026-10-31). 2: a Ruled out section (2026-10-26). The page builder (scripts/build_site.py, site_template.html, present.py)

# Stages up to the circuits make them; the dry-lab stage regrades them. A change to any of these needs review.
CIRCUIT_STAGES = {"load", "findings", "dossier", "check", "panel", "generate", "candidates", "verify_r0", "scout",
                  "investigate", "synthesize", "critique", "chase", "linkage", "revise", "circuits", "refine", "drylab",
                  "single"}


def version_of(stage: str) -> int:
    return STAGE_VERSIONS.get(stage, 1)


def recorded(chain: list[Path], stages: list[str]) -> dict[str, int]:
    """Per stage, the version a run's output was made with: the newest folder in the chain that has the stage decides;
    no 'stage_version' in its state means 1 (made before versions were recorded); a stage no folder has is 0."""
    out: dict[str, int] = {}
    for d in chain:
        st = d / "state.json"
        try:
            state = json.loads(st.read_text()) if st.exists() else {}
        except ValueError:
            state = {}
        for s in stages:
            if s in out:
                continue
            rec = state.get(s)
            if isinstance(rec, dict) and rec.get("status") == "complete" or (d / f"{s}.json").exists():
                out[s] = int((rec or {}).get("stage_version") or 1) if isinstance(rec, dict) else 1
    return {s: out.get(s, 0) for s in stages}
