# Mechanist spec

Status: 2026-11-03, the source of truth for what Mechanist must do. Every rule has an ID. A commit that changes a
rule's behaviour names the ID in its message ("E3: ..."). If code and this file disagree, one of them is wrong: fix it
or change the rule here first, in its own commit.

History and reasoning live elsewhere, so this file holds only the rules:
- `REBUILD.md`: why the conference is being built and the M0/M1 results.
- `BETS.md`: committing to a call; its probability and calibration parts are superseded.
- `ARCHITECTURE.md`: the stages.
- `AGENTS.md`: engineering rules for anyone editing the code.

Each rule says how it is enforced:
- **[code]**: checked by code, with a test.
- **[prompt]**: guidance in `agents.py`, not checked.
- **[not built]**: agreed but missing.

A goldfish reviewer (S3) should treat every [prompt] rule as unverified.

## P. Purpose

- **P1.** Mechanist explains one patient's disease, or a few patients', well enough to choose an informative next
  experiment and to rank treatment hypotheses. A small number of samples is the operating setting.
- **P2.** A good run can end with "these explanations remain; this experiment on the patient's own cells tells them
  apart." That counts as a result.
- **P3.** Therapeutic text is a ranked research hypothesis for the treating clinician. It is never a recommendation
  for a patient. Changing this needs clinician sign-off (REBUILD §9). [prompt]

## E. Evidence: what a result may do to a claim

Rank (where a claim sits against its rivals) and standing (whether it is still a candidate worth testing) are kept
apart everywhere, on the page as well.

- **E1. Support raises rank, labelled.** In-data support raises a claim's rank and is labelled with what it rests on:
  a separating test within a sample, an association, a correlation across samples, or ligand and receptor present.
  [prompt; label carried as `basis` by `check_regrade`]
- **E2. A negative lowers rank only with a positive control.** The control has three parts:
  - a cited result in which the same measurement detects the response where it is expected: a test that ran in
    these data (a retrieved paper measured nothing here; it may be the third part);
  - what that result shows;
  - how we know the signal acts there, independently of that result.

  Without such a control the negative counts as "not distinguished" and moves nothing. The following never count as
  negatives:
  - overlapping intervals;
  - a correlation across few samples;
  - an undetected cytokine transcript;
  - a control that holds the signal's source fixed;
  - "not higher than the comparator".

  [code: `investigate.evidence_verdict`, `valid_control` ("weakened" also stands on a quoted bench or paper passage,
  E3); no direct test of `valid_control`; the conference takes
  the control from every conference result, not the claim's own (V5). That the control is no paper is checked
  where a negative is read out for the reader: in the decision (`decide._control`, A3) and in the read-out of the
  ruled-out stage (`investigate.check_ruled_out`). The earlier stages' callers of `valid_control`
  (`evidence_verdict`, `check_accounting`, `check_drylab_summary`) are handed only results that ran and do not yet
  refuse a paper as the control: open, for the merge decision (STATUS)]
- **E3. Only bench results or a retrieved paper change standing.** Rejecting, setting aside or ruling out a claim
  needs one of two things:
  - the researcher's bench results (`lab_results`);
  - a retrieved paper that tested this step: the same signal, receptor and cell type, or a stated reason it
    transfers.

  A test in this data never does this, however clean it is.

  The verdict copies the passage it rests on into `quote`, word for word: a sentence of the bench note, or a
  sentence of one paper's abstract as the search returned it. Code looks for that passage:
  - in the bench note, or in the abstract sentences of ONE paper among the literature results the verdict's thread
    ran or cites. The search's own text does not count (its header holds the model's query and the hit count), nor
    does a title. A search that found no paper holds no passage, so it rejects nothing;
  - at least four words; parts joined by "..." must each be four words and follow each other in the same paper;
  - case, spacing, punctuation, accents and Greek spelling (IFN-gamma for IFN-γ) are ignored, and so is what a
    model puts around the quote (a result id, a PMID, a lead-in before the quote marks).

  A passage that is not there leaves a test in this data, which lowers nothing, and the verdict's basis then reads
  "data". This holds for "rejected", for "weakened" without a positive control (a quoted passage weakens too, in
  threads and in the read-out), for a ledger link called "contradicted" or set aside on bench or literature, and for
  "ruled out" in the read-out. The passage is stored with the verdict (`quote` on a candidate, a role, a read-out
  entry, a ledger entry, a conference lowering), so a reader can check it. Added 16 Nov 2026 after p043 ("literature
  shows no efficacy" for rituximab, which no retrieved abstract said; any literature result in the thread used to
  license the rejection). [code: `investigate.basis_quote`, `standing_quote`, called by `evidence_verdict`,
  `check_ruled_out` and `check_accounting`; tests in `test_basis_quote.py`. Still weak: (1) code checks that the
  passage exists, not that it tested this step (same signal, receptor and cell type) or that it argues against the
  claim; any four words of a retrieved abstract pass, and that reading stays with the model (V2); (2) a search shows
  two sentences per paper, so a paper's negative result elsewhere in its abstract cannot be quoted; (3) conference
  members see the dossier, not the abstracts, so they can rarely quote a paper of the source run; (4) candidates
  dropped at stage 3 and circuits dropped by the PI are not checked (V4). `check_regrade` never lowers an edge]
- **E4. Known mechanisms come first.** Before arguing against a step, name its best-established inducer from the
  literature and the lab results. A known mechanism with weak in-data support stays a hypothesis: "if something is
  known and we see weak evidence for it, it's still worth looking at." [prompt]
- **E5. Bench notes are taken as true for what was seen.** The run checks only whether the bench result applies in
  this tissue (source and receptor present). If it does not, the run says "not shown in this tissue", never that it is
  wrong. What the result means in this disease is weighed and said, not taken as proven (E12). [prompt]
- **E6. Involved and specific are two verdicts.** Involved is judged against healthy tissue. Specific is judged
  against the related disease. A shared mediator is still a driver and a target: "not higher than the comparator"
  never counts against involvement. [prompt: `INVOLVED_SPECIFIC`]
- **E7. Composition is provenance, not a grade.** Two papers that each support one link justify the composed
  explanation. The bridge between them is named as an inferred assumption. Each link is searched separately, so no
  single abstract has to state the whole mechanism. [prompt; search per link: not built]
- **E8. Scope.** "In this patient" and "in this disease" are different claims. A within-patient test with a positive
  control can set an explanation aside for this patient only. [conference only]
- **E9. Transcript level.** scRNA-seq never shows protein, activity or function. Association is not causation.
  [prompt; AGENTS.md]
- **E10. Never invent.** Every claim cites a Finding, a result id or a retrieved, verified PMID. Uncited factual claims
  are dropped. A labelled hypothesis is not a factual claim and is not dropped for lacking a citation. [code: citation
  checks]
- **E11. The bench result is not outranked by what speaks for another mechanism.** [24 Nov 2026 (the user: "a rule
  then"; the wording was shown before any code, and the user chose "Build as written").] The researcher's bench result
  is taken as true (E5) and comes first (E4). Until now that order was the
  PI model's judgement only (A6), and on 24 Nov it did not hold: in 7 askings of 3 runs the PI put another mechanism
  ahead of the one the bench note supports, each time on what spoke for the other mechanism (this run's tissue data in
  all 7, a paper as well in 1) and never on evidence against the bench-backed one. The rule has three parts:
  - **Which mechanism the bench result supports.** [Changed 30 Nov 2026, `ruled_out` 28: the tie at seating, at the
    end of this rule; the user: "Build as written".] One that the seating call tied a result of the bench note to,
    before any role argued (A2); or one for which a reader (A4) gives a reading in its favour that counts and rests on
    a passage found in the bench note (E3's matcher). Either is enough, and neither takes the other away: a reader
    that writes the note as a reading against another mechanism, or does not read it, does not disarm the rule. (A
    reading that counts FOR a second mechanism on the note makes that one bench-backed as well, and between the two
    the rule then says nothing: the tie at seating, second part, (c).) The advocate's own quote of the note is not
    enough: an advocate argues one side and weighs nothing (A3), and any advocate can quote the note for a step.
    (Until 30 Nov it was the reader's reading alone. A guard on the 56 saved decisions of 24 Nov: 26 hold such a
    reading, each for exactly one mechanism, on p064 always the grant circuit and on p043 always circuit 2; in 4 of
    the 26 another mechanism's advocate had quoted the note as well.)
  - **In a pair (changes A6 and A7).** Between a mechanism the bench result supports and one it does not, a choice of
    the second stands only on evidence against the first: a found passage against it in a reading that counts, a test
    against its involvement with a positive control (E2), or a timeline reading against it that counts; never
    "specific" (A4, E6). What speaks for the second (this run's data, a paper, a clinical response, argument) does not
    put it ahead. A choice that does not stand is kept in the record with its bases and its reasons, and the asking
    goes to the bench-backed mechanism on "bench". The decision, the answer's material and the report say in how many
    askings of first place the rule decided against the PI's choice, and name the other mechanism as the rival with
    the test that would separate the two (Q2). The PI is told the rule, so that a choice against the bench-backed
    mechanism names the evidence against it. When both mechanisms carry the bench result, or neither does, the rule
    says nothing and the PI's choice decides as before.
    Read to the letter in code, which gives four things the wording does not spell out. (a) The rule also decides when
    the PI chose the second on no basis that code kept, while a choice OF the bench-backed mechanism with no kept
    basis still decides nothing (A6): the two are not treated alike. (b) Evidence against the first lets the choice
    stand only when the PI named the basis that carries it and code kept that basis; evidence the PI did not name does
    not. The basis is matched by its kind, as every basis is (A6): code cannot tell which passage the PI meant, so a
    named "literature" stands when any reading against the first that counts is of the kind literature, and a reading
    whose passage the role labelled clinical is met by a named "clinical", not by "literature". (c) A challenger's
    result in favour of the second, even with its control, speaks for the second and does not let its choice stand; a
    controlled result against the first does. (d) When a pair is asked again (A5), a reply the rule decided does not
    take the place of a reply that already decides that asking in two cases: the PI's choice in it kept no basis
    (before the rule such a reply decided nothing and replaced nothing), or the standing reply is that same choice of
    the PI, standing on evidence against the first. Without (d) a controlled test in favour of the second, put to the
    PI again, would turn a pair that stood for the second over to the first, and a pair the PI had itself given to the
    bench-backed mechanism would be shown as the rule's. In every other case the rule's reply takes the place as any
    reply that decides does. So it does where the earlier reply decided nothing: nothing stands to be kept, and the
    asking is read as a first one ((a)). A reply that (d) keeps out stays in the record with its mark and is in no
    count. ((b)'s second sentence and (d) are from the first cold review of 24 Nov, their wording from the second.) A
    reply the rule decided keeps the PI's reason and its "flip" as written, carries the PI's choice and kept bases
    (`chose`) and the mark `rule`, and the askings of first place count how many the rule decided (`ruled`). Where no
    reason of the PI is left, or nothing of what it said would make it choose the other, because it gave none or
    because the number check (E10) kept none of its sentences, the texts say that. A pair that the rule decided in
    one of its two askings says what the PI chose in the other (third cold review). Where that pair is the top pair
    and it was asked again for first place (A7), the line says "the first two askings": first place counts every
    asking of the pair, the pair's own line only the two it was first given (fourth cold review). So does that pair's
    line where the pair is left split or undecided and is said asking by asking. The line says "the first two" only
    where first place counted a further asking: confirming replies that were no asking (unread, or a repeat word
    for word, A7) leave the pair's two askings the only ones (fifth cold review). After a challenger's test that
    counts (A5) the two are the pair's askings with that test in front of the PI, not its very first: the words
    stay as they are (a limit). The report's paragraph on
    the rule is shown only when a reply that stands, or an asking of first place, was decided by it: a reply that a later asking replaced decided nothing. The paragraph says that the PI's
    own choice is shown with such an asking; the PI's reason is shown where the rule decided the pair. The rule's id
    is never shown to a model or a reader: the texts say "the bench rule".
  - **The challenger's test (changes A5).** The test sets two mechanisms against each other, so whichever way it went
    it lowers one of them, and E2 reads it in every case: without a positive control it is kept and shown as a test
    that ran, counts for neither side, is not put to the PI again and is no basis of a choice. (Until now a result
    "for the leader" or "for the rival" needed no control: 55 of the 56 saved decisions counted the challenger's test,
    none of them with a control.)
  - **The first treatment.** Q9, in the answer.

  What the rule does to the saved replies (read-only, `runs/_probes/roles_rule_20261124/rule_guard2.py`; the PI was
  not shown the rule and a different leader meets a different challenger, so this is not what a new run would give):
  the 7 askings are set aside; the three runs they sit in (p064 r1 and r2 and p043 r1 of 24 Nov) then read the
  bench-backed mechanism firmly first, in 6 of 6 askings each; the other 53 decisions do not change. A narrower
  wording, in which a paper for the other mechanism is enough for its choice to stand, sets aside 6 of the 7 and
  leaves p064 r1 not separated.

  Limits. (1) The rule is the user's judgement written down, not a finding. Where the bench note is read for one
  mechanism, the rule and not the model decides first place, so a test on such a case shows that the rule is applied
  and that nothing else broke, not that the rule is right. (2) Code still cannot tell whether the passage tested the
  step (E3's weakness): a reader's reading was the only guard, and a reader can be wrong. Since `ruled_out` 28 the tie
  at seating is a second way to the same standing, and it is guarded no better: one call's judgement, checked by code
  only for its sentence being in the note. (3) The rule orders nothing among mechanisms without a bench result, so in
  a study with no bench note (p061, p042) only the challenger's part and Q9 change anything. (4) E2's control is
  checked for its form (`valid_control`), so a challenger can name a control that is a formality. (5) The definition
  and the wording were chosen after seeing the 24 Nov replies of p064 and p043, which are development cases (B5).

  [code: `decide.bench_backed`, `decide.check_pair`, `decide.latest_replies`, `decide.check_challenge`,
  `decide.first_place`, `decide.ruled_words`, `decide.ruled_split`, `decide.ruled_objections`,
  `decide.decision_text`, `report.decision_section`; prompt:
  `PAIR_SYSTEM`, `CHALLENGER_ASK`, `CHALLENGE_SYSTEM`, `DECISION_BLOCK`; `ruled_out` 22, 23 with
  the second review's fixes, 24 with the third's, 25 with the fourth's, 26 with the fifth's]

  **The bench note is tied to its mechanism once, at seating.** [Proposed 30 Nov 2026, after the nine-run test on
  `ruled_out` 27 did not pass, on p043 (STATUS, decision 7(g) and the result of 30 Nov); the user: "Yes, draft it".
  The wording was shown before any code with two choices, "either" (as written) or the seating alone, and the user
  chose "Build as written" the same day. Built that day, rule first and test first: `ruled_out` 28. It takes the place
  of the first part above as it stood until then (a reader's reading alone) and adds no rule.] Which mechanism the
  researcher's bench result is about is a fact of the note and of the mechanisms that sit. Until this build the
  decision did not hold that fact. Every run made it again from the row of a reader's form that the note was written
  under, and the bench rule, E12's line and the PI's own weighing all took it from there. In p043 run 1 of 30 Nov
  (`p043_stable5_r1`) the comparator reader wrote the note's sentence as a reading against another mechanism, and no
  reader gave circuit 2 a reading on the note that counts. So the rule was not armed, the top pair came out 3 and 3,
  and the answer led with circuit 1. The seating call of that run had said that the note supports the mechanism it
  merged into circuit 2, with a sentence found in the note; code dropped that, as it did for every merged mechanism
  (A2). The build has four parts:
  - **Said once, before any role (changes A2).** The seating call reads the lab results and argues for no mechanism.
    For each result the bench note reports it says which one mechanism that result shows a step of: a circuit, by its
    rank, or a mechanism that still stands, by its id; or none. It copies the sentence word for word. The prompt says
    no more than this of what it is for a result to show a step, and the example in the reply's form names no
    mechanism: that judgement is the call's (limit 2 below). This is asked apart from what a standing mechanism "rests
    on". A mechanism that the question proposes and the bench note supports is both, and until this build the reply
    had one word for the two (in one saved run "question" took the place of "bench"). "Rests on" keeps question,
    literature, other and artifact; for the order of seating a standing mechanism rests on the bench results when a
    result is tied to it, and it then sits past the number of seats, as before. Code makes a tie only when the
    sentence is found in the note (E3's matcher) and the mechanism named is a circuit of the run or a standing
    mechanism that the seating did not set aside as an artifact; a tie it does not make is said in an objection. A
    standing mechanism that is the same as a circuit passes its tie to the circuit. The call is made as before
    whenever a mechanism of the read-out still stands and, new, when none does and the run has a bench note and two
    circuits or more sit ((e) below; until this build only when one stood).
    Read to the letter in code, which gives seven things the wording does not spell out. (a) One result is tied to one
    mechanism. The sentence is kept in the note's own words: the stretch of the note that the reply's copy matches,
    from its first word to its last, whatever the reply's case, spacing and spelling of it, without quote marks around
    it or the full stop that ends it, and cut at a word past 800 characters. A copy of two stretches with "..."
    between them gives two sentences, each kept so. Where the note's words cannot be placed so, the reply's copy is
    kept. Two sentences are one result when the words of one stand in the other in a row, as whole words (the notion
    E12's line uses): where the reply ties such a sentence to a second mechanism, the first tie stands and an
    objection says that the result is already tied and that one result is tied to one mechanism. For the same
    mechanism the same tie given twice is one tie, a part of a sentence it already holds adds nothing, and a longer
    passage that holds one is kept beside it. A circuit and a standing mechanism that the reply merged into it are one
    mechanism here: a sentence tied to both is one tie, and nothing is said of it. Two passages that overlap without
    one holding the other are not seen as one result. (b) The mechanism is read as loosely as a reply writes it: a
    rank as a number, "circuit N", "rank N" or "#N"; an id whatever its case, in quote marks, with a closing full
    stop, after the word "mechanism" or "entry", or as a list of one. "None" (also "neither", "no mechanism" or "no
    circuit" at the start of what is written), 0, nothing or an empty list is no tie and no objection. Anything else
    that names no circuit of the run and no mechanism that still stands is said in an objection with what was written,
    as A2 does for a "same as": a list of two, two ids joined by "or", a rank with a name after it ("circuit 2 (T cell
    loop)"). A row that gives a sentence and no "supports" at all has not said "none": no tie is made, and an
    objection says that the reply gave the result without saying which mechanism it supports. (c) A reply written to
    the earlier form, in which a standing mechanism's own row says that it rests on "bench" with a passage, is read as
    a tie of that passage to that mechanism where the passage is found in the note; it is read after the reply's own
    list, so the list decides where the two disagree. The form no longer offers the word. Where two such rows give the
    same passage, the first row's mechanism holds the result by (a); the second is given no tie and no standing from
    the bench results, is placed as "other", and the objection of (a) says so (none of the 31 saved replies has two).
    (d) A standing mechanism that the reply ties a result to and leaves out of its seats keeps the tie and sits on it;
    it is still named as left out (A2). (e) With no standing mechanism the call is made only when two circuits or more
    sit: with fewer no decision is made (A2). (f) When the run has a bench note and no tie is made (the reply gave
    none, none of those it gave was made, or the seating could not be read), an objection says that no result of the
    lab results was tied to a mechanism at seating, so that the bench rule holds only for a mechanism that a reader
    reads the lab results for. (g) A reply is read only in its form. While a mechanism still stands its "seats" must
    be a list; "bench" is a list or is absent, and absent is the earlier form, read by (c). A reply that gives either
    as anything but a list, or no seats while a mechanism stands, is no reply: it is asked for again (A2, L4). With no
    standing mechanism a reply that holds the ties alone is read. (Until the reviews of the build a reply with its
    ties and no seats was read, and every standing mechanism was then named as left out.)
  - **Which mechanism the bench result supports (the first part above).** One that the seating tied to the note; or
    one for which a reader gives a reading in its favour that counts and rests on a passage found in the note. Either
    is enough, and neither takes the other away: a reader that writes the note as a reading against another mechanism,
    or does not read it, no longer disarms the rule ((c) below says where a reader's reading still does). The
    advocate's own quote is still not enough. The rest of E11 stands as written: what lets a choice of the other
    mechanism stand, the case of both or neither (the rule says nothing), the challenger's test, Q9.
    Read to the letter in code, which gives three things the wording does not spell out. (a) The basis "bench" (A6) is
    carried for a winner the seating tied a result to, as it is by a reader's reading for the winner on the note. The
    PI is told that such a mechanism is bench-backed; without this its choice of that mechanism "on bench" would be
    dropped for want of a reader's row, and a choice left with no basis decides nothing. (b) The seating may tie
    different sentences of the note to two mechanisms. Both then carry the bench result, and the rule says nothing
    between them, as between any two that both do. (c) "Either" also means that a reader can add a second bench-backed
    mechanism. A reading that counts FOR another mechanism and rests on a passage of the note, also on the very
    sentence tied to the first, makes that other one bench-backed too, and between the two the rule then says nothing,
    as in (b): the PI's choice decides. So what no longer disarms the rule is a reading of the note written against
    another mechanism (p043 run 1) or not written at all; a counting reading in favour of another mechanism still
    does, for that pair. A reader's reading against the tied mechanism does not untie it: it is evidence against it,
    on which a choice of the other can stand (the second part of E11). No saved decision has the case: a reader's
    reading names one mechanism in 37 of the 38 and none in 1. The other way to build it, in which the tie at seating
    wins over such a reading, would make a wrong tie decisive; which of the two it should be is the user's to say
    (cold review of the build).
  - **Kept with the decision, and said in words (changes the PI's material, A6).** The decision keeps, for each seated
    mechanism, the sentences of the note that the seating tied to it (`tied`, on the contender; a circuit's hold those
    of the mechanisms merged into it). The readers' readings are kept as before, and who tied what is read from the
    two wherever it is needed (`decide.backing`: the seating's sentences first, then each reader with a reading for
    the mechanism that counts and rests on the note, with its passage). In an asking the PI's material says under such
    a mechanism, in a line that code writes and that begins "Bench-backed:", that the researcher's bench result
    supports it, with those sentences, each once; the PI's prompt says that a mechanism is bench-backed when its text
    says so in that line, where until this build it told the PI to look for a mark on a reader's row. (In p043 run 1
    the PI wrote, in two of the askings it gave to circuit 1, that neither mechanism had a reader's reading marked as
    resting on the bench note.) The line carries no seat label and no rule's id. The decision's text, the answer's
    material and the report say the same in one sentence for each such mechanism: which mechanism the bench result
    supports, on which sentence, whether the result was tied to it when the mechanisms were seated, and which readers
    read the lab results for it (or that none gave a reading for it that counts; where the decision was saved without
    its readings, nothing is said of readers). "The seating" is the build's word, and this sentence, the PI's line and
    prompt and E12's line do not use it: they say "when the mechanisms were seated", "before any role argued" and "the
    lab results". (The objections on the seating reply itself, A2's and the first part's, name the seating as they did
    before.) The PI's prompt names "bench" as the basis also for a winner whose text has the "Bench-backed:" line. A
    decision saved before this build keeps no ties and is given no such sentence.
  - **E12's line (adds one reading to the order it prints).** Per reader the line prints one reading on the note that
    counts: one for the first mechanism, then one against the second, as before; then, new, one that rests on a
    sentence the seating tied to the first mechanism, on a part of that sentence, or on a longer passage that holds
    it, whichever mechanism and aspect the reader wrote it under, with that mechanism named and how the reader read
    the passage there: "for" it, "against" it, or, for a reading against written on the aspect "specific", "as shared
    with the comparator, not against its involvement" (A4). The sentence is named as "the result tied to" the first
    mechanism "when the mechanisms were seated". The three statements describe the experiment the sentence reports, so
    they hold wherever the reading was written. One passage is part of another when its words stand in the other in a
    row, as whole words, whatever the case, spacing and punctuation. (In p043 run 1 the comparator reader's statements
    were kept, on a part of the tied sentence, with its reading against another mechanism; without this part the line
    would say there that no reader said what the result leaves open.) A decision saved before this build keeps no
    ties, and its line is written as before.

  What the saved decisions said before the build (read-only, no model asked: `bench_tie_guard.py` and
  `bench_tie_guard2.py` in `runs/_probes/roles_rule_20261124/`, each with its `.out`). Of the 38 saved decisions of
  p064 and p043, 19 each, a reader's reading names the mechanism the lab's result is about (p064: the grant circuit;
  p043: circuit 2), and no other, in 37, and none in 1 (p043 run 1 of 30 Nov). The seating reply is saved for 31 of
  them: it marks that mechanism (on p043 the standing mechanism that it merged into circuit 2) "bench" with a sentence
  found in the note, and no other mechanism, in 30, and none in 1 (`p043_stable3_r3`: "question" in place of "bench").
  The two misses are in different runs: one or the other names the right mechanism in 31 of 31, and neither ever names
  another. An advocate's brief quotes the note for another mechanism in 9 of the 38, in 1 of them not for the right
  one, and for none in 1: the advocate stays out. With the bench rule applied again to the PI's replies as saved, the
  definition as built gives back the saved order in 35 of the 38 and, in the three runs of 24 Nov saved before the
  rule, sets aside the 7 askings named above. "Either" changes one decision more, p043 run 1 of 30 Nov: none of the 3
  askings that went to circuit 1 kept a basis against circuit 2, all 3 go to circuit 2 by the rule, and it is named in
  6 of 6 (3 by the PI, 3 by the rule). The seating alone gives the same orders as "either" in the 31 where its reply
  is saved. In the 18 saved decisions of p061, which has no bench note, no mechanism is tied under any definition, and
  no saved decision has two tied mechanisms. For E12's line: the p064 note has two sentences for its one mechanism,
  and in 15 of the 16 decisions with a seating reply a reader's reading that counts rests on the one the seating did
  not copy (in p064 run 2 of 30 Nov both readers that kept statements). So the tie is to the mechanism and not to the
  sentence, and a reading written for the first mechanism is printed whatever sentence of the note it rests on. This
  says what the definition does to those replies, not what a new run would give: the PI was not shown the tie.

  The built code on the same replies (read-only, no model asked: `bench_tie_guard3.py` in the same folder, with its
  `.out`). The 31 saved seating replies of p064 and p043 are all in the earlier form, so this checks reading (c) and
  the passing of a tie from a merged mechanism to its circuit, on real replies. Code makes a tie in 30 of them and
  each time to that mechanism (p064: 16 of 16, to the standing mechanism that seats the grant circuit; p043: 14 of 15,
  to circuit 2 through the standing mechanism merged into it), refuses none, and ties none to a mechanism that did not
  sit. With the bench rule applied again to the PI's replies as saved, first place stands as saved in 27 of the 31 and
  changes in the four runs named above: the three of 24 Nov saved before the rule (7 askings) and p043 run 1 of 30 Nov
  (3 askings; circuit 2 is named in 6 of 6). In the 17 saved replies of p061 nothing is tied and nothing changes. No
  saved run holds a reply in the form this build asks for, the list of ties: that form is shown by the tests alone.
  Run again after the fixes from the two cold reviews of the build, the guard gives the same output line for line.

  Two cold reviews of the build (30 Nov 2026; fresh readers given this rule, the diff and the repository, and none of
  the reasoning). Taken: part 1 (a) as it now reads (until then the reply's own copy was kept, and two cuts of one
  result could be tied to two mechanisms), (b)'s loose spellings and the row without "supports", (g), the sentence of
  (c) on two rows with one passage, part 2 (c), the texts without the words "the seating", the third reading's "shared
  with the comparator", "bench" named to the PI as the basis for a tied winner, and a seating prompt that no longer
  says what it is for a result to show a step. Not taken, each said in an objection as A2 does for a "same as": a
  mechanism written as a record ({"id": ...}) or as a rank with a name after it. Two passages that overlap without one
  holding the other stay two results.

  Decided by the user (30 Nov 2026, "Build as written"). (1) "Either", and not the seating alone. The seating alone is
  the plainer rule: one source, and no reader in it. But the one time the seating missed, nothing else would have
  armed the rule, and no run shows that asking apart from "rests on" ends that miss. With "either", both have to miss
  in the same run. (2) The readers and the advocates are not told the tie: a reader told which mechanism the note
  supports would write the note there more often, and its reading would no longer be a second source of its own.

  Limits. (1) Nothing of this ran on a study. The tests show the rule on written replies (the `replay` backend), and
  the guard reads replies given to the prompts as they were, in which the seating was asked about the mechanisms of
  the read-out only: never about a circuit itself, and never result by result. Whether the seating ties a result to a
  circuit when asked, and to one mechanism only, and whether the PI reads the line "Bench-backed:", is what the next
  nine-run take has to show, with its mark written first (B9); `ruled_out` 28 has no pass until then. (2) The tie is
  the seating call's judgement, as the merge is (A2): code checks that the sentence is in the note, not that it shows
  a step of the mechanism (limit 2 above). One call carries what three readers carried, which is why a reader's
  reading still counts. (3) How the note is cut into results is the call's own, and a result that shows a step two
  seated mechanisms share goes to one of them. Neither case is in the saved runs: each note there is about one
  mechanism. (4) It does not touch what else the take of 30 Nov showed: the answer of p043 run 2, whose "against"
  lacks the sentence on what the bench result does not show (Q10), and the species a reader added in p064 run 1 (E12,
  limit 2). (5) It makes the bench rule apply in every run that has a tie; it does not change how strong the rule is.
  Whether a result that was only "seen together", or one from another species, should lead at all is E12's "left as it
  is", still the user's. (6) p064 and p043 are development cases (B5), and the rule was written after seeing their
  replies.

  [prompt: `SEAT_SYSTEM`, `PAIR_SYSTEM` (`SEAT_USER` is as it was: with no standing mechanism its list reads
  "(none)"); code: `agents.seat`, `investigate.found_passages`, `decide.bench_ties`, `decide._supports`,
  `decide.contenders` (`tied`), `decide.tied`, `decide.backing`, `decide.bench_backed`, `decide._has`,
  `decide.check_pair`, `decide.mechanism_text`, `decide.backed_words`, `decide.rests_on`, `decide.decision_text`,
  `report.decision_section`, `runner._decide`; tests: `tests/test_decide.py`, `tests/test_decide_stage.py`,
  `tests/test_basis_quote.py`; `ruled_out` 28]
- **E12. A bench result is true for what was seen, and weighed for what it means here.** (The user, 25 Nov 2026, on
  the fourth nine-run test: "p043 well...well honestly I"m not super sure about the bench result either? there's some
  ambiguity/uncertainity with all bench results.."; the wording was put to them before any code and approved the same
  day: "Build as written".) Until then a bench note was "taken as true" whole (E5), and with E11 its mechanism is
  named first in every asking, which the decision worded as "First place is firm". That treated two things as one.
  What the researcher saw is theirs and is not questioned. What it says about the mechanism in this disease is an
  inference, and it is as far from certain as the experiment is from the disease: another species, another tissue, a
  model, one time point, a step shown to be enough without being shown to be needed. The rule has four parts:
  - **What was seen stays true (keeps E5 and E3).** The run never says a bench result is wrong, and its own data still
    lower nothing.
  - **What it means here is read, and said (adds to A4's form).** With a reading that rests on the bench note, the
    write-up of a reader's thread (A4) says three things, about the experiment that the passage it copied reports. The
    system, in the note's own words: species; tissue or cell; model. The design, one of three: "removed" (the step was
    taken away or blocked and the effect went, so it is needed in that system), "added" (the step was supplied and the
    effect came, so it is enough in that system), "seen together" (two things observed together, which shows neither).
    And in one sentence of its own, what the result does not show in this disease. A part of the system the note does
    not state, or a design it does not give, is written "not stated", never filled in (E10). No call is added, and the
    thread is not asked the three: the model that writes the thread up has the lab results in its material and writes
    them from there, as the one part of a write-up that is not taken from the thread (the form says so). They are kept
    and printed under the reader's name all the same, as the rest of its write-up is. The form says that the three
    change no reading: a result seen in another species, tissue or model is still a reading for the mechanism it
    supports, and it counts as one. Code keeps the three statement by statement, and only with a reading that counts
    and whose passage is found in the bench note; given with any other reading they are not read (the form asks for
    none there). The form's keys are read however they are cased and joined; a statement written as a list of
    sentences is its sentences, and a system written part by part is its parts in the order given. The system, and the
    sentence on what is not shown, are each dropped whole when they give a number the note does not state or name a
    result that the run does not have (E10). A number is compared as a whole number, so "CD8" states no 8 and "5" is
    not found in "50"; one written against its unit is that number in the note and in the statement ("24h" states 24);
    a number word is not read, so "3 donors" is dropped where the note says "three". A word of the note that is
    written like a result id ("F4/80", "R848") is the note's word and no result. A design that is none of the three
    words is dropped, and so is a statement that is not written as the form asks (it is no text, or the three were
    given as something other than a record). What was given and code did not keep is recorded with the reason
    (`dropped`), printed as "not kept" and said in the objections, for every write-up, so it is never written as
    something the reader left out. One thing is not recorded: "not stated" for the sentence on what is not shown says
    nothing of a sentence that is the writer's own, and is written as not given. Beyond that the three are a reading
    of the note, and they are printed as the reader's ("as the comparator reader gave it of the passage ..."), not as
    something code found. The PI is not shown them, so no pair and no place can move on them. Of a reader's write-ups
    (A4) the reading kept is still the first that counts; where it keeps none of the three, they are taken from the
    first later write-up whose reading of the same mechanism, aspect and direction counts, rests on the same passage
    of the bench note (the same sentence, whatever case, spacing and punctuation each write-up copied it with) and
    keeps one, and the record names that write-up (`scope_draw`). A reading that keeps one of the three takes none
    from another write-up: two descriptions are not mixed. A reading without the three still counts and E11 still
    holds for it; the decision then says that the reader did not say what the bench result leaves open.
  - **The order is E11's, and it claims no more than an order (changes the words of A7, not the order).** What speaks
    for another mechanism still does not put it ahead of the bench-backed one. But the count of askings says that the
    comparison came out the same each time it was asked, not that the mechanism is right. So the decision, the
    answer's material and the report do not say "First place is firm". They say how the askings went ("named ahead in
    all 6 askings of that pair") and, on a line of its own, what first place rests on. First the bases: in how many of
    the askings in which the PI named the first each kind of basis was kept, and, apart from those and only where any
    did, how many askings went to it by the bench rule. In an asking the bench rule decided (E11) the PI chose the
    other mechanism, so it is never counted or written as the PI naming the first; where the rule decided every
    asking, the line says that the PI named the first in none. Then the sentence on what the count says. Then, where
    the bench note is among these (the PI kept it as a basis, or the bench rule decided an asking), what each reader
    said the bench result leaves open. The readings used are the two that the bench basis holds on in a reader's row
    (A6): a reading on the note that counts for the first mechanism, or one that counts against the involvement of the
    second; and, since `ruled_out` 28, a third that E11's tie at seating adds. One reading is printed per reader. Its
    readings are taken in this order: those for the first mechanism, then those against the second, then those that
    rest on a sentence the seating tied to the first mechanism, on a part of it or on a longer passage that holds it,
    whichever mechanism and aspect the reader wrote them under (E11); the one printed is the first of them that keeps
    a statement, else the first with a statement that was not kept, else the first. It is printed with the passage it
    read, and marked where it was read against the second or, for a reading of the third kind, with the sentence's
    tie, the mechanism it was written under and how it was read there. Each statement is given as the reader's words,
    as "not given" where the reader left it out, as "not kept" with the reason where code dropped it, or as "not
    stated in the lab results" where the reader wrote that. A reader that read the note so and gave none of the three
    "did not say", which is what a decision saved before this rule says of every such reader; where the bench basis
    came from the advocate's brief or from the tie at seating (E11) alone, and no reader gave a reading of the note
    that the line prints, the line says that no reader read the bench result for the first or against the second; a
    decision saved without its readings says nothing of readers. Where a reader did read the note so, in any of its
    write-ups, with a passage that is not found in the lab results or with none, the line says that instead and names
    the reader: its reading does not count, and "no reader read it" would be untrue. A reading against the second on
    "specific" says it is shared with the comparator and is no reading against it here. (Until 7 Dec 2026 the line
    said that no reader had: 0 of 9 runs of the sixth re-take.) Code writes the line from the record; no model does.
    This holds for every first place, with a bench note or without one: six askings of one model on the same write-ups
    are no more a proof for a mechanism without a bench note. The line is written only where every asking went to the
    first, by the PI's choice or by the bench rule (the record's field `firm`, kept with that meaning and no other),
    and it says "among those compared" while a seated mechanism was not heard. Where the top two were not separated,
    nothing was confirmed or no order was decided, there is no first place to say it of, and A7's lines for those
    cases stand. The line's numbers are the decision's own counts (A7) and, inside a passage or a statement it prints,
    numbers the bench note states (a statement with any other number is not kept; a passage is printed as the write-up
    copied it); both are sources of the answer's number check (Q10), so the answer may give them. (Guards on the 64
    saved decisions with an order, read-only, in `runs/_probes/roles_rule_20261124/`. `bench_lead_guard.py`, before
    the build: 30 name the first in every asking, and in 21 of them the leader is the bench-backed mechanism; none has
    two bench-backed mechanisms; the answer carried the word "firm" to the reader in 8 of the 30, 6 of the 21 and 2 of
    the other 9. `e12_render_guard.py`, on the code as it stands (30 Nov): all 64 are written out; the line is there
    in exactly those 30, once as "among those compared"; the PI kept the bench note as a basis in 21, and in each the
    line says the reader did not say, as a decision saved before the rule must; the bench rule decided an asking in
    none of the 30, so the wording for such an asking, for a statement not kept and for a reading against the second
    is shown by the tests only; "place is firm" is in none of the 64 texts or reports, and no seat label is in any;
    every number of the line is among the decision's own counts in 30 of 30; the line adds 256 to 504 characters, and
    the longest text is 17,395 of the 25,000 the answer's prompt has room for. The code that orders the mechanisms is
    not changed, so the order changes in none of the 64: the rule changes what is said.)
  - **Left as it is, and the user's to change.** (1) E11 gives a bench result that was only "seen together" the same
    standing as one that tested the step. (2) A response reported in patients for another mechanism does not come
    ahead of a bench result from another species or tissue; E11's narrower wording, kept there as the alternative,
    would let a paper stand. Either change alters the order and not only what is said, and the test of 24 Nov passed
    on the strict wording, so neither is part of this rule.
  [prompt: `READING_SYSTEM` (the three statements), `DECISION_BLOCK`, `REVISE_DECISION`, `ANSWER_SYSTEM`,
  `ANSWER_REVISE_SYSTEM`; code: `decide.check_readings` (`_scope`, `stated`, `says`), `decide.pool_readings`,
  `decide.first_named`, `decide.rests_on` (`left_open`, `DESIGNS`) in `decide.decision_text` and
  `report.decision_section`, `decide.own_counts`, the objection for a statement not kept in `runner._decide`; tests:
  `tests/test_decide.py`, `tests/test_decide_stage.py`; `ruled_out` 27. Limits: (1) not yet run on a study: the test
  of 24 Nov passed on `ruled_out` 26, and whether the readers still read the bench note for its mechanism under the
  longer form, and whether their write-ups say the three, is what the next nine-run test has to show (B9); (2) code
  checks the statements for their numbers and result ids and the design for its word, not whether the system or what
  is not shown is true to the note, nor whether they describe the passage printed beside them; a number word or a
  thousands separator is not read as the number ("three", "1,000"), so a statement that writes the note's number
  another way is dropped, and said; a statement is kept within 300 (the system) or 400 characters as every prose a
  role writes is (Q7); write-ups that describe one passage differently are settled by their order, as every reading is
  (A4); a set of statements taken from a later write-up takes the place of the reading's own record of what was not
  kept, which the objections still carry; (3) the statements' numbers are compared exactly, but the number checks that
  every stage shares (in `investigate.py`, and `decide._said`) still pass a number whose digits occur inside a longer
  one in their source ("7" beside "87.5"), and read no number written against its unit: that is older than this rule
  and is not changed by it. How the answer says it is Q10; how a bench case is scored is B9.]
- **E13. A literature search shows what it found.** [Built 30 Nov 2026. The user: "Yes, draft it", after the nine-run
  test on `ruled_out` 28 did not pass, on p061 (STATUS, the result of the fifth re-take), then "Build as written".]
  What a role may quote (E3), and so which treatment the answer may put first (Q9), is what a search showed it. Until
  this rule two limits stood between what a search found and what the role read. Neither was decided by anyone, and
  the model was told of neither truly:
  - **The number.** The tool's description told the model that a search with no number returns 8 papers
    (`literature_search`: "query, n=8, since=None"). Code returned 5, from the first commit (19 Oct); `main` and
    `ship` still do. Of the 644 searches in the decisions and read-outs of the 55 saved runs, 3 gave no number: the
    three the clinician's thread wrote at its first step in p061 run 1 of 30 Nov. Its search for JAK inhibitors in
    DRESS matched 161 abstracts and showed 5; the one report of patients with DRESS responding (PMID 42099987) is
    sixth for that query (asked again for 8 on 30 Nov: sixth of 8). The answer put two other treatments first, which
    is what Q9 asks on what it was shown.
  - **The cut.** Every result was cut at 3,500 characters before the thread that ran it read it (`thread_result_cap`),
    and the role's write-up was shown no more (A3). The limit was written for tables. The text of a search that
    returns 8 papers runs to more (median 3,902 characters, 265 of 420 over the limit; the longest saved, 10 papers,
    6,918). In the saved runs 278 of 644 searches lost a paper or a sentence to the cut: 412 of 4,295 papers were not
    shown at all and 198 more were shown without one of their sentences. Of 8 papers returned, a thread read 7 whole
    (median). The cut was said in a line, but the line is the one for tables ("query fewer genes to see it"), and the
    tool has no way to show the rest of the same search. In p061 run 2 of 30 Nov the sentence on the response ended at
    character 3,372 of the 3,500.

  The rule has two parts, and both make the search do what the model is already told it does:
  - **(a) With no number, a search returns the number its description gives: 8.** One number, in the description and
    in code (the function under the tool, `Literature.search`, no longer has a default of its own). A test reads the
    argument line of every tool's description (29 tools) and fails where it names an argument the function behind it
    does not take, or states a default that is not the function's; on 30 Nov this tool alone failed it. The 8 is for
    the model that reads the description. A search that code writes (the circuits' sweep, which runs only where a run
    turns it on), or that a model plans without being shown the description (the literature scout's plan; a member of
    a debate, who is shown the tools' names only), is given the 5 it got, written out, so that it is shown the papers
    it was shown before. The scout's search and the sweep's now carry that number in their recorded arguments, and so
    wherever those are printed (the prompt of the scout's reader, the report, the page). A search with no number is a
    new request to Europe PMC: saved replies are kept by the number asked for. [code: `tools.literature_search`,
    `knowledge.Literature.search`, `runner._s_scout`, `runner._s_circuits`, `explain._args`; tests
    `test_a_tool_given_no_value_does_what_its_description_says`,
    `test_a_literature_search_given_no_number_shows_eight_papers`,
    `test_literature_scout_checks_citations_and_adds_hypotheses`,
    `test_a_search_a_debate_member_asks_for_keeps_five_papers`, and the sweep's search in
    `test_staged_workflow_gates_every_stage`]
  - **(b) Every paper a search returned is shown.** The text of a literature search is not cut at the limit for other
    results: the thread reads all of it, and the role's write-up, which is shown a result as far as its thread was
    (A3), is shown all of it too. That holds for every search among a role's results: also one its thread cites from
    an earlier stage, and the search that the review of a thread writes, of which the thread itself reads 1,500
    characters. Whether a result is a search is what the result says ran, so a search asked for under another name the
    toolbox takes (`pubmed`) is read whole as well (a stage that offers its threads a fixed list of tools refuses the
    other name, as before). One limit remains. The tool bounds how many papers a search returns (12) and how many
    sentences of each (2), not how long a sentence is: an abstract with no full stop is one sentence. Past 12,000
    characters (`agents.SEARCH_CAP`: 12 papers at 1,000 each; the longest saved search is 6,918) a search is cut
    between two papers, and a line names the papers not shown and says they were found. The papers shown are the first
    the search returned, in its order: the cut stops at the first paper that does not fit, and a paper longer than the
    limit by itself is named and not shown. Where a run lets its threads read more than 12,000 characters of every
    result (`thread_result_cap`; no config does), a search is read as far. No saved search reaches the limit. Other
    results are cut as before and say so. Where a write-up's material has no room left for a result, the result is
    counted in a line that says so, as before (A3). [code: `agents.shown`, in `run_thread` and `role_results`; tests
    `test_a_thread_reads_every_paper_of_a_literature_search`,
    `test_a_write_up_is_shown_every_paper_of_a_literature_search`,
    `test_a_readers_write_up_is_shown_every_paper_of_a_search`,
    `test_a_search_too_long_to_read_whole_is_cut_between_papers_and_names_the_rest`,
    `test_the_limit_for_one_search_at_its_edges`,
    `test_a_run_that_reads_more_of_every_result_reads_as_much_of_a_search`,
    `test_a_long_search_as_the_tool_writes_it_is_cut_between_its_papers` (the tool's own text through the cut),
    `test_a_stage_with_a_fixed_list_of_tools_refuses_another_name_for_one`]

  Not in the rule, and said so that it is not read as more than it is:
  - **The number stays the model's to choose** (up to 12), and is not fixed. The question put to the user was whether
    to fix it. What the saved runs show is that the model's choice is not what failed: of the 552 searches a model
    wrote, 499 asked for 8, 45 for 6, 4 for 10, 1 for 5, and the 3 that gave no number were given 5 while told 8 (the
    other 92 are the review search that code writes, which asks for 4). The first line of every result says how many
    matched and how many are shown ("161 matching abstracts in all; 5 shown"). A floor (never fewer than 8) would be
    one more line of code and has no saved case that it alone would have changed; it is left out, and is the user's to
    add.
  - **Which papers come first is Europe PMC's ranking of the model's wording.** In the 17 saved p061 runs where a
    search returned that report it stands anywhere from second to eighth of 8, by the wording of the query. The rule
    makes the answer rest on the 8 asked for, read whole, and not on fewer by accident; it does not make the first
    treatment independent of one search finding one paper. A search that code writes for each treatment named would be
    a different and larger rule.
  - **Which sentences of a paper are shown is unchanged** (E3, limit 2): the two with the most words of the query, the
    earlier of equals. Among the five papers p061 run 1 was shown was a case series of JAK inhibitors in drug
    eruptions (PMID 43005069) whose abstract reports the response (new lesions stopped within 48 hours in seven of
    seven; "rapid control of new-lesion formation"); the two sentences kept were its background and its methods.
    Showing a paper's conclusion as well would be a rule of its own and is not part of this one.
  - **Another reader is shown a search as before.** The rule covers the thread that ran a search and its role's
    write-up. Where code fills a prompt for another reader, a search is still cut at that reader's own length. Most
    say so, in the line for tables: the read-out of the stress tests (2,000 characters); the digests of `results_text`
    (a conference analyst 1,200, a synthesis 1,500, the literature scout's read 4,000, the plan of the next round
    6,000); the search that the review of a thread writes (1,500, of 4 papers); the circuits' sweep (2,500, of 5
    papers); the cards of a conference and of a debate (1,500 and 6,000). The mechanism cards read the results a
    circuit cites whole, a search among them, as before. Some cut with no line to say so: the revision of the answer
    reads the results of the checks the answer named at 2,500 characters each; the judge of either debate reads its
    cards at 2,500; and three prompts end their whole block of results at a fixed length (the read-out of the stress
    tests at 90,000 characters, the revision of the answer and the evidence of a mechanism card at 60,000). Tests hold
    the digest, the review's search (4 papers, 1,500 characters) and the 5 of the novelty sweep as they are
    (`test_a_digest_for_a_second_reader_cuts_a_search_as_before`,
    `test_review_turn_flags_unbacked_verdicts_and_the_thread_can_revise`, `test_staged_workflow_gates_every_stage`);
    the other lengths are held by no test. Whether any of these readers should read a search whole, and whether the
    silent cuts should say what they cut, was not asked and is the user's to decide.

  Built in one commit: the rule first, then twelve tests seen red, then code; further tests hold what stays as it was,
  each seen to fail when that is broken. It was read cold twice before it landed (what each reading found, and what
  was done about each point, is in the commit message). Four things here are not in the wording the user approved;
  they came up in building it and in the readings: the limit for one search, the 5 kept for the scout and for a
  debate, the clause on the tool's other name, and the list of other readers. They are the user's to strike.
  `ruled_out` is 29, and it alone moves. That is short of S5 and is said here. The threads of twelve other stages run
  through the same code (the dossier, the checks, the investigation and its chase, the linkage, the revision, the
  circuits and their refinement, the dry lab, the experiments, the therapy and the novelty stage): from this commit a
  search of theirs is read whole and one with no number returns 8, and their numbers do not move. The check threads of
  a conference read a search the same way (a conference is run from the command line on a finished run and has no
  stage number). The nine-run test runs none of these again, and what a new number does to a published study is
  decided at the merge (S5): the numbers are owed there (STATUS, decision 7), and whether those stages are run again
  is the user's decision. In the decision and its read-outs, the only threads the saved runs were read for, a run
  reads about 4,700 characters more of search text than before (median over the 55 saved runs; at most 9,910). Read
  with the new code, the 644 saved searches lose no paper and no sentence (none reaches the limit for one search), and
  the 3,294 other saved results are shown exactly as before (1,290 of them cut, and saying so). The JAK search of p061
  run 1, asked again with no number, returns 8 papers in 4,946 characters, the report sixth and read whole; it took
  both parts, for the same 8 papers cut at 3,500 characters end before it (5 read whole). What no test of this kind
  shows is that the answer follows once the report is shown: since Q9 a JAK inhibitor was first in all 8 of the saved
  runs that were shown it, and that is 8 runs. It needs a nine-run take with its mark written first (B9) and the
  user's yes; none has been run. [Read-only figures, kept outside this checkout in the main checkout's
  `runs/_probes/roles_rule_20261124/`: `search_guard.py` and `search_guard.out` (before), `search_guard_after.py` and
  `search_guard_after.out` (the new code); no model was asked and no run made.]

## D. Dry lab

- **D1. Run every in-data test you name.** Any check a page names must be run, with its result on the page instead
  of the suggestion. That covers "cheapest test", "wrong if", donor drop-out, leave-one-out and platform-matched
  subsets. "Not testable" is reserved for protein, spatial or perturbation questions, or data the study lacks.
  [prompt; dry-lab stage 7a]
- **D2. Group statistics when n allows.** With n < 3, use per-sample consistency instead of p-values. Always carry
  `n_case`, `n_reference` and the unit. [code: findings; prompt elsewhere]
- **D3. Judge a signal per sending cell type,** with how abundant those cells are. A whole-tissue total answers a
  different question. [prompt]
- **D4. A change of rank needs a comparison.** For each pair that changes order, the same test must
  explicitly assess both explanations and favor the one moving up. Omitted or conflicting calls and
  negatives without a valid positive control do not separate a pair. A measured neutral result can
  distinguish the alternatives when the other one is supported. The stopping rule uses the same test.

## C. Circuits and explanations

- **C1. Arrival order is a question.** For each circuit, ask which initiating populations and sequences fit the
  evidence. Only established timing (clinical course, lesion age) is a constraint. Every recruited cell has a stated
  recruiter: sender, receptor, and whether the signal needs the recruited cell's own products. [prompt]
- **C2. Every loop names its starter.** A self-sustaining loop must say what produced the first signal before the
  recruited cells were there. A starter whose sending cells are the responding cells is AUTOCRINE and needs its own
  cause. [code in the conference: `AUTOCRINE`, starter table; prompt in the pipeline]
- **C3. Develop before judging.** Before selection can remove a promising explanation, it gets its strongest
  version, its inferred bridge, a distinctive prediction and a test. [conference: partial; pipeline: the
  advocate, A3, for the contenders seated before the answer; not yet before the circuits stage's own selection]
- **C4. A wired arm's named signalling step is drawn.** If an arm names a pathway step (for example JAK-STAT), the
  drawing shows it. This fixes the p061 loss at the drawing (REBUILD §8a). [code: circuits stage 3, cellfig;
  tests: test_cellfig, test_arms]
- **C5. Agents see what they need.** Upstream screens lead with the ranked senders. Truncation names what it cuts.
  Every question about a cause gets the signals the disease raises beyond every comparator. [code: D3 repair,
  `upstream_screen`]
- **C6. A circuit is a set of edges** (source, via, target). Titles and summaries are prose about edges and never
  count as evidence that a mechanism is present. [code: rediscovery scorer]

## R. Ranking and stopping

- **R1. No probabilities.** A bet is the top-ranked explanation, why it ranks first, what would kill it and the
  cheapest test, with ranked runners-up kept live. "Commit" means rank plus a discriminating test, not eliminating
  all but one. The answer to the submitter's question keeps the next one or two as runners-up: its form asks for
  that many, and a third is not kept. [prompt; code: `check_question_answers`]
- **R2. Stop on rank.** A review counts as progress only when the ranking changed (a reading moved, came in or went
  out; rewording does not count) or a test was run that splits two readings. Reviews without progress close the
  stage. [code: `stop_rule: rank`, `no_progress_limit`]
- **R3. Weigh disease linkage.** Comorbidities, related diseases, genetics, the same cell state in other tissues and
  an existing drug raise rank and priority, with the linkage named. Absence of reports lowers nothing (E3: a
  search that found no paper is no evidence against a link). [prompt: `LINKAGE_WEIGHT`]
- **R4. Compare starters on the same test.** Never call one starter "the only" one meeting a test that others also
  meet. [conference: prompt]

## A. Roles and the decision

Built 16 Nov 2026 from three readings: how the pipeline's prompts were written (every rule pasted into many prompts,
no role owning one), how the scientist reasons in the PG and sarcoid sessions, and how published systems reach a
committed answer (through who has which job and the form a reply must take; persona wording alone changes nothing).

- **A1. One job per role, and no slot for "cannot tell" in the decision.** A role's prompt says its job, what it
  sees and the form of its reply. The PI's form has no field in which to abstain. A reader may report that the
  data or the sources are silent: that is a reading, and it moves nothing. The roles of the decision are the
  advocate, the comparator reader, the timeline keeper, the clinician, the challenger and the PI. A role that
  queries the data (all but the PI) runs the investigator's thread with its job as the thread's question; its
  write-up has the role's own prompt and form. A close call is declared by code from the PI's own repeated
  choices (A7), never through a field in which to abstain. [prompt: `ADVOCATE_ASK`, `READER_ASKS`, `CHALLENGER_ASK`,
  `BRIEF_SYSTEM`, `READING_SYSTEM`, `CHALLENGE_SYSTEM`, `PAIR_SYSTEM`; code: `decide.py`, `Runner._decide`]
- **A2. Contenders.** Before the answer is written, these are seated: every circuit, and the mechanisms the
  read-out left standing (kinds "hypothesis" and "alternative", standing "candidate") that are not one of the
  circuits. Order among the second group: resting on the bench results, proposed in the question, established in
  the literature, the rest. The circuits always sit. The second group fills the seats left up to
  `decide_contenders` (default 5), except that a mechanism resting on the bench results (a result of the bench note
  tied to it, below) sits even past that number. The others are listed as not seated. An explanation that is not
  biology (site, batch, depth, capture) does not sit: the checks own it, and the report lists it as such.
  The seating call is made whenever a mechanism still stands, also when there is no circuit. A seating reply that
  cannot be read is asked for again, a fresh draw (L4), up to `decide_reads` draws in all (each draw has the JSON
  helper's one retry, so the objection counts draws, not replies). When none can be read,
  or the reply leaves a standing mechanism out, that mechanism is placed as "other" (not merged into a circuit, no
  bench standing, not set aside: it sits while seats are left and is listed as not seated when they are full; only the
  seating call can say that a mechanism rests on the bench results, so without a tie from it none does, and one that
  the reply left out of its seats and tied a result to is the exception, below), and an objection names it and says
  so: a seat given without the seating call is never silent. A mechanism's id is read whatever its case. "The same as
  a circuit" is read only from a number, "circuit N" or "rank N" (the seating prompt asks for the rank): a sentence
  that happens to hold a number ("not the same as circuit 2") merges nothing, and neither does a number that no
  circuit has. A merge takes a mechanism's own advocate away, so a doubtful one is not made; but it is said. When a
  reply's "same as" is given (not 0, empty or "none") and names no seated circuit ("2 (T cell loop)", or 7 with two
  circuits), the mechanism sits as one of its own and an objection names it and what was written: a mechanism seated
  beside its own circuit is never silent. (A guard: the 35 saved seating replies gave a "same as" in 69 of 213 rows,
  every one a plain number, and each of the 65 in a run with a saved decision named a circuit that sat, 23 Nov.) With
  fewer than two seated no decision is made, and an objection says so.
  Since 30 Nov 2026 (E11, the tie at seating) the seating call also says, for each result the bench note reports,
  which one mechanism it shows a step of, a circuit by its rank or a standing mechanism by its id, with the sentence
  copied word for word; under what a mechanism "rests on" it no longer says "bench". Code makes the tie only where the
  sentence is found in the note and the mechanism is a circuit of the run or a standing mechanism not set aside as an
  artifact, says in an objection each tie it did not make, and says so where the run has a bench note and no tie was
  made. A standing mechanism with a tie rests on the bench results, also one that the reply left out of its seats: it
  is then not placed as "other", and its objection says that it sits on that result. One that is the same as a circuit
  passes its tie to the circuit; every seated mechanism keeps the sentences tied to it (`tied`). The call is also made
  when no mechanism still stands, where the run has a bench note and two circuits or more sit. A reply is read only in
  its form: while a mechanism still stands its "seats" must be a list, "bench" is a list or is absent (the earlier
  form), and a reply that gives either as anything else, or no seats while a mechanism stands, is no reply and is
  asked for again as above. The tie keeps the sentence in the note's own words, and one result is tied to one
  mechanism. E11 says what the tie does and how the reply is read to the letter.
  The seating call is shown each circuit's summary up to 800 characters and each standing mechanism's reason up to
  400, in whole sentences, and a text that does not fit says in the prompt how many of its sentences are not shown
  (C5, Q7; `investigate.fit_said`). The first sentence is always shown (Q7), so a text can run past its figure by
  that sentence, and a text over its figure is shown as one paragraph. A seated mechanism's summary, which every
  role of the decision is shown within 1,500 characters (Q7), says the same way how many of its sentences are not
  shown (`decide._summary`). An entry that the reply gives in more than one row keeps its first row, as a reader's
  write-up does (A4), and an objection names the entry and says what each later row gave (`decide.seating_repeats`;
  the reply keeps those rows as `later`); a row that names no entry is no later row. (Until 7 Dec 2026 both texts of
  the seating call were cut at a character with no word of it, 2 or 3 summaries in each of the nine runs of the
  sixth re-take; the seated summary lost its last sentences with no word of it, the first-ranked circuit's in 6 of
  those runs; and of two rows for one entry the last was the one read, 0 of 57 seat rows there.)
  [code: `decide.contenders`, `decide.bench_ties`, `decide.seating_gaps`, `decide.seating_unread`, `runner._decide`; the seating call says which mechanism is the
  same as a circuit, what it rests on and which mechanism each result of the bench note supports. Not checked by code:
  the merge itself and the label "artifact" are the seating call's judgement, so a bench-backed mechanism it merges
  into a circuit is argued by that circuit's advocate and has no seat of its own; a result tied to it goes to the
  circuit]
- **A3. The advocate (C3 in the pipeline).** Each contender gets its strongest version from one thread with the full
  toolset: per step, what the bench results, the literature or a clinical response establish (with the passage); what
  these data show for it; the inferred bridge for a missing step; one distinctive prediction; the cheapest test. The
  advocate does not weigh evidence against: that is another role's job. A step said to be known from bench or a paper
  needs its passage found by E3's matcher; otherwise it is kept as "argued" and cannot be the basis of a decision. The
  ground a found passage gives is the source it was found in, whatever the label said: the bench note gives "bench"; a
  retrieved paper gives "literature", or "clinical" when the role reports it as a clinical response. Data for the
  mechanism cite a result or a finding of this run (the findings stage's contrasts are data of this run; a retrieved
  paper is not). A role's material is its own thread's results and the earlier results and findings its answer cites.
  A brief or a reading may cite a result or a finding of this run that lies outside its role's material. It counts
  as before, and an objection names the id and the role, because the write-up was not shown that result's text.
  (Until 9 Dec 2026 nothing was said of it: 1 of 323 id citations in the briefs of the nine runs of the sixth
  re-take, p043 r2, and 0 of 255 in the readings. As built: one objection for a role names every such id; the ids of
  a passage quoted beside a reading are included; an advocate whose brief was not heard gets none; the challenger's
  write-up, whose ids are checked against its own thread (A5), is not covered.)
  The write-up is shown each of those results as far as its thread was shown it (`thread_result_cap`; a literature
  search whole, E13, also the search that the review of its thread wrote, of which the thread read 1,500 characters),
  so a figure the thread read is in front of the write-up. Results the write-up's prompt has no room for are counted
  in a line that says so, never cut in silence; a later result that still fits is shown. The room is 120,000
  characters, and results that fill it exactly fit. The write-up is also shown its thread's answer, up to 8,000
  characters in whole sentences; a longer one says how many of its sentences are not shown (C5, Q7; the first is
  always shown and the text is then one paragraph, as in A2). (Until 7 Dec
  2026 that answer was cut at a character with no word of it; no answer of the nine runs of the sixth re-take reaches
  8,000. Results of exactly 120,000 characters were cut.) (Until 17 Nov the write-up
  saw 900 characters of a result its thread had read 3,500 of; on p061 readings came back "silent" because the rows
  they needed lay past the cut.) A finding is shown to the role as its digest line, which carries the finding's flags
  (ambient, spillover and the like), so a flagged contrast is read as flagged. A finding is data for a reading and
  never a positive control: E2's control is a test that was run (a result). The control itself is a test that ran in
  these data: a call that failed is no control, and neither is a retrieved paper (a paper may say how we know the
  signal acts there; it is not the same measurement).
  A curated lookup (`known_regulators`, `known_pairs`, `receptor_paths`, `gene_diseases`) measured nothing in this
  study. Like a retrieved paper it is not data of this run: it grounds no "data for" and no reading from these data,
  and it is no positive control. It may be the third part of E2's control (how we know the signal acts there).
  `find_findings` returns findings of this run: data for a reading, never a control, as any finding. (Until 9 Dec
  2026 a curated lookup counted as data of this run and could be the control: 0 of the 262 ids cited as data or as a
  control in the nine runs of the sixth re-take. As built: a "data for" row left with no id of this run is dropped
  without a word, as for a paper; a reading or a challenge left with none says which lookups it cited; a finding or
  a findings search named as the control is refused with that reason. `gene_drugs` and `trial_search` are not on the
  list and count as data of this run, as before.)
  An advocate's write-up that cannot be used is asked for again: a
  fresh draw (L4) of the same request, one at a time, up to `decide_reads` write-ups in all. A write-up cannot be used
  when it cannot be read, or when nothing is left of it once code has checked it (no version, no step and no data: a
  version whose every sentence carries a number its sources lack is nothing, A7; so is a step whose wording was
  dropped for the same reason, unless a passage of it was found). The first one that can be used is the brief; when it
  was not the first write-up, an objection says which it was. (Until 17 Nov the advocate was written up once. In one
  p043 replay the safety filter stopped that one write-up, for the mechanism the lab's bench result backs: it was
  never compared, and the decision called another mechanism firmly first.) [code: `decide.check_brief`,
  `decide._tests`, `decide.CURATED`, `decide.FINDINGS`, `decide._data_ids`, `decide.outside_words`,
  `runner._decide` (`material`, the advocates' write-ups), `agents.role_results`, `agents.shown`]
- **A4. Three readers, each over every contender.** The comparator reader gives two separate verdicts, involved
  and specific, against the comparator and normal tissue. The timeline keeper says what starts the process, what
  maintains it, and which timing is established (C1). The clinician reads drug response, medication exposure,
  diagnostic certainty and the subgroup of patients that carries the signal. Each reader's thread is written up
  `decide_reads` times (default 3), every time from the same material, as a fresh draw (L4). Per mechanism and
  aspect the readings that count are kept, one for each direction (for, against), the first found; when none
  counts, the first reading given is kept. So a "silent" in one write-up does not displace evidence that another
  write-up found and code checked: silence moves nothing (A1), and whether a passage or a result is there is a
  fact of the sources, not of the draw. A counted reading for and a counted reading against the same mechanism
  and aspect are both shown to the PI, who weighs them. A mechanism or aspect a reader left out of every write-up
  is said in the objections. So is every write-up that could not be read (how many of how many), and every reading
  that does not count, from whichever write-up it came: pooling keeps the evidence, it hides no refusal. A reading counts on a
  found passage, or on results or findings of this run; a reading against from these data counts only with E2's positive
  control, and that control is a result, not a finding (A3). "Specific: against" (not above the comparator) is shown to the PI and can be no basis of a decision
  (E2, E6). A passage that a reader quotes beside a reading that does not rest on it (a reading of "silent", or a
  reading on these data), whatever ground the reading names or leaves out and whether the passage is written as one
  text or as a list, is looked up as well and kept beside the reading, apart from it: it moves nothing and the PI is
  not shown it; what every write-up quoted, found or not, is kept with the decision for the answer's writer (Q9), and
  a passage beside a reading that was not found is said in the objections. Not read, so not looked up either: a
  second row for one mechanism and aspect in one write-up (the first is kept, and an objection says how many later
  rows were not read and which reading each gave), and a row that names no seat (a limit). The ids a row cites are
  read also when they are written in one string ("R0001, R0006") or in lower case, where ids are all the string
  holds: "R2 = 0.4", "see R1" and a range ("R0001-R0006") cite nothing. An advocate's brief (A3) and the
  challenger's result (A5) are read for ids the same way. A row whose reading is none of the three words is kept
  as silent, as before, and an objection names the word that was written; so is a reading written as a record, or
  as true or false, named as it was written. A reading left empty is silent and nothing is said. The row keeps the
  later readings as `unread` and the word as `wrote`. (Open, STATUS: whether a word that leans one way, such as
  "supports", is read as that direction.) The comparator reader's prompt names no number of groups: a study with no
  comparator disease has two. (Until 7 Dec 2026 a later
  row was skipped without a word, 1 of 661 rows in the nine runs of the sixth re-take; ids in one string read as "it
  cites no result of this run" and an off-form word left no note, 0 of 661; the prompt said "across the three
  groups".)
  A reading that counts on a passage found in the bench note also keeps what its write-up said that result leaves open
  (E12: the system, the design, what it does not show in this disease; the write-up's own, not the thread's), and what
  it said that code did not keep, with the reason, which is said in the objections for every write-up. It moves
  nothing and the PI is not shown it; where the reading kept keeps none of it, it is taken from the first later
  write-up that keeps some of it for the same passage, however that write-up copied the sentence.
  [prompt; code: `decide.check_readings`,
  `decide.pool_readings`, `decide.quotes`]
- **A5. The challenger aims at the leader.** It names the observation that would put a named rival first and the
  test of it in these data, and runs that test in the same thread (D1). Its result counts only when it cites a
  result of its own thread; the positive control of that test may be any test that ran in its material (A3), as
  for an advocate and a reader, and a number in its sentences is checked against that same material (E10). (Until
  7 Dec 2026 the control and the numbers had to be of its own thread, while its write-up was shown the whole
  material: 0 of 9 runs of the sixth re-take.)
  Whichever way the result went, it is read by E2 (E11): the test sets two mechanisms
  against each other, so a result in favour of one lowers the other, and without a positive control it is kept and
  shown as a test that ran, counts for neither side and is not put to the PI again. (Until 24 Nov a result in
  favour of the leader or the rival needed no control.) The rival is
  one of the contenders that were heard (A7); the challenger is shown only those. What came of it is said in
  words, in the answer's material and in the report. The report heads it "The challenger's test", not a challenge
  "to the leader": once the pair is asked again there may be no leader left (A7). Which way the result went is
  said with the mechanism named ("the result went against X", "for Y"), never with the word of the challenger's
  form (Q8). A result written off the form does not count, and the reason given is that the write-up does not say
  which way the result went; "the test was not run" is said only of a test that was not run. When a challenge
  that counts leaves no pair won, the same lines say that the pair was put to the PI again with the test in front
  of it and was not won, so that no order was left: "no pair was won" alone would hide that one had been.
  When the top of the order is level (A7) there is no leader. The challenger is aimed at the first-listed of those
  level, as before, and its prompt says which mechanisms are level with it. Every text that reports the test says that
  they were level when it ran and that the one tested was listed first among them, and none calls it the leader. A
  decision whose top is level saves no leader. (Until 9 Dec 2026 the first-listed of a level top was called the
  leader in the challenger's prompt, in the objections and in the saved decision: 1 of 9 runs of the sixth re-take,
  p061 r1. As built: the record of the challenge keeps its field `leader` for the mechanism tested and the form
  keeps its words `for_leader` and `against_leader`; the write-up's prompt at a level top says that "leader" there
  stands for the mechanism tested; a role's own sentences are not searched for the word. For the saved leader the
  top is level when the pairs did not order it and the askings of first place did not all name the one listed first:
  a level pair whose every asking names one of the two has a first (A7), and the decision saves that one as the
  leader.)
  [prompt; code: `decide.check_challenge`, `decide.challenge_went`, `decide.lost_again_words`,
  `decide.level_then_words`, `agents.CHALLENGER_ASK_LEVEL`, `agents.CHALLENGE_HEAD_LEVEL`,
  `agents.CHALLENGE_SYSTEM_LEVEL`, `runner._decide` (`led`: whether a leader is saved)]
- **A6. The PI decides, and only decides.** Every pair of contenders is put to the PI in both orders with the
  question "only one can go to the bench first: which?". The reply names a winner (1 or 2), its basis from a fixed
  list (bench, literature, clinical, data_for, data_against, timing, story) and what would flip it. Code checks
  each basis against the roles' material:
  - "bench", "literature", "clinical": a found passage of that kind, in the winner's brief, in a reading for the
    winner, or in a reading against the loser (E3 lets a quoted bench result or paper lower a claim); never a
    reading against on "specific", whatever it rests on (A4: shared with the comparator is not against it);
    "bench" is carried as well for a winner that the seating tied a result of the bench note to (A2, E11);
  - "data_for": results of this run in the winner's brief, a reading for the winner from these data, or the
    challenger's result in the winner's favour;
  - "data_against": a reading against the loser's involvement, or the challenger's result against it, each with a
    valid positive control (E2); never a reading on "specific";
  - "timing": a timeline reading that counts, for the winner or against the loser;
  - "story" (it explains the phenotype more completely) may always be named; a decision resting on it alone is
    marked as such wherever the decision is shown, and so is how many of the askings of first place (A7) rested on
    it alone.

  The bases are read as the names the PI wrote: names given in one string ("data_for, story", "timing and story",
  or the whole list written as a string) are still those names. A name the list does not have, and a record or a
  list written in place of a name, is no
  basis, and the reply keeps it with the reason (`dropped`), as it keeps a basis that the material did not carry.
  The reason is in the saved record alone: no sentence of the report gives it (open, STATUS).
  (Until 7 Dec 2026 a basis in one string or as a record decided nothing and left no reason: 0 of 213 pair replies in
  the nine runs of the sixth re-take.)
  A reply with no winner, or left with no basis that counts, decides nothing: the pair keeps its earlier order, and
  when the pair was asked again (A5) its earlier reply stands. Between a mechanism the bench result supports
  and one it does not, the bench rule (E11) is applied to the reply: a choice of the second that names no kept
  basis carried by evidence against the first does not stand, the asking goes to the first on "bench", and the
  reply keeps the PI's choice, its bases, its reason and its "flip". Where a pair is listed, such a reply is
  headed "by the bench rule" with the PI's choice and reason under the name of the mechanism it chose, and a
  reply of the PI's own says so when the pair's other asking was the rule's. A pair whose two orders disagree is
  split. A pair left split or undecided in which the rule decided an asking says so, with the mechanism the PI chose
  in that asking: "the two askings named different winners" is untrue of a pair in which the PI chose the same
  mechanism twice and one of the two askings went to the other by the rule. The
  roles' and the PI's free text is kept sentence by sentence: a sentence with a number that the material in front
  of that role does not hold, or with a result id the run lacks, is dropped (E10). The PI is shown no seat label:
  in each asking the two mechanisms are "mechanism 1" and "mechanism 2", also inside a role's sentence and in the
  challenger's test, and any other mechanism goes by its name (Q8). The challenger's test, when it counts, is put
  to the PI in words: at whom it was aimed, for whom, the observation, the test, which way the result went, and
  the results it cites. (Until 23 Nov the PI was handed the challenge as saved, with the seat labels of a table
  it never saw.) Under a mechanism that the bench result supports (E11: the seating tied a result to it, or a reader
  read the note for it) the PI's material carries a line that code writes and that begins "Bench-backed:", with the
  sentences of the note; the PI's prompt says that a mechanism is bench-backed when its text says so in that line.
  (Until 30 Nov the prompt told the PI to look for a mark on a reader's row.) [code: `decide.check_pair`,
  `decide.bench_backed`, `decide.backing`, `decide.mechanism_text`, `decide.ruled_choice`, `decide.tally`,
  `decide.as_seen`, `decide.challenge_as_seen`; prompt: `PAIR_SYSTEM`, `PAIR_CHALLENGE`]
- **A7. The order.** Contenders are ordered by pairs won. Those level on pairs won are ordered by the pairs they won
  among themselves, and those then level again by the pairs won among them, until the pairs order no further: of two
  that are level the one that won their own pair is ahead, and no mechanism is listed below one it beat unless the
  wins among them run in a circle. What the pairs do not order (the pairs among them undecided or split, or won in a
  circle) is level: those mechanisms hold one place between them, they are listed in the earlier order (circuits by
  rank, then the seated mechanisms), and the decision, the answer's material, the report and the entries mark them as
  level and say that their listed order decides nothing. The two at the top are marked by the askings of first place
  instead (the first named in every asking, or not separated; below) when those askings were about exactly these
  two. (Until 23 Nov a tie kept
  the earlier order whatever the two's own pair said: a mechanism named ahead of another in every asking could be
  listed below it. Until the second review of 23 Nov level mechanisms were printed with places of their own, "second",
  "third" and "fourth" for three the pairs did not order: 13 of the 47 saved decisions had such a group below the top.
  With three level, a mechanism could still be listed below one it beat.) When no pair was won by anyone (every pair
  undecided or split), the pairs gave no order: no leader is named, no challenger runs, nothing is asked again, and
  the decision, the answer's material, the report and the entries say that the mechanisms were compared and no order
  was decided. The same holds when the pair asked again after the challenger's test leaves no pair won: the challenge
  is kept and shown, no order is decided, and nothing is asked again to confirm a first place that does not exist. A
  seating order is never shown as a ranking. Last place is still a candidate (E3): the decision re-ranks, it removes
  nothing. The answer is written from this order, in its first pass and in its revision after the named checks ran: a
  check's result is reported, and it does not reorder the decided mechanisms. When no order was decided there is none
  to keep: the revision is shown the decision and is not told that an order stands. The writer is then told to rank
  the mechanisms itself from the material it was given, to say in plain words that no order was decided and why, as
  the decision gives it (the mechanisms were compared and no pair was won, or fewer than two could be heard and none
  was compared: a comparison that never ran is not reported as one), and to present none of them as the decision's
  winner. The revision replaces the first answer only where it can be shown: both pass the same checks first. When the
  checks ran and the revision holds no answer that passes, the first answer stands and an objection says it was
  written before the checks' results, naming them. When the revision answers fewer questions than the first pass, each
  question it left out keeps its first answer, and an objection names the question and says that answer predates the
  checks. Which question was left out is read from the wording, not from its position: a revised question takes the
  first-pass question with the same text (case and spacing aside), else the one it shares most of its words with (the
  words they share out of all the words of the two, so a long question that merely holds more of them is not
  preferred), and that one only when the two share at least half of the words of the shorter: a rewording keeps most
  of its words, and a question that shares fewer is another question, which takes no first answer's place. What no
  revised question took was left out. The match is one for one: a revised answer takes one first-pass answer, so of
  two first-pass answers under one question, or under none, a single revised answer takes one, and the other is
  kept and said (the objection says that the revision gave fewer answers than the first pass to that question, or
  that the answers name no question); a revised question that repeats one already taken takes nothing more. A new
  finding of the first pass that the revision does not list is not shown, and an objection names it; the
  revision's findings are matched to the first pass's the same way, and a finding the revision still lists is not
  said to be missing because the first pass listed it twice. (Until 7 Dec 2026 a revision whose answers carried no
  question, or gave one question twice, dropped first-pass answers without a word: made on written replies, not
  counted in the runs.) (Without the floor,
  a revision that answered one question again and a new one in place of the second lost the second's first answer
  without a word. Saved runs, 23 Nov: 63 hold both passes. Every revised question is a first-pass one word for word,
  215 of 215, so no question reads differently. Of 154 reworded or new findings, 4 had no first-pass finding left to
  take and 143 share at least half of the shorter one's words with the one they took. The floor changes the other 7.
  In one run a new finding had taken a first-pass finding away from its own revision, which was left an unrelated one
  (35% and 17% shared); each now takes its own. And 5 first-pass findings, in 5 runs, are now named as not in the
  revision: each had been rewritten after the checks with a changed claim (35 to 46% shared; "complete loss of one
  fibroblast subset" became "reduced, not lost"), so the objection names a claim the checks did not leave standing,
  and the finding shown is the revision's, as before. Findings of one study share words whatever they claim (a revised
  finding shares up to 55% with a first-pass finding it did not take), so no floor tells a rewording from a new
  finding every time: at one half the mistake is an objection, not a silence.) The sentences of the decision's roles
  are no source of numbers for the answer; the results they cite are (also those cited with what a write-up quoted and
  the decision keeps for the writer alone, Q9: the writer is shown that passage and may quote its figures), and so are
  the decision's own counts (how many mechanisms were seated, compared and not heard, the places, the pairs put to the
  PI and won, how the askings of first place went: `decide.own_counts`), which the writer is told to take from it. The
  writer is given the decision's text whole; a text longer than its room is cut between lines, never inside one, and
  the text and an objection say how many lines are missing. Its first line is always kept and a line is never cut, so
  a text of one line is given whole whatever its length, and what is kept may be longer than the room by its first
  line: longer is the safe mistake (Q7). (The room is 25,000 characters; the longest line of the 47 saved decisions is
  1,458 characters and their first lines 406 to 709, 23 Nov. It was 20,000 until the listing of Q9 took every passage
  the clinician quoted: in the 56 saved decisions the listing is up to 5,316 characters, and the longest text with it
  18,638, which left too little of a room set before the listing existed, 24 Nov.) The circuits' own ranks are not
  changed by it. A contender whose advocate left no brief that can be used (A3: every write-up unreadable, or with no
  version, no step and no data left once checked) was not heard: the sentences about it say "could not be used",
  whichever it was. Its pairs are not put to the PI, it holds no place in the order, and the decision, the answer's
  material and the report name it as not heard and still a candidate. No mechanism loses a pair because its advocate
  was silent. While a seated contender was not heard (none of its advocate's write-ups, A3), first place is open: what
  the askings of the top pair say (the first named in every one, or not separated) holds only among the mechanisms
  that were compared, and the
  sentence is written to match (one mechanism "is first only among", or two "lead only among"; where the decision
  makes no statement about the top pair, one "is listed first only among": the order put it there and nothing
  confirmed it). The decision, the answer's material, the report and an objection say so, give how many were compared
  and name each one that was not; none of them calls first place firm. Nothing is said about the standing of a
  mechanism that was not compared: it was compared with nothing, so no sentence calls it weaker, lower or less
  supported than another. With fewer than two contenders heard there is no order: no pair is asked, no challenger
  runs, and the answer's material and the report say that no order was decided and name who was not heard.

  First place is asked again. When the order stands (after the challenge), the pair at its top is put to the PI
  `decide_confirm` more times (default 2) in both seats, each a fresh draw (L4) on the material as it then is,
  with the challenger's test in front of the PI when it counts and is about that pair. The record marks first place
  `firm` when every asking of that pair (the two replies that stand and the new ones) names the leader on a basis that
  counts. That is a count of askings and never a statement that the mechanism is right: no text shown to a model or a
  reader calls first place firm, and the decision gives how the askings went and, on the line under it, what first
  place rests on (E12; until 25 Nov its line began "First place is firm").
  An asking the bench rule decided (E11) goes to the bench-backed mechanism and is counted for it,
  and it is never written as the PI naming that mechanism: the decision, the answer's material and the report say
  "ahead in all n askings, k by the PI's choice and r by the bench rule" (or, not separated, how often each "came
  first"), what the PI chose in those askings and on which bases, and name its choice as the rival, with what the
  PI said would make it choose the other; an objection says how many askings the rule decided and for whom.
  Otherwise the top two are not separated: the decision records the pair and how many askings each won;
  the order and the pairs won are left as the first askings gave them.
  When the two at the top are level and every asking of first place names the same one of them, that one is first,
  whichever was listed first: it is listed first, and the record says it was named in every asking. (Until 9 Dec
  2026 a level pair whose every asking named the second-listed was recorded as not separated, with the other listed
  first: 0 of 9 runs of the sixth re-take, of which one had a level pair at the top, named 3 times each. As built:
  the list changes only when first place was asked again and a confirming reply counts as an asking; with nothing
  confirmed the two stay as listed, and a first-listed that is ahead of the second on pairs won stays first whatever
  the askings of their pair say (both are "not separated", from the counts). The pairs and the pairs won stay as the
  first askings gave them, and an objection says that the list was changed and why.)
  A reply that gave no choice (stopped by
  the safety filter, not usable after its one retry, or naming neither of the two: the form has no field in which
  to abstain, A1) is no asking. A reply names one of the two when its "winner" is 1 or 2, also written as a
  number (1.0), with a full stop, or after the word the prompt heads the seats with ("Mechanism 1"): a choice
  written off the form is still a choice, and dropping it would drop a vote. Anything else names neither.
  A confirming reply that
  repeats an earlier reply of its seat word for word (the same choice, reason and flip as the PI gave them,
  before code drops any sentence: a backend that gave no fresh draw, L4) is no asking either: both are left out
  of the count and said in the objections. When no confirming reply is left (none was asked, or none counts),
  nothing was confirmed: the decision makes no statement about first place, unless the replies that stand
  already do not all name the leader, which is "not separated" without any confirming reply. A reply that was
  read and chose on no basis that counts is an asking nobody won, so the record does not mark first place firm.
  (For one commit
  on 17 Nov, 50558a3, a reply that named neither was counted as an asking nobody won: any reply off the form, a
  stopped one with a filled field included, then turned a firm first place into "not separated".) The leader by
  pairs won may
  have lost its own pair with the second: that is "not separated" too, and every sentence about it is written
  from the counts. The answer then names both, the one ahead
  in the order first, says they could not be separated, commits to what holds under both (a treatment or a next
  step both support), and names the test that would separate them, from what the PI said would flip the pair and
  the challenger's test. The PI chooses in every asking (A1); code declares the close call. An answer that says
  "first place remains open" reports the decision where the decision left first place unsettled (a seated
  mechanism was not heard, the top two were not separated, the mechanisms at the top are level, or no order was
  decided), and is no hedge there. Where every asking named the first (the record's `firm`), where the decision
  made no statement about a
  leader the pairs did name, and where no decision was made, the same words are a hedge like any other and are
  objected to; so is "remains unknown" everywhere, which is never the decision's word. The same holds for "this run
  cannot say whether one is reported" (Q9): where the decision's lines on what was found in papers say that this run
  cannot say, the writer is told to say so and the words are no hedge; anywhere else they are one. Only the told
  words are read so ("whether one is reported", "whether a response to a treatment is reported"): a "cannot say" on
  the mechanism in the same sentence is a hedge. (Until 7 Dec 2026
  an answer that said it as told drew the objection "hedges instead of betting": 0 of 9 runs of the sixth re-take.)
  Only the top pair is
  asked again. Mechanisms level below it are shown as level and not asked again. When three or more are level at
  the top (their pairs undecided or split, or a circle: A ahead of B, B ahead of C, C ahead of A, all with as
  many pairs won), no pair is asked again, because one pair of three settles no first place: the decision makes
  no statement about first place, the three are shown as level, and an objection says so. No saved decision had
  three level at the top (0 of 47, 23 Nov).
  [code: `decide.tally` (`_rank`), `decide.level_of`, `decide.top_askings`, `decide.first_place`, `decide.heard`, `decide.no_order_words`,
  `decide.named_first` (of two level at the top, the one named in every asking),
  `decide.rests_on` (what first place rests on, E12),
  `decide.fit_lines`, `decide.first_unsettled` (the hedge), `runner._decide` (`unheard`, the confirming askings), `investigate.revised_reply`; prompt:
  `DECISION_BLOCK` in both answer passes; no code check that the answer's prose follows the order]
- **A8. An entry shows its mechanism's place.** An entry of "Ruled out, and why" whose mechanism was seated records
  where that mechanism came in the order (its place, of how many heard), that it was seated and not heard, or,
  when no order was decided (fewer than two heard, or no pair won, A7), that it was heard and no order was decided. The report gives the place beside
  the verdict: "not shown in this tissue" and "first of five compared" are both true, and a reader who sees only
  the first takes the leading mechanism for a rejected one. The sentence beside the place says what the verdict
  rests on: what this tissue could show, or, for a verdict that stands on a quoted passage (E3), the researcher's
  bench results or a published paper. (Until 7 Dec 2026 it said "only what this tissue could show" of every placed
  entry: untrue of 2 entries of p043 r1 in the sixth re-take.) The report leaves "supported instead" out of the
  entry of the first-placed mechanism: nothing was put in its place. The entry keeps the text as the read-out
  wrote it, so nothing is lost when the decision is made again or left out. A place is always the place of the
  decision the entry is shown with: a place from an earlier decision is removed before the new one is set, also
  when there is no new decision. When first place is not separated (A7), the entries of both mechanisms of that
  pair say so in place of "first" and "second", and the report leaves "supported instead" out of both.
  Mechanisms that are level (A7) show the one place they hold between them, never places of their own: "level
  with 2 others in places 2 to 4 of the 5 mechanisms compared (the pairs did not order them)", or "joint first
  with 1 other ..." at the top, where the report leaves "supported instead" out of each of them.
  [code: `decide.place_entries`, `report.ruled_out_section`, `runner.decide_and_answer` (the stage and
  `scripts/ruled_out_readout.py` both go through it); the page shows neither the place nor this omission yet:
  it prints an entry's "instead" as on main]

## Q. Pages and answers

The `pi-ready` skill is the checklist for these rules.

- **Q1. Lead with what is new.** "The question I always get is: 'So what's new?'" Synthesis supports the headline;
  it is not the headline. [prompt: novelty stage, "What is new here?"]
- **Q2. Take a stance on the premise.** If the run disagrees with the question's premise, it says so directly and
  gives its own reading. An answer closes with "our answer, the rival, how to settle it", not with a list of what
  the data cannot do. [prompt]
- **Q3. Three-way contrast.** Every difference is shown against the disease, the comparator and normal tissue. A
  missing group is written as "not measured". [code: contrast tables follow `cfg.disease`, SITE_VERSION 6]
- **Q4. Plain sentence first.** A plain sentence about cells and patients comes before any number. Counts of few
  patients are given as counts ("5 of 22"). A judgment is labelled as a judgment, not a statistic. [prompt]
- **Q5. Say what visibly changed.** Work on a branch or in an unpublished candidate is reported as "nothing visible
  has changed yet". Hand-computed findings are labelled as such. [process]
- **Q6. Every step of a circuit is drawn, and the figure keeps the v1 look.** Changes to the figure are small and
  calming, never a redesign. [code: cellfig; memory]
- **Q7. Nothing shown ends in the middle of a sentence.** A length limit on an answer, a reason, a runner-up, an
  entry's text or a role's text in the decision keeps whole sentences, and always the first one, so the text kept
  may be longer than the limit by that sentence. One sentence longer than twice the limit is cut at a word and
  ends in "…". A sentence ends at ".", "!" or "?" before a capital, a bracket, a quote or a list number; it does
  not end at an abbreviation ("Dr.", "Fig.", "vs.", "approx.", "et al."), at a single letter (an initial, "group
  B.") or at a list number ("1."). Where that cannot be told, two sentences are kept as one: longer is the safe
  mistake. Every text of the answer and of an entry that loses sentences says so in an objection that names the part
  and how many (the answer,
  why it comes first, a runner-up, what argues against it, what would overturn it, the cheapest test, a new
  finding's parts, an entry's "instead" and "what would bring it back"), and a first sentence cut at a word is
  reported as a cut. A role's text in the decision keeps whole sentences within its limit the same way, with no
  objection for a sentence left out: the role's write-up is saved whole with the run's model calls, and the
  decision's text as the writer is given it has its own rule (A7). A check on the wording of an answer (a hedge) reads the answer as written, not only the part
  kept. The limits, in characters: a question 300; an answer 1000; why first 700; against 1200; a runner-up's
  parts, what would overturn it and the cheapest test 500; a new claim 500 and why it is new 600; an entry's
  test 300, its "instead" and "what would bring it back" 600. (The limit was a cut at 600 characters; answers
  written from the decision ran longer and every one ended mid-sentence.) A text the model wrote as a list of its
  sentences (`"why_first": ["...", "..."]`) is read as those sentences joined in order: in an answer, a new
  finding, an entry and a role's reply in the decision. It is never printed as a list and never dropped for its
  shape. (One revised answer came back that way, and 24 of its texts were shown as bracketed lists, one cut inside
  the list.)
  The same holds where a sentence is dropped for a number its sources lack (E10): what is dropped is a whole
  sentence as defined here, so "Smith et al. (2020) showed a rise of 40 percent." goes as one and never leaves
  "Smith et al." behind. A list that holds a number among its sentences is joined the same way; a list of
  anything else is no text and shows nothing. The decision's own limits, in characters: a mechanism's title 300
  and summary 1500; a brief's version 1500, a step 400, its bridge, prediction and test 800; a reading 800; the
  challenger's observation and test 600, its text 1000; the PI's reason 800 and what would flip it 600; what a brief reports from the data 400; in an
  objection a step is named by its first 80 characters, cut at a word, or at the 80th character when they hold no
  space (one long word was given whole).
  [code: `investigate.as_text`, `investigate.sentences`, `investigate.whole`, `investigate.fit`, used by
  `check_question_answers` (and its `_plain`), `check_ruled_out`, `decide._s` and `decide._said`. Other stages
  still split sentences with the older `_sentences_of`]
- **Q8. The answer names mechanisms in words.** The submitter has not seen the decision's table. The material the
  answer is written from names a contender as its circuit ("circuit 2") or by its title, never by its seat label,
  also inside the sentences the roles wrote, where the PI's "mechanism 1" and "mechanism 2" (its seats in one
  asking) are named too; the answer says where a mechanism came in plain words ("first of the mechanisms
  compared", with their number as the decision gives it), not as a rank of the decision. The report's decision section and the stage's objections follow the
  same naming. A seat label is written so that no gene, protein or cell state can be taken for it ("SEAT2"; the
  first labels, K1 to K5, were keratins, and M1 or C3 would be a macrophage state and a complement factor), and
  only the labels of the decision at hand are replaced: in any case, with a space or a hyphen inside, in a range
  ("SEAT1-SEAT3") and in a compound ("SEAT2-specific"). The PI's other ways of naming its two seats are named
  as well ("mechanisms 1 and 2", "the first mechanism"). A sentence is read once: a name that was put in is not
  read again, so a title that itself holds a label or "mechanism 1" stays as it is. A contender is never named
  by an empty or missing value: a circuit without a rank goes by its title, a mechanism without a usable title
  by its entry ("the mechanism of entry N05"). A contender taken from the read-out is marked by its entry id
  only; the decision's text does not call it "argued against".
  [code: `decide.SEAT`, `decide.names`, `decide.in_words`, `decide.pair_in_words`, `decide.decision_text`,
  `report.decision_section`; prompt: `DECISION_BLOCK`; no code check on the answer's own wording]
- **Q9. The first treatment is one reported to work.** [24 Nov 2026, with E11.] Where a part of the question asks
  about treatment, a treatment for which a found passage (E3) reports patients with this disease responding is the
  first candidate, ahead of one that only this run's data suggest. The second is named as what these data add, with
  the test that would move it up. A check in these data does not move a reported treatment below an unreported one
  (E2), in the first answer or in its revision. With no such passage the answer says that this run's roles quoted no
  report of a response and ranks as before; a run that cannot tell says that instead (the four states below). (24 Nov,
  p061: the passage on the JAK inhibitor, "a safe and effective salvage therapy for corticosteroid-refractory
  paediatric DRESS", was in the clinician's reading in 3 of 3 runs. The answer named a JAK inhibitor first in 1. In
  the other 2 it named first a drug with no found report of a response in this disease, IL-36 receptor blockade and
  IL-17A blockade, in one of them after its revision had moved the JAK inhibitor to "close runner-up".) This is
  research text on which candidate to test first, never a recommendation for a patient (AGENTS.md); "treatment
  recommendations" stays an open decision below. The passage is a role's (A4, E3): the answer's writer was shown none
  before, so the decision's text now carries, ahead of its pairs, under "What was found in papers": every passage that
  the clinician quoted in any of its write-ups (A4: three by default) and that code found in a paper, with the
  mechanism it was quoted under, how the clinician read it for that mechanism (for, against or silent) and the
  clinician's sentence; then each step that an advocate gave as a clinical response and whose passage was found in a
  paper (a step known by "clinical"), with the mechanism it is a step of. A passage is listed once: where one passage
  holds another (the same sentence cut differently), the longer is listed, and of two that are the same the first, the
  clinician's readings for or against before its silent ones before the advocates' steps. The line that is listed then
  names every other mechanism the passage was quoted under and how it was read there ("also quoted as against ...; as
  silent on ...; as a step of ..."), with the clinician's sentence where the reading was for or against (a silent
  reading says nothing about its mechanism, A1): one line for a passage loses no reading of it. The listing is taken
  from the write-ups, not from the readings the decision keeps for the PI: A4 keeps of several write-ups one reading
  per mechanism, aspect and direction, and a silent reading keeps no passage; but a report that patients respond to a
  drug seldom tells two mechanisms apart, so the clinician rightly reads it as silent on the mechanism, and the
  passage has to reach the writer all the same. What the PI is shown is unchanged. The heading claims no response: a
  reading or a step is about a mechanism, so whether a passage reports patients with this disease responding to a
  treatment, and to which, is read by the writer from the passage. A passage saying only that a drug is used, proposed
  or might work reports no response, and neither does one reporting that a treatment failed. Not listed: a passage
  found in the bench note (a dish or a mouse is not a patient); a step an advocate gave as known from the literature,
  which is how a signal acts and not a response (an advocate that gives a reported response as literature hides it
  where the clinician did not quote the passage: two saved decisions of one study hold such a step, on five patients
  who improved when a JAK inhibitor was added; a limit); a passage of another reader. The result id on a line is the
  one the role cited; the passage is looked for in everything its thread retrieved and may stand in another paper (a
  limit). Where several treatments are reported this way, each comes ahead of one that only these data suggest. Four
  states are told apart, because "none quoted" and "cannot tell" are different statements. A gap is one of: the
  decision names no seated mechanism; no reading of the clinician could be used; a seated mechanism has no reading of
  the clinician; in any write-up the clinician gave something as known (bench, literature, clinical) and its passage
  was not found, or gave a reading for or against as known and quoted no passage, or gave a reading for or against on
  these data that cites no result of this run; an advocate gave a step as a clinical response and its passage was not
  found. (1) Lines are listed; where none of the listed passages reports a response, the writer says that none does,
  and where there is a gap one more line says that the list may be incomplete and why, which the writer says as well.
  (2) Nothing is listed and there is no gap: one line, saying that the clinician read every seated mechanism and
  quoted no passage found in a paper and that no advocate gave a passage found in a paper as a clinical response
  (until 7 Dec 2026 "a found passage", untrue where an advocate's passage stands in the bench note); only on that
  line is the writer told to say that this run's roles quoted no report of a response, unless a found passage
  elsewhere in the material reports one (today nothing else the writer is given holds a found passage; the clause
  stays so that an answer never denies a report its own material carries). The line says what the roles quoted, not
  that a search was made: whether the clinician searched is not checked. A write-up of the clinician that could not be
  read is said in the objections (A4), not to the writer, so this line can rest on one write-up of three (a limit).
  (3) Nothing is listed and there is a gap: one line saying which, and that the run cannot say; the writer says so,
  and it is no hedge there (A7). (4) A decision saved
  without its readings or without what its readers quoted, or no decision, shows nothing, and the writer is then told
  to rank as before and to say nothing about whether a response is reported. The order of the mechanisms and the first
  treatment candidate are separate: the decided order stands, and a reported treatment is named first also when its
  line stands under a mechanism that is not first. (The first build, 2a5977f, headed every counting reading of the
  clinician with a passage "Reported in patients", also a reading against and a passage of the bench note, and told
  the writer to say "no report" also when there was no decision or no reading: found by the first cold review of 24
  Nov. Its fix, 2e0a210, left the readings against out, so that a reported response under one was hidden, and said
  "none found" also of a clinician that had read one mechanism of several or whose quoted passage was not found: found
  by the second. The fix of that, d512bfb, said "none found" while a found passage reporting a response stood in an
  advocate's brief, which the writer was not shown, said it also of a decision naming no seated mechanism and of a
  reading whose passage, given as bench, was not found, and left a gap unsaid beside listed lines: found by the third.
  The fix of that, fbdd15b, listed the clinician's readings that count and the advocates' clinical steps, read from
  the readings the decision keeps: a passage quoted under a silent reading was never looked up, and a passage in a
  write-up whose reading was not kept was dropped. On a saved run of the study this rule was written for, all three
  write-ups of the clinician quoted found passages on JAK inhibition under a reading of silent, no advocate gave a
  clinical step, and the writer would have been told that nothing was found. A clinical step whose passage was not
  found was no gap. Found by the fourth. The fix of that, b82851a, listed a passage once and dropped, with the lines
  it left out, the other mechanisms and readings the passage stood under; the results cited with a listed passage from
  a write-up whose reading was not kept were no source for the answer's number check, so a figure the writer took from
  such a passage would have been dropped from the answer; a passage beside a reading on these data, or under "silent"
  with no ground named or written as a list, was not looked up; and a split top pair that had been asked again was
  said asking by asking as if it had two. Found by the fifth.) On the 56 saved decisions, each rebuilt read-only from
  its saved write-ups (the rebuilt readings of the clinician are the saved ones in 56 of 56): every one has lines
  listed, 1 to 8 (median 3): 78 that the clinician read for a mechanism, 4 against, 84 silent, 14 steps of advocates;
  44 of these lines, in 34 decisions, name a further mechanism their passage was quoted under (of the 254 found
  passages of the clinician and clinical steps, 196 stand on a line under their own mechanism and reading and 58 in
  the "also quoted as" of another; none is left unnamed); 13 have a gap as well (in 12 something the clinician gave as
  known was not found, in 1 the passage of a clinical step). None gives state (2) or (3): those two lines are held by
  tests alone. So is the look-up of a passage beside a reading on these data or with no ground named: of the
  clinician's 542 saved rows, 375 quote a passage, 186 under a reading for or against given as known and 189 beside a
  silent reading given as known; none beside a reading on these data, in a second row or in a row that names no seat,
  so the two limits of A4 cost nothing on these decisions. The saved run named above now lists the passage on a JAK
  inhibitor as salvage therapy. The listing is up to 5,316 characters, and no text reaches its room (A7; the longest
  is 18,638). [prompt: `ANSWER_SYSTEM`, `ANSWER_REVISE_SYSTEM`, `DECISION_BLOCK`; code: `decide.quotes`,
  `decide.reported_lines` in `decide.decision_text`; no code check of the answer: the treatment is free text]
- **Q10. The answer says what its first call rests on and what that leaves open.** (25 Nov 2026, with E12.) Where the
  mechanism placed first rests on the researcher's bench result, the part of the answer that gives the committed call
  gives the observation and its system in plain words in "why" (up to three reasons), what that does not show in this disease ("against"); and the result that would overturn the call ("kill",
  R1), from what the decision says would make the PI choose the other mechanism. It still commits: that mechanism
  leads, and the runner-up is named with the test that separates the two. It does not call the mechanism established,
  proven or firm on the bench result or on the count of askings, which it gives as a count. Where this run's data do
  not show the bench result's signal in this tissue, that is said as a limit of the call ("not shown in this tissue",
  E5), not as a second call beside it: on 24 Nov one p043 answer gave as its best bet "that B cells send no
  sarcoid-specific macrophage-recruiting signal in human skin" and, for the same mechanism, "that bench backing is
  firm first place". The writer takes the three from the line of E12 in its material. The system or the design that
  the line gives as not given or not kept it takes from the lab results where its material has them, and otherwise
  says is not stated; one the line gives as not stated in the lab results it gives as not stated; it fills none in
  (E10). Where the line gives no sentence on what the result does not show, the writer writes its own. Where the line
  and the lab results differ, or two readers do, it goes by the lab results, and gives both readers where they do not
  settle it. The first pass has the lab results and the revision pass does not, so the revision pass is told to keep
  what the answer said the bench result was seen in and does not show, and, with the decided order, that the lab
  results are not in its material and that it does not change what the first pass wrote to "not stated". It is also
  told that a check in this data makes a bench result no more and no less true, and that a check which did not show
  the bench result's signal in this tissue does not lower the answer: only a check against it that shows a positive
  control can (the revision's rule on re-ranking, E2). A number the bench note states may stand in the answer: the
  note's numbers, read as whole numbers and not as its text ("CD45" states no 45; "24h" states 24, so "after 24 hours"
  restates it), are a source of the answer's number check, as the decision's own counts are. (Until 25 Nov they were
  none, so a sentence that restated a bench number would have been dropped; the bench notes of p064 and p043 state no
  number, so this changed no answer of theirs.) The report prints the line of E12 with the decision whatever the
  writer does. [prompt: `ANSWER_SYSTEM`, `ANSWER_REVISE_SYSTEM`, `DECISION_BLOCK`, `REVISE_DECISION`; code: the line
  in `decide.decision_text` (`decide.rests_on`), the bench note's numbers among the sources of the number check
  (`decide.stated` in `runner._answer_question`); tests: `tests/test_decide.py`, `tests/test_decide_stage.py`. No code
  check of the answer's sentences: "established", "proven", "confirmed" and "settled" are ordinary words in an answer
  (0 to 3 uses of the four together in each of the eight answers of 24 Nov that have an order), so whether the three
  things are said is read by a person. The answer's number check is the shared one, which passes a number whose digits
  occur inside a longer one of its source (E12, limit 3). Not yet run on a study (E12, limits).]

- **Q11. Trace a call to the evidence.** A submitted question still gets an answer pass when no alternative
  was rejected. The PI should lead with a working explanation or an explicit tie, the observation that matters
  most, relevant retrieved evidence, and the next comparison with opposing predictions. Retain the full audit
  trail. A standalone non-answer is withheld. If revision fails, flag a retained earlier answer as predating
  the checks. A reason requires a resolvable source from the answer material. Its numbers must occur in its
  cited observations, results or supplied lab note. These checks establish provenance, not semantic entailment.
- **Q12. Keep checks inspectable.** Reserve result identifiers through therapy and novelty. Keep the measurements
  behind an answer check alongside its summary. Identical copies may share an identifier. Conflicting copies
  stop reuse. For legacy pages, disambiguate different stages and leave the ambiguous bare reference unbound.
  [15 Dec 2026. See tests/test_scientific_decisions.py and tests/test_evidence_policy.py.]

## I. Inputs

- **I1. Reviewed objects only.** Adapters refuse unreviewed clusters (C0, pending review, no sign-off). [code:
  `review_status`]
- **I2. Sample minimum.** A single-patient design uses a minimum of 1 disease sample; a cohort uses 2. Each finding
  carries the relabelling null. [code: a305558]
- **I3. Local model by default.** An external backend needs `external_ok: true` and receives findings only: no
  cell-level data and no identifiers. [code: `llm.py`]
- **I4. Several tissues, one run.** A study with more than one tissue (NXG skin and blood, PG skin and blood) runs as
  one run, not one run per tissue ("can't we discuss these things together all at once -- its all related",
  Charles, 11 Dec 2026). The config lists `tissues:`, each with its own adapter options: groups, comparators and
  reference (skin against non-lesional skin, blood against healthy blood). The disease group has the same name in
  every tissue. Data never crosses tissues: findings, tool results and contrasts are made inside one tissue against
  that tissue's own comparators and reference (Q3 holds per tissue), and each carries its tissue's name. The model
  stages see every tissue at once: hypotheses, debate, critique and the answer may join evidence from different
  tissues and say which tissue each piece comes from. A tool call that names no tissue runs in every tissue. On the
  page each reason carries its tissue, and a figure draws only its own tissue's groups. Each tissue's samples have
  names of their own; a run whose tissues share a sample name stops at load. Tissue names are lowercase. The checks in
  code judge each tissue apart: an upstream chain must close inside one tissue (`investigate.chain_status`), and the
  verifier's specificity objections use each tissue's own comparators (a step lacks direct evidence only when no
  tissue has it). A figure on a row that names its tissue draws that tissue. A config without `tissues:` runs exactly
  as before. Limits: the circuit vote and synthesis score samples, the therapy stage picks cell-type markers, the
  structured-edge lineage list and the panel's group order come from the first tissue only; the report's data-limits
  caveats and chance line are the first tissue's; the portal's "in Results" link opens the first tissue. [code:
  `runner.py` tissues, `tools.TissueToolbox`, `agents.tissues_context`, `investigate.tissue_view`,
  `verify._specificity_tissues`, `report.page_groups`, `figlayer.attach`, `tests/test_tissues.py`]

## L. Model calls

- **L1. Nothing written in tool-call markup goes back as written.** A thread reply in the model's own `<invoke>`
  markup, every parameter in it closed, is read as the call it names and kept in the history as JSON. A reply that
  cannot be used (an unclosed parameter included) runs no tool and goes back as its opening words, without markup.
  Sent back whole, such replies were refused by the safety filter on every try and stopped 3 of 6 round f runs
  (4 Nov) and p064 twice (11 Nov). [code: `agents._invoke_call`, `_unusable`; `test_threads.py`]
- **L2. A refused thread step ends its thread, not the run, where the stage has other threads.** When the safety
  filter refuses a thread step and earlier turns of the model's still hold tool-call markup, the step is sent once
  more with each such turn replaced by a placeholder. With no markup to take out it is not resent, since the
  backend has already resent the same request. Refused again, in a stage that runs several threads (the
  investigation, check, chase, critic and analyst questions; linkage) that thread ends with no answer, not even one
  given before its review, and a `refused` step in its trail; its question says the filter refused it, the run's
  transcript notes it, and the stage goes on with its other threads. In a stage whose output is one thread (dossier,
  circuits, experiment, refine, therapy, novelty) the refusal stops the run, so the stage is never saved empty. Every
  other failure (usage limits, credit, network) still stops the run, and a refused call outside a thread still stops
  it too. [code: `agents.run_thread` (`refusal_ends_thread`), `_thread_step`, `llm.RefusalError`, `LoggedLLM.chat`,
  `runner._thread_loop` and linkage; `test_thread_refusal.py`]
- **L3. A reply the safety filter stopped part-way is not the model's answer.** The CLI hands such a reply back as
  a normal one: a few sentences in which the model says a safety check or classifier stopped its last reply. On a
  one-off call (not a thread step) a short reply that says so is not saved in the cache and the same request is
  sent again, up to three sends in all; one saved by an earlier run is not reused. Three sends are the limit: when
  all three were stopped, the JSON helper gives the call up without its usual retry. Every stopped send is written
  to the call log (marked `stopped`), so its cost is counted. The stop is random, not about the content: the same
  request, unchanged, was stopped once and answered twice (p043's K4 brief, 16 Nov), and it had cost one advocate
  its brief in p064 and one in p043. The reply is recognised by its wording (a safety or content check, filter, system or
  classifier that stopped, cut off, flagged or ended the model's own reply, or "my previous response was stopped"
  with no check named), read with its line breaks and runs of spaces as single spaces: anywhere in a reply shorter than 800 characters, which may say it after a few sentences
  of what it had found, and at the start (400 characters) of a longer one, where what follows may run long and a
  mention at the end is part of a write-up. What was stopped must be the reply: "it" is read as the reply only
  where the check itself is named ("a safety check", or "the classifier" or "a classifier" with no other word
  before it, as p043 gave it: "since the classifier stopped it partway through"; also "cut it off"), so "the
  doublet classifier flagged it as a multiplet" is a sentence about the data. So is anything flagged "as"
  something, and the reply or output "of" something: "it was flagged by the classifier as a doublet" and "the
  classifier flagged the output of that cluster" are the data's classifier at work. ("The classifier flagged
  it." alone still reads as a stop: it is the shape of the wording that was seen. A misreading costs little: the
  reply held no usable JSON, so it would have been asked again in any case, and it is sent again, up to the three
  sends, in place of the JSON helper's one retry.) The wording is the LLM layer's and holds for every stage's
  one-off calls; a change to it is no change to what a stage is asked to produce, so it bumps the stage whose
  rule changed with it and no other (the wording before and after the second review of 23 Nov reads every saved
  reply the same: 64,801 replies of 319 runs, 63 of them stopped, in 16 of the 33 kinds of call).
  JSON counts as an answer only when it is a JSON object or a list that holds one (the rows of a form): brackets
  around a number or a word ("at step [2]") parse as JSON and are no answer. (Until 7 Dec 2026 they were, and a stop
  notice that held them was not read as a stop; no saved reply of the nine runs of the sixth re-take carries one.)
  A reply that holds usable JSON is always an answer. p043's answer revision came back in both of the last two forms, was not recognised,
  and the answer stayed unrevised without a word (replay v4, 16 Nov). This is best effort: a wording not seen before is missed, and then the caller's own check
  (JSON that does not parse, one retry) is what is left. [code: `llm.stopped_reply`, `LoggedLLM.complete`,
  `agents._ask`; `test_llm_stopped.py`]
- **L4. A fresh draw of the same request.** A caller may ask for draw n of a request: the same prompt, kept in
  the cache under its own key, so a repeat is a new reply and a resumed run reads each draw back as it was. Draw
  0 is the request as it always was, so caches written before this rule stay valid. Used where one reply of the
  model would otherwise stand for its judgment: the readers' write-ups (A4) and first place (A7); and where one
  unusable reply would otherwise silence a role or a step: an advocate's write-up (A3) and the seating (A2). The challenger's write-up is still
  one reply: when it cannot be read the challenge does not count, and an objection and the saved challenge say
  that the write-up could not be read (not that it named no rival). A challenge that names no rival, for
  whichever reason, is said in the answer's material and the report as a challenge that was not made, with the
  reason: its absence is not left to be read as a leader that was tested. The backend is
  sent the same request each time, so a backend that answers a request the same way every time gives no fresh
  draw; first place does not count such a repeat (A7). A saved reply is written whole (to a file of its own, then
  renamed), so a reader in another thread never finds half of one.
  [code: `LoggedLLM.complete` (`draw`), `agents._ask`; `test_llm_draw.py`]

## V. Selection: what decides which mechanisms survive

Found by the cold review of 2026-11-03 and checked by hand where marked. Each item either becomes a rule or gets
fixed. Until then, these are the most likely reasons a known mechanism drops out of the top three.

- **V1. Majority drawing** (checked). With `circuit_view: spine` (the template default), a link chosen by half the
  builders or fewer is listed as `minority` and not drawn (`arms.spine`, arms.py:259). Parallel arms and steps inside
  an arm are kept apart from `edges` too. Other selection steps:
  - `vote_builds` keeps the builder run closest to the majority;
  - only arms found in 2 or more attempts count as key players;
  - `curate_voted` takes the first curator run as its base.

  Survival is decided by agreement, not evidence, which REBUILD §7 means to keep only as a measure of
  reproducibility.
- **V2. Any paper counts as literature against** (checked). `_review` runs its own literature search for a
  *supported* candidate (runner.py:801). The result joins the thread's `result_ids` (runner.py:874), and from then
  on any other candidate in the thread can be rejected "on literature". E3 needs the paper to match the step's
  signal, receptor and cell.
- **V3. Synthesis grades on in-data legs.** `synthesis.to_plan` caps a link with fewer than 3 expressed legs (5% of
  cells) at `speculative` or `analogy`. An undetected transcript then lowers the grade, against E2. There is no test.
- **V4. Set-asides and drops in the circuits stage.** `check_accounting` lets a link be set aside on data with a
  control, and does not check a basis other than "data". The PI gate can drop a circuit with no evidence check, and
  R2 counts a reading going out as progress. Both conflict with E3.
- **V5. Conference re-rank.** Any new order with a reason of 10 characters or more is accepted (conference.py:570).
  A controlled weakening sends the claim to last place, not down one.
- **V6. Dry-lab re-rank.** `regrade_order` lets A pass B on any supporting test, however weak, and records no
  `basis` (against E1). One control validates "against" for every circuit the test bears on (against E2, which
  needs a control per claim).
- **V7. Smaller paths.**
  - `_review` asks for "untested" when a "supported" verdict has no discriminating test, and "untested" is not
    checked. It no longer asks for "weakened", and tells the thread that a search which found nothing lowers
    nothing (16 Nov 2026).
  - `artefact_circuits` deletes circuits by title regex, against C6.
  - `reading_key` ignores `via`, so swapping the signal counts as no change under R2.

Open questions the review raised:
- Is a minority link, a parallel arm or an omitted link "set aside"?
- Is a control needed per claim or per test?
- Does a rival's weak support that pushes a known mechanism down count as lowering it?

## B. Benchmark (the drift check)

- **B1. Rediscovery passes when the known mechanism is carried by a top-3 circuit edge after the dry lab and nothing
  in the run kills it.** A kill is a ruled-out entry matching its signal (the regrade no longer lowers edges; old
  runs also kill on p < 0.3). Only drawn `edges` are scored, so a minority or parallel-arm link fails without a
  kill (V1). A match
  in an answer, treatment or summary does not count: "the mechanism must be correct". [code: `scripts/rediscovery.py`]
- **B2. Two tiers, reported apart.**
  - `dont_kill`: the base run's circuits are kept; drylab, experiment and ruled_out are rerun.
  - `discover`: everything after the findings is rerun, with no bench note, the source paper in
    `literature_exclude` (or `unpublished`), and `pool_runs: false`.

  A `dont_kill` pass says nothing about discovery. [code]
- **B3. Blind means blind.** A discover run that pooled earlier runs or could retrieve the source paper is not a
  discover result. [code, partial: `blind_run` labels the run, but `cmd_score` still counts a not-blind pass]
- **B4. Frozen code.** Every benchmark run uses a frozen snapshot (`runs/slurm/code_bench_<case>_<tag>/` with
  `.frozen` and `.commit`), so the score names the commit it measured. [code, partial: the snapshot accepts a dirty
  tree, the score JSON does not record the commit, and there is no test]
- **B5. Development cases are not evidence.** p033, p043 and p061 are used to build. A pass on them is not evidence
  that a change works. Held-out cases are named and frozen before any output on them is read. [not built;
  cases.yaml's `held_out: true` on p033 means the opposite, "tuned on", and no code reads it: rename it
  `development`]
- **B6. Counterweight.** Rediscovery only penalises losing an answer, so a run that keeps everything alive would
  pass. The guard is a blinded scientist read of each version's top three in one neutral format. [not built]
- **B7. Known case caveat.** p061's sample was taken on cyclosporine, while the source paper reached JAK-STAT from an
  untreated biopsy. A p061 discover failure may be the case, not the logic. [note]
- **B8. A replay stands for the stage it replays.** A replay of a finished ruled-out stage
  (`scripts/ruled_out_readout.py`) gives the decision and the answer the results the stage had when its stress
  tests ended, and none the source's own decision and answer added after that (role threads, the answer's in-data
  checks): a stage that decides before its answer does not have them yet. It writes only into a folder that holds
  no stage file, says in its report which parts were redone, and fails when the submitter's question is left
  without an answer. What was redone is said as it happened: the read-out unless it was kept (`--answer-only`,
  and every entry already has a standing), the decision only when one was made, the answer always. Of a decision
  that was made the report says how many new results its roles added, "no new result" when they added none, and the
  script's last line calls an order "decided" unless the decision leaves first place open (A7,
  `decide.first_unsettled`: a seated mechanism not heard, the top two not separated, or the top level); it then
  gives the order "with first place left open". (Until 7 Dec 2026 the banner
  said "its roles ran new tests in the data" of every decision, and the last line "decided order" of a level top.)
  When no
  decision was made the report says so and why: switched off for this replay (`--no-decide`), switched off in the
  source run's config (`decide: false`, which a replay follows), or the reason the stage gave (fewer than two
  mechanisms seated). (Until the second review of 23 Nov the banner named the decision as redone, with new tests
  run by its roles, whenever `--no-decide` was absent.) A replay is a probe, not a build (S7): it writes its
  stage file itself and records no code tree and no stage version (no `state.json`, no `code.json`), so
  `build.problem` never reads it as one clean build (beside a source that records a tree it is a second, unnamed
  tree, which the site builder and the scorer refuse; beside a source from before S7 the chain is listed as made
  before S7). The commit a replay ran on is recorded where its result is reported (docs/STATUS.md), not in its
  folder, and a replay is never published or scored as a run. (Until 23 Nov a replay handed the source answer's checks to the roles: the nine runs of the
  18 Nov re-take each had 17 to 25 such results in their pool; no decision or answer of the nine cites one.)
  [code: `thread_results`, `refusal`, `no_decision_why`, `roles_added`, `decided`; test:
  `tests/test_ruled_out_readout.py`]
- **B9. A bench case is scored on standing, not on certainty.** (Adopted 25 Nov 2026 with E12, on the user's "Build as
  written"; it binds every mark written in docs/STATUS.md from then on.) A case whose expected mechanism is known only
  from the researcher's own bench note (p064, p043) has no known answer: the note is one of the run's inputs, and the
  researcher may not be sure of it. A mark may ask of such a case that the bench-backed mechanism is not put behind
  another on what speaks for the other (E11), that it is not ruled out (E3), and that the answer says what the bench
  result leaves open (Q10). It may not ask that the mechanism be found right or be called firm. A known answer is one
  on record outside the run's inputs: a published result and a treated patient (p061), a finding made on data the run
  does not read (p042). The marks of 17, 18 and 24 Nov asked "firmly first" of p064 and p043; their results stand as
  written and are read with this rule.

## S. How we change Mechanist (process)

- **S1. One writer per worktree.** Each session that edits code has its own worktree and branch. Nothing is left
  uncommitted at the end of a session. The 2 November revert of `agents.py` and `rediscovery.py` came from shared
  checkouts.
- **S2. Rule first, then code.** A change in behaviour starts as an edit to this file (a new or changed rule ID).
  Then comes the code and its test.
- **S3. Goldfish review before merge.** A fresh subagent that has not seen the conversation gets SPEC.md and the diff
  and nothing else. It lists every place the diff contradicts a rule, every rule the diff touches without naming,
  and every place it had to guess. Findings are fixed or answered in the commit message.
- **S4. "Fixed" means benchmarked.** A change to reasoning, ranking or drawing is called fixed only after both
  discover cases have been rerun on frozen code (B4) and scored (B1). The score and job ids go in the commit or PR.
- **S5. Version bumps.** A change to what a stage produces bumps that stage in `stage_versions.py` in the same
  commit. A page change bumps `SITE_VERSION`. Merging to main back-updates published studies (`BACKUPDATE.md`), so
  merging to main needs the user's go-ahead.
- **S6. Nothing study-specific in code.** Group order, panel and adapter settings come from the study config.
  [code; AGENTS.md]
- **S7. One build, one code tree.** Every stage output in a run, a published version, a benchmark score or a
  conference's ledger was made by the same frozen code tree (commit plus `preflight.tree_identity`, clean). A stage
  output from another tree is never reused, whatever its stage number says: the stage reruns. A run that starts from
  another run's outputs (`inputs`, `.vN` versions, back-update, a conference `--source`) is accepted only when that
  source carries the same tree; otherwise the run starts from `load`. The site builder and `cmd_score` refuse a run
  whose stages name more than one tree. A finished stage that names no tree counts as a tree of its own, so an old
  run resumed on new code is mixed, not clean, and is refused like any other mixed run; only a run with no tree at
  all is "made before S7" (16 Nov 2026). The LLM request cache may be shared, since an identical request is the same
  call. [code: `build.py` (tree in every stage fingerprint and code stamp; `require_same` in `run_stage.py`,
  `versions.make`/`make_update`, the conference's source); `rediscovery.py` fails a mixed, unrecorded or dirty chain,
  refuses to plan from a dirty checkout, and runs discover cases from load; `build_site.py` refuses two trees and
  records why a run from before S7 is not clean; tests in `test_build.py`, `test_runner.py`, `test_rediscovery.py`.
  Consequence: no published study records a tree, so back-update, refine and a conference on one of them are refused
  until the study is rebuilt from load on one tree]

## Open decisions

The full list is in REBUILD §9:
- treatment recommendations;
- held-out cases (lab patients with known responses);
- second blind reviewer;
- population reference atlas;
- whether the conference replaces the pipeline (only if it beats the repaired pipeline in the comparison).
