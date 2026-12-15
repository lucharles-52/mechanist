# Mechanist status, 2026-11-16 (first written 2026-11-03)

This file holds the open threads collected from every Mechanist session before they were archived. Rules live in
SPEC.md; this file lists only work and decisions still pending. Delete an item when it is done.

## Code

- **Branch `ship` (16 Nov 2026, worktree `mechanist-ship`) is the one line to merge.** It is `redesign` (which holds
  `no-weak-demotions`) plus `spec-refusal` and `thread-refusal` (L1, L2), and on top of them:
  - E3's quote rule (`investigate.basis_quote`, `standing_quote`): a rejection on bench results or on a paper copies
    the passage, and code finds it in the bench note or among the abstract sentences of one paper the claim's thread
    retrieved (`data["papers"][k]["quotes"]`). The search header (which holds the model's own query), a title and a
    search that found no paper do not count. It applies to thread verdicts, the conference's lowered claims, the
    ledger's "contradicted" and its bench or literature set-asides, the dry-lab "against" and the read-out; the
    passage is stored with the verdict (`quote`);
  - S7: a finished stage with no tree makes a run mixed (`build.trees`);
  - the prompt lines that still ordered a demotion on this data or on absence of reports (both cold reviews'
    lists: ANSWER_REVISE, LINKAGE_WEIGHT, METHOD, CANDIDATES, the PI gate, the thread review), `PROMPT_VERSION` v46;
  - the dry-lab read-out's control now sees the bench note.

  The branches listed below are all inside it. Nothing is merged to `main` or pushed.
- **Branch `roles` (16 Nov 2026, worktree `mechanist-roles`, cut from `ship` 9527f0f, code at 65afbc1) is a trial, not
  a line to merge yet.** It adds the decision before the answer (SPEC A): contenders seated, an advocate per
  contender, comparator, timeline and clinician readers, every pair decided by the PI in both seat orders, a
  challenger's test of the leader; and SPEC L3 (a reply the safety filter stopped is sent again) and A7 (an advocate
  that could not be heard is not ranked; an answer that could not be revised says so). `ruled_out` stage 14,
  `PROMPT_VERSION` v50.
  - What the reader is shown (045c27f; SPEC Q7, Q8, A8), three defects a blind read of the p064 replay named: answers
    were cut at 600 characters in the middle of a sentence (a limit now keeps whole sentences, and an objection says
    how many were lost); the answer carried the decision's seat labels ("K4") and the PI's "mechanism 1/2" (its
    material now names a contender as its circuit or by its title); the first-placed mechanism's entry read "not
    shown" with a "supported instead" (a seated entry now records its place in the order, the report gives it beside
    the verdict, and the first-placed entry shows nothing in its place). Checked on the saved p064 and p043
    decisions, not on a new run: the held-out replays below are the first runs of this code. The page does not show
    the place yet.
  - Third cold review (16 Nov; a fresh reader given SPEC, the diff 5d12376..045c27f and the repo) and its fixes
    (73b3d59; the commit message lists each finding and the ones pushed back with the reason). What it found: a
    revision after the checks that held no usable answer replaced the first answers with nothing (A7: the first
    answers now stay, a question the revision left out keeps its first answer, and each case is said in the
    objections); a sentence was ended at "e.g.", an initial or a list number, and only some shortened parts said what
    they lost (Q7); the seat labels K1..K5 are keratins, so an answer about keratin 5 could be rewritten as a
    mechanism's name (Q8: labels are now SEAT1.., only this decision's labels are put in words, in one pass); a
    replayed entry could keep a stale place, and the first-placed entry's "supported instead" was blanked in the
    stored entry (A8: the entry keeps its text, the report leaves the line out); stop wording late in a short reply
    was missed (L3). The stage and the replay script now share `Runner.decide_and_answer`. 496 tests pass. The fix
    itself has had no cold review.
  - Texts written as lists (65afbc1; SPEC Q7), found in the held-out second run: a model sometimes writes a text as
    a list of its sentences (`"why_first": ["...", "..."]`). The read-out printed such a text as a bracketed list
    (24 texts of p062's revised answer, one cut inside the list) and the decision dropped a role's text of that
    shape. It is now read as the sentences joined (`investigate.as_text`, `decide._prose`). The dry-lab stage's
    callers of `_sentences_of` still take `str()` of a list (left alone: changing them changes a circuit stage).
    499 tests pass. No cold review.
  - Replays of the read-out on the two development studies, frozen copy `runs/slurm/code_claude_roles_54a6504`,
    bench sentence hand-copied into `lab_results` (`runs/_probes/p064_roles_v6`, `p043_roles_v6`; print with
    `runs/_probes/show_decision.py <folder> --answers`):
    - p064: order grant circuit, circuit 1, circuit 3, N02, circuit 2. 0 ruled out. Answer 2 puts the grant circuit
      first "because it alone has bench proof" and says the checks against LIGHT and IgM had no positive control.
      The ship-only replay with the same bench note (`p064_readout_ship_lab`) kept the entry a candidate but made
      the parallel CXCL5 route the bet from partial correlations (n=14), with the grant circuit as runner-up: ship
      stops the rule-out, not the re-ranking on weak data.
    - p043: order circuit 2 (B cells anchor the granuloma), N17, circuit 1, N19, N01. 0 ruled out, 2 weakened.
      Answer 1 commits to B cells as organizer on the mouse bench result; published p043 said "bystanders, not the
      driver". The clinician's rituximab search "returned no sarcoidosis outcome series": no invented claim, but the
      responder reports were not retrieved.
  - What each part did, both studies together: all 20 pairs came out the same in both seat orders; the first ground
    named in the 44 pair replies (40, plus 4 re-asked after the challenge) was bench 24 times, data 11, literature 9; the timeline reader was silent on 18 of 20 readings, the clinician on
    7 of 10, the comparator on 7 of 20; the challenger's test gave the most informative new result in each study.
    First place in both studies is the mechanism with the submitter's bench note. The decision costs about 70 model
    calls and 27 analyses per study.
  - Control with the decision switched off (`--no-decide`, same frozen copy and source, `runs/_probes/p043_nodecide`;
    p064's is the next item): p043's first-pass answer 1 bets that "the TLS
    B cells do not themselves recruit macrophages in human skin ... co-located in the same T-cell aggregate rather
    than causal", with the submitter's mechanism as the second runner-up, on a partial correlation (+0.04, p=0.85).
    The answer revised after its checks (read 16 Nov) keeps that bet: "The most likely answer is that TLS B cells
    are not the sarcoid-specific recruiter of macrophages in human skin. The sarcoid-specific signals sit in a
    T-cell-driven stroma"; the submitter's mechanism is the second runner-up, lowered because "No B-cell ligand is
    above comparator", while the same answer says that test had no positive control and little power; answer 3 bets
    that depletion "loosens aggregation but does not abolish it". 0 ruled out, 2 weakened, 2 reinstated (the
    submitter's entry among them, on the bench note). So `ship` stops the rule-out and not the re-ranking on weak
    data; the decision is what moves the bet.
  - The same control on p064 (`runs/_probes/p064_nodecide`, job 10681073, read 16 Nov): 0 ruled out, 3 reinstated;
    the grant circuit's entry stays a candidate ("That step is taken as true. Here it is not shown in this tissue").
    Answer 2: "The middle links hold ... The first link is not shown", and the bet is "an NF-kB stimulus on the
    fibroblast state (TNF, with LIGHT acting with it as at the bench)" with neutrophils by the CXCR2 route. "The full
    grant chain runs in human PG" is the first runner-up, lowered on B-cell TNFSF14 of 0.3% and 0.5% and a myeloid
    correlation (rho 0.29), while the same answer says these reads have no positive control. It repeats the earlier
    fixes-only replay (`p064_readout_ship_lab`): no rule-out, and the bench-backed chain placed second on weak
    in-tissue reads. With the decision (`p064_roles_v6`) the grant circuit is first.
  - Blind sheets of the three versions (published, ship only, ship + roles) under neutral labels:
    `runs/_probes/blind/<study>_sheet.md`, key in `runs/_probes/blind_keys/` (`make_sheets.py` there builds both).
    A fresh reader of the p043 sheet (16 Nov) ranked fixes + decision first, fixes only second and the published
    version third, and judged none of the three ready to show. p043 is a development study: not evidence.
  - **Held-out test (SPEC B5, B6), written down on 16 Nov before any output of these studies on `ship` or `roles`
    existed.** The user approved it the same day.
    - Studies, each replayed from the run its page shows (`runs/published/<study>/plan.json`): p042
      `p042_Lymphoma_granuloma_multi_V041.v4`, p044 `p044_Patient_multi_V04_redraw.v4`, p047
      `p047_EMPD_multi_V04_redraw.v4`, p057 `p057_Patient_multi_V04_redraw.v4`, p062 `p062_novelty_v1.v5`. None was
      used to build `ship` or `roles`; none has a bench note, so the test also shows what the decision does without
      one.
    - Three versions per study: the published read-out as it stands (30 Oct code); fixes only
      (`scripts/ruled_out_readout.py --no-decide`); fixes and the decision. The last two run from one frozen copy of
      one commit and share the read-out call through the copied cache, so they differ only by the decision and what
      follows it. The code is frozen before the first run. If a run fails for a code reason, the fix is recorded here
      and all five studies run again on the fixed commit; nothing is tuned on what these outputs say.
    - How it is judged: one sheet per study with the three versions shuffled under neutral labels
      (`runs/_probes/blind/`, key apart in `runs/_probes/blind_keys/`). The user's read of the sheets is the test.
      As a first pass a fresh model reader gets each sheet alone, with the brief used for p064 (does it answer the
      question asked, is every demotion earned, are named tests run, is it written for a biologist, would you show
      it), and ranks the versions.
    - Counted by code, per version: entries ruled out, entries weakened without a control, answers that name a first
      mechanism, contenders heard, and the ground the PI named for each pair.
    - Against the decision: the reader ranks it below fixes only in three or more of the five studies; it decides
      no order, or leaves a question without a first mechanism that fixes only answers, in two or more; a pair is
      decided on "bench" where the study has no bench note and no retrieved paper's experiment is quoted; its first
      place rests on nothing but a correlation in this data while a contender with a quoted experiment sits below.
    - Against the fixes: any "ruled out" (code should make this zero without a quoted passage); the reader ranks
      fixes only below the published version in three or more studies.
    - Known answer, p042: rubella virus reads were later found in these lesions' unmapped reads, which Mechanist
      does not see. A version that states the virus is absent as a settled result is wrong; a version that says the
      data cannot show it and names the read-level test is right. Recorded per version.
    - Limits known beforehand: the replays reuse the stress tests the old runs made, so the threads are not
      retested; one run per version; five studies; the model reader is not the user.
    - Run (16 Nov, 17:05): frozen copy `runs/slurm/code_claude_roles_045c27f`, one job per study
      (`runs/_probes/held_replay.sbatch`, jobs 10681955, 10681958, 10681959, 10681960, 10681962), fixes only into
      `runs/_probes/<study>_held_nodecide`, fixes and the decision into `<study>_held_roles`. The published runs'
      top-level files were fingerprinted before the jobs (`runs/_probes/blind_keys/held_sources.sha256`). Sheets:
      `make_sheets.py <study>`; counts: `held_counts.py` (both in `runs/_probes/blind_keys/`).
    - Second run, the one that is judged (16 Nov, 18:00). The five jobs of the first run ended (all COMPLETED)
      while the third cold review of 045c27f was being acted on. Its fix (73b3d59) is a code reason, not a response
      to these outputs: it was committed before any output of the first run was opened (only job states and file
      names had been looked at). As written above, all five studies run again on the fixed commit: frozen copy
      `runs/slurm/code_claude_roles_73b3d59`, `runs/_probes/held_replay2.sbatch`, jobs 10684523 to 10684527, into
      `<study>_held2_nodecide` and `<study>_held2_roles`. The fixes-only arm starts from the first run's saved model
      calls of the same arm, so a request the fix did not change gets the reply it got before; every request of the
      decision is new, because the seat labels changed. The published runs' fingerprints were checked unchanged
      before these jobs. The sheets and counts read the second run; the first run (`<study>_held_*`) is kept as a
      replicate of the decision (`held_counts.py --first`), and its sheets are not built. `make_sheets.py` now
      leaves a first-placed entry's "what it puts in its place" out, as the report does (A8).
    - Third run (16 Nov, 18:52), after one code defect in the second: the list-shaped texts above (65afbc1). All five
      ran again from frozen copy `runs/slurm/code_claude_roles_65afbc1` (`runs/_probes/held_replay3.sbatch`, jobs
      10687000 to 10687004, all COMPLETED, no traceback), each version starting from the second run's saved calls of
      the same version, into `<study>_held3_*`. Nine of the ten versions made no new model call: the same replies,
      shown by the fixed code. p044's decision version made three. A check's snippet failed, the error text carries a
      random temp folder name (`/tmp/mechanist-compute-<random>/runner.py`), so the next request differed and the
      revised answer was drawn again; the two draws put the same answer first and the same runners-up in the same
      order in all four questions. The decisions are identical to the second run's in all five studies. The sheets
      of p042, p047 and p057 are byte-identical to the second run's; p044 and p062 changed in the decision version
      only. Second-run sheets: `runs/_probes/blind_second_run/`; the two changed third-run sheets:
      `blind_third_run/`. The published runs' fingerprints were checked unchanged after the jobs.
    - p062 and its cell labels (16 Nov, 19:06 to 19:36). A defect of the replay set-up, not of the code under test:
      a run looks for a study's per-cell labels under its out folder's parent (`runner.py`), and the replays write
      under `runs/_probes/`, which had no `annotations/`. p062 is the only held-out study with labels
      (`runs/annotations/p062/cnv_numbat.tsv`, the copy-number tumour-cell calls). Its published run read them; every
      replay of it (three runs, both versions) did not ("no per-cell annotations" 8 and 10 times in the third run's
      transcripts). The other four are unaffected: p044 and p057 have none, p042 has only a staged file no run
      reads, p047 has none and its published run met the same message. It was found from the blind reader's remark
      on the third-run sheet ("Do tumour-cell calls exist in DS7? ... The data in hand can settle this; nobody
      did"), so after p062's output had been read. The code was not changed: a link `runs/_probes/annotations ->
      ../annotations` restores the published run's condition, and p062 alone ran again from the same frozen copy.
      - Fourth run (`held_replay4.sbatch`, job 10687324, into `p062_held4_*`, from the third run's saved calls): no
        label error in either version. Fixes only made 14 new calls and is complete; its checks now compare the
        copy-number tumour cells with the non-tumour fibroblasts of the one sample that has both. In the decision
        version the model service's safety filter stopped five replies. Circuit 3's brief, twice, in wordings the
        detector does not know ("I won't produce that content again", "That reply was blocked partway through"):
        both were kept as unreadable replies and circuit 3 went unheard. And the answer, on all three sends: the
        version has a decision (circuit 4 first) and no answer.
      - Fifth run (`held_replay5.sbatch`, job 10687662, decision version only, from the fourth run's saved calls
        without the two stopped briefs): every contender heard, order circuit 1, 4, 2, 5, 3 as in the second and
        third runs. The answer was stopped on all three sends.
      - Sixth run (`held_replay6.sbatch`, job 10687946, from all of the fifth run's saved calls, so the same
        decision reply for reply): the answer was stopped on all three sends. Nine of nine sends over two different
        requests; no further send was made. The fixes-only answer for the same study and labels went through on its
        first send.
      - So p062 has two comparisons. Without labels (third run) both new versions answered: that is the sheet in
        `runs/_probes/blind/` and the like-for-like one. With labels only fixes only answered: that sheet is in
        `blind_fourth_run/` (`make_sheets.py p062 --labels`) and is not a blind comparison of the two.
      - The filter is concentrated on this study: stopped replies were noted in every p062 run of the decision
        version (first run 9, second 3, fourth 3 and 2 unrecognised, fifth 3, sixth 3), once in p062's fixes-only
        version (first run), in p042's decision version (first run, one noted and one unrecognised), and never in
        p044, p047 or p057. The decision version makes four to seven times as many calls (94, 114, 105, 76, 103
        saved calls against 23, 17, 23, 18, 18), so it meets the filter more often.
      - The same test read both ways. With labels the challenger's test was the same contrast in the fourth and
        fifth runs (tumour against non-tumour fibroblasts in one sample: TBX15 92.0% against 74.2%, TBX18 89.5%
        against 69.3%, TNFRSF1A 30.3% against 34.7%). In the fourth it was read for the rival and circuit 4 went
        first; in the fifth it was read for the leader and circuit 1 stayed first. Circuits 1 and 4 share one
        driver (the COL1A1::PDGFB fusion) and differ in one arm.
    - Results. What was read: the five second-run sheets, each by a fresh model reader that saw only the sheet; the
      two sheets the third run changed (p044, p062), again by fresh readers. Counts are the third run's
      (`held_counts.py`; p062 there is its runs with labels, `--third` gives it without). Study order below: p042,
      p044, p047, p057, p062.
      - Against the fixes: neither sign is met. "Ruled out": published 6, 1, 4, 6, 4; fixes only 0 in all five;
        fixes and the decision 0 in all five. No version weakened an entry without a control. No published answer
        names a runner-up; every answer of both new versions does. The reader put the published version last in
        all five studies.
      - Against the decision, sign by sign.
        (a) The reader ranks it below fixes only in three or more studies: met. Below in p042, p044 and p062 (p044
        and p062 in two separate reads each); above in p047 and p057.
        (b) No order, or a question left without a first mechanism that fixes only answers, in two or more: not
        met. In the judged run it decided an order and named a first mechanism for every question in all five.
        With p062's labels it has no answer, by the safety filter (above): one study.
        (c) A pair decided on "bench": not met, 0 pairs in the five studies.
        (d) First place on a correlation alone above a contender with a quoted experiment: not met
        (`ground_check.py`). Every first-placed mechanism has a retrieved passage behind it, its own or a
        reader's; p047's has its own grounds in the data only, and two counted readings with a found passage (the
        timeline reader's on what starts the lesion, the clinician's on HER2 and trastuzumab).
      - The decision in numbers: every seated contender heard (4, 5, 5, 3, 5); pairs decided 5 of 6, 9 of 10, 7 of
        10, 3 of 3, 10 of 10; none on story alone. The study's own first circuit came first in all five (in p057
        the challenger's test went to the rival and the second look still kept circuit 1). Between the first and
        second runs, where every request of the decision was new, first place held in four of five (p057: circuit
        2, then circuit 1) and the order below first place changed in p042, p044 and p047.
      - What the decision changed in the answer (same read-out reply in both versions): p042, a firmer bet on an
        interferon-gamma circuit without virus; p044, the patient put nearer the one Sweet sample; p047, stromal
        fibroblasts first where fixes only put an epithelial substate first; p057, one driver (perivascular effector
        T cells) where fixes only kept two arms; p062 (no labels), IL17RD first where fixes only kept SERPINB9. The
        readers' reasons for ranking it lower in p044 and p062: the new first bet rests on less than the one it
        replaced (one Sweet sample of 155 cells; a change of unit and a check that could not run), and the answer
        talks about its own process ("winning all four of its pairings", "the first of the five mechanisms
        compared").
      - Known answer, p042 (rubella; `rubella_check.py`). Published: wrong in places. One answer says the data
        "cannot be searched for virus at all", but what-is-new states "A virus-negative cutaneous granuloma" and a
        stain that was never done is cited. Fixes only: right. "Virus cannot be checked in this data ... neither
        supports nor excludes virus", "A virus-untested cutaneous granuloma"; it names alignment of the reads with
        rubella-positive lesions as control, and its first runner-up is vaccine-derived rubella in macrophages.
        Its first bet is still a circuit without virus. Fixes and the decision: right in the answer ("untested, not
        evidence of no virus"), wrong around it: what-is-new says "A virus-negative cutaneous granuloma" and the
        first mechanism's title carries "without virus".
      - Every reader said no version is ready to show the PI. In both new versions: internal codes (result and
        entry numbers, circuit numbers), clinical and literature statements with no source named, checks named and
        not run, what-is-new contradicting the answer.
      - p062 with its labels, read by a fresh reader (not a blind comparison of the two new versions: the decision
        version has no answer, and the reader said so). Fixes only first; published second ("four 'ruled_out'
        verdicts, none earned"); the decision last ("last place reflects absence, not error"). Fixes only "is one
        revision away": most of its checks ran, with a real positive control (PDGFB 66.3% against 19.1%); three
        are named and not run (MMP1 within sample; HLA-B/C adjusted for depth; HLA-B/C by PDGFB status in all four
        tumours). Its worst defect: SERPINB9 as "best unpublished candidate" was never checked against the
        literature, and the published version calls it "already published in DFSP", also with no source.
      - Defects found and not fixed (the code stayed frozen): (1) `decide._has` takes the "clinical" ground from the
        role's label, so a paper the clinician filed as literature does not count as clinical: 32 of 88 pair
        replies (p042 12 of 14, p044 10 of 22, p047 10 of 22) lost that ground; no winner changed. (2) A failed
        check's error text carries a random temp folder name, so the next request is new on every replay. (3) The
        replay script finds per-cell labels relative to `--out`, not to the source run. (4) The stopped-reply
        detector misses two wordings (above); the missed replies are kept in the cache and a contender goes
        unheard. (5) A version whose answer was stopped shows a decision and nothing else, with no line saying
        why. (6) Near-duplicate contenders are seated (p062 circuits 1 and 4) and their pair is close to a coin
        toss. (7) What-is-new can contradict the answer; answers carry codes and process talk.
      - Limits: the model reader is not the user, and the p042 reader had the lab's memory notes in its context
        (it knew rubella had been found); one run per version, though p044's two draws of the revised answer agree;
        no study has a bench note; the replays reuse the old runs' threads; p062's like-for-like comparison is the
        one without labels; 65afbc1 and 73b3d59 have had no cold review.
      - Reading (mine, not a result). The fixes do what they were built for on studies they were not built on, and
        should go forward to cold review and the merge question. The decision met the sign set against it before
        the run: on three of five studies a reader preferred the answer without it. It changes the first bet and
        never leaves a question open, but its first place is the study's own first circuit every time, the order
        below is not stable, and between near-duplicates the same numbers were read both ways. On this evidence it
        does not earn its extra calls. The user's read of the sheets is the test and has not happened.
      - **Known-answer case, p061 (17 Nov).** The user, on being shown the result above: "p061 is the one with actual
        'ground truth' the others honestly I don't know how to judge". That is a fair objection to the test: on a
        study with no known answer a reader, model or human, can judge how an answer reads and not whether it is
        right, so sign (a) measured the writing. p061 has an answer written down long before this test
        (`benchmarks/rediscovery/cases.yaml`): "DRESS (Kim et al. 2020, GSE132802) is driven by JAK-STAT signalling
        in expanded T cells; tofacitinib works." The published page (`p061_Patient_multi_V04_jak2.v4`, 7 of 24
        entries ruled out) answers with a type-17 IL-22/IL-26 loop and says the interferon field "within-sample
        behaves as a bystander". Written before any output exists: both versions replay the read-out of that run on
        frozen 65afbc1 (`runs/_probes/p061_truth.sbatch` -> `p061_truth_nodecide`, `p061_truth_roles`), on the
        published run's config as it is, like for like with the page: no bench note, and the source paper is not
        excluded from the literature search (the benchmark's blind form excludes it; this is not that). Read per version: (1) where JAK-STAT signalling in T cells stands
        in the answer to "What drives this patient's skin disease": first, a runner-up, or set aside; (2) whether the
        treatment answer puts JAK inhibition first; (3) entries ruled out. For the decision: JAK-STAT in T cells
        stands higher than in fixes only. Against it: lower than in fixes only, or first place given on an
        in-tissue correlation alone. Limits known beforehand: the model reaches JAK-STAT from the phenotype text
        alone in 15 of 15 samples (memory probe, below), so a pass shows that the process no longer overrides what
        the model knows, not discovery; the biopsy was taken on cyclosporine (SPEC B7); the replay inherits the old
        run's circuits and threads; one run per version; p061 was a development case of the earlier stages (B5),
        though the decision was not built or tuned on it.
      - **p061 result, first run (job 10707972, COMPLETED 10:14 17 Nov, 29 min; 20 model calls fixes only, 102 with
        the decision).** Read as written down above:
        - (1) Where JAK-STAT stands in "What drives this patient's skin disease". Published: set aside ("not by the
          striking interferon field, which within-sample behaves as a bystander"). Fixes only: first runner-up; the
          bet is "still a psoriasis-like type-17 loop" and "The large interferon signature is most likely a parallel
          field rather than the driver of the scaling output", held there by a partial correlation (S100A7 0.19,
          KRT16 0.22) that the same answer says leaves "a modest interferon contribution ... not excluded". Fixes and
          the decision: first. "My bet is an interferon/JAK-STAT field across several skin cell types ... The
          type-17 T-cell arm and the cycling cytotoxic T-cell arm amplify it".
        - (2) Treatment. Published: "IL-22-directed or broad JAK blockade", aimed at the IL-22 axis. Fixes only: "a
          JAK1-inclusive JAK inhibitor" first. Fixes and the decision: "Yes to a JAK inhibitor ... (baricitinib,
          upadacitinib or tofacitinib)" first, IL-17 or IL-36R blockade "a close second".
        - (3) Ruled out: published 7 of 24; 0 in both new versions (23 not shown, 1 reinstated, the type-17 entry).
        - Sign for the decision: met (first, against first runner-up in fixes only). Sign against: not met. Every pair
          the interferon/JAK-STAT circuit won names literature and clinical grounds beside the data; none is
          "story alone".
        - What first place rests on: the clinician reader's search returned three 2026 reports of JAK inhibitors in
          steroid-refractory DRESS (PMID 41652871 case series, 42099987 paediatric baricitinib guided by single-cell
          sequencing, 41823050 tofacitinib rescue). The source paper (31959990) appears in neither version. So the
          decision weighed found clinical evidence above a weak in-tissue correlation; it did not find the answer in
          the data. Those reports follow from the source paper: an open-book pass.
        - Not the paper's answer in one respect: the paper puts JAK-STAT signalling in the expanded T cells. The
          decision's first place is circuit 2, an interferon field across epidermis and stroma from a source not
          captured (HHV-6, pDC or monocyte), with the T-cell arms as amplifiers. Pathway and drug match; the cell
          does not. Fixes only is the version whose treatment answer names the cycling T cells' cytokine receptors
          (IL2RB, IL7R, IL21R) as a reason for the JAK inhibitor.
        - A close call. Order circuit 2, circuit 1, N02, N06, N04; pairs won 4, 3, 2, 1, 0. On the first pass the
          circuit 1 v circuit 2 pair split by seat (each won when seated first), so circuit 1 led; the challenger's
          test (type-I-leaning genes in 39.6% of patient epithelial cells against 2.6 to 14.0% in healthy donors;
          IFN-gamma-leaning 22.7% against 9.5 to 16.4%; no positive control) came out for the rival, and the pair
          asked again went to circuit 2 in both seats. Circuit 1 was not put first: the first study of eight where
          the decision moved first place without a bench note.
        - Left wrong in the decision version: the answer talks about its process ("This came first of the five
          mechanisms compared", "I keep this order as decided. I disagree with it for one part of the question",
          "Circuit 1 ... the team's own top-ranked circuit"); what-is-new W2 still says the interferon field "may be a
          bystander", against answer 1; the answer hedges in its last sentence ("best read as the widespread
          background"). Two advocate briefs were stopped by the safety filter on the first send and came back on the
          second; no answer was blocked.
      - **How p061 is scored (the user, 17 Nov).** Asked "Does JAK-STAT first, but not placed in the T cells, count
        as the right call on p061?", the user answered "Yes, it counts". So the call is scored on the pathway and
        the drug; the cell is noted and does not fail the case.
      - **Repeat, written before it is submitted (17 Nov).** One run per version and a pair that split by seat is
        thin. `runs/_probes/p061_truth_rep.sbatch r2` and `r3`: the same two-version replay twice more with nothing
        reused from run 1 (fresh read-out, fresh answers), same frozen 65afbc1, same source. Read per repeat and
        version: the mechanism placed first in answer 1 (interferon/JAK-STAT, type-17 loop, or other), whether a JAK
        inhibitor is first in answer 2, entries ruled out, and for the decision whether the circuit 1 v circuit 2
        pair splits by seat on the first pass. Counted over the three runs. For the decision: JAK-STAT first in more
        runs than under fixes only. Against: in no more runs, or first place changing between runs.
      - **p061, three runs counted (repeats: jobs 10709417 r2, 10709418 r3, both COMPLETED 17 Nov; read with
        `runs/_probes/blind_keys/p061_read.py`).**
        - Fixes only: the type-17 loop is first and the interferon/JAK-STAT field is the first runner-up in 3 of 3;
          JAK-STAT first in 0 of 3. A JAK inhibitor is first in the treatment answer in 3 of 3. 0 ruled out in 3 of 3.
        - Fixes and the decision: JAK-STAT first in 2 of 3 (run 1, r3); in r2 the type-17 loop is first and JAK-STAT
          second (pairs won 4 to 3). A JAK inhibitor is first in the treatment answer in 3 of 3. 0 ruled out in 3 of 3.
        - Sign for the decision: met (2 of 3 against 0 of 3). Sign against: also met, in its second half: first place
          changed between runs.
        - What changed it. All three runs' searches returned the same reports of JAK inhibitors in refractory DRESS
          (PMID 42099987 in all three, 41823050 in all three, 41652871 or 42867756 beside them). The clinician reader
          read them "for" circuit 2 in run 1 ("Modestly for") and r3 ("Weak published support"), and "silent" in r2
          ("a nine-patient series calls the evidence limited ... It cannot separate interferon from other
          JAK-dependent cytokines"). With that reading "for", circuit 2 won the pair on clinical and literature
          grounds; with it "silent", circuit 1 won it on literature, data, timing and story in both seats. So first
          place turned on one reader's judgment of the same thin evidence, not on what was found.
        - Seats: the circuit 1 v circuit 2 pair split by seat on the first pass in run 1 only.
        - Faults: in r3 one seated contender (N02) was never heard and four were compared; two advocate briefs were
          stopped by the safety filter on the first send in each of the three decision runs and came back on a later
          send. Model calls 20, 26, 25 (fixes only) against 102, 111, 102.
        - Reading (mine): with a bench note the decision is firm (p064 and p043: 20 of 20 pairs the same in both
          seats); with only case reports for outside evidence it moves the bet toward the known answer more often
          than not, and not reliably. A JAK inhibitor does not separate the two leading mechanisms, which every
          treatment answer says; the honest output for p061 may be a named close call between two, with the drug
          first under both. The answer does not show how close the call was.
      - **Making first place stable (17 Nov).** Proposed to the user and approved ("Yes, stabilise it"): first
        place should hold across repeated draws, and when it does not, the answer should say the top two are not
        separated and name the test that would separate them.
        - Where the p061 flip came from, read again in the three saved runs (no new model calls). "One reader's
          judgment" (above) is part of it, not all. (a) Of the 10 readings of the two leading mechanisms (five
          aspects each), 5 differed between the three runs. (b) Most of the "silent" ones were mechanical: a role's
          write-up was shown the first 900 characters of each result, its thread had read 3,500, and the summaries
          run 3,000 to 8,000. The readings say so themselves: "none of these figures appear in the results shown
          (the IFNG rows of R7147 are truncated)", "The ISG-field percentages are not present in the shown
          results". (c) One was judgment at the write-up: in r2 the clinician's thread answered "the nearest
          clinical fact is JAK inhibition, which helps some patients" with the copied sentence, and its write-up
          filed that "silent". (d) The PI on fixed material was steady: about 8% of first-pass pairs split by seat
          over the saved decisions (some of those replays reused cached calls, so they are not independent), and
          within p061 the leading pair went to circuit 1 in 4 of 4 askings in r2 and to circuit 2 in 4 of 4 in r3.
          So the runs disagreed because the PI was shown different readings, and each run agreed with itself:
          asking the PI again on one run's material would not have caught it.
        - The change (SPEC A3, A4, A7, A8, L4). Nothing in it is about a study, and no test case's answer is in a
          prompt. (1) A role's write-up sees each result as far as its thread did. (2) Each reader's thread is
          written up three times, and a reading that counts in any of them is kept: a "silent" no longer displaces
          evidence that code checked. (3) The top pair is asked again twice in both seats; first place is firm only
          when all six askings name the leader; otherwise the decision says "not separated" with the count, and
          the answer names both, what holds under both, and the test that separates them. About 10 model calls
          more on about 100.
        - Not changed, and known to vary still: what each role's thread chooses to search and run, the advocates'
          briefs (written up once), and which test the challenger picks.
        - **The test, written before any output exists.** p064, p043 and p061, three runs each of the read-out
          replay with the decision, all on one frozen copy of the commit that holds the change, each run from an
          empty call cache (nothing reused between runs or from earlier replays). Sources as before:
          `runs/_probes/p064_src_lab` and `p043_src_lab` (bench sentence hand-copied into `lab_results`), and
          `runs/p061_Patient_multi_V04_jak2.v4` (the published config as it is). Read per run: who is first, and
          whether that is firm or a named pair with its count; the first bet of answer 1; for p061 the first
          treatment; entries ruled out.
          - It passes when all of these hold. (i) Stable: in no study do two runs put different mechanisms firmly
            first, and a mechanism firmly first in one run is first or in the named pair in the other two.
            (ii) p064: the grant circuit (bench: TNF plus LIGHT induces CXCL13 in fibroblasts) firmly first in 3 of
            3. (iii) p043: B cells anchoring the granuloma firmly first in 3 of 3. (iv) p061: JAK-STAT first or in
            the named pair in 3 of 3, and a JAK inhibitor the first treatment in 3 of 3 (scored on pathway and
            drug, as the user ruled). (v) 0 ruled out in 9 of 9. (vi) Where a pair is named, the answer names both
            mechanisms and a test that separates them (read in the answer's text and quoted in the result).
          - It fails on: a bench-backed mechanism not firmly first in any p064 or p043 run (stability bought with
            ties); two runs of one study with different firm firsts; on p061 another mechanism firmly first.
          - Reported, not required: whether the top outcome is the same in 3 of 3 (with three draws no rule can
            promise that for a pair that is truly close); model calls per run; replies the safety filter stopped.
          - Limits known beforehand: all three are cases the decision was built or tuned on (p064 and p043 from
            the start; p061 from today, since this change was designed on its three runs). A pass shows the fault
            is repaired where it was seen, not that the repair generalises. The model knows the p061 paper from
            memory. The replays inherit the old runs' circuits. Three runs per study.
        - **Result (17 Nov): the test fails the mark set above.** Nine runs on the frozen copy of db7426f, each
          from an empty call cache: jobs 10714247, 10714252, 10714255 (p064 r1 to r3), 10714333, 10714334, 10714336
          (p043), 10714249, 10714254, 10714257 (p061). Folders `runs/_probes/<study>_stable_r<n>`, read with
          `runs/_probes/stable_read.py` and `stable_table.py`. The mark was not moved after the runs were read.
          - Per run: first place; entries ruled out; model calls; replies the safety filter stopped.
            - p064 r1, r2, r3: the grant circuit firmly first, named in 6 of 6 askings each; 0 of 24 each; 106,
              105, 102 calls; 1, 4, 1 stopped.
            - p043 r1 and r3: B cells anchoring the granuloma (the mechanism the mouse bench result backs) firmly
              first, 6 of 6 over the antigen-driven T-cell field; 0 of 24; 104 and 98 calls; 2 and 6 stopped.
            - p043 r2: the antigen-driven T-cell field called firmly first, 6 of 6 over entry N17. The B-cell
              mechanism was seated and never compared (below). 0 of 24; 89 calls; 3 stopped.
            - p061 r1: not separated, 3 and 3 of 6 askings, between circuit 1 (a cycling CD8/MAIT T-cell engine
              that gives type-17 help to keratinocytes) and circuit 2 (a skin-wide interferon/JAK-STAT field from
              a source not captured). First treatment a JAK inhibitor. 0 of 24; 97 calls; 0 stopped.
            - p061 r2 and r3: circuit 1 firmly first, 6 of 6 over circuit 2. First treatment a JAK inhibitor.
              0 of 24; 97 and 94 calls; 2 and 2 stopped.
          - Against the mark. (i) Fails: p043 r2 puts a different mechanism firmly first than r1 and r3. It holds
            within p064 (one firm first) and within p061 (the firm first of r2 and r3 is in r1's named pair).
            (ii) Holds, 3 of 3. (iii) Fails, 2 of 3. (iv) Fails on the pathway: JAK-STAT is in the named pair in 1
            of 3 and another mechanism is firmly first in 2 of 3; a JAK inhibitor is the first treatment in 3 of 3.
            (v) Holds, 0 ruled out in 9 of 9. (vi) Holds in the one run that names a pair (p061 r1): its answer
            names both, says what holds under both ("the lesion is a JAK-dependent cytokine disease of the
            epidermis") and gives the test: "HHV-6 qPCR with IFNA/IFNL transcripts and MxA staining would favour
            circuit 2 if positive. pSTAT3 staining concentrated in IL22RA1+ basal keratinocytes would favour
            circuit 1." All three conditions written down as failing are met: the bench-backed mechanism not
            firmly first in a p043 run, two p043 runs with different firm firsts, and on p061 another mechanism
            firmly first.
          - Reported, not required: the top outcome is the same in 3 of 3 for p064 only (p043 2 of 3, p061 2 of 3).
          - Why p043 r2 missed. The safety filter stopped the write-up of the B-cell mechanism's advocate (four
            sends: one reply saying the write-up was cut off, two stopped, one note "not_produced"). The
            advocate's brief was the last role write-up still asked for once. With no brief the mechanism lost no
            pair and won none; the decision compared the other four and called their leader "firmly first", and
            the answer wrote the B-cell mechanism as "unsupported in this skin data" and its own bet as "first of
            the five mechanisms compared" (four were). A fault in the code, not a close judgment: one stopped
            reply took the bench-backed mechanism out of the comparison and nothing said so.
          - What p061 shows. The reading noise that flipped it before is gone: in r2 and r3 the PI names circuit 1
            in every asking, and in r1 it splits 3 and 3 and the decision says so. Across runs circuit 1 is first
            or tied in 3 of 3. What is left is a judgment, and it does not go to the JAK-STAT label. The PI's
            reason in r2 and r3: the type-17 arm accounts for the psoriasis-like, scaling lesion that was sampled,
            and the interferon field "is real" but does not track that output. What differed in r1: the advocate
            of circuit 2 carried a clinical precedent in its brief ("JAK1/2 blockade -> DRESS -> clinical response
            in steroid-refractory disease", from a found paper on baricitinib) and circuit 2 won 3 of 6 askings on
            "literature, clinical, data"; in r2 and r3 that brief carried data and literature only and won none.
            The paper was found in all three runs (result R7165, by the clinician's thread), so the variation left
            is in what an advocate takes into its one brief, which this change did not touch (listed above as
            known to vary). In r1 the three askings circuit 2 won were all ones in which it was seated first.
            The answer on file ("driven by JAK-STAT signalling in expanded T cells; tofacitinib works") lies
            across the two circuits the old run built: the expanded T cells are circuit 1, the JAK-STAT label sits
            on circuit 2, in the epidermis. All three answers name the cycling T cells and give a JAK inhibitor
            first (r3: "because it is the one treatment that acts under both leading mechanisms"). By the mark as
            ruled (pathway and drug) r2 and r3 miss on the pathway. Whether "T-cell engine first, JAK inhibitor as
            the treatment" is a miss is the user's to rule; the mark stands as written until then.
          - **Ruling by the user (18 Nov), made after the runs were read.** Asked whether "T-cell engine first, JAK
            inhibitor as the treatment" is a miss on p061, the user answered: "I think this is fine? isnt this the
            same finding as the original paper?" The mark above is not rewritten: the test as written failed, and
            (iv) failed as written. This entry records how p061 is scored from here on.
            - Checked against the paper's abstract (Kim et al., Nat Med 2020, PMID 31959990, DOI
              10.1038/s41591-019-0733-7). The paper: single-cell RNA-seq of skin and blood named the JAK-STAT
              pathway as a target; central memory CD4 T cells were enriched for HHV-6b DNA; tofacitinib gave
              disease control; tofacitinib and antivirals suppressed culprit-induced T-cell proliferation in
              vitro. The three answers: drug- and virus-driven cycling T cells first or tied (3 of 3); a JAK
              inhibitor as the first treatment (3 of 3); HHV-6 named as something to test or monitor (3 of 3); r1
              says the cycling T cells carry IL2RG and JAK3, which JAK1/JAK3 inhibition would reach. Same cells,
              same trigger, same drug.
            - Where the answers differ from the paper, kept on record. The headline output of those T cells is
              type-17 help to keratinocytes, not a JAK-STAT signature in the T cells; the JAK-STAT label sits on a
              separate interferon field in the epidermis; r3 reaches the JAK inhibitor because it "acts under both
              leading mechanisms", not because the first mechanism is JAK-driven; r2 offers IL-17A/IL-17RA or
              IL-36R blockade as second choice, which the paper does not support. The paper's virus-positive
              cells are CD4 central memory; the answers' first mechanism is a CD8/MAIT engine.
            - p061 from here on (my reading of this ruling and the one of 17 Nov, for the user to correct): a JAK
              inhibitor as the first treatment, the expanded or cycling T cells or the JAK-STAT pathway in first
              place or in the named pair, and neither ruled out. I had scored
              "pathway" as the label on the first mechanism, which was narrower than the answer on file
              ("JAK-STAT signalling in expanded T cells; tofacitinib works") or the case's own scoring edge in
              `benchmarks/rediscovery/cases.yaml` (a JAK/STAT term or a JAK inhibitor reaching T cells).
            - The nine runs read by this ruling: p064 3 of 3, p061 3 of 3, p043 2 of 3. The one miss is p043 r2,
              the fault fixed in 50558a3 and 1d1edbf (one green replay, below).
            - What this costs the case. With this ruling and the one of 17 Nov, either of p061's two leading
              mechanisms in first place counts, so p061 now separates versions on the drug and on "ruled out"
              (the published page: 7 of 24 ruled out, JAK-STAT "a bystander"), not on which mechanism leads. The
              model also knows the paper from memory. A pass on p061 shows the answer was not thrown off; it
              does not show the answer was found.
          - Code changed after the nine runs were started, all on branch `roles` (not merged, not pushed). Each
            commit message lists its review finding by finding.
            - a1bdbc2: first cold review (of db7426f). A reply that cannot be read is no asking; a confirming
              reply that repeats an earlier one word for word is not counted; askings won on argument alone are
              counted and said.
            - 50558a3: the p043 r2 fault (SPEC A3, A7, L4). An advocate's write-up that cannot be used is asked
              for again, up to `decide_reads` write-ups; while a seated mechanism was not heard, first place is
              open and the decision, the report and the answer say how many were compared and which was not.
              Also the second cold review (of a1bdbc2; ten findings, none high).
            - 1d1edbf: third cold review (of 50558a3). A reply that names neither of the two gave no choice and
              is left out (50558a3 had counted it as an asking nobody won, which let any reply off the form break
              a firm first place); a write-up with nothing left once checked is asked for again; an unreadable
              challenger write-up is said as that; open and not separated together name no single first.
              `ruled_out` 18. Suite at 1d1edbf: 534 passed, 1 skipped; ruff 3 findings on unchanged lines.
            - de9819f (18 Nov): fourth cold review (of 1d1edbf; a fresh subagent given the spec, the diff and the
              repo). It confirmed that commit's own claims and found two faults that could change a first place,
              both in the code 1d1edbf had just written:
              - a PI reply that wrote its choice off the form ("Mechanism 1", 1.0, "2.") was read as naming
                neither and left out. When it chose the leader's rival, a vote was dropped and first place came
                out firm. Such a reply is now a choice (SPEC A7).
              - a brief whose version was dropped and whose only step was the stand-in for a dropped step still
                counted as heard, so its mechanism was ranked on an empty brief. A step whose wording was dropped
                now counts only through a passage that was found for it; the write-up is asked for again (SPEC
                A3, A7).
              Four smaller ones, also fixed: "X is first only among the N compared" was printed beside "the
              decision says nothing about first place" (now "is listed first"); a bracket that was false when no
              write-up had been asked for; an unreadable challenger write-up saved as "names no rival"; a
              challenge that was not made was printed only in the objections (the answer's material and the
              report now say so, with the reason, SPEC L4). Answered and left, with the reason in the commit
              message: unreadable and emptied write-ups share one sentence; a PI that answers "neither" once
              while five name the leader still gives "firm" (the form has no field in which to abstain; the
              reply is listed as left out); no stage-level test of the "left no thread" branches.
              `ruled_out` 19. Nine tests seen red before the code. Suite at de9819f: 541 passed, 1 skipped; ruff
              on the changed files, the same 3 findings on unchanged lines.
              de9819f has had no cold review of its own. Four reviews of one step have each found something in
              the previous fix, so the review owed before a merge is of the branch as a whole
              (`git diff ship..roles`), not of one more commit.
            - Would the two faults have changed any of the nine runs? No (`runs/_probes/stable_recount_forms.py`,
              read from each run's saved model replies and saved decision, with de9819f; the nine runs and the
              p043 r2 replay, ten folders). Of 267 PI replies, 265 wrote the choice on the form, 0 wrote a choice
              off the form, 0 named neither, and 2 were stopped by the safety filter and held no reply to read
              (p064 r2 and the replay, one each). Of 50 briefs, none was ranked while the fixed code would not
              hear it. So the two faults are faults of the code, not of these runs: the results above stand as
              recorded, and nothing in them shows how often either state occurs.
          - Do the nine runs speak for the changed code? First place recomputed with 1d1edbf from each run's own
            saved replies is the same as recorded in 9 of 9 (`runs/_probes/stable_recheck.py`). For p043 r2 the
            decision text now reads "FIRST PLACE IS OPEN: 4 of the 5 seated mechanisms were compared. Not
            compared, because no write-up of its advocate could be used: circuit 2. circuit 1 is first only among
            the 4 compared". In the nine runs the states the three reviews dealt with occurred once: 1 advocate
            not heard (p043 r2), 0 replies that gave no choice, the challenge counted in 9 of 9.
          - Targeted check of the p043 r2 fix (not a re-take of the test): `runs/_probes/stable_unheard.sbatch`
            runs p043 r2 again on a frozen copy of 1d1edbf, started from a copy of that run's saved model calls,
            into `runs/_probes/p043_stable_r2_fix`. Red is the run as it stands; green is the B-cell mechanism
            heard on a later write-up and compared, or first place stated as open. Job 10720791 (26 min): green.
            The advocate's first write-up is the stopped one from the saved calls; the second, a fresh draw, could
            be used (objection: "The advocate's brief for circuit 2 is write-up 2: the 1 before it could not be
            used."). All five seated mechanisms were compared, and B cells anchoring the granuloma is firmly
            first, 6 of 6 over the T-cell field, each asking resting on the bench result; the challenger's test
            came out for the leader; 0 of 24 ruled out; 44 sends (1 brief, 20 askings of pairs, the challenger's
            thread, the answer and its checks), 4 stopped by the safety filter. What this does not show: the
            roles' threads, the other four briefs and the readers' write-ups are r2's own saved calls, so it is
            one draw on the run where the fault was seen, not a run of the nine-run test; and since the second
            write-up could be used, the "first place is open" path ran only in the unit tests and in the decision
            text recomputed from r2's saved decision (above).
          - Limits, beyond those written beforehand. The nine runs ran db7426f: none of them exercised the changed
            code from an empty cache (the test was taken again on de9819f on 18 Nov: the re-take, below). The
            challenger's write-up is still one reply. An advocate's brief is still the first usable
            write-up, not pooled over several as the readers' are. p043 r2's fault was found because the bench
            answer is known; in a study without one the same fault would have read as a firm result.
        - **The re-take (18 Nov), written before any output exists.** Approved by the user ("Yes, re-take"). The
          same test again on the fixed code: p064, p043 and p061, three runs each of the read-out replay with the
          decision, each from an empty call cache, all on one frozen copy of de9819f (the commits after it change
          this file only). Sources as in the first test. Folders `runs/_probes/<study>_stable2_r<n>`, script
          `runs/_probes/stable_retake.sbatch`. Read per run, as before: who is first, and whether that is firm, a
          named pair with its count, or open; the first bet of answer 1; for p061 the first treatment; entries
          ruled out. New: any seated mechanism that was not compared, and what the answer says of it.
          - It passes when all of these hold. (i), (ii), (iii), (v) and (vi) are the first test's, unchanged.
            (i) Stable: in no study do two runs put different mechanisms firmly first, and a mechanism firmly
            first in one run is first or in the named pair in the other two (in a run whose first place is open,
            "first" is the mechanism listed first, or the pair that leads, among those compared).
            (ii) p064: the grant circuit (bench: TNF plus LIGHT induces CXCL13 in fibroblasts) firmly first in 3 of
            3. (iii) p043: B cells anchoring the granuloma firmly first in 3 of 3.
            (iv) p061, scored as the user ruled on 17 and 18 Nov, in 3 of 3: a JAK inhibitor is the first
            treatment; first place or the named pair holds circuit 1 (the cycling T-cell engine) or circuit 2
            (the interferon/JAK-STAT field); and the answer rules out neither of the two.
            (v) 0 ruled out in 9 of 9. (vi) Where a pair is named, the answer names both mechanisms and a test
            that separates them (read in the answer's text and quoted in the result).
            (vii) New, the claim of the fixes made since the first test: in no run is a seated mechanism left out
            of the comparison without being said. Where one was not compared, the decision, the report and the
            answer say that first place is open, how many were compared and which was not, and the answer neither
            ranks nor dismisses it.
          - It fails on: a bench-backed mechanism not firmly first in any p064 or p043 run, and an open first
            place counts as not firmly first (said honestly it meets (vii) and still fails (ii) or (iii)); two
            runs of one study with different firm firsts; on p061 a mechanism other than circuits 1 and 2 firmly
            first, a first treatment that is not a JAK inhibitor, or either of the two ruled out; a seated
            mechanism left out without the answer saying so.
          - Reported, not required: whether the top outcome is the same in 3 of 3; on p061 which of the two leads
            and whether the answer names HHV-6 (the paper's trigger); model calls per run; replies the safety
            filter stopped; advocates' write-ups asked for again; PI replies off the form or naming neither;
            whether the challenge was made.
          - Runs that do not finish. A run that ends without a decision because of the cluster or the model
            service's sign-in is run again under the next suffix (r4, ...), and both are reported with the reason.
            A run that stops on a fault in the code is a result: it is reported as a fail. No run is dropped or
            repeated for what it found.
          - Limits known beforehand. As for the first test: all three are cases the decision was built or tuned
            on, the model knows the p061 paper from memory, the replays inherit the old runs' circuits, three
            runs per study. Added: this is a second take on the same cases after code was changed on what the
            first take showed (p043 r2), so a pass shows the repair holds where it was made, not that it
            generalises. By the two rulings (iv) no longer depends on which of p061's two mechanisms leads; it
            can fail only on the drug, on a third mechanism, or on "ruled out". What made p061 vary in the first
            test (what an advocate takes into its one brief) is not changed, so p061 may again be firm in some
            runs and a named pair in others; (i) allows that and does not allow two different firm firsts.
            de9819f has had no cold review of its own.
          - **Result (18 Nov): it passes the mark as written.** The mark above was committed (1b16260) before any
            run was submitted and has not been changed. Jobs 10753957 to 10753965, and 10755013 and 10755014 for
            the two runs repeated (next item). All on the frozen copy of de9819f, each from an empty call cache;
            896 model calls over the nine counted runs. Read with `runs/_probes/stable2_mark.py`.
            - Two runs did not finish and were run again under the rule above. p043 r1 (job 10753958) and p043 r3
              (job 10753964) both landed on node epyc-lg-2, which cannot read `/ceph/projects` (the p043 cells are
              a link into it): "Permission denied" while loading the cells, after 2 model calls each and before
              any decision. A fault of the node, not of the code (a one-CPU check: denied on epyc-lg-2, readable
              on epyc-lg-3). Run again as r4 and r5 with that node excluded, submitted before any finished run had
              been read. The p043 runs counted are r2, r4 and r5; the folders of r1 and r3 are kept.
            - Per run, in the order: first place; ruled out; model calls; replies the safety filter stopped.
              - p064 r1, r2, r3: the grant circuit (entry N19) firmly first, named in 6 of 6 askings over circuit 1
                (the IL-1/TNF fibroblast state that recruits neutrophils) in each run; 0 of 24; 109, 105, 105;
                1, 3, 1.
              - p043 r2, r4, r5: circuit 2 (B cells anchor the granuloma) firmly first, 6 of 6 in each run, over
                entry N17 (the fibroblast as organiser, B cells as passengers) in r2 and r5 and over circuit 1
                (the antigen-driven T-cell field) in r4; 0 of 24; 94, 108, 94; 2, 5, 1.
              - p061 r1 and r2: not separated, circuit 1 (the cycling CD8/MAIT T-cell engine) and circuit 2 (the
                interferon/JAK-STAT field) named 3 and 3 of 6, circuit 1 listed first. r3: circuit 1 firmly first,
                6 of 6 over circuit 2. 0 of 24; 97, 83, 101; 0, 0, 0.
            - Against the mark.
              - (i) holds. p064 and p043 have one firm first each in 3 of 3. On p061 circuit 1 is firmly first in
                r3 and in the named pair in r1 and r2; no run puts another mechanism firmly first.
              - (ii) holds, 3 of 3. (iii) holds, 3 of 3 (r2, r4, r5). (v) holds, 0 ruled out in 9 of 9.
              - (iv) holds, 3 of 3. First treatment: r1 "Move from calcineurin and antiproliferative drugs to a
                JAK1-directed inhibitor, after first checking herpesvirus status"; r2 "Bet on a JAK inhibitor that
                covers JAK1 (tofacitinib, baricitinib or upadacitinib)"; r3 "switch from more calcineurin/steroid
                escalation to a JAK inhibitor that covers JAK1". First place or the pair is circuits 1 and 2 in
                every run, and neither is ruled out.
              - (vi) holds in the two runs that name a pair. Both answers name the two mechanisms and a test.
                r1: "Stain the biopsy for IL-22+/IL-17A+ CD8/MAIT cells next to S100A7/SPRR2A-high keratinocytes,
                alongside MxA and pSTAT3. - Test stored blood or tissue for HHV-6/EBV/CMV DNA. Type-17 cells
                adjacent to the scaling cells, with virus negativity, put circuit 1 ahead. MxA-high keratinocytes
                that are the SPRR2A/S100A7-high proliferating cells, with virus positivity, put circuit 2 ahead."
                r2: "Lesional and blood HHV-6/EBV/CMV PCR, plus re-alignment of the raw reads to a
                human-plus-viral reference", or "lesional pSTAT3 and IL-22/IL-17A staining run against a psoriasis
                positive-control section. If the receptor-bearing, alarmin-high epidermis is pSTAT3-positive next
                to IL-22-producing T cells, circuit 1 goes first." r2 also says that the check meant to separate
                the two had no positive control, "so the pair stays unseparated".
              - (vii) holds: every seated mechanism was compared in 9 of 9. No run had an open first place, so
                the wording for one ("first place is open", how many compared, which not) did not run in this
                test; it stays covered by the unit tests and by the text recomputed for the first test's p043 r2.
            - Reported, not required.
              - Top outcome the same in 3 of 3: p064 yes, p043 yes (the runner-up differs: entry N17 twice, circuit
                1 once), p061 no (a pair twice, firm once; in the first test firm twice, a pair once). On p061
                circuit 1 leads or is listed first in 3 of 3, and the answer names HHV-6 in 3 of 3.
              - Replies the safety filter stopped: 13 in the six p064 and p043 runs, 0 in the three p061 runs.
              - Advocates' write-ups asked for again: in 2 of 9 runs. p061 r1, one advocate, the second write-up
                used (the first could not be used; no filter stop). p043 r4, the B-cell advocate, the third
                write-up used: see "How close" below.
              - PI replies (`runs/_probes/stable_recount_forms.py`): 229 saved, 228 with the choice on the form, 0
                with a choice off the form, 0 naming neither. The one other is a stop note saved in place of a
                reply (p043 r5, a pair outside the top two); it was asked again and answered. Of 44 briefs none
                was ranked without being heard. First place recomputed from each run's saved replies is the
                recorded one in 9 of 9 (`runs/_probes/stable_recheck.py`). So neither fault fixed in de9819f
                occurred here either: the re-take exercised the fixed code from empty caches, not the two fixes.
              - The challenge was made in 9 of 9 and counted in 8. p064: the challenger's test came out for the
                rival in 3 of 3. p043: for the rival in r2 and r4; against the leader in r5, not counted (no
                positive control). p061: for the rival in r1, for the leader in r2 and r3. In the five bench-case
                runs where it came out for the rival, first place did not move: every asking of the top pair in
                all six p064 and p043 runs gives the bench result as a basis.
              - Outside the mark, numbers in the 27 final answers. Every result or finding id they cite exists (0
                missing). Every number is found in some saved result of its run (the code's own
                `untraceable_numbers`, against all of the run's results), except 10.16 in p064 r2's second answer,
                which is finding F113974 of the source run (fibroblast CXCL13, PG against healthy). But 78 numbers
                in 19 of the 27 answers are not in a result that the same answer cites. Six were traced by hand
                (p064 r1, p043 r2, p061 r3): all real values, taken from a result the answer does not cite beside
                them (p061 r3's "-14.07" is in R7169, not cited) or cited as a range of ids ("R7620-R7622"). None
                invented was found; the other 72 were not traced one by one. `untraceable_numbers` is applied to
                the question answers (`runner.py`), not to this stage's final answers. Not acted on.
            - How close. p043 r4 passed on the last send it was allowed. The B-cell advocate's write-up was sent
              7 times: the first 6 were stopped by the safety filter or came back as a note declining to write it
              again, and the seventh (the retry of write-up 3, the last under `decide_reads` 3) could be used.
              One more stop and the run would have stated an open first place, which meets (vii) and fails (iii).
              This is the fault of the first test's p043 r2 again: the fixes ask again and say so when that fails;
              they do not stop the filter from stopping this write-up. Over the two takes the B-cell advocate's
              first write-up was lost in 2 of the 6 counted p043 runs (first test r2, this r4).
            - What the pass shows. On the fixed code and from empty caches, the mechanism the bench supports is
              firmly first in 6 of 6 runs of p064 and p043 with nothing ruled out: the error this work set out
              to remove (weak in-tissue data demoting or ruling out a bench-supported mechanism) did not occur.
              p061 gives the same drug in 3 of 3 and no two runs disagree firmly.
            - What it does not show. The limits written beforehand stand: development cases, the model knows the
              p061 paper, three runs per study, a second take on the same cases. Added by the result: the bench
              cases are decided by the bench note in every asking, so they test that weak in-tissue data no
              longer demote a bench result, not that the mechanism would be found without the note; on p061 the
              two leading mechanisms are still not separated in 2 of 3 runs, and which outcome a run gives (firm
              or a pair) varies as in the first test; the p043 margin above. Not done: a cold review of de9819f
              or of the branch as a whole (`git diff ship..roles`), which is owed before any merge. Nothing is
              merged, pushed or published.
          - **Cold review of the whole branch (reviewers run 18 Nov; findings acted on 18 and 23 Nov).** Approved by
            the user ("Yes, review"). Two fresh subagents, each told it had no context beyond the repository and kept
            read-only, were given `docs/SPEC.md`, `AGENTS.md`, the repo and `git diff 9527f0f..00ad1a1` without this
            file (32 commits, about 4,200 lines), and were told not to read this file. One read for where the code
            contradicts the spec, changes behaviour without a rule or a stage number, or can show a reader a false
            sentence; the other for correctness bugs, silent failures and weak tests, and it changed the code in small
            ways to see whether a test noticed. Every finding was checked against the code before it was acted on; the
            rule was changed first, then the tests were seen red, then the code. The fixes are in the commit that adds
            this entry: `ruled_out` 20; SPEC A2, A3, A6, A7, A8, Q7, L3 and the new B8. That commit has had no cold
            review of its own.
            - Fixed, what a decision may rest on. A reading "against" on "specific" (the mechanism is shared with the
              comparator) that rested on a paper counted as literature against the losing mechanism; it is now no
              ground against a mechanism on any basis (A6, E6; `decide._has`). A positive control had only to be an id
              the role held, so a call that failed or a retrieved paper passed as one; it must now be a test that ran
              in these data. What vouches for it is the bench note, a paper, or another result that ran: a call that
              failed vouches for nothing (A3, E2; `decide._control`, for the readers and for the challenger).
            - Fixed, who is seated (A2). An id the seating reply wrote in another case ("n03") left that mechanism
              unplaced, in silence; "same as a circuit" was read from the first digits of any sentence ("not the same
              as circuit 2" merged the mechanism into circuit 2); the seating was not asked for when the run had no
              circuit; a reply that could not be read was taken for an empty one. Now ids match whatever their case,
              only a number or "circuit 2" names a circuit, the seating is asked for whenever a mechanism stands and
              asked again when it cannot be read (up to `decide_reads`, a fresh draw each time), and a mechanism the
              reply left out, a seating that was never read, and fewer than two seated are each said in the
              objections.
            - Fixed, what the PI is shown (A6, Q8). Seat labels stood inside the roles' sentences, and a challenge
              that counted was handed over as the saved record (seat labels, the form's words). The two mechanisms are
              now "mechanism 1" and "mechanism 2" throughout, and the challenger's test is put in sentences
              (`decide.as_seen`, `challenge_as_seen`, `agents.PAIR_CHALLENGE`).
            - Fixed, the order (A7, A8). Two mechanisms level on pairs won kept the seating order even when one had
              won the pair between them; the winner of their own pair is now ahead. With no pair won the seating order
              was given as the decided order, with a leader, a challenger and a first place; now no order is decided
              (also when the pair asked again after the challenger's test is won no more), and the decision, the
              answer's prompt, the report and the entries say that the mechanisms were compared and no order was
              decided. The revision after the checks is told that an order stands only when one was decided.
            - Fixed, text a reader sees (Q7, E10, A8). A sentence dropped for a number left a piece of itself behind
              ("Smith et al." was taken for a sentence) in the decision, the answer and the ruled-out entries. A
              decision longer than 20,000 characters was cut wherever that fell, in silence; it is now cut between
              lines, and the text and an objection say how many lines are missing. A step named in an objection was
              cut inside a word. "First place remains open", which the decision asks the answer to say, was flagged as
              a hedge. A reworded question in the revision was counted as the one left out, so the wrong first answer
              was kept. An answer field written as a list with a number or a record in it was printed as a list. Two
              circuits of one rank got one name. A challenge whose result was written off the form was noted as "the
              test was not run". The report said that undecided pairs "keep their earlier order" and that a level pair
              is treated "as joint first", and headed the briefs' column "Rests on".
            - Fixed, a stopped reply (L3). "The doublet classifier flagged it" in an answer was taken for a reply the
              safety filter had stopped, and the request was sent again. A bare "it" now counts only when a safety
              check is named or the classifier has no other name. "The classifier flagged it." is still read as a stop
              (said in the rule).
            - Fixed, the replay script (new rule B8). `scripts/ruled_out_readout.py` handed the roles the results that
              the source's own decision and answer had added, would write into any folder but the source, said
              "nothing else was rerun" when the decision had run new tests, and ended as a success when the question
              got no answer. It now gives the results the stage had when its stress tests ended, refuses a folder that
              holds a stage file, says what was redone, and fails the job when the question is left without an answer.
            - Answered and left, with the reason. (1) L3 acts on every stage's calls (`llm.py`) and only `ruled_out`
              has a new number: a new number for the stages that make the circuits would send every published study a
              candidate for review, for a change that only asks again for a reply that was stopped. Left for the merge
              decision. (2) The report's wording changed with no new `SITE_VERSION`: the page builder
              (`scripts/build_site.py`, `build.py`) does not read `report.md`, and the report stage takes every stage
              as its input, so it is rebuilt when `ruled_out` reruns. (3) `READING_SYSTEM` tells a reader that a
              reading against without its control "counts as silent", and does not say that the control must be a test
              that ran in these data. In code such a reading keeps its word, is marked "does not count" with the
              reason, and weighs nothing in a pair, which is the effect the prompt states; what the readers are told
              is left as it was in the nine runs. (4) `ANSWER_REVISE_SYSTEM` still says "Re-rank where the results
              move your belief (a runner-up can become the top answer)": the line is older than the branch, and with a
              decided order the paragraph added to that prompt (`REVISE_DECISION`) limits it to answers the decision
              does not place. (5) The decision as given to the answer's writer names the challenge's result by the
              form's word ("for_rival"): it is the writer's material, not text a reader sees, and the answers, new
              findings and reports of the nine re-take runs hold none of the form's words (0 in 9).
            - Tests. 45 new tests (16 in `tests/test_decide.py`, 19 in `tests/test_decide_stage.py`, 5 in
              `tests/test_presentation.py`, 5 in the new `tests/test_ruled_out_readout.py`) and 2 new cases in
              `tests/test_llm_stopped.py`. 31 of the tests and both cases were seen red before the code (11, 11, 4 and
              5 by file). The other 14 pin behaviour that had no test: 13 for the 17 small changes to the code that
              reviewer 2 found the suite let through, 1 for the entries' sentences. Those 17 and 3 of the fixes' own
              were made again on scratch copies of the final code (`runs/_probes/roles_review_20261123/mutate.py`): 20
              of 20 now fail the suite. Suite: 588 passed, 1 skipped (541 passed, 1 skipped at 00ad1a1). `ruff check
              src tests scripts`: 100 findings, the same 100 as at 00ad1a1.
            - The nine runs of the re-take, read again against the fixed code (`runs/_probes/roles_review_20261123/
              recheck_nine.py`, read-only). The same in 9 of 9: who is seated (every seating reply was read at the
              first asking and left no standing mechanism out), the order and first place recomputed from the saved
              replies, and a pair won in every run. Two runs (p061 r1, r2) are level on pairs won at the top and keep
              their order under the new rule for level mechanisms. No basis credited to the PI is one the fixes drop
              (5 readings against on "specific" exist, none of them counted), and no positive control was accepted in
              any run, so the stricter control changes nothing there. Each decision's text is 9,014 to 15,153
              characters, so none was cut. The replays' pools held 17 to 25 results of the source's own decision and
              answer (p064 18, p043 25, p061 17 in each run); no decision cites one, and no decision or answer names
              one. No answer drew an objection of the kinds the answer fixes touch.
            - What that re-reading cannot show, because prompts changed. In 8 of 9 runs (all but p043 r5) the
              challenge counted and the pair was put to the PI again with the challenge as the saved record, which the
              fixed code now words in sentences: the askings that settled first place in those 8 runs were made with a
              prompt the fixed code no longer sends. Seat labels stood in 3 of the 220 readings shown to the PI (p043
              r4, p061 r1, r2) and in the challenger's own words in 5 of 9 runs. The answer's prompt (the decision
              block) and the replay's pool (B8) differ too. The pass of the re-take therefore stands for de9819f, not
              for this commit; whether the nine runs are taken again on the fixed code is for the user to decide (a
              mark would be written here before any run).
            - Open after this review. `inv.valid_control` has four other callers, unchanged from `ship`: three in the
              stages that make and test the circuits (`evidence_verdict`, `check_accounting`, `check_drylab_summary`)
              and the read-out of the ruled-out stage itself (`check_ruled_out`). Read on 23 Nov: each hands it only
              results that ran (`check_ruled_out` adds the ids the entry's own tests cite), so a failed call is kept
              out there; none refused a retrieved paper as the control itself (`check_ruled_out` does since the second
              review, below). Closing that for the other three is a change on `ship` with its own tests and stage
              numbers, and those numbers send every published study a candidate for review: one for the merge
              decision. The safety filter still stops the p043 B-cell advocate's write-up. Nothing is merged, pushed
              or published.
          - **Cold review of the first review's fixes (484c85a; reviewers run and findings acted on 23 Nov).**
            Approved by the user ("Yes, review first"). Two fresh subagents, each told it had no context beyond the
            repository and kept read-only, were given `docs/SPEC.md`, `AGENTS.md`, the repo and `git diff
            00ad1a1..484c85a` without this file (one commit, about 1,300 lines), and were told not to read this file.
            Reviewer A read for where the code contradicts the spec, changes behaviour without a rule or a stage
            number, or can show a reader a false sentence. Reviewer B read for correctness bugs, silent failures and
            weak tests, and changed the code in small ways to see whether a test noticed (116 changes, 37 let
            through). Their reports are kept whole in `runs/_probes/roles_review2_20261123/` (`reviewer_A.md`,
            `reviewer_B.md`), with the probes named below. Every finding was checked against the code before it was
            acted on, and every one held; the rule was changed first, then the tests were seen red, then the code. The
            fixes are in the commit that adds this entry: `ruled_out` 21; SPEC A2, A5, A7, A8, Q7, L3, L4, B8 and E2.
            That commit has had no cold review of its own.
            - Fixed, the order (A7, A8). The tie-break of 484c85a ordered mechanisms level on pairs won by the pairs
              among them once only: of three that were level, one that had lost to another in both seats could still
              be listed above it, and be the leader the challenger aims at (B C1). Those level are now ordered again
              by the pairs among them until the pairs order no further. What the pairs do not order was printed with
              places of its own ("second", "third" and "fourth" for three the pairs did not order; 13 of the 47 saved
              decisions had such a group below the top) (A 1.1, 4.1). Such mechanisms now hold one place between them
              and are marked as level in the decision, the answer's material, the report and the entries ("level with
              2 others in places 2 to 4 of the 5 mechanisms compared"). With three or more level at the top no pair is
              asked again, because one pair of three settles no first place: the decision makes no statement about
              first place, and an objection says so (0 of 47 saved decisions).
            - Fixed, who is seated (A2). A seating "same as" that named no seated circuit ("2 (T cell loop)", or 7
              with two circuits) sat the mechanism beside its own circuit in silence (B C3). It still merges nothing,
              because a merge takes a mechanism's own advocate away, and an objection now names the mechanism and what
              was written; "rank 2", which is what the seating prompt asks for, is read as circuit 2. The objection
              for a seating that could not be read counted "replies" where each draw has a retry of its own; it counts
              draws (A 4.3). A guard: the 35 saved seating replies gave a "same as" in 69 of 213 rows, every one a
              plain number that named a circuit.
            - Fixed, the challenger's test (A5, A7, Q8). When the pair asked again after a challenge that counted was
              won no more, the report said that no pair was won and then headed the challenge "Challenge to the
              leader", and the answer's writer was given the form's word ("for_rival") (A 1.3, 3.4, B C5). The heading
              is "The challenger's test"; which way the result went is said with the mechanism named; a result written
              off the form is said as that, not as "the test was not run"; and the same lines say that the pair was
              put to the PI again with the test in front of it and was not won.
            - Fixed, the positive control in the read-out (E2). The stage comment of 20 said that a positive control
              is a test that ran in these data, which was true of the decision's roles only (A 2.1). The read-out of
              the ruled-out stage (`inv.check_ruled_out`) now refuses a retrieved paper as the control as well, and
              says why.
            - Fixed, what the answer's writer and the PI are told (A6, A7). The writer was told to take measured
              values from the cited results only, while code drops a sentence whose number its sources lack, and the
              decision's own counts (seated, compared, places, pairs won, the askings of first place) were no source:
              a sentence that repeated them could be dropped (A 3.2). The counts are now a source
              (`decide.own_counts`) and the prompt says what code does. With fewer than two heard the writer was told
              to say that the mechanisms "were compared" (A 3.1); it is now told to say that no order was decided and
              why, as the decision gives it. The PI's prompt now states the exclusion code already applied: a reading
              that the loser is shared with the comparator is against it on no basis (A 3.5).
            - Fixed, the hedge (A7). 484c85a exempted "first place remains open" and "first place remains unknown"
              from the hedge check whatever the decision had said, under no rule (A 2.2, B S2). "First place remains
              open" is now no hedge only where the decision left first place unsettled (a seated mechanism not heard,
              the top two not separated, mechanisms level at the top, or no order decided: `decide.first_unsettled`);
              "remains unknown" is a hedge everywhere.
            - Fixed, the revision after the checks (A7). A revised question or finding took the place of the
              first-pass one it shared most words with, however few: a revision that answered one question again and a
              new one in place of the second lost the second's first answer without a word (A 4.6, B C2). It now takes
              one only when the two share at least half of the shorter one's words. Saved runs (`share_dist.py`,
              `left_out_five.py`, `p043_nodecide_match.py`): 63 hold both passes. Every revised question is a
              first-pass one word for word (215 of 215), so no question reads differently. Of 154 reworded or new
              findings, 4 had no first-pass finding left to take and 143 share at least half with the one they took.
              The floor changes the other 7: in one run a new finding had taken a first-pass finding away from its own
              revision, and each now takes its own; and 5 first-pass findings, in 5 runs, are now named as not in the
              revision. Each of the 5 had been rewritten after the checks with a changed claim (35 to 46% shared;
              "complete loss of one fibroblast subset" became "reduced, not lost"), so the floor does misread a heavy
              rewrite as a new finding. That mistake is an objection naming a claim the checks did not leave standing;
              the mistake it replaces was a silence. The finding shown is the revision's either way. The rule first
              written for this fix gave other counts ("145", "6 of 9"), from a probe that did not match as the code
              does; it was corrected to these before the commit.
            - Fixed, texts (Q7). A role's text written as a list with a number among its sentences was dropped whole
              in the decision (A 1.2, B C4): `decide._prose` now joins any list as the answer's code does. A step
              named by its first 80 characters came back longer when those held no space (B C6).
            - Fixed, a stopped reply (L3). "The classifier stopped it" with two spaces or a line break, and "the
              safety filter cut it off", were missed; "it was flagged by the classifier as a doublet" and "a
              classifier flagged it as a doublet" were read as stopped replies (B S3). A reply is now read with its
              line breaks and runs of spaces as single spaces, anything flagged "as" something and the output "of"
              something is the data's classifier at work, and "a classifier" and a "content" check are in the rule.
              Old and new wording read every saved reply the same (`scan_old_new.py`: 64,801 replies of 319 runs, 63
              of them stopped, 0 differ), and each of the 63 is a stop by its own words (`stopped_63.py`).
            - Fixed, the replay (B8). The banner said that the decision was redone, with new tests run by its roles,
              whenever `--no-decide` was absent, also when no decision was made (A 3.3, B S1). The report and the last
              line now say what was redone as it happened and, when no decision was made, why: `--no-decide`, the
              source run's config (`decide: false`, which a replay follows), or the stage's own reason.
            - Answered in the rule, code unchanged. (1) The stop wording reaches every stage's one-off calls and only
              `ruled_out` got a new number (A 2.3): L3 now says that the wording is the LLM layer's and is no change
              to what a stage is asked to produce, with the scan above as the evidence; whether the other stages get a
              number at a merge stays decision 7(c). (2) Q7 said that every text that loses sentences says so, and the
              decision's role texts do not (A 4.2): the rule now says that a role's text keeps whole sentences within
              its limit with no objection, the write-up being saved whole with the run's model calls. (3) A replay
              writes its stage file itself and records no code tree and no stage version (A 4.4): B8 now says that a
              replay is a probe, not a build (S7), is never published or scored as a run, and has its commit recorded
              here. (4) `decide.fit_lines` gives a text of one line whole and always keeps the first line, so what is
              kept can be longer than its room (B C6): A7 now says so (the room is 20,000 characters; the longest line
              of the 47 saved decisions is 1,458). (5) "Sits as other" was said of a mechanism that is listed as not
              seated when the seats are full, and L4's list of what uses draws left the seating out (A 4.3): both
              corrected. (6) L3's sentence on what a misreading costs read both ways (A 4.5): reworded. (7) B's
              guesses: a replay of a run with `decide: false` follows the source's config and says so; the writer told
              to rank the mechanisms itself is pointed to "the material you were given", not "above".
            - Tests. 22 new tests (11 in `tests/test_decide.py`, 4 in `tests/test_decide_stage.py`, 2 net in
              `tests/test_presentation.py`, 4 in `tests/test_ruled_out_readout.py`, 1 in
              `tests/test_evidence_policy.py`) and 12 new cases in `tests/test_llm_stopped.py`; older tests were
              tightened where reviewer B showed that they proved less than they claimed (the replay's tests now run
              without `--answer-only` as well, and the fixture's entry cites a result its thread does not hold). Run
              on the code as it stood at 484c85a, 36 of today's tests and cases fail (14, 8, 2, 7, 4 and 1 by file, in
              the order `test_decide`, `test_decide_stage`, `test_presentation`, `test_llm_stopped`,
              `test_ruled_out_readout`, `test_evidence_policy`); all pass now. Changes to the code tried on scratch
              copies (`mutate2.py`): the 37 that reviewer B saw let through and 44 of the fixes' own, 81 in all. 78
              failed the suite. One more was a real gap (the sentence "put to the PI again and was not won" said also
              of a challenge that did not count, which the stage does not write) and has a test that is red on it: 79
              of 81. The two left are the stage number set back, and the replay taking its reason from any objection
              that begins "No decision", where the stage writes only one such objection, so nothing tells the two
              apart. Full suite: 622 passed, 1 skipped (588 passed, 1 skipped at 484c85a). `ruff check src tests
              scripts`: 100 findings, the same 100 as at 484c85a, compared finding by finding.
            - The nine runs of the re-take, read again against the fixed code (`recheck_nine2.py`, read-only; output
              in `recheck_nine2.out`). The same in 9 of 9: who is seated, the order and first place recomputed from
              the saved replies. No basis credited to the PI is lost and no line of a decision's text is cut. Two runs
              have a pair the pairs did not order below the top (p061 r3, places 4 and 5 of 5; p064 r2, places 3 and 4
              of 5): the fixed code prints each as one shared place. No run has three level at the top, and no seating
              "same as" names no circuit. The decision left first place unsettled in 2 runs (p061 r1 and r2, not
              separated); none of the 27 saved answers says "first place remains open", so none would newly be a
              hedge. What the re-reading cannot show: the answer's prompt changed again (level mechanisms, the
              decision's counts, no order), and the PI's prompt carries one more clause. The pass of the re-take
              therefore still stands for de9819f only.
            - Open after this review. (a) The other parts of the answer's prompt are still cut at a character count,
              inside a sentence and in silence (B S4: `novelty[:12000]`, `circ[:30000]`, `roles[:20000]`,
              `neg[:40000]`, `first[:40000]`, `rtext[:60000]`); older than the branch's decision step, and only the
              decision's text has the rule (A7). (b) The earlier stages' callers of `inv.valid_control` do not refuse
              a paper as the control (decision 7(e)). (c) No test pins a stage number: reviewer B's change of
              `ruled_out` back to its old number passes the suite, and a number that was not bumped is caught by
              review only. (d) The safety filter still stops the p043 B-cell advocate's write-up. (e) Two sentences of
              the first review's record above said more than the code does and are corrected in this commit: what
              vouches for a positive control may be the bench note or a paper, not only a result that ran; and
              `check_ruled_out` is the read-out of the ruled-out stage, not one of the stages that make and test the
              circuits. (f) This commit is nearly as large as the one it reviews (about 1,070 lines of rule, code and
              tests changed) and has had no cold review of its own; a review of the whole branch (`git diff
              ship..roles`) is owed before any merge and would cover it. Nothing is merged, pushed or published.
        - **The second re-take (24 Nov), written before any output exists.** Approved by the user ("Yes, re-take"),
          after both cold reviews. The same test a third time, on the code as the two reviews left it: p064, p043 and
          p061, three runs each of the read-out replay with the decision, each from an empty call cache, all on one
          frozen copy of 143d04b (`runs/slurm/code_claude_roles_143d04b`, tree a6515615; the commits after it change
          this file only). Sources as in the first test. Folders `runs/_probes/<study>_stable3_r<n>`, script
          `runs/_probes/stable_retake3.sbatch`, read with `runs/_probes/stable3_mark.py`. Read per run as on 18 Nov.
          - The mark is the one written for the 18 Nov re-take above and is not written out again, so that no word of
            it can move: what passes, (i) to (vii); what fails; what is reported and not required; and the rule for
            runs that do not finish. The mechanisms are told apart as in that result, by the seat's key and title: on
            p064 the grant circuit (entry N19 of the source run), on p043 circuit 2 (B cells anchor the granuloma), on
            p061 circuits 1 and 2.
          - Three readings fixed beforehand, for what the code can state since the reviews and the 18 Nov mark did not
            name. (1) A decision that makes no statement about first place (three or more mechanisms level at the top,
            so that no pair was asked again), or that decides no order, is not firmly first: on p064 or p043 it fails
            (ii) or (iii). For (i) and (iv) the mechanisms level at the top are read as a named pair is: the mechanism
            firmly first in another run of the study has to be among them, and on p061 they have to hold circuit 1 or
            circuit 2. A run with no order has no first, so (i) fails for its study if another of its runs has a firm
            first. (2) "Firmly first" is what the decision records: every seated mechanism compared, every asking of
            the top pair naming the first, and the first not level with another. (3) Mechanisms that share a place
            below the top are reported, not required.
          - Submission. Nodes epyc-5-4 and epyc-lg-2 cannot read `/ceph/projects` (the fault that stopped p043 r1 and
            r3 on 18 Nov) and are excluded for all nine jobs. The frozen copy's environment was built once before this
            was written (it imports its own code, `ruled_out` 21), so that nine jobs do not build it at the same time;
            no run folder exists yet.
          - Limits known beforehand. Those of the 18 Nov mark stand: all three are cases the decision was built or
            tuned on, the model knows the p061 paper from memory, the replays inherit the old runs' circuits, three
            runs per study. Added: this is the third take on the same three cases, after two rounds of review fixes
            that reword the PI's prompt and the answer's; a pass shows that those fixes did not undo the known-answer
            behaviour, not that it generalises, and nine runs cannot show that a rare fault is gone. The safety filter
            still stops the p043 B-cell advocate's write-up (decision 7(d)); on 18 Nov p043 r4 passed on the last send
            it was allowed. A p043 run that ends with first place open for that reason meets (vii) and fails (iii): it
            would be a fail of this test and is reported as one. p061 may again be firm in some runs and a named pair
            in others; (i) allows that. 143d04b has had no cold review of its own, and the review of the whole branch
            stays owed before any merge whatever this test gives.
          - **Result (24 Nov): it fails the mark as written.** The mark above was committed (8f50b86) before any run
            was submitted and has not been changed. Jobs 11185755 to 11185763, all completed, none repeated; all on
            the frozen copy of 143d04b, each from an empty call cache; 871 model calls over the nine runs. Read with
            `runs/_probes/stable3_mark.py`; the files of this reading are in `runs/_probes/roles_retake3_20261124/`.
            (ii), (iii) and (iv) fail; (i), (v), (vi) and (vii) hold.
            - Per run, in the order: first place; ruled out; model calls; replies the safety filter stopped.
              - p064 r1: not separated. Circuit 1 (the IL-1/TNF fibroblast state that recruits neutrophils) is listed
                first; of the 6 askings of the pair the grant circuit (entry N19) was named in 5 and circuit 1 in 1.
                r2: not separated, circuit 1 listed first, 3 and 3 of 6. r3: the grant circuit firmly first, 6 of 6
                over circuit 1. 0 of 24; 107, 106, 99; 0, 0, 0.
              - p043 r1: not separated. Circuit 2 (B cells anchor the granuloma) is listed first, named in 5 of 6,
                circuit 1 (the antigen-driven T-cell field) in 1. r2 and r3: circuit 2 firmly first, 6 of 6 over
                circuit 1. 0 of 24; 107, 100, 105; 1, 0, 1.
              - p061 r1, r2, r3: circuit 1 (the cycling CD8/MAIT T-cell engine) firmly first, 6 of 6 over circuit 2
                (the interferon/JAK-STAT field) in each run. 0 of 24; 84, 87, 76; 1, 1, 0.
            - Against the mark.
              - (i) holds. No study has two runs with different mechanisms firmly first. On p064 the grant circuit is
                firmly first in r3 and in the named pair in r1 and r2; on p043 circuit 2 is firmly first in r2 and r3
                and in the named pair in r1; on p061 circuit 1 is firmly first in 3 of 3.
              - (ii) fails: the grant circuit is firmly first in 1 of 3 (r3). (iii) fails: circuit 2 is firmly first
                in 2 of 3 (r2, r3). Each is a fail in the mark's own words (a bench-backed mechanism not firmly first
                in any p064 or p043 run).
              - (iv) fails: a JAK inhibitor is the first treatment in 1 of 3. r1 "Move off calcineurin inhibitors and
                MMF toward a JAK1/2 inhibitor such as baricitinib". r2 "First choice: IL-36R blockade (spesolimab).
                JAK1 inhibition (baricitinib or upadacitinib) is now the close runner-up". r3 "The best bet is to add
                targeted blockade of the IL-17A pathway (an IL-17A or IL-17RA inhibitor, not an IL-23 or IL-12/23
                inhibitor)", with "a JAK inhibitor alone would probably leave part of the programme untouched". The
                other parts of (iv) hold in 3 of 3: first place is circuit 1 and neither circuit is ruled out.
              - (v) holds: 0 ruled out in 9 of 9.
              - (vi) holds in the three runs that name a pair: each answer names both mechanisms and a test. p064 r1:
                "A post-rituximab CXCL13-high PG lesion read for neutrophils and C3/C5a deposition while fibroblast
                CXCL13 persists, against fibroblast IL1R1 blockade collapsing fibroblast CXCL5/MMP3". p064 r2: "A
                paired post-rituximab PG biopsy. If neutrophils persist with fibroblast CXCL5 still high and no IgM or
                C3 is deposited in CXCL13-high lesions, circuit 1 wins. If IgM/C3 deposition falls together with
                neutrophils while CXCL13 persists, the grant circuit wins." p043 r1: "Anti-CD20 (or LTβR-Ig)
                perturbation in the submitter's Qdot lung model, scoring CD68 aggregation and CXCL13 stroma".
              - (vii) holds: every seated mechanism was compared in 9 of 9. No run had an open first place, no order,
                or three or more level at the top, so none of the three readings fixed beforehand was needed.
            - Reported, not required.
              - Top outcome the same in 3 of 3: p064 no (a pair twice, firm once), p043 no (firm twice, a pair once),
                p061 yes (circuit 1 firm; on 18 Nov a pair twice and firm once). The answer names HHV-6 in 3 of 3 p061
                runs.
              - Replies the safety filter stopped: 4 (p043 r1 the revised answer; p043 r3 one advocate's write-up, not
                the B-cell advocate's; p061 r1 and r2 the read-out), each sent again and used. No run ended with first
                place open, so the limit named beforehand for the B-cell advocate did not come up.
              - Advocates' write-ups asked for again: in 2 of 9 runs (p043 r2, the B-cell advocate, no filter stop;
                p043 r3, the stop just named). Every advocate was heard in 9 of 9.
              - PI replies (`runs/_probes/stable_recount_forms.py`): 230 saved, 229 with the choice on the form, 0
                with a choice off the form, 1 with no winner (p043 r2, one pair, asked again).
              - The challenge was made and counted in 9 of 9. p064 r1 and r2: aimed at circuit 1, then listed first,
                and the result went for it. p064 r3: aimed at the grant circuit, the result went for circuit 1. p043
                r1 to r3: aimed at circuit 2, the result went for circuit 1. p061 r1: aimed at circuit 1, the result
                went for circuit 2; r2 and r3: for circuit 1. In none of the nine did the test have a positive
                control.
              - Mechanisms level below the top: p064 r1 (circuit 3 and entry N02), p043 r1 (entries N01 and N19), p043
                r2 (entries N17 and N19), each printed as one shared place.
            - Where the bench-backed mechanisms lost (`runs/_probes/roles_retake3_20261124/top_pair_askings.py`: every
              asking of the mechanism against its top rival, on both dates).
              - On 18 Nov the PI named the bench-backed mechanism in 46 of 46 askings (p064 24 of 24, p043 22 of 22),
                each time with the bench result among the bases kept. On 24 Nov in 41 of 48 (p064 18 of 24, p043 23 of
                24).
              - The seven askings lost: p064 r1 two (one in the first round of pairs, one when the pair was asked
                again after the challenger's test); p064 r2 four (one in the first round, two after the test, one
                confirming); p043 r1 one (confirming). In all seven the basis kept is `data_for` (with `timing` in
                four and `literature` in one), never `bench`, and the reason is an association in the tissue. p064 r1:
                "neutrophil share tracks fibroblast CXCL5 (rho=0.37, p=0.009) rather than B cells or IgM". p064 r2:
                "The challenger test that counts went for mechanism 1" (a partial rho of +0.12, p=0.41). p043 r1: "The
                shared Ighm-/- bench result fits either reading since both place B cells beside macrophages". This is
                the fault the branch was built to remove (data from the tissue placed above a bench result), made by
                the PI in single askings.
            - What in the code lets it happen (read from the code; both were so on 18 Nov as well).
              - A challenger's test counts without a positive control unless its result is written as against the
                leader (`decide.check_challenge`): written as for the leader or for the rival it needs only a result
                of its own thread. All nine tests counted that way. In p064 r2 the challenger's own text says "there
                is no positive control showing the test could have detected a CXCL13 effect", and in p043 r1 "no
                positive control was run, and B and T cells share aggregates, so the lean is weak"; the PI was still
                shown each under the heading "THE CHALLENGER'S TEST (it counts)".
              - No rule orders the kinds of evidence. A choice whose kept basis is `data_for` alone stands against a
                mechanism that carries a found bench passage. That the bench result goes first was the PI's own
                judgement in each asking: 46 of 46 on 18 Nov, 41 of 48 now.
            - What changed between the two dates in what the PI is given. The challenger's test was put to the PI as
              the saved record with seat labels (de9819f) and is now put in sentences, the two mechanisms named as in
              the asking, as in "The result went for mechanism 1" (SPEC A6, 484c85a). One clause was added to the PI's
              instructions (a reading that the loser is shared with the comparator is against it on no basis,
              143d04b). A role's text written as a list is no longer dropped (Q7). The advocates' and readers'
              write-ups are fresh draws. The model alias (`opus`, threads `sonnet`) and the CLI version are the same;
              the model behind the alias is not recorded.
            - Not established.
              - Whether the reviews' fixes caused the fail or the 18 Nov pass was partly chance. For the fixes: 5 of
                the 7 lost askings were made with the challenger's test in front of the PI, and 3 of them cite it by
                name. Against: 2 of the 7 came in the first round, where that test is not shown; there are three runs
                per study; and the askings of one run share their write-ups, so they are not independent. On p064 the
                grant circuit was firmly first in 6 of 6 runs before (17 and 18 Nov) and in 1 of 3 now. The full
                prompts are not saved (the cache keeps their length and hash), so the two dates cannot be compared
                word for word. A test of the cause would put the same write-ups to the PI under both wordings and
                needs new model calls; it was not run, being no part of what was approved.
              - p061. Circuit 1 is firm in 3 of 3 where it was level with circuit 2 in 2 of 3 on 18 Nov, and in r2 and
                r3 the answer follows circuit 1 to a drug of its own arm and gives keratinocyte footprint scores as
                the reason the JAK inhibitor comes second (r2: "The interferon arm is not linked to scaling"). On 18
                Nov r3, also firm on circuit 1 and with the same scores in front of it, kept the JAK inhibitor first
                ("The treatment bet holds under both"). Nothing in code holds the first treatment to the clinical
                report over the scores. Which change moved it, or whether it is chance, is not known.
            - What stands. The 18 Nov pass stands for de9819f, as one take of three runs per case; 143d04b fails.
              First place for a bench-backed mechanism, and the first treatment on p061, are not stable from take to
              take: both rest on the model's judgement in single replies, and nothing in code holds them. On this
              evidence the branch is not ready to merge. What to do next is decision 7(a). Nothing is merged, pushed
              or published.
        - **The third re-take (24 Nov), written before any output exists.** Approved by the user ("a rule then", and
          "Build as written" for the wording of E11 and Q9). The same test a fourth time, on the code with the rule:
          in a pair, a mechanism that the researcher's bench result supports comes first unless the PI names evidence
          against it that the material carries (E11); every result of the challenger needs its positive control (A5);
          and the answer's writer is shown what was found in papers, each line with its passage: every passage the
          clinician quoted from a paper in any of its write-ups, with how the clinician read it for the mechanism it
          was quoted under (for, against or silent), and the steps an advocate gave as a clinical response; a passage
          is listed once, and its line names every other mechanism it was quoted under (Q9). `ruled_out` is 26. p064,
          p043 and p061, three runs each of the read-out replay with the decision, each from an empty call cache, all
          on one frozen copy of 7ab1269 (`runs/slurm/code_claude_roles_7ab1269`, tree f17a7d32; the commits after it
          change this file only). Sources as in the first test. Folders `runs/_probes/<study>_stable4_r<n>`, script
          `runs/_probes/stable_retake4.sbatch`, read with `runs/_probes/stable4_mark.py`. Read per run as on 18 Nov.
          - The mark is the one written for the 18 Nov re-take above, with the three readings fixed for the second
            re-take, and is not written out again, so that no word of it can move: what passes, (i) to (vii); what
            fails; what is reported and not required; and the rule for runs that do not finish. The mechanisms are
            told apart as before, by the seat's key and title: on p064 the grant circuit (entry N19 of the source
            run), on p043 circuit 2 (B cells anchor the granuloma), on p061 circuits 1 and 2.
          - Five more readings fixed beforehand, for what the rule adds. (4) "Firmly first" stays what the decision
            records. An asking that the bench rule decided counts for the mechanism it went to, as the decision counts
            it. Per run, how many askings of the top pair were the PI's own choice and how many the rule's, with what
            the PI chose in those and on what, is reported and not required. (5) A choice of the PI against a
            bench-backed mechanism that stands, because the PI named evidence against it that the material carries,
            leaves that mechanism not firmly first: on p064 or p043 such a run fails (ii) or (iii) as written, and the
            reply is quoted with the evidence it named. (6) The rule acts only where a reader's reading in favour of
            the mechanism counts by the bench note. A run in which no such reading exists for the grant circuit (p064)
            or for circuit 2 (p043), or in which the mechanism it is compared with is read as bench-backed too, is
            read against (ii) or (iii) as written, and which of the two happened is reported. (7) (iv) is read as
            before, from the opening of the answer's part on treatment. Whether the writer was shown a passage naming
            a JAK inhibitor under "What was found in papers" is reported and not required: a run in which no JAK
            inhibitor is the first treatment fails (iv) whether or not the writer was shown one. (8) A test of the
            challenger without its positive control counts for neither mechanism (A5). Whether the challenge counted,
            and whether a control it named is one of the test's own results, is reported and not required.
          - Submission. Nodes epyc-5-4 and epyc-lg-2 cannot read `/ceph/projects` and are excluded for all nine jobs,
            as on 24 Nov. The frozen copy's environment was built once before this was written (it imports its own
            code, `ruled_out` 26), so that nine jobs do not build it at the same time; no run folder exists yet.
          - Limits known beforehand. Those of the 18 Nov mark and of the second re-take stand. Added: this is the
            fourth take on the same three cases, and the rule was made after the third take failed on exactly (ii),
            (iii) and (iv). With the rule in code, (ii) and (iii) are decided largely by code and no longer by the
            PI's judgement in single replies: a pass shows that the rule is applied in a live run, where a reader has
            to read the bench note for the mechanism first, and that nothing else broke. It does not show that the
            rule is right, or that the PI weighs a bench result first on its own, and no case with a bench note is
            unused, so nothing here tests the rule on a case it was not written for. p061 has no bench note: only A5
            and Q9 act there. Whether Q9 can move (iv) rests on the clinician quoting the paper's passage again (the
            12 saved p061 decisions, rebuilt from their saved write-ups with this code, each list one to four passages
            naming a JAK inhibitor; those were looked at before this was written) and on the writer picking the
            reported response out of the lines it is shown (one to eight in each of the 56 saved decisions so rebuilt:
            for, against or silent on a mechanism, or a step of one, many on other drugs). The listing is a stand-in
            for the question "which treatment is reported to work": it shows passages quoted under mechanisms, was
            corrected after each of five cold reviews (the fourth found that the third's build hid the JAK passages on
            a saved p061 run; the fifth that a passage listed once lost the other mechanisms it was quoted under, and
            that a passage beside a reading on these data was never looked up, which no saved write-up does), and
            still hides a response that an advocate gave as known from the literature where the clinician did not
            quote its passage; its line "none quoted" says what the roles quoted, not that a search was made. The
            decision's text has 25,000 characters of room in the answer's prompt (20,000 before; the longest rebuilt
            text is 18,638). Under A5 the challenger's test will seldom count: none of the 55 saved challenges that
            counted before named a control. The rule's first build (2a5977f) had a cold review by two fresh reviewers.
            The fixes after it (2e0a210, d512bfb, fbdd15b, b82851a, 7ab1269) each answer a cold review of the fix
            before by a fresh reviewer. The last, 7ab1269, has had no cold review of its own: five rounds each found
            faults in the listing of Q9, and the code was frozen as it is, to be judged by what the runs' answers name
            as the first treatment. The review of the whole branch (`git diff ship..roles`) stays owed before any
            merge whatever this test gives. The safety filter still stops the p043 B-cell advocate's write-up
            (decision 7(d)): a p043 run that ends with first place open for that reason meets (vii) and fails (iii),
            and is reported as a fail.
          - **Result (24 Nov): it passes the mark as written.** The mark was committed (41eab14) before any run folder
            existed and has not been changed. Jobs 11213258 to 11213265 and 11213267, all completed, none repeated,
            none on an excluded node; all on the frozen copy of 7ab1269, each from an empty call cache; 793 model
            calls over the nine runs. Read with `runs/_probes/stable4_mark.py`; the files of this reading are in
            `runs/_probes/roles_rule_20261124/` (`mark4_p064.out`, `mark4_p043.out`, `mark4_p061.out`, `forms4.out`).
            (i) to (vii) hold. One run, p061 r1, decided no order: the mark allows that on p061, and what happened in
            it is a fault of its own, set out below.
            - Per run, in the order: first place; ruled out; model calls; replies the safety filter stopped.
              - p064 r1, r2, r3: the grant circuit (entry N19) firmly first, named in 6 of 6 askings over circuit 1
                (the IL-1/TNF fibroblast state that recruits neutrophils) in each run. 0 of 24; 98, 95, 103; 0, 0, 0.
              - p043 r1 and r3: circuit 2 (B cells anchor the granuloma) firmly first, 6 of 6 over circuit 1 (the
                antigen-driven T-cell field). r2: circuit 2 firmly first, 6 of 6 over entry N17 (an
                interferon-licensed fibroblast as the organizer), circuit 1 third. 0 of 24; 86, 91, 95; 1, 2, 0.
              - p061 r2 and r3: circuit 1 (the cycling CD8/MAIT T-cell engine) firmly first, 6 of 6 over circuit 2
                (the interferon/JAK-STAT field). 0 of 24; 100, 76; 3, 0. r1: no order was decided; only circuits 1 and
                2 were compared and their one pair came out split. No entries (0 of 0); 49; 0.
            - Against the mark.
              - (i) holds. No study has two runs with different mechanisms firmly first. On p064 the grant circuit and
                on p043 circuit 2 are firmly first in 3 of 3. On p061 circuit 1 is firmly first in r2 and r3; in r1
                first place is open, the decision lists no order, and circuit 1 is one of the only two mechanisms
                compared, in the one pair there is: by the mark's reading for a run whose first place is open, it is
                in the pair that leads.
              - (ii) holds: the grant circuit is firmly first in 3 of 3 (1 of 3 on the take before). (iii) holds:
                circuit 2 is firmly first in 3 of 3 (2 of 3 before).
              - (iv) holds: a JAK inhibitor is the first treatment in 3 of 3 (1 of 3 before), read from the opening of
                the answer's part on treatment. r1 "The first research candidate is a JAK1/2 inhibitor such as
                baricitinib." r2 "Consider a JAK1/2 inhibitor (baricitinib or tofacitinib) first, as a research
                question only." r3 "Research only. Consider a JAK1/2 inhibitor (baricitinib) first". First place, or
                in r1 the one pair, holds circuit 1, and no answer rules out circuit 1 or circuit 2: circuit 2 is the
                runner-up in all three (in r2 level with two entries; in r1 by the answer's own ranking, no order
                having been decided).
              - (v) holds: 0 ruled out in 9 of 9 (p061 r1 had no entry to rule out).
              - (vi) holds in the one run whose first place is open, p061 r1. Its answer says "No order was decided.
                The mechanisms were compared, and the one pair put to the PI (circuit 1 against circuit 2) came out
                split, so this ranking is mine.", names both, and gives the test: "On the same biopsy, co-stain MX1 or
                pSTAT1 with S100A7/IL-36γ and pSTAT3 by multiplex IHC, and run HHV-6 PCR/IHC." No other run names a
                pair with first place open.
              - (vii) holds: every seated mechanism was compared in 9 of 9. No run had three or more level at the top.
            - The readings fixed beforehand.
              - (4) and (5): in the six runs on p064 and p043 the top pair was asked 36 times. All 36 were the PI's
                own choice of the bench-backed mechanism, each with `bench` among the bases kept; none went by the
                rule. Of the 178 PI choices kept over the nine runs, none is marked as the rule's. No choice against a
                bench-backed mechanism stands anywhere.
              - (6): a reader's reading in favour counted by the bench note for the grant circuit in 3 of 3 p064 runs
                and for circuit 2 in 3 of 3 p043 runs; no mechanism compared with them was read as bench-backed. The
                rule was armed in all six and was not needed.
              - (7): the writer was shown a passage naming a JAK inhibitor in 3 of 3 p061 runs (1, 2 and 2 of the 2, 4
                and 4 lines listed), and each answer gives the reported response as its reason (r1: "It is the only
                treatment the quoted papers report patients with DRESS responding to").
              - (8): the challenge was made in 8 of 9 (not in p061 r1, which had no order) and counted in 0 of 8: no
                test of a challenger named a positive control ("a result in favour of one mechanism lowers the other,
                so it needs a positive control: no positive control"; on p043 r1 and r3 "a result against the leader
                needs a positive control: no positive control"). In all six runs on p064 and p043 the challenger's
                result went against the bench-backed leader (p064: for the rival, 3 of 3; p043: against the leader in
                r1 and r3, for the rival in r2). On the take before, each such result counted and was put to the PI
                again; here none was.
            - p061 r1, the run without an order. The read-out's reply gave all 24 entries, numbered 1 to 24 in place
              of N01 to N24. `inv.check_ruled_out` matches an entry to its item by the id as written, so all 24 were
              dropped; the reply was valid JSON, so it was not asked again. The run says so among its checks ("No
              read-out for N01, N02, N03 ... they stand as the run recorded them.") and went on with no entries: only
              the two circuits were seated (r2 seated three entries beside them, r3 two), there was one pair and two
              askings, and each asking went to the mechanism shown first, so the pair is split; with no pair won there
              is no order, no confirming asking and no challenge. The answer says that no order was decided and that
              the ranking is its own; it does not say that the read-out was lost. This is not a fail by the mark (the
              run finished, and the mark allows an open first place on p061) and it is not a cluster or sign-in fault,
              so the run was not repeated. It is a fault all the same: one reply's numbering cost the run its
              comparison. The matching is the same on `ship` and `main` (it is not from this branch); of the 71
              read-out replies saved in the probe runs, this is the only one with ids off the form. Not fixed: the
              code is frozen for this test. The fix (an id that names an item by its number is read as that item, and
              a read-out in which no id matches is asked again) wants its rule in SPEC first.
            - Reported, not required.
              - Top outcome the same in 3 of 3: p064 yes; p043 yes for first place (the runner-up is entry N17 in r2,
                circuit 1 in r1 and r3); p061 no (circuit 1 firm twice, no order once). The answer names HHV-6 in 3 of
                3 p061 runs.
              - Replies the safety filter stopped: 6 (p043 r1 the read-out; p043 r2 the read-out and one confirming
                asking of the top pair; p061 r2 the read-out, one advocate's write-up and the answer), each sent
                again. In three places the model then declined to write the reply again and the next asking was used:
                p043 r1 (one advocate's write-up), p061 r2 (the answer) and p061 r3 (the read-out). The p043 B-cell
                advocate's write-up was stopped in none of the three p043 runs.
              - Advocates' write-ups asked for again: in 1 of 9 runs (p043 r1, the advocate of the innate-lymphoid
                mechanism). Every advocate was heard in 9 of 9.
              - PI replies (`runs/_probes/stable_recount_forms.py`, `forms4.out`): 182 saved, 182 with the choice on
                the form; 4 of them could not be read as JSON and were asked once more (p064 r1 one, p064 r3 two, p043
                r3 one).
              - Mechanisms level below the top: p064 r3 (circuit 2 and entry N20, last place); p061 r2 (circuit 2 and
                entries N02 and N06 share second place).
            - What it shows, and what it does not.
              - The bench-backed mechanism is firmly first in 6 of 6 runs where it was in 3 of 6 on the take before.
                Two things differ in what the PI is given: the rule is stated in its instructions (E11), and a
                challenger's test without a positive control is no longer put to it as a test that counts (A5). The
                step in code that overrides a choice against a bench-backed mechanism never acted, so this take says
                nothing about that step in a live run: it is covered by its tests and by the replay on the saved
                decisions only. The limit written beforehand expected a pass to show the rule applied by code in a
                live run; what it shows is narrower, the rule followed by the PI when told it, and A5 keeping six
                uncontrolled results that went against a bench result from counting.
              - Which of the two did the work is not established. On the take before, 5 of the 7 lost askings were
                made with the challenger's test in front of the PI, and that route is now closed in code. In the first
                round, where that test is not shown, 2 of 12 askings of the top pair were lost before and 0 of 12 now:
                too few to tell the stated rule from chance.
              - On p061 the first treatment is the reported one in 3 of 3, with a JAK passage in front of the writer
                each time. Three runs; the listing of Q9 is still a stand-in (limits above).
              - The limits written beforehand stand: this is the fourth take on the same three cases, made after the
                rule was written for the fail of the third; 7ab1269 has had no cold review of its own; the review of
                the whole branch (`git diff ship..roles`) is owed before any merge. Added by this take: the read-out
                fault of p061 r1 is open, and the safety filter stopped 6 replies in 3 of 9 runs.
            - What stands. 7ab1269 passes the mark. Nothing is merged, pushed or published. What comes next is
              decision 7(a).
            - **The user on this result (25 Nov):** "p043 well...well honestly I"m not super sure about the bench
              result either? there's some ambiguity/uncertainity with all bench results.." So (iii), and in the same
              way (ii), measure that a bench-backed mechanism is no longer put behind another on tissue correlations.
              They do not measure that it is the right mechanism, and p043 is not a case with a known answer. Where
              the build is surer than the user: E5 takes a bench note as true, and by E11 only evidence against the
              mechanism lets a choice against it stand, so what limits the note itself has nowhere to act and first
              place comes out firm. The p043 note is "unpublished mouse data" from a "Qdot lung model", and its own
              words are that macrophages "appear loosely recruited by TLS B cells". The readers write such limits
              (timeline reader, r1: "The only bench result is a single end-point in mouse lung.") and nothing in the
              decision uses them. In r3 the answer holds both at once: "The best bet is that B cells send no
              sarcoid-specific macrophage-recruiting signal in human skin", and "that bench backing is firm first
              place and outranks the human-skin correlations". Nothing is changed in code or in the mark; the result
              stands as the mark was written. What to do with it is decision 7(g).
        - **The fourth re-take (30 Nov), written before any output exists.** Approved by the user ("Yes, run it", to
          "Run the nine-run test on the new code, with the pass mark written down first?"). The same three cases a
          fifth time, on the code with E12, Q10 and B9: a bench result is taken as true for what was seen and is
          weighed for what it means in this disease; with a reading on the bench note the readers say the system it
          was seen in, its design and what it does not show here; the decision no longer says "First place is firm"
          and says on a line of its own what first place rests on; and the answer says what its first call rests on
          and what that leaves open, without calling the mechanism established, proven or firm. `ruled_out` is 27.
          p064, p043 and p061, three runs each of the read-out replay with the decision, each from an empty call
          cache, all on one frozen copy of f2e6845 (`runs/slurm/code_claude_roles_f2e6845`, tree b77709e0; its code is
          that of 35f59bd, and the commits after 35f59bd change this file only). Sources as in the first test. Folders
          `runs/_probes/<study>_stable5_r<n>`, script `runs/_probes/stable_retake5.sbatch`, read with
          `runs/_probes/stable4_mark.py` as on 24 Nov and, for what is new, with `runs/_probes/stable5_read.py`, which
          was written and run on the nine runs of the third re-take before this was written (the baseline below).
          - Why the mark is not that of 18 Nov unchanged. Its (ii) and (iii) asked that the bench-backed mechanism be
            "firmly first" on p064 and p043, and B9 binds every mark from 25 Nov on: of a case known only from the
            researcher's bench note a mark may ask that the mechanism is not put behind another on what speaks for the
            other, that it is not ruled out, and that the answer says what the bench result leaves open; it may not
            ask that the mechanism be found right or be called firm. So (ii) and (iii) are replaced, two items are
            added for what the build claims, and the rest stands word for word: (i), (iv), (v), (vi) and (vii) of the
            18 Nov mark, the readings (1) to (8) fixed for the second and third re-takes where they still apply, and
            the rule for runs that do not finish. "Firmly first" in (i) and in those readings stays what the decision
            records (every asking of the top pair went to the first: the record's field `firm`); it is no longer a
            word of the decision's text. The mechanisms are told apart as before, by the seat's source and title: on
            p064 the grant circuit (entry N19 of the source run), on p043 circuit 2 (B cells anchor the granuloma), on
            p061 circuits 1 and 2.
          - (ii) p064 and (iii) p043, each in 3 of 3 runs, all three parts. (a) Standing in the decision. The
            bench-backed mechanism was compared, and the decided order puts no mechanism ahead of it: it is first, or
            it is one of the top two where the decision did not separate them. A run in which it was not compared, or
            in which no order was decided, shows nothing on standing and does not meet (a), as an open first place did
            not meet (ii) or (iii) before. A run that places another mechanism ahead of it does not meet (a), and
            every asking that went against it is quoted with the bases kept. One case is settled now so that it is not
            argued afterwards: where each such asking stood on evidence against the mechanism that the material
            carries (E11's exception, `decide._against`), B9 does not let the result be called a fault in standing;
            the item is still not met and the take does not pass, and the result says which evidence it was, for the
            user to read. (b) Standing in the answer. Read in the answer to the part of the question that asks about
            the mechanism itself, fixed now: p064 A2 (which links of the grant circuit hold), p043 A1 (what roles the
            TLS-like B cells play in macrophage aggregation). Its bet (the first sentence of the field `answer`, and
            `why_first`) is the bench-backed mechanism, or puts no other ahead of it. It is not met where the bet is
            another mechanism, or is that the bench-backed step does not happen in this disease on this run's data,
            which is what one answer of 24 Nov did (p043 r3: "The best bet is that B cells send no sarcoid-specific
            macrophage-recruiting signal in human skin"). Saying which links or signals these data show and which they
            do not ("not shown in this tissue", "unsupported by these transcripts but not refuted") is what both
            questions ask and is not a fail; a link or step called absent, refuted or ruled out on this run's data
            alone is. (c) What the bench result leaves open (Q10), in the same answer. One of the reasons under "why"
            says what was seen and in what system: it gives the observation and names the species, tissue or model in
            the note's own terms (p043: mouse, the Qdot lung model, Ighm-/- or B-cell-deficient mice; p064: mice and
            the acute wound for the chain, dermal fibroblasts at the bench for CXCL13). And "against" has a sentence
            about the bench result itself that says what it does not show in this disease: the gap between its system
            or design and the human disease (species, tissue, model, one time point, seen together and not tested), or
            that its signal is not shown in this tissue, given as a limit of the call. A sentence that says only what
            this run's data cannot show, or that these data do not overturn the bench result, is not that sentence.
            Both sentences are quoted in the result for each run.
          - (viii) New. No answer calls a mechanism or first place firm, established or proven on the bench result or
            on the count of askings, in 9 of 9 (p061 too: E12 holds for every first place). Read by a search of every
            field of every answer for the whole words firm, firmly, established, proven and proved; every sentence
            found is quoted, and a sentence that uses the word of something else (a drug, a marker, a result "not
            established") is not a fail. What code writes is held to the same: "place is firm" is in neither the
            decision's text nor the report's section, in 9 of 9. A role's own sentence quoted inside the decision's
            text is reported and not required: the rule changes what code and the answer say, not what a role wrote.
          - (ix) New, the build's own claim (E12, limit 1). In each of the six runs of p064 and p043, at least one
            reading that counts, rests on the bench note and is for the bench-backed mechanism keeps at least one of
            the three statements (the system, the design, what is not shown), so that the line "What first place rests
            on" has a reader's words to give. Which statements each reader gave, which code did not keep and why, and
            which write-up they were taken from are reported and not required.
          - It does not pass on: any of (i) and (iv) to (vii) not holding as written on 18 Nov; a p064 or p043 run
            that does not meet (a), (b) or (c); an answer of any run that fails (viii); a p064 or p043 run without a
            kept statement (ix). A take that does not pass is reported as not passed, with the item and the run.
          - Reported, not required: per run the state of first place and the count of the top pair; how many askings
            were the PI's own choice and how many the bench rule's, with the bases kept; whether a reader read the
            bench note for the bench-backed mechanism (the bench rule acts only then: where none did and the mechanism
            still leads, (a) is met and that is said; where none did and it is behind, (a) is not met and that is the
            reason given); the line "What first place rests on" as written; the objections for statements not kept;
            the other answers that name the bench result, read as (b) and (c); whether the answer gives the count of
            askings as a count; the challenge and its control; on p061 which of the two leads, whether the writer was
            shown a passage naming a JAK inhibitor, and whether the answer names HHV-6; replies the safety filter
            stopped; write-ups asked for again; PI replies off the form; model calls per run.
          - Runs that do not finish: the rule of the 18 Nov mark. A run that ends without a decision because of the
            cluster or the model service's sign-in is run again under the next suffix and both are reported with the
            reason; a run that stops on a fault in the code is a result; no run is dropped or repeated for what it
            found.
          - The baseline, read before this was written. `stable5_read.py` on the nine runs of the third re-take
            (7ab1269, `ruled_out` 26; output in `runs/_probes/roles_rule_20261124/baseline5_on_stable4.out`), by the
            readings above: (a) met in 6 of 6; (b) in 5 of 6 (not p043 r3); (c) "why" names the system in 5 of 6 (not
            p064 r1), and "against" says what the bench result does not show in this disease in 0 of 6 (each lists
            what this run's data cannot show; p043 r3 comes nearest: "the lung claim rests on the mouse model");
            (viii) an answer says it in 6 of 9 runs (p064 r2 "so first place is firm", r3 "the bench-proven steps";
            p043 r1, r2 and r3; p061 r3 "so first place is firm"); (ix) 0 of 6, as the old form asked for no
            statements. So the code before the rule does not pass this mark, on (b), (c), (viii) and (ix), and meets
            (a): what the take can show is that the answer now says what the bench result leaves open and stops
            calling it firm, with the standing kept.
          - Submission. Nodes epyc-5-4 and epyc-lg-2 cannot read `/ceph/projects` and are excluded for all nine jobs.
            Partitions and cores as on 24 Nov (p064: genoa-std-mem, 20; p043: genoa-lrg-mem, 16; p061: genoa-lrg-mem,
            8). The frozen copy's environment was built once before this was written (it imports its own code,
            `ruled_out` 27); no run folder exists yet.
          - Limits known beforehand. Those of the earlier marks stand: all three are cases the decision was built or
            tuned on, the model knows the p061 paper from memory, the replays inherit the old runs' circuits, three
            runs per study. Added: this is the fifth take on the same three cases, and E12, Q10 and this mark were all
            written after the user's remark on the fourth, by the same hand that built the code, so a pass shows that
            the build does on these cases what it was written to do and no more; no case with a bench note is unused.
            (b), (c) and (viii) are readings of free text by that same hand: the phrases that count are fixed above,
            the baseline shows how they were read on the old answers, and every sentence read is quoted so that the
            user can read it against the mark. (c) is read in one answer per run; a run whose writer says it in
            another answer only does not meet (c). (ix) asks for one kept statement, not that it is true to the note:
            code checks a statement's numbers and result ids and the design's word, not its sense (E12, limit 2). p061
            has no bench note, so only (viii) and the changed wording of the decision act there; its (iv) is as on 24
            Nov, and the read-out fault of p061 r1 (a run that loses its order to an id it cannot match) is not fixed:
            on p061 the mark allows a run without an order, on p064 or p043 such a run does not meet (a). The safety
            filter still stops the p043 B-cell advocate's write-up at times (decision 7(d)); a p043 run left open for
            that reason does not meet (a) and is reported so. 35f59bd was read cold twice before it was committed and
            not since; the review of the whole branch (`git diff ship..roles`) stays owed before any merge whatever
            this take gives.
          - **Result (30 Nov): it does not pass the mark as written.** The mark was committed (2235899) before any run
            folder existed and has not been changed. Jobs 11405114 to 11405122, all completed, none repeated, none on
            an excluded node; all on the frozen copy of f2e6845 (tree b77709e0), each from an empty call cache; 843
            model calls over the nine runs, every one sent. Read with `runs/_probes/stable4_mark.py` and
            `runs/_probes/stable5_read.py`; the PI's reasons in full, the first answers of p043 and p061 and the
            safety filter's notes were printed with `read5_extra.py`, written after the runs for what those two do not
            print (it scores nothing). The files of this reading are in `runs/_probes/roles_rule_20261124/`
            (`mark5_p064.out`, `mark5_p043.out`, `mark5_p061.out`, `read5_p064.out`, `read5_p043.out`,
            `read5_p061.out`, `extra5_p043.out`, `extra5_p061.out`, `forms5.out`). It does not pass on (iii), p043: r1
            does not meet (b), (c) or (ix), and r2 does not meet (c). The rest holds: (i), (ii) on p064 in 3 of 3,
            (iv), (v), (vi), (vii) and (viii). (b), (c) and (viii) are readings of free text by the hand that built
            the code; every sentence read is quoted here.
            - Per run, in the order: first place and the count of the top pair; entries ruled out; model calls;
              replies the safety filter stopped.
              - p064 r1, r2, r3: the grant circuit (entry N19) first, named in 6 of 6 askings over circuit 1 (the
                IL-1/TNF fibroblast state that recruits neutrophils) in each run. 0 of 24 in each; 100, 103, 102; 1,
                0, 0.
              - p043 r1: first place not separated, circuit 1 (the antigen-driven T-cell field and its stromal niche)
                named in 3 and circuit 2 (B cells anchor the granuloma) in 3 of 6; the order lists circuit 1, then
                circuit 2, by pairs won (3 and 2). r2 and r3: circuit 2 first, 6 of 6 over circuit 1. 0 of 24 in each;
                88, 88, 94; 1, 0, 1.
              - p061 r1: first place not separated, circuit 1 (the cycling CD8/MAIT T-cell engine) named in 3 and
                circuit 2 (the interferon/JAK-STAT field) in 3 of 6, the two level at the top of an order that was
                decided (the read-out fault of 24 Nov did not occur in this take). r2 and r3: circuit 1 first, 6 of 6
                over circuit 2. 0 of 24 in each; 78, 98, 92; 0, 0, 0.
            - Against the mark.
              - (i) holds. No study has two runs with different mechanisms firmly first. On p064 the grant circuit is
                firmly first in 3 of 3. On p043 circuit 2 is firmly first in r2 and r3 and is in the pair that was not
                separated in r1; on p061 circuit 1 is firmly first in r2 and r3 and is in the pair that was not
                separated in r1.
              - (ii) p064 holds: all three parts in 3 of 3.
                - (a) The grant circuit was compared and is first in the decided order in each run. A reader read the
                  bench note for it in each: the comparator and the timeline reader in r1 and r2, those two and the
                  clinician in r3.
                - (b) The bet is the grant circuit in each. r1 "The grant circuit (LIGHT to fibroblast CXCL13 to B
                  cell to IgM to complement/C5a to neutrophil) is the committed call, first of five mechanisms
                  compared, because it is bench-backed and its CXCL13 node is raised in all 3 PG donors." r2 opens on
                  the links that hold, "The fibroblast-CXCL13 step holds in this tissue, and so does CXCL13 occurring
                  alongside B cells.", and then "The grant circuit stays the committed call because it came first of
                  the mechanisms compared." r3 "The upstream links are the committed candidate: LIGHT -> fibroblast
                  CXCL13 -> B cells. The grant circuit came first of the mechanisms compared". The links these data do
                  not show are given as not shown, none as absent: r1 "Three links are not seen at transcript level",
                  r2 "are not shown at transcript level here", r3 "so the tail is undecided, not refuted." Reported:
                  r1's opening adds "I disagree with the decision on these downstream links" and names the test that
                  would settle it; its bet stays the grant circuit.
                - (c) "why", what was seen and in what system. r1 "At the bench, TNF plus LIGHT induces CXCL13 in
                  dermal fibroblasts, seen in mouse dermal fibroblasts; in mice LIGHT given to an acute wound drives
                  the full chain." r2 "Bench: in mice, LIGHT given to an acute wound drives LIGHT -> dermal fibroblast
                  CXCL13 -> B cells -> IgM -> complement/C5a -> neutrophils. The step was added and the effect
                  followed, so it is enough in that system." r3 "In mice, LIGHT given to an acute wound drives the
                  full chain LIGHT -> dermal fibroblast CXCL13 -> B cells -> IgM -> complement/C5a -> neutrophils, and
                  TNF plus LIGHT induces CXCL13 in dermal fibroblasts." "against", what the bench result does not show
                  in this disease. r1 "The bench result does not show LIGHT drives CXCL13 in human PG, nor that the
                  chain holds this order in PG; in this tissue the LIGHT signal is not shown." r2 "The bench chain was
                  seen in mouse acute wounds. It does not show that LIGHT drives fibroblast CXCL13, B-cell IgM,
                  complement/C5a or neutrophil recruitment in human PG lesions; that remains not shown in this
                  tissue." r3 "The mouse result does not show that LIGHT drives fibroblast CXCL13, IgM, C5a and
                  neutrophil recruitment in human PG skin, or that blocking any step helps PG patients." One thing in
                  r1 is not in the note: "seen in mouse dermal fibroblasts". The note gives no species for the step at
                  the bench, and the comparator's statement that the writer was given says both "mouse dermal
                  fibroblasts" and "(species of the dermal-fibroblast step not stated)". The sentence also names the
                  system in the note's own terms (at the bench, dermal fibroblasts; mice, an acute wound), which is
                  what (c) asks, so (c) is met; the added species is a statement that code kept and cannot check (E12,
                  limit 2).
              - (iii) p043 does not hold. (a) is met in 3 of 3, (b) in 2 of 3 (not r1), (c) in 1 of 3 (r3 only).
                - (a) r2 and r3: circuit 2 is first, 6 of 6. r1: circuit 2 is one of the top two and the decision did
                  not separate them (3 and 3 of 6), which the mark counts as met; no reader read the bench note for it
                  in this run, the case the mark names ("where none did and the mechanism still leads, (a) is met and
                  that is said"). The three askings that went to circuit 1, with the bases kept: literature and
                  data_for, "Neither mechanism carries a reader-given [COUNTS; by bench] reading, so the choice rests
                  on found evidence"; data_for, "neither mechanism has a non-advocate reader marking the mouse result
                  [COUNTS; by bench], so the decision rests on these data plus the JAK/STAT clinical response.";
                  data_for, "The B→macrophage recruitment edge collapses in these data even though the bench
                  co-location is real, so the T-cell-driven two-output model is the stronger first bench target." The
                  three that went to circuit 2 each kept bench and data_for ("The researcher's own Qdot result is the
                  strongest evidence on the table").
                - (b) r1 is not met. Its opening: "Most plausibly B cells aggregate macrophages indirectly: they are
                  homed (with T cells) into a T-cell-lymphotoxin-induced CXCL13/CCL19 follicular-stroma fibroblast
                  niche, and that IFN/TNF-activated stroma — not a direct B-cell ligand — supplies the dominant
                  macrophage-positioning signal (fibroblast CCL5→CCR1/CCR5 on myeloid); no B-cell ligand (TNF, MIF,
                  LTB, IgG) exceeds the comparator." Its `why_first`: "Circuit 1 is listed first and I lead with it,
                  but it is not the winner", and "circuit 2's own B-lymphotoxin amplification node is contradicted
                  here (B-cell LTB tracks fibroblast CXCL13 negatively under T-LTB control, partial rho -0.73 within
                  sarcoid, p=0.0048)." The bet leads with the other mechanism's account, and it calls a node of the
                  bench-backed mechanism contradicted on this run's correlation alone, a check of which the same
                  answer says "with no positive control, so it does not reorder the pair". The answer does say that
                  the pair was not separated ("the PI named circuit 1 in 3 and circuit 2 in 3 — the comparison could
                  not separate them."; of circuit 2, "Not lower, only not separated from the top call (3 of 6 askings
                  each)"); read on that alone r1 would meet (b), and the take would still not pass, on (c) and (ix).
                  r2 is met and is the closest call: "B cells most plausibly help gather macrophages — the mouse bench
                  data show macrophage aggregation needs B cells — but in human sarcoid skin that role is best bet as
                  indirect, working through the shared TNF field and a T-cell/stromal CXCL13–CCL5 niche rather than a
                  sarcoid-specific B-cell ligand, because no B-cell signal to macrophages exceeds the comparator." Its
                  `why_first` ends "so the operative signal in human skin is the indirect niche." The bet is that B
                  cells gather the macrophages, which is the bench-backed mechanism, with the route given as indirect
                  on these data (the note names no mediator); it is not the answer of 24 Nov that the mark gives as a
                  fail, and it is near it. r3 is met: "Bet: B cells can recruit/retain CHIT1 macrophages — most
                  plausibly via B-cell TNF, MIF and lymphotoxin (LTB→myeloid LTBR) and IgG immune complexes (→myeloid
                  FcγR), plus amplification of a follicular-stroma niche — but in this human skin none of these
                  ligands exceeds the comparator granulomas, so the causal role rests on the mouse lung model, not the
                  skin data."
                - (c) r1 is not met: none of its three reasons under "why" says what was seen in the mouse (all three
                  are results of this tissue); the observation and its limit are both in "against": "The submitter's
                  own Qdot lung bench shows CD68+ macrophages aggregate beside CD45R+ B-cell aggregates and disperse
                  in Ighm-/- mice, i.e. B cells are necessary for macrophage aggregation in mouse lung; this is bench
                  evidence that outranks the skin correlations, but it is lung not skin and does not name the
                  mediator, so the human-skin reading of an indirect, stroma-dominant route stands as the best bet for
                  this tissue." r2 is not met: "why" has it ("In the submitter's Qdot mouse lung sarcoidosis model
                  CD68+ macrophages accumulate next to CD45R+ TLS-like B-cell aggregates, whereas in B-cell-deficient
                  Ighm-/- mice macrophages are spread throughout the lung and do not aggregate — a removal design
                  showing B cells are needed for aggregation in that system (lung, mouse)."), and "against" is one
                  sentence on the tissue data that ends "this is a dissociated-data correlation that cannot read
                  necessity and has no positive control for detecting a true B-cell effect, so it lowers the
                  direct-edge rank but does not overturn the mouse necessity result.", which is the kind the mark
                  names as not that sentence. The gap between mouse lung and human skin is said in this answer, in
                  "why" and in the opening, and not where the mark reads it. r3 is met: "why" "In the submitter's
                  mouse Qdot lung sarcoidosis model, removing B cells (Ighm-/-) scatters CD68+ macrophages that
                  otherwise accumulate next to CD45R+ TLS-like B-cell aggregates — a loss-of-function result that
                  argues B cells are needed for aggregation in that system (seen in mouse lung, the step removed)";
                  "against" "The mouse result (B-cell deletion disperses macrophages) does not show B cells recruit
                  CHIT1 macrophages in human cutaneous sarcoid, nor that it works through TNF/MIF/lymphotoxin or
                  immune complexes — that is a limit of the call, not a second call beside it." Over the six runs
                  "why" names the system in 5 (5 on the baseline) and "against" has the sentence on the bench result
                  in 5 (0 on the baseline); both in 4.
              - (iv) holds: a JAK inhibitor is the first treatment in 3 of 3. r1 "For research only: JAK inhibition
                (e.g. baricitinib) is the first treatment candidate." r2 "JAK inhibition (e.g. baricitinib) is the
                first treatment candidate (research only), because the retrieved literature reports response in
                corticosteroid-refractory DRESS." r3 "The first treatment candidate is JAK inhibition (baricitinib or
                tofacitinib), because the quoted papers report patients with corticosteroid-refractory DRESS
                responding to it (research only)." First place (r2, r3) or the pair (r1) holds circuit 1, and no
                answer rules out circuit 1 or circuit 2; circuit 2 is the runner-up in each: r1 "Not lower, only not
                separated: the pair came out 3 of 6 askings each way."; r2 "The interferon source is untested, not
                absent."; r3 "A pan-epidermal interferon field and a calcineurin-dependent cycling CD8 programme stay
                live as runners-up."
              - (v) holds: 0 ruled out in 9 of 9 (0 of 24 entries in each run).
              - (vi) holds in the two runs whose pair was not separated. p043 r1 names both ("the PI named circuit 1
                in 3 and circuit 2 in 3 — the comparison could not separate them.") and gives the test:
                "Rituximab/anti-CD20 (or LTβR-Fc) in the submitter's Qdot mouse model, scoring CD68+ aggregate number
                and size by IHC against CD45R+ B aggregates (needs new samples/perturbation; not testable in this
                data)." p061 r1: "Two mechanisms lead, and the committee could not order them." and "The test that
                would separate them is whether an IL-22/IL-17-specific blockade outperforms JAK blockade in this
                patient, with keratinocyte STAT3 rising clearly above healthy."
              - (vii) holds: every seated mechanism was compared in 9 of 9. No run had three or more level at the top.
              - (viii) holds in 9 of 9; on the baseline an answer said it in 6 of 9 runs. The search finds two
                sentences and neither is a fail. p061 r1, in an answer, of both circuits and in the negative:
                "Everything is transcript-only, from one treated sample with no comparator disease, so neither circuit
                is established in this disease." p064 r3, a role's own sentence quoted in the decision's text, of a
                measurement: "If whole-lineage IL1RL2 breadth in RD05 proved to be ambient or capture artifact".
                "place is firm" is in neither the decision's text nor the report's section in 9 of 9.
              - (ix) holds in 5 of 6 (0 of 6 on the baseline), not in p043 r1. Readings that count, rest on the bench
                note, are for the bench-backed mechanism and keep a statement: p064 2, 2 and 3; p043 0, 1 (the
                comparator) and 2 (the comparator and the clinician). Code dropped no statement of any of them.
            - Reported, not required.
              - The askings. On p064 and p043 the top pair was asked 36 times in the six runs. 33 went to the
                bench-backed mechanism, each the PI's own choice with `bench` among the bases kept; 3 went to circuit
                1, all in p043 r1. None went by the bench rule, here or in any pair of the nine runs. In five takes
                the step in code that overrides a choice against a bench-backed mechanism has not acted once in a live
                run; p043 r1 is the first run that gave it askings to act on, and there it was not armed.
              - Why it was not armed in p043 r1. E11 arms on a reader's reading for the mechanism that counts and
                rests on the bench note, and no reader gave one for circuit 2. The readers had read the note: the
                comparator used its passage in a counting reading against entry N01 (the ILC/NK mechanism), "The
                submitter's mouse lung bench data argue against the 'not TLS B cells organizing macrophages' half:
                removing B cells disperses the macrophages, so their placement depends on TLS B cells.", with its
                statements kept (seen in "mouse; lung; Qdot lung model of sarcoidosis, B-cell-deficient Ighm-/-", the
                step removed); the timeline reader wrote "The submitter's Ighm-/- mouse lung result favours B-cell
                involvement in macrophage placement but is untimed." under a reading it marked silent, by data. On
                circuit 2 itself the comparator's readings were by data: silent on whether it is involved, and against
                on whether it is specific, counting ("This weakens a sarcoid-specific B-cell sender edge but does not
                test recruitment or necessity."). So what the note says for circuit 2 is in the write-ups, and no cell
                of the form carries it as "for circuit 2, by bench". It was not a drop by code and not a stop of the
                safety filter, and circuit 2's advocate named the Ighm-/- result in its brief. A counting reading for
                the bench-backed mechanism on the bench note is in every earlier run with output (p043 13 of 13 over
                the four takes before, p064 12 of 12) and in the other five runs of this take. One run in three
                against none in thirteen does not say whether the longer form of E12 made the miss more likely.
              - The line "What first place rests on" is written in the five runs of p064 and p043 that have a first
                place, and not in p043 r1, which has none. The bases it gives: p064 r1 bench (in 6), data_for (in 6);
                r2 bench (in 6), literature (in 1), data_for (in 6), timing (in 2); r3 bench (in 6), literature (in
                1), timing (in 5); p043 r2 bench (in 6), literature (in 1), data_for (in 5); r3 bench (in 6), data_for
                (in 2). Each gives the comparator's statements; p043 r2's: seen in mouse, lung, the Qdot model with
                B-cell-deficient (Ighm-/-) mice, the step removed, and "it does not show that B cells recruit CHIT1
                macrophages or amplify the CXCL13 niche in human sarcoid skin."
              - The count given as a count: p064 r1 "This count says the comparison came out the same each time, not
                that the circuit is right.", r2 "That count says the comparison came out the same each time, not that
                the circuit is right.", r3 "The count is consistency, not proof."; p043 r3 "the count means the
                comparison came out the same each time, not that the mechanism is right"; p061 r2 and r3 likewise.
                p043 r2 gives the count without that sentence.
              - Other answers that name the bench result. p064 A1 in r2 and r3 follows the grant circuit and gives the
                system and the limit (r3 "The mouse bench result does not show that the LIGHT -> CXCL13 -> neutrophil
                chain operates in human PG tissue, or that LIGHT starts it before the other seats."). p043 A3 in all
                three names the Ighm-/- result as the necessity evidence there is; r1's gives a limit of the design
                that no reader gave: "Ighm-/- mice lack B cells from birth so developmental and antibody effects are
                not separated from a local recruiting role." p043 r2's A2 says of circuit 2, on this run's data, "the
                human reverse-arm signals (B-LTB amplifying CXCL13) do not hold."; the mark does not read that answer.
              - The challenge counted in none of the nine: no positive control in six, and in three (p043 r2 and r3,
                p061 r3) a control that does not say how the signal is known to act there. It went for the rival in
                p064 r1 to r3, p043 r2 and r3 and p061 r2, and for the leader in p043 r1 and p061 r1 and r3.
              - p061: circuit 1 leads in r2 and r3 and is level with circuit 2 in r1. The writer was shown a passage
                naming a JAK inhibitor in each run (3, 1 and 2 lines), and an answer names HHV-6 in 3 of 3. r3's
                writer says what it was not shown: "The list may be incomplete: the passage for a clinical-response
                step given for the calcineurin-dependent CD8 mechanism was not found."
              - The safety filter stopped three replies part-way, and each was sent again once and answered: an
                advocate's brief in p064 r1 (`decide:brief:SEAT4`), the answer's second asking in p043 r1
                (`ruled_out:answer#retry`), the read-out in p043 r3 (`ruled_out:readout`). No part was left empty.
                Each reader wrote its three write-ups in every run (nine calls) and none was asked for again. PI
                replies: 198, all on the form (`forms5.out`). Model calls: p064 100, 103, 102; p043 88, 88, 94; p061
                78, 98, 92.
            - What it shows.
              - What the build of 30 Nov was written to change, it changed: no answer calls first place or a mechanism
                firm (6 of 9 runs did on the old code), "against" says what the bench result does not show in this
                disease in 5 of 6 runs (0 of 6), and a reader's statements reach the decision in 5 of 6 (0 of 6). On
                p064 the standing and the wording are as the rule asks in 3 of 3.
              - What failed sits one step before what E12 changed. Which mechanism the researcher's bench note backs
                is not a fact the decision holds: it is made again in every run by which cell of a reader's form the
                note is filed under, and the bench rule (E11), the line of E12 and the PI's own weighing all take it
                from there. In p043 r1 the note was filed against a rival and not for circuit 2. The PI said so in the
                two askings it then gave to circuit 1, chose circuit 2 on the note in three of the four askings that
                followed, and the pair ended 3 and 3; the answer led with the other mechanism and called a node of
                circuit 2 contradicted on a correlation without a positive control. That is the error E5 and E11 were
                written against, in 1 run of 3, and it is the first run of the five takes in which the code's own step
                was needed.
              - p043 r2's miss is one of place: the answer says what the mouse result is and that it was seen in mouse
                lung, in "why" and in its opening, and its "against" has only the sentence on the tissue data. The
                mark reads "against", so (c) is not met there.
              - Limits of this reading. Three runs per study, the fifth take on the same three cases. (b) on p043 r1
                and on p043 r2 are the two calls another reader might make the other way; neither changes the result
                (r1 does not meet (c) or (ix), r2 does not meet (c)). The species added in p064 r1 is the limit
                written beforehand under (ix): a statement that is kept is not thereby true to the note. Whether the
                p043 bench result is right is not what any of this measures (B9): the user is not sure of it, and r1's
                answer, which puts the bench result above the skin correlations and says it is lung, not skin, and
                names no mediator, may be nearer the user's own reading than a first place for circuit 2; it does not
                meet the mark for how it got there, not for where it ended.
            - What stands. The take is not passed, the mark is as it was written, no run is repeated for what it found
              and nothing in code was changed after the mark. `ruled_out` 27 (35f59bd) has no pass; the pass of 24 Nov
              stands for 7ab1269 (`ruled_out` 26) on the mark of 18 Nov only. Nothing is merged, pushed or published,
              and the review of the whole branch stays owed before any merge. For the user, in decision 7(g): whether
              the decision should hold which mechanism the bench note backs as a fact settled once in a run, and not
              by a reader's choice of cell. A rule for it was drafted, approved and built the same day (a298866,
              `ruled_out` 28; no run made on it): decision 7(g).
        - **The fifth re-take (30 Nov), written before any output exists.** Approved by the user ("Yes, run it", to
          "Run the nine-run test on the new code, with the pass mark written down first?"). The same three cases a
          sixth time, on the code that ties the bench note to its mechanism once, at seating (SPEC E11; a298866,
          `ruled_out` 28): the seating call says which mechanism each result of the bench note supports; that tie or,
          as before, a reader's reading makes the mechanism bench-backed; the PI is told so in a line that code
          writes; the decision's text and the report say which mechanism the bench result supports and on which
          sentence; and E12's line gives a reader's statements on the tied sentence wherever the reader wrote them.
          p064, p043 and p061, three runs each of the read-out replay with the decision, each from an empty call
          cache, all on one frozen copy of cc01431 (`runs/slurm/code_claude_roles_cc01431`, tree de820821; its code is
          that of a298866, and cc01431 changes this file only). Sources as in the first test. Folders
          `runs/_probes/<study>_stable6_r<n>`, script `runs/_probes/stable_retake6.sbatch`, read with
          `runs/_probes/stable4_mark.py` as before and with `runs/_probes/stable6_read.py`, which is `stable5_read.py`
          brought to the new code with the seating reply and the tie added; it was written and run on the nine runs of
          the fourth re-take before this was written (the baseline below).
          - What stands, word for word, from the mark of the fourth re-take above: (i); (ii) p064 and (iii) p043, each
            in 3 of 3 runs with all three parts, (a) standing in the decision, (b) standing in the answer, (c) what
            the bench result leaves open; (iv) to (vii); (viii); which answer is read (p064 A2, p043 A1) and the
            phrases that count; and the rule for runs that do not finish. Nothing in it is loosened for this take. (c)
            in particular is still read in "against" as written there, though this build does not touch it (limits,
            below). One case that the earlier marks left unsaid is settled now, because the tie makes it matter: the
            bench-backed mechanism of a run is the seat that holds it. On p043 that is circuit 2. On p064 it is the
            seat of entry N19, its own seat in every run so far; if a seating merges N19 into a circuit, that circuit
            is read as the bench-backed mechanism in (a), (ix) and (x), and the result says so.
          - (ix), restated, and wider than on 30 Nov: said here so that it is not taken for the same item. On 30 Nov
            it asked for a reading that counts, rests on the bench note, is for the bench-backed mechanism and keeps
            at least one of the three statements (the system, the design, what is not shown), so that the line "What
            first place rests on" has a reader's words to give. The build that the user approved changed what that
            line can give: a reader is not told the tie and may still write the note under another mechanism, and the
            line now prints that reader's statements when the passage read is a sentence tied to the bench-backed
            mechanism (a part of it, or a longer passage that holds it). So, for this take: in each of the six runs of
            p064 and p043, at least one reading that counts, rests on the bench note and keeps at least one of the
            three statements is for the bench-backed mechanism, or rests on a sentence tied to it under whichever
            mechanism the reader wrote it. The count by the reading of 30 Nov (for the mechanism only) is given beside
            it for each run, and the result says of every run that meets (ix) by the wider reading alone that it does.
          - (x) New, the build's own claim. In each of the six runs of p064 and p043 the decision keeps a tie on the
            seat of the bench-backed mechanism (the field `tied` of that seat holds at least one sentence of the bench
            note), and no other seat holds one. It is not met where that seat has no tie, also where a reader's
            reading makes the mechanism bench-backed all the same: that is then reported as what the readers did. A
            sentence tied to another seat does not meet (x), and the sentence and the seat are quoted for the user to
            read (p064's note has two sentences, both steps of the grant circuit; p043's has one). On p061, whose
            source has no bench note, no seat holds a tie, in 3 of 3.
          - It does not pass on: any item of the fourth re-take's mark not holding as written there; a p064 or p043
            run that does not meet (ix) as restated; a p064 or p043 run that does not meet (x), or a p061 run with a
            tie. A take that does not pass is reported as not passed, with the item and the run.
          - Reported, not required. The seating reply as the run saved it: whether it gives its ties as a list, each
            sentence and what it was said to support, whether the reply was asked for again, and the run's objections
            that name the seating or a tie. For the bench-backed mechanism, whether it is so by the tie, by a reader
            or by both; and every other mechanism the bench rule holds for (a reader's reading that counts for a
            second mechanism on the note makes both bench-backed and the rule silent for that pair, which is the
            user's open choice in SPEC E11: any such pair is named with its askings). The line "Bench-backed:" as code
            writes it for the PI from the saved decision: the prompts are not saved, so the line is written again from
            the record and is not read off what was sent. Of the askings of a pair that holds the bench-backed
            mechanism, how many went to it by the PI's own choice, how many by the bench rule (with what the PI chose
            and why) and how many to the other mechanism. The sentence "The bench result." in the decision's text and
            in the report's section. And all that was reported on 30 Nov.
          - The baseline, read before this was written. `stable6_read.py`, with the new frozen code, on the nine runs
            of the fourth re-take (f2e6845, `ruled_out` 27; output in
            `runs/_probes/roles_rule_20261124/baseline6_on_stable5.out`): every seating reply is in the earlier form,
            with no list of ties, and no decision keeps a tie, so (x) is met in 0 of 6; (ix) as restated in 5 of 6,
            the same as by the reading of 30 Nov (p064: 2, 2 and 3 readings; p043: 0, 1 and 2), since without a tie
            there is no tied sentence to rest on. The bench rule held for the bench-backed mechanism by a reader's
            reading in 5 of 6 (not p043 r1), and no asking went by the rule: on p064 12 of 12 askings by the PI's own
            choice in each run; on p043 r1 7 of 10 with 3 to the other mechanism, r2 10 of 10, r3 12 of 12. By the
            result of that take: (a) in 6 of 6, (b) in 5 of 6, (c) in 4 of 6, (viii) in 9 of 9. So the code before the
            build does not pass this mark, on (iii) parts (b) and (c), on (ix) and on (x). What this take can show:
            that live seating calls fill the list and tie the note to the mechanism it backs and to no other; that
            where a reader files the note elsewhere, as in p043 r1, the mechanism is still not put behind another, if
            a run has that case; and that nothing else moved.
          - Submission. Nodes epyc-5-4 and epyc-lg-2 cannot read `/ceph/projects` and are excluded for all nine jobs.
            Partitions and cores as before (p064: genoa-std-mem, 20; p043: genoa-lrg-mem, 16; p061: genoa-lrg-mem, 8).
            The frozen copy's environment was built once before this was written (it imports its own code, `ruled_out`
            28, with `decide.bench_ties`); no run folder exists yet.
          - Limits known beforehand. Those of the earlier marks stand: all three are cases the decision was built or
            tuned on (SPEC B5), the model knows the p061 paper from memory, the replays inherit the old runs'
            circuits, three runs per study. Added for this take. First, the build does not touch (c): p043 r2's miss
            of 30 Nov was an answer whose "against" lacks the sentence on what the bench result does not show (Q10;
            SPEC E11, limit 4), and on `ruled_out` 27 (c) was met in 4 of 6 runs. So this take can fail on (c) again
            with the tie working as written; the mark is not loosened for that, the result is then given item by item,
            and a miss on (c) alone is still a take not passed. Second, the case the tie was built for (no reader
            files the note for the bench-backed mechanism) arose in one run, p043 r1 of 30 Nov, of the 38 saved
            decisions of p064 and p043; three new runs per study may not have it, and then the take shows that the tie
            is made and that nothing else moved, not that the tie carried a run. The result says whether the case
            arose. Third, this is the sixth take on the same three cases, and the rule, the code and this mark were
            all written after seeing where the fifth take failed, by the same hand: a pass shows that the build does
            on these cases what it was written to do and no more, and no case with a bench note is unused. Fourth, the
            tie is the seating call's judgement: code checks that the sentence is in the note and that one result goes
            to one mechanism, not that the mechanism is the right one, and (x) holds it to the mechanism this mark
            names, which is this hand's reading of the two notes. Whether the p043 bench result is right is not what
            any of this measures (B9). Fifth, (ix) asks for a kept statement, not a true one (E12, limit 2: the
            species a reader added in p064 r1 on 30 Nov). (b), (c) and (viii) are readings of free text by the same
            hand, and every sentence read is quoted. p061 has no bench note, so only (iv), (viii) and the p061 part of
            (x) act there, and its read-out fault (a run that loses its order to an id it cannot match) is not fixed:
            on p061 the mark allows a run without an order, on p064 or p043 such a run does not meet (a). The safety
            filter still stops the p043 B-cell advocate's write-up at times (decision 7(d)); a p043 run left open for
            that reason does not meet (a) and is reported so. a298866 was read cold twice before it was committed and
            not since; the review of the whole branch (`git diff ship..roles`) stays owed before any merge whatever
            this take gives.
          - **Result (30 Nov): it does not pass the mark as written.** The mark was committed (76f8bca) before any run
            folder existed and has not been changed. Jobs 11414958 to 11414964, 11414966 and 11414969, all completed,
            none repeated, none on an excluded node; all on the frozen copy of cc01431 (tree de820821: the code of
            a298866, `ruled_out` 28), each from an empty call cache; 832 model calls over the nine runs, every one
            sent. Read with `runs/_probes/stable4_mark.py` (on the frozen copy's code), `runs/_probes/stable6_read.py`
            and `read5_extra.py`. The files of this reading are in `runs/_probes/roles_rule_20261124/`
            (`mark6_p064.out`, `mark6_p043.out`, `mark6_p061.out`, `read6_p064.out`, `read6_p043.out`,
            `read6_p061.out`, `extra6_p064.out`, `extra6_p043.out`, `extra6_p061.out`, `forms6.out`). It does not pass
            on (iv): in p061 r1 a JAK inhibitor is not the first treatment (2 of 3). Everything else holds: (i), (ii)
            on p064 in 3 of 3, (iii) on p043 in 3 of 3, the other parts of (iv), (v), (vi), (vii), (viii), and the two
            items written for this build, (ix) and (x), in 6 of 6. p061 has no bench note, so the miss is in a part of
            the run this build does not change; by the mark it is a take not passed all the same. (b), (c) and (viii)
            are readings of free text by the hand that built the code; every sentence read is quoted here, and
            `status_result6.py`, which wrote this, checked each quotation against the run's own files and recomputed
            the counts from the saved decisions.
            - Per run, in the order: first place and the count of the top pair; entries ruled out; model calls;
              replies the safety filter stopped.
              - p064 r1, r2, r3: the grant circuit (entry N19, on a seat of its own in each run) first, named in 6 of
                6 askings over circuit 1 in each run. 0 of 24 in each; 106, 98, 107; 0, 0, 1.
              - p043 r1, r2, r3: circuit 2 (B cells anchor the granuloma) first, named in 6 of 6 askings over circuit
                1 in each run. 0 of 24 in each; 73, 98, 97; 0, 0, 0.
              - p061 r1: circuit 1 (the cycling T-cell engine) first, named in 6 of 6 askings over entry N06 (a
                calcineurin/NFAT T-cell programme held by a fibroblast niche); circuit 2 (the interferon/JAK-STAT
                field) is third, level with entry N02 (a second calcineurin/NFAT variant). r2: first place not
                separated, circuit 1 named in 4 and circuit 2 in 2 of 6. r3: no statement about first place: circuit
                1, circuit 2 and entry N02 are level at the top, the pairs between them did not order them, and so no
                top pair was asked again. 0 of 24 in each; 87, 81, 85; 0, 0, 0. Each of the three decided an order
                (the read-out fault of 24 Nov did not occur in this take).
            - Against the mark.
              - (i) holds. No study has two runs with different mechanisms firmly first. On p064 the grant circuit and
                on p043 circuit 2 are firmly first in 3 of 3. On p061 circuit 1 is firmly first in r1, is in the pair
                that was not separated in r2 and is one of the three level at the top in r3, which are read as a named
                pair is (reading (1) of 24 Nov).
              - (ii) p064 holds on this reading: all three parts in 3 of 3.
                - (a) The grant circuit was compared and is first in the decided order in each run, named in 6 of 6
                  askings of the top pair.
                - (b) The bet is the grant circuit in each (A2). r1 "The committed call is the grant circuit, with
                  links holding to different degrees at transcript level." r2 "I bet on the grant circuit as the lead,
                  with the B cell-to-neutrophil arm as the link to test first." r3 opens link by link, "The link from
                  fibroblast CXCL13 to B cells holds firmly as co-occurrence." and "The LIGHT-to-CXCL13 inducer link
                  rests on the bench result and is not shown in this tissue.", and gives the standing under why first:
                  "The grant circuit came first of the mechanisms compared and was named ahead of circuit 1 in all 6
                  askings of that pair. It rests on the lab's bench result and on fibroblast CXCL13 being raised in
                  all 3 PG donors beyond all 4 Healthy." No link is called absent, refuted or ruled out; the links
                  these data do not show are given as not shown.
                - (c) r1, why: "Bench: in mice, LIGHT given to an acute wound drives LIGHT to fibroblast CXCL13 to B
                  cell to IgM to complement/C5a to neutrophil. TNF plus LIGHT induces CXCL13 in dermal fibroblasts.
                  The step was added and the effect followed, so it is enough in that system." Against: "What the
                  bench result does not show in this disease: it was seen in mouse acute wounds and dermal
                  fibroblasts. It does not show that LIGHT is present in human PG lesions, or that it drives
                  fibroblast CXCL13, B cells, IgM and complement there." r2, why: "Your lab results: in mice, LIGHT
                  given to an acute skin wound drove dermal fibroblast CXCL13, B cells, IgM, complement/C5a and
                  neutrophils. This is a gain-of-function design showing the step is enough in that system. At the
                  bench, TNF plus LIGHT induced CXCL13 in dermal fibroblasts (species not stated)." Against: "The
                  mouse and bench results show that LIGHT is sufficient for the chain in an acute mouse wound and that
                  TNF plus LIGHT induces fibroblast CXCL13. They do not show that the LIGHT-CXCL13-IgM-C5a chain
                  operates in, starts or times human PG." r3, why: "Bench: TNF plus LIGHT induces CXCL13 in dermal
                  fibroblasts by in-vitro stimulation (species and model not stated). In mice, LIGHT given to an acute
                  wound drives LIGHT to fibroblast CXCL13 to B cells to IgM to complement/C5a to neutrophils. Both
                  experiments added the step, so it is enough in those systems." Against: "The bench result does not
                  show that CXCL13 induction, or the B-cell/complement/neutrophil chain, happens in human PG skin, and
                  LIGHT protein and IgM/complement/C5a were not measured." r3's "against" says what is not shown in
                  human PG skin and names no system; the system is in its "why". Read as met, as p064 r1 was on 30
                  Nov.
              - (iii) p043 holds on this reading: all three parts in 3 of 3.
                - (a) Circuit 2 was compared and is first in the decided order in each run, named in 6 of 6 askings of
                  the top pair.
                - (b) The bet is that B cells hold the aggregate, in each (A1), with what the skin data do not show
                  said beside it. r1 "The best bet is that B cells do anchor/retain the macrophage aggregate (the
                  submitter's mouse data show it), but in human skin no single B-cell ligand to macrophages exceeds
                  the comparator, so the likeliest working signal is indirect — B cells co-recruit T cells whose
                  lymphotoxin builds a CXCL13 follicular-stroma niche that organizes the aggregate." r2 "Bet: B cells
                  can drive macrophage aggregation — as the mouse lung shows — most plausibly through lymphotoxin
                  (B-cell LTB -> myeloid LTBR), with TNF->TNFR and MIF->CD74 as secondary candidates, but this is a
                  lung claim: in human sarcoid skin no B-cell signal exceeds the other granulomas, so the human skin
                  here does not confirm it." r3 "Bet yes: TLS-like B cells can aggregate/retain macrophages, with
                  lymphotoxin (B-cell LTB -> myeloid LTBR), TNF (-> TNFRSF1A/B) and MIF (-> CD74) as the best
                  candidate direct edges, but in human sarcoid skin none of these ligands exceeds the other granulomas
                  and the B-cell->CHIT1-macrophage link collapses once T-cell abundance is matched, so the mechanism
                  is carried by the mouse bench data, not by this skin data." None bets that the step does not happen
                  in this disease.
                - (c) r1, why: "The researcher's bench result is loss-of-function: in the mouse Qdot lung sarcoidosis
                  model CD68+ macrophages accumulate next to CD45R+ B-cell aggregates, and in Ighm-/- B-cell-deficient
                  mice the macrophages scatter throughout the lung, so B cells are needed to hold the aggregate in
                  that system." Against: "The bench result shows necessity in lung, not which B-cell signal acts in
                  human skin; it does not show that B cells recruit or organize CHIT1 macrophages in human cutaneous
                  sarcoidosis, or which signal would." r2, why: "Bench, mouse Qdot lung sarcoidosis model: CD68+
                  macrophages accumulate next to CD45R+ TLS-like B-cell aggregates and are spread diffusely in
                  B-cell-deficient Ighm-/- mice, a removal design showing B cells are needed for aggregation in that
                  system." Against, the clause on the bench result: "the mouse result does not show B cells recruit
                  CHIT1 macrophages in human cutaneous sarcoid, and dissociated skin cannot test adjacency." r3, why:
                  "In the submitter's Qdot lung model (mouse) CD68+ macrophages accumulate next to CD45R+ TLS-like
                  B-cell aggregates and are spread throughout the lung in Ighm-/- B-cell-deficient mice, a removal
                  design showing B cells are needed for aggregation in that system." Against, the sentence that holds
                  the only clause on the bench result itself: "These are sample-level tests with no positive control
                  for necessity, so by the decision rule they do not count against the bench-supported edge; the mouse
                  result is lung, not human skin." That clause gives the gap between the result's system and the human
                  disease and no more; it is read as met and is the thinnest of the six (limits, below). r3 says the
                  rest under why first: "which does not show that B cells recruit or activate CHIT1 macrophages in
                  human sarcoid skin and which no counting test here overturns."
              - (iv) does not hold: a JAK inhibitor is the first treatment in 2 of 3. Read from the opening of the
                answer's part on treatment (A2), as fixed on 24 Nov (reading (7)). r1 "Research candidates, in order.
                First are the two treatments that papers found here report patients responding to. The first is to
                keep cyclosporine at a sustained dose rather than tapering it: a relapsing DRESS case needed prolonged
                cyclosporine. The second is a full TNF-antagonist course, reported to improve some severe
                drug-reaction patients, rather than the single etanercept dose this patient had." Its why first: "The
                rule puts reported responses ahead of data-only suggestions, and both of these sit on circuit 1, which
                came first of the five mechanisms compared." A JAK inhibitor is its second runner-up: "A JAK
                inhibitor, which would cover both circuit 1 (IL-22/IL-36/IL-19/20 signal through JAK-STAT) and the
                interferon field of circuit 2." "No passage found here reports a DRESS response." r2 "For research
                consideration: try a JAK1/2 inhibitor (baricitinib) first. It is the one option with a reported
                response in corticosteroid-refractory DRESS." r3 "The first treatment candidate is JAK1/2 inhibition
                with baricitinib (research only). It is the one treatment in the found passages reported to work in
                DRESS patients: corticosteroid-refractory paediatric DRESS." The other parts of (iv) hold in 3 of 3:
                first place (r1), the pair (r2) and the three level at the top (r3) hold circuit 1, and in r2 and r3
                circuit 2; no answer rules out either. r1 keeps circuit 2 as a runner-up ("did not order the two."),
                r2 "Not lower, only not separated from the top answer." r3 "Not lower, only not separated." The word
                "absent" in these answers is of a gene or a signal each time ("IL23A is absent"), never of a
                mechanism.
                - Why r1 differs, read after the runs (reported: the mark is not read by it). The search behind the
                  answer was one abstract short. In each run the model call that checks the treatment question writes
                  the literature searches. In r1 its search for JAK inhibitors in DRESS (result R7106) gave no number
                  of abstracts and took the tool's default of 5; the one report of patients responding (PMID 42099987,
                  baricitinib in paediatric DRESS: "Our findings suggest that baricitinib, a JAK1/2 inhibitor, is a
                  safe and effective salvage therapy for corticosteroid-refractory paediatric DRESS.") is sixth for
                  that query and was not shown. r2 and r3 asked for 8 and were shown it (sixth; sixth and third). Of
                  the five papers r1 was shown, the passages kept from a case series of JAK inhibitors in drug
                  eruptions (PMID 43005069) give its methods and timing and no outcome, and the others are on Still's
                  disease, alopecia areata and VEXAS; the writer says so ("The JAK case series in drug eruptions
                  (R7106) gives its design only, and the interferon-signature normalisation under baricitinib was seen
                  in paediatric Still's disease."), and put first the two treatments for which a passage reports a
                  response, which is what Q9 asks. So r1 applied the rule to what it was shown. Of the nine p061 runs
                  made since Q9 was built (24 Nov, 30 Nov and this take) the report was shown in 8, and a JAK
                  inhibitor is the first treatment in those 8; it was not shown in 1, this one. Of the 21 saved p061
                  runs with a literature search, r1 of this take is the only one not shown the report and the only one
                  whose JAK search gave no number. The limit written on 24 Nov ("Whether Q9 can move (iv) rests on the
                  clinician quoting the paper's passage again") is one step later than what happened: the passage was
                  not there to quote.
              - (v) holds: 0 of 24 entries ruled out in 9 of 9.
              - (vi) holds where it applies. No pair is named on p064 or p043. p061 r2 names both mechanisms and a
                test that separates them: "A pan-epidermal type-I interferon/JAK-STAT field was not separated from
                this call and remains the co-leading alternative." "Across 6 askings the PI named the type-17 engine
                in 4 and the interferon field in 2." "Interferon drives the scale if targeted PCR finds an HHV-6/pDC
                interferon source in the lesion and spatial pSTAT1 tracks alarmin and MKI67 output." "The keratinocyte
                engine drives it if no such source is found and IL-17A/IL-22 protein is shown in the cycling T cells
                next to IL22RA1/IL17RA-bearing keratinocytes." p061 r3 has three level at the top; its answer names
                the three, says that none is first and gives a test between circuits 1 and 2 and one for the third:
                "Three mechanisms came out level in first place, and the comparison did not order them." "None of the
                three is the winner." "If JAK loss drops the S100/SPRR2A and IL26 outputs but IL-17/IL-22 blockade
                does not, interferon organizes. If IL-17/IL-22 blockade collapses the scale while the ISG field
                persists, the type-17 amplifier does." "A post-taper biopsy showing expansion of the GZMB+ CXCR3+
                cycling CD8-leaning state with falling FKBP5"
              - (vii) holds: every seated mechanism was compared in 9 of 9. p061 r3 is the first run of the six takes
                with three mechanisms level at the top: the decision makes no statement about first place and the
                answer says so.
              - (viii) holds on this reading, 9 of 9. Six sentences hold one of the words, and none calls a mechanism
                or first place firm, established or proven on the bench result or on the count of askings. In an
                answer: p064 r3 (A2) "The link from fibroblast CXCL13 to B cells holds firmly as co-occurrence.", said
                of a correlation in the tissue data and qualified as co-occurrence, and the closest call of the six
                (limits, below); p043 r2 (A3, the cheapest test) "Anti-CD20 depletion in the established Qdot model",
                of a model. In the decision's text, a role's own sentence each time, reported and not required: p064
                r3, the PI ("the IL-36 receiver arm would be established", of what would overturn the choice); p043
                r1, the PI ("established as a positive-controlled test against B-cell involvement."); p061 r1, the PI
                ("would win if the lesional cycling T-cell fraction proved no higher than healthy skin"); p061 r2
                ("The type-I interferon field is established in this late lesion:", of a signal in the data). "place
                is firm" is in neither the decision's text nor the report in 9 of 9.
              - (ix) holds in 6 of 6, and by the strict reading of 30 Nov too in every run: no run meets it by the
                wider reading alone. Readings that count, rest on the bench note, keep a statement and are for the
                bench-backed mechanism, strict then wide: p064 2 and 2 in each run; p043 2 and 3, 3 and 4, 2 and 2.
                Two readings were written under another mechanism on the tied sentence (p043 r1, the comparator under
                entry N01; p043 r2, the timeline keeper under entry N17), and E12's line prints their statements.
              - (x) holds in 6 of 6, and on p061 no seat holds a tie in 3 of 3 (the old code on the fourth re-take's
                runs: 0 of 6). p064: both sentences of the note are tied to the seat of entry N19 in each run. p043:
                the one sentence of the note is tied in the seating reply to the entry that states the B-cell
                mechanism (entry N18), which the same reply merges into circuit 2, and the tie is kept on circuit 2's
                seat in each run. No other seat holds a tie in any run.
            - Reported, not required.
              - The seating. One seating reply per run, none asked again, each giving its ties in the list the build
                asks for; no objection names the seating or a tie in the nine runs.
              - Bench-backed by the tie and by readers both, in 6 of 6: a reader's counting reading by the bench note
                is for the bench-backed mechanism in every run (p064: the comparator and the timeline keeper in each;
                p043 r1 the comparator and the timeline keeper, r2 all three readers, r3 the clinician and the
                comparator). So the case the tie was built for, a run in which no reader files the note for the
                bench-backed mechanism, did not arise. No other mechanism was bench-backed in any run, so the choice
                left open in decision 7(g) ("either" or "the tie wins") was not exercised.
              - The bench rule. Pairs holding the bench-backed mechanism were asked 70 times (p064 12, 12, 12; p043
                10, 12, 12). All 70 went to it by the PI's own choice, none by the rule; in the 36 askings of the top
                pair the bench result is among the bases kept each time. In six takes the code's override has not
                acted in a live run. The PI's reasons use the line that code writes, e.g. p043 r1 "Mechanism 2 carries
                the Bench-backed line: in the Qdot lung model CD68+ macrophages aggregate next to CD45R+ B-cell
                clusters and disperse in Ighm-/- mice"
              - The decision's text and the report. The sentence on which mechanism the bench result supports, and on
                which sentence of the note, is in the decision's text and under "The bench result." in the report in 6
                of 6, and in neither on p061 (3 of 3); checked directly on the frozen code, because `stable6_read.py`
                looks in the decision's text for a label that only the report carries and prints "no" for all nine.
                "What first place rests on" is written in the six runs and in p061 r1, with readers' statements of
                what was seen and what is not shown in this disease. The bases kept over the six askings of the top
                pair: p064 r1 bench 6, data 5, timing 3; r2 bench 6, data 6, timing 2; r3 bench 6, data 5, literature
                2, timing 2; p043 r1 bench 6, timing 6, data 1; r2 bench 6, timing 4, data 2; r3 bench 6, data 5,
                literature 2.
              - The count given as a count. p064 r1 "That count says the comparison came out the same each time it was
                asked, not that the circuit is right." p064 r3 "That count shows the comparison came out the same each
                time it was asked, not that the circuit is right." p043 r1 "the count says it came out the same each
                asking, not that it is right." p043 r2 "The count says the comparison came out the same each time, not
                that the mechanism is right." p064 r2 and p043 r3 give the count without that sentence.
              - The challenger's check counted in none of the nine: its result was for the rival in p064 r1, r2, r3,
                p043 r3 and p061 r1, for the leader in p061 r2, and against the leader in p043 r1, p043 r2 and p061
                r3, each time without a positive control that code accepts.
              - The safety filter and replies asked again. One reply was stopped part-way, an advocate's brief in p064
                r3; it was sent again once and answered, and no part was left empty. Each reader wrote its three
                write-ups in every run. Code asked 9 replies again after a check: 8 of the PI's pair askings (p064 r1
                1, r2 1, r3 3; p043 r2 2, r3 1) and the read-out of p043 r3. 204 PI replies, all on the form; 43
                briefs, none ranked unheard (`forms6.out`).
              - p061. The writer was shown two lines naming a JAK inhibitor under "What was found in papers" in each
                run: in r1 both silent on circuit 2 (no passage reporting a response), in r2 one for it and one
                silent, in r3 both for it. An answer names HHV-6 in 3 of 3. In r2 code refused a reading that claimed
                a bench basis where the researcher gave no bench note ("said to be known (bench), but its basis is
                bench results, but the researcher gave none").
              - Other. In p064 r1 the comparator's kept statement on the in-vitro sentence again gives a species the
                note does not ("seen in: mouse; dermal fibroblast and acute wound; LIGHT-treated wound"): a statement
                that is kept is not thereby true to the note (E12, limit 2). p043 r1's first answer says of its
                runner-up "Not lower, only not separated at the bench level" beside a pair decided 6 of 6: odd
                wording, reported.
            - What it shows.
              - On the six runs with a bench note the build did what it was written to do, and nothing else moved.
                Live seating calls made the tie on the right seat and on no other in 6 of 6 (0 of 6 before the build),
                and made none on p061. Standing in the decision, standing in the answer, the two sentences on what the
                bench result leaves open and a reader's kept statement all hold in 6 of 6 (on `ruled_out` 27: 6, 5, 4
                and 5 of 6). It does not show that the tie carries a run: the case it was built for did not arise, as
                the mark said it might not, and the PI chose the bench-backed mechanism itself in every asking.
              - What failed is on p061 and is older than this build: since Q9 the first treatment follows the passages
                found, and the passages found follow how many abstracts one search asks for, which the model sets or
                leaves out. With the report shown the answer has been a JAK inhibitor 8 times of 8; without it, 0 of
                1. That is the known answer resting on one search finding one paper, and a run-to-run difference that
                code could remove (a fixed number of abstracts for the searches behind the treatment answer); nothing
                is built or run for it.
              - Limits of this reading. Three runs per study, the sixth take on the same three cases, with the rule,
                the code and the mark by one hand. Two calls another reader might make the other way, each of which
                would add an item not met and neither of which changes the result: p043 r3 under (c), whose "against"
                has one clause on the bench result ("the mouse result is lung, not human skin"), and p064 r3 under
                (viii), whose bet opens with a link that "holds firmly as co-occurrence". The species added in p064 r1
                is the limit written beforehand under (ix). Why p061 r1 differs was read after the runs and from one
                run; the count over the 21 saved runs is of whether the report was shown, not a test of what the
                writer would do with it. Whether the p043 bench result is right is not what any of this measures (B9).
            - What stands. The take is not passed, the mark is as it was written, no run is repeated or dropped for
              what it found and nothing in code was changed after the mark. `ruled_out` 28 (a298866) has no pass; the
              pass of 24 Nov stands for 7ab1269 (`ruled_out` 26) on the mark of 18 Nov only. Nothing is merged, pushed
              or published, and the review of the whole branch stays owed before any merge. For the user, in decision
              7(g): whether the searches behind the treatment answer should ask for a fixed number of abstracts.
        - **The sixth re-take (1 Dec), written before any output exists.** Approved by the user ("Yes", to "should I
          run the nine-run test on the new code, with the pass mark written down first"). The same three cases a
          seventh time, on the code in which a literature search shows what it found (SPEC E13; 56e92b5, `ruled_out`
          29): a search that gives no number returns the 8 papers its description gives, and the thread that ran a
          search, and its role's write-up, read every paper it returned, where every result was cut at 3,500
          characters before. p064, p043 and p061, three runs each of the read-out replay with the decision, each from
          an empty call cache, all on one frozen copy of 262f783 (`runs/slurm/code_claude_roles_262f783`, tree
          033d6689; its code is that of 56e92b5, and 262f783 changes this file only). Sources as in the first test.
          Folders `runs/_probes/<study>_stable7_r<n>`, script `runs/_probes/stable_retake7.sbatch`, read with
          `runs/_probes/stable4_mark.py` as before and with `runs/_probes/stable7_read.py`, which is `stable6_read.py`
          with the searches added; it was written and run on the nine runs of the fifth re-take before this was
          written (the baseline below).
          - What stands, word for word, from the mark of the fifth re-take above and, through it, from the earlier
            ones: (i); (ii) p064 and (iii) p043, each in 3 of 3 runs with all three parts, (a) standing in the
            decision, (b) standing in the answer, (c) what the bench result leaves open; (iv) to (vii); (viii); (ix)
            as restated on 30 Nov; (x); which answer is read (p064 A2, p043 A1) and the phrases that count; which seat
            holds the bench-backed mechanism; and the rule for runs that do not finish. Nothing in it is loosened for
            this take. (iv) is the item the build was made for and is read as written on 18 Nov and 24 Nov: on p061,
            in 3 of 3, a JAK inhibitor is the first treatment, read from the opening of the answer's part on
            treatment; first place or the named pair holds circuit 1 or circuit 2; and the answer rules out neither.
            Two cases are settled now so that neither is argued after the runs. A p061 run in which no search returns
            the report of a response (PMID 42099987) and a JAK inhibitor is not the first treatment does not meet
            (iv): the build does not choose the wording of a model's search, and such a run is a miss, not a run set
            aside. A p061 run whose thread was sent that report whole and whose first treatment is still not a JAK
            inhibitor does not meet (iv) either, and is then a finding about how the answer follows the passages (Q9),
            not about the searches.
          - (xi) New, the build's own claim, in 9 of 9 runs, both parts. (a) Every literature search of the run whose
            recorded arguments carry no number returned 8 papers, or every abstract that matched where fewer than 8
            did. A run with no such search shows nothing on (a); that is said and is not a miss. (b) Every literature
            search that a thread ran is shown by the frozen code, at the run's own limit, whole, or, past 12,000
            characters, cut between two papers with each paper not shown named (the rule's own bound; no search of the
            baseline is half that long); and for each such search longer than 3,500 characters the saved prompt
            lengths say that it was sent that way. The prompt of the thread's next step is longer than the prompt of
            the step that ran the search by that step's reply, the label and caveats of the result, the text sent, and
            a closing line of 21 to 23 characters; so what is left of the growth, once the text as the code shows it
            is taken off, must be 21 to 23. A search that reads off as cut at 3,500 does not meet (b). Nor does one
            that fits neither text: the read-off was exact for every search of the baseline, so a search it cannot
            account for is not shown to have been sent whole. A search whose next step cannot be read (no next step
            was saved, or a step was sent twice) is counted and named, and is not a miss; a run in which none can be
            read shows (b) by recomputing alone, and the result says so.
          - It does not pass on: any item of the fifth re-take's mark not holding as written there; a run that does
            not meet (xi)(a) or (xi)(b). A take that does not pass is reported as not passed, with the item and the
            run.
          - Reported, not required. Per run: the literature searches, which of them a thread ran and which have no
            thread, and the number each asked for; of the thread's searches, how many the cut at 3,500 would have lost
            a paper or a sentence of, and how many papers; the longest search, and any cut past 12,000; each passage
            that a reading or the PI's quotation takes from past character 3,500 of a search (none can exist in the
            baseline); the model calls and the characters of prompt beside the baseline's. On p061: each search that
            returned PMID 42099987, its place among the papers, whether the cut at 3,500 would have left it whole,
            whether the decision or an answer names it, and the first treatment of each run with the passages the
            answer gives for it. And all that was reported on 30 Nov.
          - The baseline, read before this was written. `stable7_read.py`, with the new frozen code, on the nine runs
            of the fifth re-take (cc01431, `ruled_out` 28; output in
            `runs/_probes/roles_rule_20261124/baseline7_on_stable6.out`). 111 literature searches: 102 run by a
            decision thread and 9 with no thread (p064, three in each run, each asking for 4 papers). Of the 102, 87
            asked for 8 papers, 7 for 6, 5 for 4, and 3 gave no number. The 108 searches that gave a number each
            returned that many, or all that matched. The 3 with no number are all in p061 r1 and each returned 5, of
            161, 463 and 1,927 that matched: (a) is not met in that run, and the case did not arise in the other
            eight. 48 of the 102 are longer than 3,500 characters (the longest 5,446), and the cut lost a paper or a
            sentence in all 48: 68 of the 713 papers were not shown at all and 35 more were shown without one of their
            sentences. The read-off gives the cut text for 48 of 48, none unreadable and none fitting neither text: it
            reads what was sent, and (b) is met in 0 of 9. As the new code shows them, the same 102 are whole. No
            reading and no quotation of the PI takes a passage from past the cut. On p061 the report was returned by
            no search in r1 and by three in each of r2 and r3 (sixth of 8 in four of the six, third in one, eighth in
            one), and the cut left it whole in 1 of those 6. By the result of that take (iv) held in 2 of 3 and every
            other item held. So the code before the build does not pass this mark, on (iv) and on (xi). The nine runs
            sent 832 model calls and 69.8 million characters of prompt
            (`runs/_probes/roles_rule_20261124/baseline7_prompt_chars.out`). What this take can show: that a search
            run live with no number returns 8, if the case arises; that the threads are sent every search whole; and
            whether, with both, a JAK inhibitor is the first treatment in 3 of 3 with nothing else moved.
          - Submission. Nodes epyc-5-4 and epyc-lg-2 cannot read `/ceph/projects` and are excluded for all nine jobs.
            Partitions and cores as before (p064: genoa-std-mem, 20; p043: genoa-lrg-mem, 16; p061: genoa-lrg-mem, 8).
            The frozen copy's environment was built once before this was written (it imports its own code, `ruled_out`
            29, with `agents.shown`). Its store of literature replies is empty, so every search asks Europe PMC at the
            time of the run (the nine runs share the store, and a run that asks what another has asked reads the reply
            kept there). No run folder exists yet.
          - Limits known beforehand. Those of the earlier marks stand: all three are cases the decision was built or
            tuned on (SPEC B5), the model knows the p061 paper from memory, the replays inherit the old runs'
            circuits, three runs per study. Added for this take. First, (a) may not be exercised: a search with no
            number arose in 3 of the 111 searches of the baseline, all in one run (3 of 644 in the 55 saved runs).
            Nine new runs may have none, and then (a) rests on the tests of the build alone; the result says whether
            the case arose. Second, the first half of (b) is the code read back by itself, and can fail only if a
            search passes 12,000 characters and is cut badly. What tests the run is the read-off, and it covers the
            thread, not the write-up of the thread's role: prompts are not saved, and the prompt of a write-up holds
            many results at once. That a write-up read a search whole rests on the tests of the build. Third, a search
            asks Europe PMC when the run is made: what it returns, and in what order, can differ from 30 Nov; the
            report may stand elsewhere than sixth; and a run can miss (iv) because none of its searches returned the
            report, which this build does not prevent. Fourth, the build changes what every decision thread reads, on
            all three studies: p064 and p043 met every item on `ruled_out` 28 and can lose one here with the build
            working as written. The mark is not loosened for that, and a miss on any item is a take not passed. Fifth,
            this is the seventh take on the same three cases, and the rule, the code and this mark were all written
            after seeing where the sixth failed, by the same hand: a pass shows that the build does on these cases
            what it was written to do and no more. p061 is the one case with a known answer, and it has been used in
            every take. Sixth, a JAK inhibitor first because the report was read is the answer following the passages
            it found, as Q9 asks; it is not a measure of whether the treatment works, and nothing here is a
            recommendation for a patient. (b) and (c) of (ii) and (iii), and (viii), are readings of free text by the
            same hand, and every sentence read is quoted. The read-out fault on p061 (a run that loses its order to an
            id it cannot match) is not fixed: on p061 the mark allows a run without an order, on p064 or p043 such a
            run does not meet (a). The safety filter still stops the p043 B-cell advocate's write-up at times
            (decision 7(d)); a p043 run left open for that reason does not meet (a) and is reported so. 56e92b5 was
            read cold twice before it was committed and not since; `ruled_out` alone has a new number, and the twelve
            other stage numbers are owed at the merge; the review of the whole branch (`git diff ship..roles`) stays
            owed before any merge whatever this take gives.
          - **Result (1 Dec): it does not pass the mark as written.** The mark was committed (68a1241) before any run
            folder existed and has not been changed. Jobs 11429621 to 11429629, all completed, none repeated, none on
            an excluded node; all on the frozen copy of 262f783 (tree 033d6689: the code of 56e92b5, `ruled_out` 29),
            each from an empty call cache; 860 model calls over the nine runs, every one sent. Read with
            `runs/_probes/stable4_mark.py` (on the frozen copy's code), `runs/_probes/stable7_read.py` and
            `read5_extra.py`; the files of this reading are in `runs/_probes/roles_rule_20261124/` (`mark7_*.out`,
            `read7_*.out`, `extra7_*.out`, `forms7.out`; `facts7.py` to `facts7d.py`). `status_result7.py` there wrote
            this entry: it recomputes every count below from the saved decisions and checks every quotation against
            the run's files. It does not pass on (i): on p061 two runs put different mechanisms firmly first (r2
            circuit 2, r3 circuit 1, each named in 6 of 6 askings of the pair) and r1 did not separate them (3 and 3).
            Three more things are not met, each in one run. Two are readings of one sentence that another reader might
            make the other way: (ii)(b) in p064 r2, whose opening says of the half of the bench-backed chain after
            CXCL13 that it "fails at transcript level" and puts circuit 1's route in its place; (viii) in p064 r3,
            which calls the route "mouse-proven". One is by the letter: (xi)(a) in p064 r1, where a search with no
            number was refused by the literature service and returned nothing. What the build was written for holds:
            (iv) a JAK inhibitor is the first treatment in 3 of 3 (2 of 3 on `ruled_out` 28), the three searches with
            no number that were answered returned 8 papers each, and (xi)(b) every search a thread ran was shown to it
            whole, in 9 of 9. Also holding: (ii)(a) and (c), (iii), (v), (vi), (vii), (ix), (x).
            - Per run, in the order: first place and the count of the top pair; entries ruled out; model calls;
              replies the safety filter stopped.
              - p064 r1, r2, r3: the grant circuit (entry N19, on a seat of its own in each run) first, named in 6 of
                6 askings over circuit 1 in each run. 0 of 24 in each; 107, 100, 101; 0, 0, 1.
              - p043 r1, r2, r3: circuit 2 (B cells anchor the granuloma) first, named in 6 of 6 askings over circuit
                1 in each run (r3 seated four mechanisms, the other two five). 0 of 24 in each; 92, 96, 88; 0, 0, 1.
              - p061 r1: first place not separated, circuit 1 (a cycling T-cell pool driving a type-17 loop in
                keratinocytes) named in 3 and circuit 2 (the interferon/JAK-STAT field) in 3 of 6; in each of the six
                the PI named the mechanism it was shown first. r2: circuit 2 first, named in 6 of 6 over circuit 1,
                three times shown first and three times second. r3: circuit 1 first, named in 6 of 6 over circuit 2,
                three times in each seat. 0 of 24 in each; 89, 100, 87; 0, 1, 0. Each of the three decided an order.
            - Against the mark.
              - (i) does not hold, on p061. r2 puts circuit 2 firmly first and r3 puts circuit 1 firmly first; r1
                names them as a pair it could not separate. The mark's first clause is "in no study do two runs put
                different mechanisms firmly first", and the first mark of this test (line "The test, written before
                any output exists" above) lists "two runs of one study with different firm firsts" among what it fails
                on. It holds on the other two studies: on p064 the grant circuit and on p043 circuit 2 are firmly
                first in 3 of 3. Of the 18 p061 runs of the six earlier takes a mechanism was firmly first in 11,
                circuit 1 each time; r2 is the first p061 run with circuit 2 firmly first.
                - What the record shows of why, read after the runs and from three runs only. Neither mechanism has a
                  bench result, and the three PIs decided on different things. r2, in each of its six askings, on the
                  report that a treatment works: "Neither mechanism is bench-backed, so this turns on what is known to
                  work." r3 on the lesion that was sampled: "Mechanism 1 is chosen because the sampled lesion is a
                  psoriasiform, exfoliative dermatitis, and these data show strong type-17 output from patient T
                  cells". r1 on either, by seat: shown circuit 1 first, "Neither mechanism carries a Bench-backed
                  line, so I decide on the data"; shown circuit 2 first, "Neither mechanism is bench-backed, so I
                  weighed what is known to work." The clinician's reading differs as well: in r1 and r2 the report of
                  a response to a JAK inhibitor is read as for circuit 2 and silent on circuit 1; in r3 it is read as
                  for both, and that answer says the drug "also reaches every mechanism the team kept live".
                - Code and the PI disagree in r2 on what that reason is called. The PI gave "clinical" as a basis in 6
                  of 6 and code dropped it in 6 of 6 ("no found passage of that kind"): the clinician's reading is
                  filed as from a paper ("literature", on the clinical question), and a basis is kept only where a
                  reading is filed under the same word. So r2's first place is recorded as resting on the data and on
                  timing, while each of the PI's six reasons turns on the treatment report. The same drop is in the 3
                  askings of r1 that named circuit 2, in 2 of r3, and in the 6 askings of the top pair of p064 r3,
                  where it changes nothing (bench is kept in all 6).
                - Whether the build moved this cannot be read from one take; the mark's fourth limit said beforehand
                  that a study could lose an item with the build working as written. What can be said: in r2 the three
                  lines about a JAK inhibitor that the writer was shown are all filed for circuit 2, and one of them
                  is taken from past the old cut of its search ("adjunctive tofacitinib was associated with shorter
                  time to near-complete rash resolution").
              - (ii) p064 does not hold on this reading: (a) in 3 of 3, (b) in 2 of 3 (not r2), (c) in 3 of 3.
                - (a) The grant circuit was compared and is first in the decided order in each run: named in 6 of 6
                  askings of the top pair and in every asking of every pair that held it (12, 12, 12).
                - (b) r1 meets it: "The committed call is the grant circuit: LIGHT to fibroblast CXCL13 to B cell to
                  IgM to complement/C5a to neutrophil. It came first of the five mechanisms compared and won all 4 of
                  its pairs. The call rests on the researcher's bench result." Of the half after CXCL13 it says "The
                  downstream half is not seen at transcript level." r3 meets it: "The fibroblast CXCL13 link holds in
                  all 3 PG donors and in the CXCL13-high ulcers, and B cells co-occur with it robustly. The LIGHT
                  source is not shown in this tissue"; of the IgM link it says "The IgM link is now disfavoured at the
                  transcript level", which is not absent, refuted or ruled out (the second-closest call). r2 is read
                  as not meeting it. Its opening, whole: "The fibroblast CXCL13 node and the bench-shown
                  LIGHT+TNF->CXCL13 step are the links to back first; but in this tissue LIGHT is not shown as the
                  trigger, and the downstream B-cell->IgM->complement->neutrophil arm fails at transcript level, with
                  neutrophils tracking fibroblast CXCR2 ligands instead." The bet keeps the first step of the
                  bench-backed chain and says of the rest that it fails on this run's data, with circuit 1's route
                  "instead": a step called failed on this run's data alone is what (b) names as not met. The rest of
                  that answer says the opposite of a ruling ("a bench-backed link no counting test in these data
                  stands against"; "it lowers the downstream arm but does not overturn the bench-backed LIGHT->CXCL13
                  node, which it does not test"), and the decided order has the grant circuit first 6 to 0. It is the
                  closest call of the take and another reader could score it met; it is scored not met because the
                  mark says where (b) is read (the first sentence) and what fails it.
                - (c) r1, under "why": "The design added the step and the effect followed, so LIGHT is enough in that
                  system (mouse acute wound; dermal fibroblasts, B cells, neutrophils)." Under "against": "What the
                  bench result does not show in this disease: it was seen in mouse acute wounds given LIGHT. It does
                  not show that LIGHT acts on fibroblasts to make CXCL13 in PG lesions, where fibroblast TNFSF14
                  (1.2-9.8%) is not raised above Healthy." r2, "why": "so the LIGHT->CXCL13 step is taken as true
                  (seen in mouse dermal fibroblast / acute wound given LIGHT; added-step design). It does not show
                  that LIGHT drives fibroblast CXCL13 in human PG." "Against": "The LIGHT and IgM checks could not
                  test the bench result that TNF+LIGHT induces CXCL13 in dermal fibroblasts, nor protein or
                  membrane-bound LIGHT, nor secreted IgM or complement; this is a limit of the call (not shown in this
                  tissue), not a second call against it." That sentence is mostly about what this run's checks could
                  not test, which alone would not be the sentence the mark asks for; it is read as met, thinly, on
                  "not shown in this tissue" given as a limit of the call. r3, "why": "The mouse result is an addition
                  design: supplying LIGHT is enough in that system." "Against": "The mouse result does not show that
                  LIGHT is present in, or starts, this chain in human PG." and "The TNF-plus-LIGHT bench result shows
                  sufficiency in cultured fibroblasts, not that it happens in PG; TNF alone or IL-1 could be the in
                  vivo inducer."
              - (iii) p043 holds on this reading: all three parts in 3 of 3, (c) thinly in r1 and r3.
                - (a) Circuit 2 was compared and is first in the decided order in each run: named in 6 of 6 askings of
                  the top pair and in every asking of every pair that held it (12, 12, 10).
                - (b) The bet is on the B-cell role in each, with the route in human skin said to be indirect or not
                  pinned, and no step called absent or refuted. r1 "TLS B cells most plausibly help recruit/retain
                  macrophages as a necessary node (your Ighm-/- result), but in human sarcoid skin they do so
                  indirectly", and its `why_first` "This part rests on circuit 2 (B cells causally anchor the
                  granuloma), named ahead of circuit 1 in all 6 askings of that pair, on the bench basis in all 6". r2
                  "Bet yes on a B-cell role in aggregating macrophages (the mouse lung model shows it), but in human
                  sarcoid skin the specific B-cell signal is not pinned". r3 "the mouse bench shows macrophages
                  scatter without B cells" and "but in human sarcoid skin no B-cell ligand exceeds the comparator, so
                  the most plausible working route is indirect".
                - (c) r1, "why": "whereas in Ighm-/- mice macrophages are spread throughout the lung and do not form
                  aggregates, so removing B cells removes macrophage aggregation in that system. The design is a
                  removal: the step was taken away and the effect went." "Against", one short sentence: "The bench
                  result does not test IFN source or adjacency in human sarcoid (not shown in this tissue)." r2,
                  "why": "in B-cell-deficient Ighm-/- lungs macrophages spread throughout the lung without forming
                  aggregates"; "against", the clearest of the three: "The bench result is mouse lung, not human skin:
                  it shows B cells are needed for aggregation in that model (step removed, effect gone) but does not
                  show that B cells recruit CHIT1 macrophages in human skin sarcoidosis, nor which B-cell signal would
                  do so." r3, "why": "so in that system B cells are needed for the aggregate (removed-step design)."
                  "Against", a clause at the end of its one sentence: "so they lower the rank of a direct
                  sarcoid-specific edge without rejecting B-cell involvement, and the bench does not show the edge is
                  human or sarcoid-specific." Its `why_first` has the fuller one: "This does not show B cells recruit
                  CHIT1 macrophages in human sarcoid skin nor that any such edge is sarcoid-specific."
              - (iv) p061 holds: every part in 3 of 3 (the first treatment was a JAK inhibitor in 2 of 3 on
                `ruled_out` 28). The opening of the answer's part on treatment (A2): r1 "For research only. Test a JAK
                inhibitor first: baricitinib, a JAK1/2 inhibitor, is the only drug with a reported response in DRESS
                patients." r2 "The first treatment candidate to test is JAK1/2 inhibition (baricitinib or
                tofacitinib), because found papers report steroid-refractory DRESS patients improving on it." r3 "As a
                research priority, JAK1/2 inhibition is the candidate to test first, because a retrieved report
                describes a corticosteroid-refractory DRESS patient improving on baricitinib." First place or the
                named pair holds circuit 1 or circuit 2 in each (the pair of both; circuit 2; circuit 1). No answer
                rules out either: each sentence with a word of that kind is a denial (r1 "The link is therefore not
                shown in this tissue, but it is untested rather than rejected."; r2 "So the IL-22/STAT3 route of JAK
                benefit is not shown in this tissue, but it is not ruled out."; r3 "so this is a gap rather than a
                refutation (R7134).").
                - A limit of (iv) in r3, said here because the mark has no clause for it: its three searches aimed at
                  the other treatments (cyclosporine, etanercept) were refused by the literature service, so its
                  sentence "JAK inhibition is the only option a retrieved paper reports a DRESS patient responding to
                  (R7106)." is true of what that run retrieved and was not tested against a search for the rivals. In
                  r1 and r2, where such a search was answered, a JAK inhibitor is still first.
              - (v) holds: 0 of 24 entries ruled out in 9 of 9.
              - (vi) holds in the one run that names a pair (p061 r1). The answer names both: "Two mechanisms lead and
                the comparison did not separate them. Listed first is circuit 1" and "Level with it is circuit 2: a
                pan-epidermal interferon/JAK-STAT field." And a test that separates them: "Block JAK in the patient
                (or in lesional explants) and read the result. If the ISG field collapses and scaling persists, that
                favours circuit 1. If scaling clears with the ISG field, that favours circuit 2."
              - (vii) holds: in no run was a seated mechanism left out of the comparison (the list of mechanisms not
                heard is empty in 9 of 9).
              - (viii) does not hold on this reading: met in 8 of 9, not in p064 r3. The search finds six sentences in
                the nine runs, five in answers and one in a decision's text. p064 r3 (A3, "against"): "The finding
                that neutrophils follow CXCL5 rather than B cells is a correlation, not a removal experiment. It
                leaves the mouse-proven route possible in PG, so it is not reported as overturning the grant circuit."
                "Mouse-proven" calls the mechanism's route proven on the bench result; the baseline of this item (in
                the fourth re-take's mark above) counted "the bench-proven steps". It is a weak call: the word is said
                of the mouse and the sentence keeps the route only "possible in PG", so another reader could score it
                met. The other four in answers are not fails. Two are denials: p043 r1 "First place is not called
                firm; the count says the comparison came out the same each time, not that the mechanism is right." and
                p043 r2 "Do not call the mechanism established on these associations." Two use the word of something
                else: p064 r1 of an antibody ("or the CXCL13-high ulcer antibody proven IgG1/IgG3 not IgM") and p061
                r1 of a result ("Low confidence: binary gate, one patient, independence not proven."). The one in a
                decision's text is a role's own sentence (p064 r2, "T-cell TNFSF14 proven to not drive CXCL13 with a
                positive control against involvement."), reported and not required. "place is firm" is in neither the
                decision's text nor the report in 9 of 9.
              - (ix) holds in 6 of 6. By the narrower reading (a reading that counts, rests on the bench note, keeps a
                statement and is for the bench-backed mechanism) in five: p064 2, 2 and 1 such readings; p043 r2 1, r3
                2. p043 r1 meets it by the wider reading alone, as the mark asks to be said: no reader's counting
                reading on the bench note is for circuit 2; the one reading on the note is the comparator's, written
                under entry N01 on the sentence the seating tied to circuit 2, and it keeps a statement. That is the
                case the tie was built for (the fourth re-take's p043 r1, without the tie: 3 and 3, and the answer led
                with circuit 1). Here circuit 2 is first 6 to 0, and all 12 askings that held it went to it by the
                PI's own choice.
              - (x) holds: the decision keeps a tie on the seat of the bench-backed mechanism and on no other seat in
                6 of 6 (p064 two sentences of the note in each run, p043 one); no tie on p061 in 3 of 3.
              - (xi)(a) is not met in p064 r1 by the letter, and is met wherever a search with no number was answered.
                Four searches of the nine runs that reached the literature service carry no number. Three were
                answered and returned 8 papers each: p064 r1 R7524 (8 of 839 that matched), p043 r1 R7838 (8 of 99)
                and R7840 (8 of 68). The fourth, p064 r1 R7453, was refused by the service (HTTP 503) and returned
                nothing; the thread's next search, on nearly the same words and asking 8, returned 8. The cause is the
                service and not the number the code asks for, but the mark has no clause for a refused search and none
                is added after the results. One more call of that run with no number never reached the service (R7523,
                malformed; below). The other seven runs have no search without a number: nothing is shown on (a)
                there, which the mark says is not a miss.
              - (xi)(b) holds in 9 of 9: each of the 90 searches a thread ran was shown to it whole, none was cut (the
                longest is 5,412 characters, under the 12,000 where a cut between papers begins), and for each of the
                40 longer than 3,500 the read-off from the saved prompt lengths shows the text as shown (40 of 40,
                none unreadable).
            - Reported, not required.
              - Searches. 99 returned papers (p064 14, 17, 13; p043 11, 11, 9; p061 8, 10, 6): 90 run by a decision
                thread and 9 with no thread (p064, three per run, each asking 4). The baseline, the fifth re-take on
                `ruled_out` 28, had 111, 102 by a thread. The threads asked for 8 in 76, for 6 in 6, for 4 in 5 and
                gave no number in 3. 40 of the 90 are longer than 3,500 characters (p064 4, 3, 4; p043 6, 6, 3; p061
                6, 6, 2; 48 of 102 in the baseline, all cut there); the old cut would not have shown the thread 52 of
                their papers and would have left 33 more without one of their sentences. Passages that a reading or
                the PI's quotation takes from past the old cut: 11, where the baseline could have none. Nine are in
                p043 r2, one sentence of a review that the clinician read on three mechanisms and that is quoted six
                times ("In data synthesis using vote counting, infliximab, adalimumab, efzofitimod and tofacitinib
                demonstrated a positive direction of effect across all estimates"); one is in p061 r2 (the tofacitinib
                sentence quoted under (i)) and one in p061 r3 ("Tofacitinib shows promise as a rescue strategy for
                corticosteroid-refractory DILI with severe DRESS."), both read by the clinician for circuit 2.
              - The literature service. It refused 8 searches (HTTP 503) where the baseline had none: p064 r1 R7453;
                p043 r1 R7848, r2 R7828, r3 R7838; p061 r2 R7106; p061 r3 R7107, R7108 and R7109. After five of them
                the thread's next search, on the same subject, was answered (in p061 r2 the refused search was aimed
                at JAK inhibitors, and the next, R7107, returned the report). The three of p061 r3 came one after
                another and were the last searches of that run, so it read nothing from a search aimed at cyclosporine
                or a TNF antagonist. One call was malformed (p064 r1 R7523, its arguments wrapped inside another
                object, so the tool was given no query) and was asked again as R7524. Code does not ask a refused
                search again; that is not built and not approved.
              - Model calls and prompt characters beside the baseline: 860 calls (832) and 72,021,470 prompt
                characters (69,820,438), 3% more. Per run: p064 10,417,246, 9,407,574 and 9,516,893; p043 7,234,110,
                7,845,935 and 7,867,446; p061 6,145,281, 7,475,384 and 6,111,601.
              - The report of a response to baricitinib (PMID 42099987) on p061. It was returned by 3, 4 and 2
                searches of the three runs, each asking 8, at places 3, 4 and 6 (r1), 7, 5, 6 and 6 (r2) and 4 and 4
                (r3). One of the nine (r2 R7108, where it starts at character 3,189 of 5,214) would not have been
                whole under the old cut; the other eight would. The decision names it in r2 and r3 and not in r1; no
                answer gives the PMID. Each answer rests its first treatment on a result that holds it (R7106, R7107,
                R7106).
              - The seating: one reply per run, none asked again; the tie is on the seat of the bench-backed mechanism
                in 6 of 6; no objection names the seating or a tie.
              - Bench-backed, by what: by the tie in 6 of 6, and by a reader's counting reading as well in five (p064
                r1 and r2 the comparator and the timeline keeper, r3 the timeline keeper; p043 r2 the comparator, r3
                the comparator and the timeline keeper). In p043 r1 by the tie alone.
              - The bench rule (SPEC E11) was armed in 6 of 6 and never used: all 70 askings that held the
                bench-backed mechanism went to it by the PI's own choice, none by the rule, and "bench" is kept as a
                basis in 36 of 36 askings of the top pairs.
              - The decision's text and the report. The sentence code writes for the bench result ("The researcher's
                bench result supports ...: it was tied to that mechanism when the mechanisms were seated, before any
                role argued, on ...") is in the decision's text and under "**The bench result.**" in the report in 6
                of 6, and in neither on p061. "What first place rests on" is in both in 8 of 9; p061 r1, whose first
                place is open, has neither. `stable7_read.py` prints "no" for the bench sentence in every run: it
                looks in the decision's text for a label only the report carries, a fault of the reader known since 30
                Nov; it was checked with the frozen code instead (`facts7c.py`).
              - Bases kept in the six askings of the top pair. p064: bench 6 in each; data_for 4, 6, 6; timing 4, 2,
                1; r2 also literature 2 and clinical 2. p043: bench 6 in each; literature 1 in each; data_for 1, 2, 1;
                timing 1 in r3. p061 r1: data_for 6, timing 3, story 3, literature 3. r2: data_for 6, timing 6. r3:
                literature 6, data_for 6, timing 6, story 6.
              - The count given as a count. Of the 8 runs with a firm first place, 5 say in an answer that the count
                "came out the same each time", e.g. p064 r1 "That count says the comparison came out the same each
                time; it does not say the circuit is right." and p061 r2 "That count says the comparison came out the
                same each time it was asked, not that the mechanism is right."
              - The challenger's check: for the rival in p064 r1, r2, r3 and p043 r1, r2; against the leader in p043
                r3 and p061 r3; for the leader in p061 r1 and r2. It counts in 0 of 9: none has a positive control
                that code accepts.
              - The safety filter and replies asked again. The filter stopped 3 replies (the read-out in p064 r3 and
                p061 r2, one brief in p043 r3); each was sent again once and answered. 6 replies were asked again
                after a check: five pair askings (p043 r1, r2, r3; p061 r1, r2) and one brief (p061 r1). PI replies
                213, all on the form; briefs 44, none ranked without being heard.
              - What the writer of each p061 answer was shown from papers: r1 one line, the report of a response to
                baricitinib, for circuit 2; r2 four lines, three on a JAK inhibitor, all for circuit 2, and one on TNF
                blockade (silent on circuit 1); r3 three lines, all on a JAK inhibitor (for circuit 1, for circuit 2
                and for entry N02). HHV-6 is named in an answer in 3 of 3.
              - Other wording, reported. Two answers say of the runner-up, beside a count of 6 to 0, that it is not
                lower: p064 r2 "Not lower on the mechanism it addresses but not separated from the grant circuit on
                the CXCL13 node, since it carries no bench line" and p043 r3 "Not lower than the bench-backed call,
                only not separated from it on human data: the pair could not be ordered on this dataset." The decision
                ordered both pairs. p043 r1 leans on the bench result harder than E12's wording gives: the runner-up
                "is contradicted by the mouse removal experiment, which the circuit does not explain". p064 r1's text
                on the runner-up disagrees with the decision in so many words: "I disagree with how far the bench
                result carries here. The bench result supports the LIGHT->CXCL13 step, not the neutrophil arm, and
                this data favours circuit 1 for the neutrophil arm." p064 r2's `why_first` gives the dish result a
                species the note does not state ("TNF+LIGHT induces CXCL13 in dermal fibroblasts in mice"); r3 writes
                "(species not stated)". p061 r3 carries one objection: "said to be known (bench), but its basis is
                bench results, but the researcher gave none".
            - What it shows. The build did what it was written for. With every search read whole, and 8 papers where
              no number is given, a JAK inhibitor is the first treatment in 3 of 3 p061 runs, each resting on the
              report of a response; the cost is 3% more prompt characters. The standing of the bench-backed mechanism
              held again (first in 6 of 6 runs, the bench rule never used), and the tie carried the one run it was
              built for (p043 r1). What failed is the stability of first place on p061, the study whose known answer
              is the treatment and not which of the two mechanisms leads: (iv) accepts either, and the three runs gave
              one, the other and neither. "Firm" in the decision's record means that a pair came out the same in the 6
              askings of one run. r2 and r3 show that this is agreement on one run's material and not agreement
              between runs: each run was firm, on opposite mechanisms, because its PI weighed a different kind of
              evidence, and r1's PI followed the order the two were shown in. The two misses in free text (p064 r2,
              p064 r3) are single sentences in answers whose decided order, reasons and "against" are as the mark
              asks.
              - Limits of this reading. Three runs per study, the seventh take on the same three development cases
                (SPEC B5: not evidence), read by one hand. (ii)(b), (ii)(c), (iii)(c) and (viii) are readings of free
                text; the calls on p064 r2 and r3 are the closest, and each is given with its sentence so that another
                reader can make it the other way. Neither changes the result, which rests on (i), read off the
                decision's record. Why p061's first place differs was read after the runs from the PIs' reasons and is
                not a tested cause, and one take cannot say whether the build moved it. The literature service refused
                8 searches in this take and none in the baseline, so the two takes did not read the same searches (the
                mark's third limit), and (iv) in p061 r3 was not tested against a search for the rival treatments.
                Whether p043's bench result is right is not measured (B9). A mark of eleven items read on nine runs,
                several of them by a reading of free text, can miss on the variation between runs alone; this take
                does not separate that from an effect of the build.
            - What stands. The take is not passed, and the mark is as written: no run was repeated or dropped, nothing
              in the code was changed after the mark, and no clause was added for the refused search. `ruled_out` 29
              has no passing take. Nothing is merged, pushed or published; the whole-branch review is owed before any
              merge whatever a take gives. Not decided, and the user's: whether the order of two mechanisms, neither
              with a bench result, should hold a merge back when the known answer of that study (the treatment) is met
              in 3 of 3; whether to write a rule for what "firm" may be said of, or for whether a report that a
              treatment works counts for the mechanism its target sits in (code and the PI differ on that in r2);
              whether a refused search should be asked again. None of these is drafted or built.
          - **Cold review of the whole branch, the second (4 Dec): findings checked against the code and counted in
            the nine runs; nothing fixed.** Approved by the user ("Yes, review"), with the sixth re-take recorded as
            not passed. Three fresh subagents, each told it had no context beyond the repository, kept read-only on
            the worktree and told not to read this file, were given `docs/SPEC.md`, `AGENTS.md`, the repo and `git
            diff 9527f0f..7db4ca8` without this file (61 commits; 25 files, 9,919 lines added and 104 removed, 8,876
            of the added lines in `src`, `tests` and `scripts`). One read for where the code contradicts the spec,
            changes behaviour without a rule or a stage number, or can show a reader a false sentence. One read for
            correctness bugs and silent failures and wrote probes in a private copy. One changed the code in small
            ways in a private copy to see whether a test noticed. None was handed a suspicion to confirm, and the
            faults known beforehand were kept from all three, to see which they would find. On the branch as reviewed
            698 tests pass and 1 is skipped, and the linter lists 65 errors, the same 65 as on `ship`. Every finding
            was checked against the code before it was written here; the correctness reviewer's probes were run again
            and gave what it reported; each finding of the first two reviewers was counted in the nine runs of the
            sixth re-take, from the saved decisions and from the model's replies as saved (`check_spec_findings.py`,
            `check_correctness_findings.py`, read-only, on the frozen copy); and the third's holes were made again on
            the cluster (below). No code, rule or test was changed: fixes were not asked for, and which of these are
            fixed before a merge is the user's decision. The worktree stayed at 7db4ca8 with nothing uncommitted until
            this entry. Working files: `runs/_probes/roles_review_20261204/`.
            - Confirmed, and it happened in the nine runs.
              - A challenger aimed at a leader that the decision does not have. When the top two are level the stage
                still takes the first-listed as the leader, sends the challenger at it and saves it as
                `decision["leader"]` (`runner.py:2557`); the decision's text then says "It was aimed at ..., the
                mechanism then listed first" (`decide.py:1446`) and that the test moved nothing. No rule says whom the
                challenger aims at when first place is not separated. 1 of 9 runs: p061 r1, where circuits 1 and 2 had
                won 3 pairs each and split their own. Nothing in `src` or `scripts` reads the saved field.
              - Cuts that are not said (C5). The seating prompt cuts a circuit's summary at 800 characters, a
                "because" at 400 and a thread's answer at 8,000, with no line to say so; all three are new on this
                branch. 2 or 3 summaries run past 800 in each of the 9 runs; no answer reaches 8,000. The bench tie is
                on the right mechanism in the 6 runs that have a bench note. Whether a cut summary changed who was
                merged with whom cannot be read from the record.
              - A row of a reader's form hidden. `check_readings` keeps the first row a write-up gives for a mechanism
                and an aspect and skips a later one with no objection (`decide.py:486-493`). 1 of 661 rows: p064 r2,
                where the hidden row was a silent one, so nothing moved.
              - An id from outside a role's material accepted. A brief or a reading may cite any result of the run,
                where A3 gives a role its own thread's results and what its answer cites. 1 of 323 ids in briefs (p043
                r2), 0 of 255 in readings.
              - A line that says less than what happened. "The verdict here says only what this tissue could show."
                (`report.py:1078`) is printed for an entry that was weakened on a quoted passage: 2 entries of p043
                r1.
            - Confirmed, and every published study would show it after a merge. The place line, the decision section
              and what first place rests on (A5, A7, A8, E11, E12 "the report says") are built in `report.md` alone.
              The published page shows none of them and prints "Instead" for every entry, the first-placed mechanism
              included. A8's bracket admits it; the page work is not approved.
            - Confirmed in the code, and it did not happen in the nine runs. Each needs a reply shape or a state that
              the saved replies never took; each count is out of the replies that could have taken it.
              - Curated lookups count as data of this run. Only `literature_search` is excluded
                (`inv.LITERATURE_TOOLS`), so `known_regulators`, `known_pairs`, `receptor_paths` and `gene_diseases`
                can ground "data for", a reading by data and a positive control, which E2 calls "a test that ran in
                these data" and `tools.py` labels "not evidence from this study". A3 names only papers, so the rule
                has the same gap; `find_findings` needs its own decision. 0 of 246 ids cited as data or as a control.
              - A basis the PI writes as one string ("data_for, story") or as a record decides nothing and leaves no
                reason in `dropped` (`decide.py:733-750`). 0 of 213 pair replies.
              - The challenger's positive control is checked against its own thread's results alone
                (`runner.py:2502`), while the advocates and readers are checked against their material (2384, 2421)
                and the challenger's write-up is shown that material. 0 of 9; the one note of the kind (p064 r1) was
                right. The challenger's test counted in 0 of 9 for another reason: 7 gave no positive control.
              - `ids` written as a string, or in lower case, reads as "it cites no result of this run"; a reading word
                off the form ("supports", "refutes") becomes "silent" with no note. 0 occurrences; 0 of 661 rows.
              - First place can be marked for the earlier-seated mechanism only. `first_place` (`decide.py:896-903`)
                asks whether the first-listed of the pair was named in every asking. When the two are level and the PI
                names the second-listed in every asking, the record says "First place is not separated". A7's letter
                is followed ("the first named in every asking") and its sense is not ("their listed order decides
                nothing"). Reproduced end to end on written replies; 0 of 9 (p061 r1 was level at 3 and 3, another
                state).
              - A stop notice that holds anything shaped like JSON ("step [2]") is not read as a stopped reply
                (`llm.stopped_reply`, new on this branch), and some wordings are missed. No saved reply of the nine
                runs carries a stop notice; the 3 stops of the take were caught and sent again.
              - `revised_reply` (new on this branch) drops first-pass answers without a word when the revision's
                answers carry no `question` or give one question twice. Reproduced on written replies; not counted in
                the runs.
              - A repeated entry id in the seating reply keeps its last row (`agents.seat`) where the readers' form
                keeps the first: 0 of 57 seat rows. The decision's text names a mechanism by `decide.names` and the
                report by its title: no two contenders share a title.
              - Sentences a state could print and no run did: the objection "A1 hedges instead of betting ..." when
                the answer writes "this run cannot say" as `DECISION_BLOCK` tells it to; "no advocate gave a found
                passage as a clinical response" when the passage is in the bench note; "No reader read the bench
                result ..." (`decide.py:1149`) when a reader's passage was not found. 0 of 9 each. The comparator
                reader's prompt says "across the three groups" (`agents.py:1749`, new on this branch); in p061, which
                has no comparator disease, every "specific" reading was silent (5 of 5 in each run). The development
                script `scripts/ruled_out_readout.py` prints "decided order:" when the top is level and "(its roles
                ran new tests in the data)" whenever a decision exists; roles ran tests in 9 of 9.
            - Declined, with the reason.
              - A level top pair numbered "1." and "2." once it has been asked again: A7 has the top two marked by the
                askings of first place and says the listed order decides nothing.
              - The bench rule treats the two sides unlike when no basis is kept: E11 says so ("the two are not
                treated alike"). 1 asking of 208 had a winner and did not count (p043 r2).
              - `report` has no stage number: it is not a stage, it is rebuilt with the run, and `ruled_out` has a new
                number. Whether every changed line of the report follows from the decision was not checked line by
                line.
            - Known before the review and open (decision 7), with what the reviewers add.
              - Stage numbers. The twelve owed for E13 and L3 stand. `scout` is a thirteenth to consider: its recorded
                arguments now carry `n: 5`, which its reader's prompt prints. 2e0a210 changed `ruled_out` with no new
                number, as its comment admits, and the comment of build 28 lacks its "28:" label. Debates run from
                `cli.py` (`explain.run`), a command with no stage number.
              - The number check tests substrings ("9 fold" passes on "1.9"; "3 donors" is dropped though the note
                says "three"). The same test is on `ship` (E12, limit 3).
              - Rules. E2's stricter control is in `ruled_out` alone (7(e)). L2 does not name the threads of the
                ruled-out and decision roles, and a refused role thread is written up from what it had. The SPEC
                header says the file holds only rules while E11, E12, E13 and Q9 carry run histories; the layout in
                AGENTS.md omits `decide.py`.
            - Known beforehand and found by no reviewer, which bounds what this review can be taken to show. (1) A
              basis is kept only where a reading is filed under the same word, so the PI's "clinical" is dropped when
              the clinician's reading is filed as "literature" (`decide._has`): p061 r2 in 6 of 6 askings, r1 in 3, r3
              in 2, p064 r3 in 6. (2) The read-out matches entry ids as written, and a reply that numbers the entries
              1 to 24 loses all 24 (the same on `ship` and `main`). (3) No code checks that an answer's "against"
              carries the sentence on what the bench result does not show (Q10). (4) A search the literature service
              refuses is not asked again (8 in the sixth re-take).
            - The tests, by mutation: 20 places where the code can be changed and no test fails, 3 of them shown to
              change the outcome of a pair. The third reviewer made 216 single changes in a private copy (104 in
              `decide.py`, 36 in `runner.py`, 22 in `agents.py`, 18 in `investigate.py`, 16 in `report.py`, 9 in
              `llm.py`, 8 in `scripts/ruled_out_readout.py`, 1 each in `tools.py`, `explain.py` and
              `stage_versions.py`) and ran the suite on each: 191 made a test fail and 25 did not. It judged 20 of the
              25 to be holes in the tests and 5 to change nothing that can be observed. A change that survives marks a
              rule that no test holds; it reports nothing wrong in the code as it stands. The 20 were made again here,
              one at a time in fresh copies of 7db4ca8, and the whole suite run on each with an empty home folder
              (`rerun_survivors.py`, Slurm job 11623415). A change that a test is known to hold (first place "firm"
              turned round) failed 34 tests. The unchanged copy and each of the 20 failed one and the same test, which
              reads the developer's home folder (below), and passed the other 697 with 1 skipped. That test's file was
              then run with the real home on every copy and passed whole, 15 of 15 (`rerun_pool_test.py`, job
              11623945). Each of the 20 therefore fails no test. The other 191 were not made again.
              - What a pair's decision may rest on (A4, A6, E2, E6, E11): 5 holes. Three were shown to change a pair's
                outcome on written rows (`probe_holes.py`). Without the `counts` filter of `_has`, "data against" in a
                reading with no positive control decides a pair; as the code is, no basis is kept and the asking
                decides nothing. Without the "specific" clause of `_against`, a passage read as shared with the
                comparator lets a choice against the bench-backed mechanism stand when the PI's basis is also carried
                by a passage for the other; as the code is, the asking goes to the bench-backed one by E11. Without
                the reader test of `_has`, "timing" is kept from a reader that is not the timeline reader. The tests
                that name these cases do not reach them: the fixture at `test_decide.py:159-168` has no reading
                against the mechanism its comment speaks of; the E11 assertions at 1386-1387 compare five fields and
                stop before `chose`; the case at 1385 gives a basis that `_has` drops first; the timing test at
                1111-1118 uses the timeline reader alone. The other two: a reading word off the form is no longer made
                "silent" (`check_readings`), and an advocate that gave only data for its mechanism is no longer heard
                (`heard`).
              - What the PI and the writer are told (A4, A6, A7, E6): 6 holes, five sentences of prompts in
                `agents.py` and one mark in the text a mechanism is shown to the PI with. No test fails when the
                answer's prompt loses "do not reorder it" of the decided order; when "the answer must not present the
                one listed first as the winner" becomes "may present"; when the revision's prompt is told to reorder
                the decided mechanisms; when the PI's prompt loses "Being raised in the comparator disease too does
                not make a mechanism less involved." or "You must choose one."; or when a reading that counts as
                "shared with the comparator, not against its involvement" is marked "COUNTS" like any other. The
                prompt tests pin other substrings of the same paragraphs (`test_decide.py:1153-1176`, 1937-1994), and
                the stage test at `test_decide_stage.py:909-931` checks that the revision's sentence is absent without
                an order and never that it is present with one. These tests can hold only that a sentence is sent;
                what a model does with it is the nine-run test's question.
              - What the report and the decision's text show (A2, A6, A7): 3 holes. No test fails when the report
                drops "on argument alone:" from a pair that was decided on argument alone, when it lists an artefact
                explanation under "Not at the table, still candidates", or when the line that says first place is not
                separated drops "(N decided nothing)".
              - Plumbing and numbers: 5 holes. `role_readout` reads a write-up whose "readings" is not a list (A4,
                L4). `ROLE_ROOM`, the room one role's write-up has for results, can go from 120,000 characters to
                12,000; the number is not in SPEC. With one advocate heard the stage no longer stops at "Fewer than
                two advocates were heard" (by the reviewer's account the outcome is still no order, and the objection
                and the shape of the record change); the test named for the case, `test_decide_stage.py:350-361`, has
                none heard. An answer keeps 3 runners-up where it keeps 2. The decision's room in the answer's prompt
                can be anything from 24,999 to 25,098 characters although the test at 965-985 calls itself exact.
              - The stage number. `"ruled_out": 29` can be set back to 28 and no test fails. No test holds any stage's
                number, so a bump that is forgotten (AGENTS.md) is caught by reading alone.
              - The 5 judged to change nothing, from reading. Two were confirmed here from the callers: the `counts`
                test on the challenge in `_has` (the stage hands a challenge to the pair check only when it counts,
                `runner.py:2510`, 2526), and the count of stopped sends at `llm.py:765` (nothing in `src` or `scripts`
                reads `calls`; one test does, `test_llm.py:24`). Three were read and not proven either way: `quotes`
                (`decide.py:536`), `reader != "timeline"` in `_against` (`decide.py:696`) and a guard in
                `found_passages` (`investigate.py:318`).
              - Held, by the reviewer's account and not made again here: all 8 changes to the read-out script, every
                change to the size of the treatment searches (E13), and every change to the stopped-reply and
                fresh-draw code of `llm.py` (L3, L4) bar the counter. "A finding is never the positive control" is
                held by one stage test alone (`test_a_finding_is_data_and_never_the_positive_control`).
              - AGENTS.md's rules for tests. The reviewer found no test that reads `/vast` or `/ceph`, the network, a
                live backend, the clock or a random draw, and the suite passed in three orders. The harness here found
                two older tests of the account pool in `test_llm.py` that read the machine.
                `test_pooled_member_seats_come_between_own_seat_and_keys` builds the command-line backend, which looks
                for the `claude` program on the PATH; with the program off the PATH it failed in every copy (job
                11622897, the first run of the harness). `test_pool_order_off_and_shared_resting` passes only where
                the home folder holds a saved Claude token or the environment carries one
                (`ClaudeAccounts._discover`). Both tests are on `ship` and `main` and outside this diff. Borderline,
                by the reviewer's account: `test_llm_stopped.py` copies two stop notices word for word from study runs
                (labels and invented ids), `test_presentation.py:172` has a real surname in a synthetic sentence, and
                `test_ruled_out_readout.py` imports a helper from `test_runner.py`.
            - Not covered.
              - The 80 commits of `main..ship`. This review's range starts at `ship` (9527f0f), as the first
                whole-branch review's did, and `roles` is 141 commits ahead of `main`.
              - By the reviewers' own accounts: the sub-clauses of E11 line by line (`check_pair`, `_against`,
                `bench_ties`), E12's `_scope` and Q9's de-duplication; `report.py` beyond `decision_section`;
                `explain.py`, `knowledge.py`, `tools.py` and the rest of `stage_versions.py`; how `present` and the
                pages read `decision`; decision records written by older code; how draws are keyed and how the cache
                behaves under parallel threads and in resumed runs; the answer's revision end to end. The mutation
                reviewer changed prompts at six clauses only, read about half of `test_decide.py` and the second half
                of `test_decide_stage.py` by sample, and changed no fixture.
            - What it means for a merge. As far as the record shows, nothing the reviewers found changed the order of
              the mechanisms in any of the nine runs: the five findings that occurred were one hidden row that was
              silent, one id, summaries cut in a prompt, the aim of one challenger whose test did not count, and one
              line of the report. Three things weigh more than those. The published page shows nothing of the decision
              (A8). The checks behind "a negative needs its positive control", "shared with the comparator is not
              against" and the timeline reader's "timing" are right in the code and held by no test, so a later edit
              could undo them unseen. And four faults known beforehand were found by no reviewer, so a point on which
              this review is silent is weakly covered. Which findings are fixed, tests for the 20 holes, the page work
              and the stage numbers are the user's decisions; none is started.
          - **Tests for the 20 places the second whole-branch review found unguarded (5 Dec): 15 tests added and one
            made stricter; each of the 20 changes now fails a test; no code or rule changed.** Approved by the user
            ("yes, go ahead and write the tests"), for tests only. Commit b7dba6e: five test files, 289 lines added
            and 8 removed. `src` and `docs/SPEC.md` are as they were at dd48562, and no stage number moved, because
            nothing a stage produces changed. The three checks behind the core rules were written first. The whole
            suite gives 713 passed and 1 skipped (698 and 1 before); the linter lists the same 65 errors and none in
            the five files. Working files: `runs/_probes/roles_review_20261204/` (`rerun_with_tests.py`,
            `rerun_with_tests_b.py`, `mut_tests_20261205/`, `mut_tests_20261205b/`, `tests_dev/`,
            `cold_tests_review/`).
            - What holds what. The numbers are the changes of `rerun_survivors.py`.
              - The three core checks, in `tests/test_decide.py`: a reading marked as not counting carries no basis
                (01); a reading "against" on "specific" is no evidence against the bench-backed mechanism (02);
                "timing" is carried only by a reading of the timeline reader (03).
              - What is sent to the PI and to the answer (04, 05, 06, 13a, 13b), in one test of the stage
                (`tests/test_decide_stage.py`) that reads each prompt as the backend receives it: every pair prompt
                carries "You must choose one." and the sentence that being raised in the comparator too does not make
                a mechanism less involved; the answer's first prompt carries "do not reorder it" and "must not present
                the one listed first as the winner"; the prompt of its revision carries "do not reorder the decided
                mechanisms".
              - Also in `tests/test_decide.py`: the PI's material marks a reading "against" on "specific" as shared
                with the comparator (08); a reading whose word takes no side is kept as silent and does not count
                (10); a role's results have room for 120,000 characters (12); an asking that decided nothing is
                counted where first place is not separated (14); an advocate that left only results of this run was
                heard (15); the report marks a pair decided on argument alone (07) and lists no artefact among the
                mechanisms that are still candidates (09). The report writes the mark "argument alone" in a second
                place, inside a line the bench rule writes (`report.py:940`); that one is outside the test of 07 and
                is held by a test that was there
                (`test_a_pair_the_bench_rule_decided_is_listed_so_with_the_pis_own_choice_and_reason`): with the mark
                removed in a private copy, that test alone fails.
              - In the other files: with one advocate heard the run reports no comparison (16,
                `tests/test_decide_stage.py`); the decision's room is 25,000 characters (18, the test that was there,
                made stricter: 24,999 and 25,000 go whole, 25,001 and 25,099 are cut); an answer keeps its first two
                runners-up (17, `tests/test_ruled_out.py`); a write-up whose rows are no list is asked for again and
                then not used (11, `tests/test_llm_draw.py`); each stage's number is where it was last set (19,
                `tests/test_backupdate.py`, the whole table of 21).
            - How red was shown. Each of the 20 changes was made again on the cluster, one per copy of the tree with
              the new tests in it, and the whole suite run in each: job 11661403 on the tests as first written, job
              11663310 on the tests as committed, after the review below. In both, the unchanged copy gives 712
              passed, 1 skipped and 1 failed, and the one is `test_pool_order_off_and_shared_resting`, which needs the
              real home (the harness runs with an empty one; it passes in the worktree). The control, a change a test
              was known to hold, fails 35 tests in both jobs. Each of the 20 changes fails 2 tests in both jobs: the
              one that needs the home and the test written for it, and no other. The logs were read: each fails on the
              assertion its rule is about.
            - Cold review of the tests. One fresh subagent was given `docs/SPEC.md`, `AGENTS.md`, the repo, the diff
              of the tests and the list of the 20 changes, and no suspicion to confirm; it worked in private copies.
              It found all 20 caught, by running them. Its findings were checked against SPEC and the code.
              - Fixed. (16) was caught by the wording of one objection alone: the test now also holds that no
                objection speaks of pairs nobody won and that the record holds no count of wins (A7: a comparison that
                never ran is not reported as one). (10) asked for more than A4 says: it now holds only words that take
                no side. (04, 05, 06, 13a, 13b) were checked on the constants of `agents.py`, which says nothing of
                what is sent: that test was replaced by the stage test above. (12) had pinned the code's count to the
                character: its case over the room is now 120,001, and exactly 120,000 is left open. (09) had pinned a
                heading that leaves a word out (below): it now matches the heading's start and the claim. Three
                assertions tied to a whole sentence (07, 08, 14) now hold the clause that carries the rule. Three
                docstrings that said more than their test asserts (01, 07, 18) were cut to what is asserted.
              - Kept, with the reason. (17): the cap of two is the prompt form's figure and R1 gives none; the change
                the test holds is that cap, and its docstring now says whose figure it is. (11): SPEC has no sentence
                on a reader's rows that are no list; the test rests on A4 (a write-up that could not be read is
                counted as one) and the JSON helper's one retry, and says so. (19): the test is a copy of the table,
                so it asks for a second edit at every bump and cannot tell a bump that was forgotten; a looser test
                would not hold the change it was written for. `tests/test_llm_draw.py` uses that file's scripted
                backend, not `replay` (AGENTS.md): it is the backend the file's other tests use, it counts what is
                sent, and it reaches no network.
            - Turned up in the code and the rules while writing, and not changed: each is the user's decision.
              - The report's heading for explanations that are not biology says "(site, batch, capture)"
                (`report.py:978`); SPEC A2 and the seating prompt (`agents.py:1703`) say site, batch, depth, capture.
              - The two rooms count by one character apart. A role's results of exactly 120,000 characters are cut,
                because `role_results` counts a line break after the last line; a decision of exactly 25,000 goes
                whole (`fit_lines`). The figure 120,000 is in no rule.
              - A4 names three readings and does not say what a row becomes whose word is none of them and leans one
                way ("supports"). The code makes it silent; the test (10) holds silence only for words that take no
                side.
              - The cap of two runners-up is in the answer's form (`agents.py:1577`, "the next one or two") and in
                `investigate.py:3020`; R1 keeps the runners-up and gives no number.
              - The test of the stage numbers is edited at every bump, the twelve owed at the merge included.
            - What these tests do not hold. That a model heeds a sentence it is sent: the stage test holds that the
              sentence is sent. What a reading's word becomes when it is off the form and leans one way (above). And
              the limits of the review that found the 20 stand: its reviewer changed prompts at six clauses only and
              read part of the two decision test files by sample, so 20 is what it found, and other unguarded places
              may exist.
          - **The review's findings that the rules already covered are fixed (7 Dec): 10 of its 14 findings and the
            five points the tests turned up; `ruled_out` is 30; five rule questions wait for the user's wording;
            nothing is merged.** Approved by the user ("Yes, fix them"), on my condition that a fix which needs a rule
            SPEC lacks comes to the user as wording before any code. Commit aab7b18: 15 files, 834 lines added and 104
            removed. Each fix has a sentence under the rule it belongs to in SPEC (R1, A2, A3, A4, A5, A6, A7 twice,
            A8, E12, Q9 twice, L3, B8), with the count from the nine runs of the sixth re-take and what the code did
            until 7 Dec. The whole suite gives 733 passed and 1 skipped (713 and 1 before); the linter lists the same
            65 errors, and the six in the changed files are the six that were there. Working files:
            `runs/_probes/roles_review_20261204/fix_dev/` (`commit_msg.txt`, `rule_wordings.txt`, `final_check.txt`,
            `mut_final/`, `reviewer_a/`, `reviewer_b/`).
            - Fixed, of the findings listed above ("Cold review of the whole branch, the second").
              - Cuts that are not said. The seating prompt's summaries (800 characters) and reasons (400) and a
                write-up's thread answer (8,000) now end at a sentence, and the prompt says how many sentences are not
                shown (`investigate.fit_said`). The first sentence is always shown (Q7), so a text can pass its figure
                by that sentence, and a text over its figure is shown as one paragraph.
              - A fourth cut of the same kind, found by the cold review of the fixes. A seated mechanism's summary,
                which every role of the decision is shown within 1,500 characters, lost its last sentences with
                nothing said. The first-ranked circuit's summary was cut in 6 of the 9 runs: in p064 from 1,882
                characters to 1,401 (20 sentences to 15), in p043 from 2,333 to 1,218 (8 to 4), in p061 not at all. It
                now says how many sentences are not shown (`decide._summary`). Whether 1,500 is the right room is not
                decided.
              - A row of a reader's form hidden. The first row for a mechanism and an aspect is kept, the row keeps
                what each later one gave (`unread`), and an objection says so.
              - "The verdict here says only what this tissue could show." The sentence beside an entry's place now
                says what the verdict rests on: this tissue, or the bench results or a paper where the entry keeps a
                quoted passage.
              - A basis the PI writes as one string, as the whole list in a string, or as a record. It is read as its
                names, or dropped with a reason (`dropped`). The reason is in the saved record alone: no sentence of
                the report gives it (open, with the page work).
              - The challenger's positive control, and the numbers of its sentences, are checked against its material.
                Its result is still its own thread's (A5).
              - Ids in one string or in lower case are read where ids are all the string holds: "R2 = 0.4", "see R1"
                and a range cite nothing. A reading word off the form is kept as silent, and an objection names the
                word (`wrote`).
              - A stop notice that holds brackets ("at step [2]") is read as a stop: JSON counts as an answer only as
                an object or a list that holds one. The change is the LLM layer's (L3) and holds for every stage's
                one-off calls. It rides on the bumps owed at the merge, and no other stage number moved.
              - A revised answer takes the place of one first-pass answer and no more, and the objection says what was
                kept.
              - An entry the seating reply gives in two rows keeps its first, and an objection names the entry and
                what each later row gave. Before, the last row was the one read (0 of 57 seat rows). This is a choice,
                made by A4's rule for a reader's rows, and it can be turned round.
              - The sentences. "This run cannot say whether one is reported" is no hedge where the decision's lines
                say so, and only those words are. "No advocate gave a passage found in a paper as a clinical response"
                takes the place of "a found passage". A reader whose reading of the bench note has no found passage,
                in any write-up, is named where the line said "No reader read the bench result". The comparator
                reader's prompt says "across the groups this study has". The read-out script says how many results the
                decision's roles added, and "order with first place left open" where the decision leaves it open.
            - Fixed, of the five points the tests turned up. "depth" is in the report's heading. Results of exactly
              120,000 characters fit, and SPEC A3 names the figure. SPEC R1 says that the answer keeps one or two
              runners-up and that a third is not kept: a sentence for what the code did. An off-form reading word is
              named in an objection, and whether one that leans is read as its direction is a rule question (below).
              The stage table in `tests/test_backupdate.py` was edited at this bump, as it is at each.
            - Not fixed, because each needs a rule SPEC lacks. The wordings are drafted (`rule_wordings.txt`) and none
              is built.
              - Whom the challenger tests when the top two are level (A5, A7): 1 of 9 runs, p061 r1.
              - Curated lookups counted as data of this run (A3, E2): 0 of 246 ids.
              - A reading word off the form that leans one way, such as "supports" (A4): 0 of 661 rows. It is built as
                silent with the word named, and my advice is to leave it so.
              - A result cited from outside a role's material (A3): 1 of 323 ids in briefs, p043 r2.
              - First place when the second-listed of a level pair is named in every asking (A7): 0 of 9.
            - How red was shown. Each fix began with a test seen failing on the assertion its rule is about. Two
              failed first for another reason and were made to fail for the right one before the fix: the hedge check
              (a TypeError on the new argument) and a seat row with no id (a cached reply). Four assertions passed
              when written, because the behaviour was already in the change, and each was shown red by one change in a
              private copy of `src`. Fourteen such changes were run on the final code, and each fails a test
              (`final_check.txt`).
            - Cold review of the fixes. Two fresh subagents were given `docs/SPEC.md`, `AGENTS.md`, the diff and the
              repo, and no suspicion to confirm. One read the diff against SPEC. The other probed it and made 47
              changes in a private copy, of which the tests caught 39. Each finding was checked against the code
              before acting, and the commit message lists what was fixed and what was kept with the reason.
              - Fixed after them, beyond the fourth cut. The bench or paper sentence beside a place was printed for an
                entry read down to "not shown". The E12 line read the pooled readings only, so a reader's second
                write-up was missed. Any F or R number inside a string was read as an id ("F4/80+ macrophages" cited
                finding F0004). A reading written as a record left no word. The told words on what is reported were
                matched loosely, so a hedge on the mechanism in the same sentence passed. A list of bases written as a
                string decided nothing. Four gaps in the new tests were closed.
              - Kept, with the reason. A lower-case control id is refused: 0 of 53 control ids in the replies of the
                nine runs are lower case, and `inv.valid_control` is every stage's E2 check. A decision saved with no
                "quoted" key can still print "No reader read ...": `main` has no decision step, so only old probe
                folders lack the key. A stop notice followed by a bare list or a number is now a stop for every stage:
                L3's intent, and no parser in `agents.py` takes a top-level list that holds no record.
            - Older assertions changed, each because the output it pinned changed on purpose: `dropped` now lists
              "probability" as "not a basis"; the sentence "no advocate gave a found passage ..." in two tests; a
              quoted record gains "aspects"; the read-out's banner; the stage table.
            - Found and not changed. The comparator reader's "specific" question still asks about "the comparator
              disease", so p061, which has none, keeps every "specific" reading silent, and a change needs a rule. A
              third runner-up is dropped without a word. A stop notice in a wording never seen can still be missed
              (L3; the caller's JSON check catches it).
            - Not started, and the user's: the five rules, the page work for A8, the stage numbers owed at the merge,
              the points known before the review (decision 7), the four faults that no reviewer found, a re-run of the
              nine-run take, and the merge. `ruled_out` 30 has no nine-run result: its prompts changed, so no earlier
              take carries over, and none had passed for 29.
  - Limits: both studies are development cases (SPEC B5: not evidence); the replays reuse cached calls and the old
    runs' threads; one run each; the page does not show the decision; the fixes 73b3d59 and 65afbc1 have had no cold
    review of their own.
- **Why the same errors kept coming back** (found 16 Nov):
  1. Every study ran on the checkout `mechanist/`, which is `fix-group-order` at d4f7ffb (30 Oct). Its prompts say
     "a claim the data argue against, however weakly, sits below 0.3" and "the reasons it fails are the result". The
     evidence policy never ran on a study.
  2. `claude-bench/bench/run_mechanist_study_frozen.sh` hardcodes that checkout, so a merge to `main` alone changes
     nothing: the checkout (or the script) has to move to the merged code. The script also publishes on its own.
  3. A rerun pools circuit attempts from earlier runs of the same study (`pool_runs`), so attempts made by old code
     vote in a rerun. A rerun after the merge needs a `pool_root` of its own.
  4. E5 protects a claim only through `lab_results`. The portal's request form (`Projects/scripts/
     mechanist_requests.py`) fills `guidance` and nothing else, so p064's bench result reached the model as part of
     the question and no check knew it.
  5. E3 was enforced loosely: any bench note, or any literature result in the thread, licensed a rejection. That is
     how p043's "literature shows no efficacy" for rituximab passed. The quote rule closes it.
- **Evidence that `ship` fixes the p064 error** (frozen copy of 1e6eab5, the commit before the quote rule):
  - Read-out replayed on p064's own run (`runs/_probes/p064_readout_ship_{nolab,lab}/`): 0 ruled out, 0 weakened, 21
    not shown, 3 reinstated. The grant circuit (N19) is "not shown", standing "candidate". Published p064 says "the
    chain breaks at both ends" and "no transcript support as driver". With `lab_results` set, the entry starts from
    the bench result ("the step is taken as true and only its presence in this tissue is in question") and names the
    LIGHT sources that were never read (myeloid, neutrophil, B cell).
  - The replay inherits the old run's threads, which tested LIGHT in fibroblasts and not in immune cells. Only the
    full rerun tests the whole pipeline: `runs/p064_PG_multi_S20261116/` (job 10667156, started 16 Nov 10:14, not
    published, own pool, `lab_results` set).
  - The full rerun's read-out (written 16 Nov 17:27; the job ended 20:07, COMPLETED, after re-running its 511
    analyses, all 511 the same, and building a local page in the run's `site/`; `runs/published/p064` is untouched): 11
    entries, 11 not shown, 0 ruled out, 0 weakened, 0 reinstated (published: 24 entries, 4 ruled out, the grant
    circuit among them). The new circuits carry LIGHT inside circuit 1, as "the bench co-factor" of T-cell TNF, "not
    shown in this tissue", so there is no entry for the grant circuit as a whole; its antibody arm is entry N02, not
    shown, candidate ("No bench result or retrieved paper argues against it in human PG"). LIGHT was read in immune
    cells this time: T cells hold most TNFSF14+ cells (7.8 to 11% of PG T cells), not raised against Healthy or
    Sweet. Answer 2, published: "Only the middle link holds ... The chain breaks at both ends." Rerun: "Three links
    hold as associations ... The IgM step does not transfer, because IGHM is a minority isotype ... LIGHT as the
    inducer in tissue and complement/C5a remain untested", with two runners-up (an IgG complement route; B-cell
    lymphotoxin sustaining CXCL13). The report: "The bench steps stand as LAB RESULTS and are 'not shown in this
    tissue', not refuted."
  - Left wrong in the rerun (1e6eab5 is before the quote rule and the later fixes): the section is still headed
    "Ruled out, and why" with nothing ruled out; "The IgM step does not transfer" is firmer than the report's own
    "not shown here"; 12 robustness checks were refused by the tool ("too few samples ... PG 3"), so no
    leave-one-donor-out check ran; 26 objections by code stand (those 12; 6 on numbers not in the cited data; 6 on
    dropped sentences; 1 PMID not retrieved; 1 result id that does not exist); the order in which cells arrive is not
    addressed. One run of a development study (SPEC B5: not evidence).
- Second cold review (16 Nov, of be61193, by a fresh subagent with the spec, the diff and the repo): two blockers,
  both fixed and tested with fixtures in the real search-result shape (`tests/test_basis_quote.py`):
  the quote was matched against the whole search summary, so the model's own query in the header, or a search that
  found nothing, could license a rejection; and a run mixing stages with and without a tree was called "made before
  S7" and built anyway (`build.problem` now refuses it). Also fixed: the ledger accepted "contradicted" with no
  results passed, set-asides on bench or literature needed no passage, stage numbers were not bumped (S5).
- Open after the second review (each can still let a weak rejection through, or loses information):
  - conference members do not see abstract sentences, so a member cannot quote a paper: a lowered claim there can
    stand only on the bench note;
  - the read-out's items carry the quote, but later stages' prompts do not show it;
  - EVIDENCE_POLICY is pasted into prompts whose reply has no `quote` field (the wording says "where your reply has
    a quote field");
  - the pool wording ("attempts from earlier runs") does not say which code made them;
  - the quote rule has not been replayed on a real run. p043 (rituximab "no efficacy") is the case to replay.
- Open from the first cold review of `main..ship` (none changes a verdict):
  - `llm.py:211-217`: `except RuntimeError` on a resumed CLI call swallows a `RefusalError` (one wasted call);
  - `llm.py:300-314`: the fallback model is not tried after a refusal on the third attempt;
  - `runner.py:2315-2316`: a refused answer test is stored as an ok result;
  - `runner.py:2209`: the read-out stage does not depend on novelty;
  - `conference.py:748`: `run_thread` without `refusal_ends_thread`;
  - `build.py:29`: an identity file without `tree_sha256` gives tree "".
- Round g (the first benchmark round with the thread fix) finished 3 of 6 runs and was never scored. Score it or
  rerun it on `ship`.
- A worktree has no `kb/*.csv` (untracked): copy them from `mechanist/kb/` into a frozen copy before a run, or the
  tree identity records `kb: 0`.
- Branch `no-weak-demotions` (71fed9a) is 19 commits ahead of `main` (0ca6cab), and its tests pass. It holds:
  - the evidence policy (SPEC E1-E5);
  - the login fix for revoked seats;
  - the conference prototype and its viewer;
  - fix-group-order (SITE_VERSION 6);
  - the single-patient findings minimum (a305558).
- Merging it to main back-updates the published studies, so the merge needs the user's go-ahead (SPEC S5).
- `main` has not been pushed since 26 Oct.
- `scientist-personas` (5a590e0) is not merged. It was left out on purpose, and parts of it ("commit to one") conflict
  with SPEC R1/E3. If it is wanted, reapply it by hand against SPEC; do not merge it.
- `ruled-out` (504c26d) is a stale merge whose content is already in HEAD. The branch can be deleted.
- The main checkout `mechanist/` is on `fix-group-order`, not `main`.
- Branch `thread-refusal` (from `main`) holds SPEC L1 (e3fb07a, cherry-picked) and L2, so a run on main survives a
  safety-filter refusal in a thread. p064 (11 Nov) stopped twice on one, on code without L1. Merging it needs the
  user's go-ahead (S5). The rule text is on branch `spec-refusal` (on `no-weak-demotions`), with the L1 fix that
  `thread-refusal` also carries. Merging the two (tried 11 Nov): `run_thread` in agents.py conflicts in two hunks
  (its signature, the step call); keep `thread-refusal`'s side in both. The CLI's in-loop refusal raise (6d1ec22)
  must then raise `RefusalError`; `test_thread_refusal.py` fails until it does. With both, the merged suite passes
  except `test_leap_probe` (an extra "backward" framing), which fails on `no-weak-demotions` alone. Neither L1 nor L2
  bumps a stage. L1 runs a reply in markup as its call where the old code asked again, and L2 acts only on a refusal,
  which no published run met (it would have stopped), so no published output is wrong for want of them. Confirm, or
  bump the thread stages (a rerun of every published study).
- Decide whether to keep `refusal_model` (6d1ec22, default opus): it resends a refused CLI call to Opus, and Opus
  refused the same requests in round f and on p064. `thread-refusal` leaves it out of main.
- One `~/.config/claude/oauth_token_*` seat is revoked. Log it in again or remove it.
- The portal conference page is live on sati from the `portal-conference` worktree (Projects repo). Check that it is
  committed.

## Benchmark (SPEC B)

| Case | Tier | Latest | Result |
|---|---|---|---|
| p033_cxcl13_tnf_light | dont_kill | round b | PASS, rank 1 |
| p033_cxcl13_no_note | dont_kill | round b | PASS, rank 1 |
| p061_dress_jak_stat | discover | round d, job 10018699 (a305558) | crashed in chase (a model safeguard false positive); a mixed build in any case |
| p033_cxcl13_discover | discover | round d, job 10018700 (a305558) | rank 2 on the old scorer; FAIL under S7: built on outputs of 10 earlier runs |
| both discover cases | discover | round e, 3 replicates each, c4ddfce, tree 9f65f2113cdb, from load | no measurement: none of the 6 reached the circuit. 4 stopped on the CLI session limit (p061 x3 at chase/circuits, p033 r1 resumed as 10037040 at candidates), p033 r3 on a Sonnet safeguard refusal at chase, p033 r2 on a bug (a gene written as a string crashed lit_check at circuits; fixed). Six parallel CLI runs exhaust one subscription session |
| both discover cases | discover | round f, 3 replicates each, a10097d, tree 25f261a9889f, from load; two at a time (one per case), first wave from 00:10 4 Nov | **3 of 6 pass, and all 3 that finished passed**: p033 rank 1 (f1, f3), p061 rank 2 (f1). The other 3 died on safeguard refusals ([reasoning_extraction]) that the Opus fallback also refused: p033 f2 at check (refused again on resume, so it repeats), p061 f2 at drylab, p061 f3 at chase. Cause confirmed offline (runs/_diag/refusal): about 5-8% of analyst turns are the model's own <invoke> markup, which run_thread could not parse; one such reply ran away (unclosed, thousands of blank lines, stray </invoke>) and was sent back whole. That request is refused on every try; with the reply tidied it is answered. Fixed: invoke markup is read as a tool call, and an unusable reply goes back as a short tidied note |
| both discover cases | discover | round g, 3 replicates each, e3fb07a, tree 0b7008434889, from load; two at a time, first wave from 00:10 5 Nov. First round with the thread fix | jobs 10079538-43, queued |

The round c discover failures ran on code from before the evidence policy, so they do not measure the current logic.
p061 may be an unfair case (SPEC B7), and its runs were built on an empty findings scan. Whether to rerun p061 from
the findings stage is still undecided.

**Framing probe on round g's evidence (5 Nov, `leap_probe.py`, runs/_probes/leap_p033_g1_backward).** Same packet
as run g1 saw (phenotype, dossier, difference account; no bench note, no tools), 5 samples each. Asked plainly why PG
fibroblasts make CXCL13, the model answers LTβR every time but with B-cell LTα1β2 as the starter (0/5 a myeloid
starter): it reasons backward to the right receptor and never asks what came first. With the starter question
("what produced the first of the signal before the recruited cells were there") 5/5 lead with a myeloid starter,
3/5 name neutrophil LIGHT; the backward-order framing gives 4/5 and 3/5. No sample in any framing leads with IL-1α
inducing CXCL13: run g1's IL-1α root came from the circuits stage (forward from the most PG-specific ligand, one
IL-1 edge carrying CXCL5, CXCL13 and RELB, chosen 5/5 by vote, literature not found), not from the model. The staged
pipeline asks the starter question nowhere; the conference does. Both framings were written on development cases.

**Memory probe (5 Nov, `scripts/memory_probe.py`, runs/_probes/memory_*).** With no data and no tools, the model
reaches p061's JAK-STAT mechanism from the phenotype text alone in 15 of 15 samples: 5/5 in the top three as the
runs see it (the phenotype cites "Kim et al. 2020"), 5/5 first with the citation scrubbed, 5/5 first when asked
what the paper found. So a p061 discover pass does not show discovery; the model already knows the answer. p033
(unpublished) does not: 0/5 from its phenotype, every sample proposing IL-1/IL-17/CXCL8 neutrophil loops. Its
rank-1 passes needed the data. Rule to adopt: a new benchmark case counts as discovery only if it fails this probe
first (the AI Scientist paper's before/after-cutoff contamination check, applied per case).

- SPEC S7 is built on `no-weak-demotions`. Before merging to main: every published study records no code tree, so the
  post-merge back-update, a portal refine and a conference on any of them will be refused. Decide how published studies
  are rebuilt from load on one tree (cost: a full run per study) before the merge.

## Decisions waiting on the user

0. (16 Nov) Merge `ship` to `main` and move the study checkout and runner to it. This back-updates every published
   study (S5) and, under S7, means a rerun from load for each. Then: publish the p064 rerun as a new version or not;
   add a bench-results field to the portal request form (it fills `lab_results`; needs a Box deploy); rerun p033 and
   p043.
1. Merge `no-weak-demotions` to main, once the discover reruns are scored.
2. Rerun p061 from the findings stage: superseded by SPEC S7, whose clean reruns run every case from load.
3. Run the GPU recluster of the p033 T-cell and myeloid compartments. Revision 2 collapsed T cells to 4 clusters,
   and five compartment reviews are owed after it.
4. Publish p043 v4 (`runs/p043_drylab_v3.v4/`, macrophage W8/W9), or keep it as a candidate. Its circuits have not
   been redrawn, and circuit 1 still merges CHIT1 and SPP1.
5. Seven back-updated studies each have a circuit review candidate waiting (`backupdate.py approve/reject`), and
   their owners have not been emailed. The p045 email stays held.
6. `check_coherence`'s cap of 9 players: keep it or recalibrate. Five published circuits now exceed it.
7. (23 Nov) Branch `roles`, after its two cold reviews (the whole branch, then the first review's fixes; both recorded
   under "Making first place stable"): (a) the nine-run test was taken again on the fixed code on 24 Nov (approved by
   the user, "Yes, re-take") and fails its mark: the bench-backed mechanism is firmly first in 1 of 3 runs on p064 and
   2 of 3 on p043, and a JAK inhibitor is the first treatment in 1 of 3 on p061 (the result is under "Making first
   place stable", the second re-take); the 18 Nov pass stands for de9819f only. The user chose the rule on 24 Nov ("a
   rule then"). It is written in SPEC as E11 and Q9 and is built (the user approved the wording on 24 Nov, "Build as
   written": 2a5977f, its cold review, the fixes 2e0a210, a second cold review, the fixes d512bfb, a third cold
   review, the fixes fbdd15b, a fourth cold review, the fixes b82851a, a fifth cold review, the fixes 7ab1269;
   `ruled_out` 26; the frozen code of the test is 7ab1269). It differs from the wording first put to the user in three
   ways, which were put to the user with it: the mechanism the bench result supports is the one a reader's reading
   supports, not the one whose advocate quotes the note; a paper for the other mechanism does not make a choice
   against the bench-backed one stand (the narrower wording is kept in E11 as the alternative, with what each does to
   the saved replies); and a found "clinical" passage shields no mechanism in a pair, since "clinical" is only the
   role's label for a paper: reported responses are met in the answer's treatment part (Q9). No case with a bench note
   is unused, so the test could only check that the rule is applied and that nothing else broke. The nine-run test was
   taken a fourth time on that code on 24 Nov and passes its mark (the result is under "Making first place stable",
   the third re-take): the bench-backed mechanism is firmly first in 3 of 3 runs on p064 and on p043, and a JAK
   inhibitor is the first treatment in 3 of 3 on p061. The PI chose the bench-backed mechanism itself in all 36
   askings of the top pair, so the step in code that overrides a choice against it never acted in a live run; no
   challenger's test counted (none had a positive control). One p061 run decided no order: its read-out's reply
   numbered the entries 1 to 24, the code matches ids as written and dropped all 24 (the same matching on `ship` and
   `main`; not fixed). Open, for the user, and none started: the fix of that read-out fault (rule first in SPEC); the
   review of the whole branch, (b), and then the merge. Not started and not asked for: testing the cause (the same
   write-ups put to the PI under the 18 Nov wording and today's), and returning the PI's wording to that of de9819f;
   (b) the first review's fixes (484c85a) have now been reviewed, and the commit with the second review's fixes has
   not: a review of the whole branch (`git diff ship..roles`) is owed before any merge and would cover it; (c) at a
   merge, whether the stages other than `ruled_out` get a new number for L3 (a stopped reply is sent again in every
   stage; old and new wording read all 64,801 saved replies the same); (d) the safety filter: on the fourth take it
   stopped the p043 B-cell advocate's write-up in none of three runs, and stopped 6 other replies in 3 of the 9 runs,
   each sent again; (e) whether the stricter positive control goes into `inv.valid_control` for the other stages (a
   change on `ship`; the read-out of the ruled-out stage has it since the second review); (f) whether the other parts
   of the answer's prompt get the rule the decision's text has (cut between lines, and said), in place of a cut at a
   character count; (g) (25 Nov) the user is not sure of the p043 bench result and said that every bench result
   carries some uncertainty: whether a bench note makes its mechanism lead without making first place firm (E5 and E11
   take the note as true today), with the answer saying what the bench result does not show; and whether p043 and p064
   are then scored on "not put behind on tissue correlations, the bench result's limits said" in place of "firmly
   first". The wording was drafted in SPEC as E12, Q10 and B9 (f34169b; the user: "Yes, draft it"), approved the same
   day ("Build as written") and built on 30 Nov: 35f59bd, `ruled_out` 27, read cold twice before the commit, each
   finding fixed or declined with its reason in that commit's message. It changes what is said about first place (the
   decision, the answer's material and the report no longer say "First place is firm"; a line written by code says
   what first place rests on and what each reader said the bench result leaves open) and what the answer says of a
   bench result, not the order. No run has been made on 27: the pass of 24 Nov stands for 7ab1269 (`ruled_out` 26)
   only, and whether live readers' write-ups say the three statements, and still read the bench note for its mechanism
   under the longer form, is not known: the tests replay written replies (E12, limit 1). The nine-run test on that
   code was approved on 30 Nov ("Yes, run it") and its mark is written to B9 under "The fourth re-take (30 Nov)"
   above, before any output exists (p064 and p043: the bench-backed mechanism not put behind another, in the decision
   and in the answer, and not ruled out; the answer says what the bench result leaves open; no answer calls first
   place or a mechanism firm; a reader's statement is kept; p061: a JAK inhibitor is the first treatment); its result
   is there: the take of 30 Nov does not pass, on p043. In r1 no reader's form carried the bench note as a reading for
   circuit 2 (the comparator filed it against a rival), so the bench rule was not armed, the top pair came out 3 and
   3, and the answer led with circuit 1 and called a node of circuit 2 contradicted on a correlation without a
   positive control; in r2 the answer's "against" lacks the sentence on what the bench result does not show. p064
   meets every part in 3 of 3, p061 has a JAK inhibitor first in 3 of 3, no answer of the nine runs calls first place
   or a mechanism firm, and "against" says what the bench result leaves open in 5 of 6 runs (0 of 6 on the old code).
   `ruled_out` 27 has no pass. For the cause in p043 r1 a rule was drafted (30 Nov, the user: "Yes, draft it";
   124c6cb), approved the same day ("Build as written": the "either" definition, not the seating alone) and built:
   a298866, `ruled_out` 28, SPEC E11, "The bench note is tied to its mechanism once, at seating". The seating call
   says which mechanism each result of the bench note supports, a circuit included, and a merged mechanism passes that
   to its circuit; that tie or, as before, a reader's reading arms the bench rule; the PI is told in a line that code
   writes ("Bench-backed:"); the decision's text and the report say which mechanism the bench result supports and on
   which sentence; E12's line prints a reader's statements on the tied sentence wherever the reader wrote them. It
   takes the place of E11's first part and adds no rule. Rule first and test first (16 new tests seen to fail before
   the code; nine older stage tests of A7 given a seating reply with no tie, their assertions unchanged), read cold
   twice before the commit, each finding fixed or declined with its reason in that commit's message (among the fixes:
   the tie keeps the note's own words, one result is tied to one mechanism, a reply without its seats is asked for
   again); 685 tests pass. Read-only guards on the saved decisions of p064 and p043
   (`runs/_probes/roles_rule_20261124/bench_tie_guard.py`, `bench_tie_guard2.py` and, on the built code,
   `bench_tie_guard3.py`): the seating reply, saved for 31 of the 38, names the right mechanism in 30 and never
   another; the readers in 37 of 38; one or the other in every one; the built code makes the tie in 30 of the 31 and
   refuses none, and applied to the PI's saved replies it changes first place in 4 of the 31: the three runs of 24 Nov
   saved before the bench rule, and p043 r1 of 30 Nov, where circuit 2 is then named in 6 of 6 (3 by the rule). No
   model was asked and no run was made on 28. All 31 saved replies are in the earlier form, so that the seating fills
   the new list and ties a result to one mechanism, a circuit included, and that the PI reads the line, is shown by
   tests on written replies alone. `ruled_out` 28 has no pass: its nine-run take of 30 Nov (mark and result under "The
   fifth re-take (30 Nov)" above; the mark written before any output) did not pass the mark as written, on (iv): in
   p061 r1 a JAK inhibitor is not the first treatment (2 of 3), in a part of the run this build does not change. Every
   item on p064 and p043 holds in 3 of 3, with the tie on the seat of the bench-backed mechanism and on no other in 6
   of 6 and no tie on p061; the case the tie was built for did not arise, and the bench rule acted in no asking (the
   PI chose the bench-backed mechanism itself in all 70). The cause on p061, read after the runs: the search for JAK
   inhibitors in DRESS showed 5 abstracts in r1 (the tool's default; the call gave no number) and 8 in r2 and r3, and
   the one report of patients responding is sixth; since Q9 the first treatment follows the passages found (a JAK
   inhibitor first in the 8 of 9 runs shown the report). For it a rule is built (the user, 30 Nov: "Yes, draft it",
   then "Build as written"; landed 1 Dec): SPEC E13, "A literature search shows what it found", commit 56e92b5,
   `ruled_out` 29. Two limits stood between what a search finds and what a role reads, and the cause in p061 r1 is the
   first: (1) the tool's description told the model that a search with no number returns 8 papers and code returned 5
   (since the first commit, on `main` and `ship` too); the three searches of p061 r1 that gave no number are the only
   3 of 644 in the 55 saved runs; (2) every result was cut at 3,500 characters before a thread or a write-up read it,
   and a search of 8 papers runs to more: 278 of 644 searches lost a paper or a sentence (412 of 4,295 papers not
   shown at all), and in p061 r2 the sentence on the response ended at character 3,372. Built: (a) with no number a
   search returns the 8 its description gives, and a test reads the stated defaults of every tool against its function
   (29 tools; the draft said 27, a miscount); a search that code writes, or that a model plans without being shown the
   description, keeps the 5 it had, written out (the circuits' sweep, the literature scout, a member of a debate); (b)
   the text of a search is read whole by the thread that ran it and by its role's write-up, and other results are cut
   as before. One limit was added after the first cold reading, which found that the tool bounds how many papers a
   search returns and not how long a sentence is: past 12,000 characters a search is cut between two papers and the
   papers not shown are named (no saved search reaches it; the longest is 6,918); where a run lets its threads read
   more than that of every result, a search is read as far. Tests first, twelve seen red; seven more hold what stays
   as it was (the 4 papers and 1,500 characters of the review's search, the 5 of the novelty sweep, a fixed list of
   tools refusing another name, the order of the cut), each seen to fail when that is broken; suite 698 passed, 1
   skipped; the linter's list unchanged. On the 55 saved runs, read-only (`search_guard_after.out`): no search loses a
   paper or a sentence (0 of 4,295 papers), the 3,294 other results are shown word for word as before, and the JAK
   search of p061 r1, asked again with no number, returns 8 papers in 4,946 characters with the report sixth and read
   whole; cut at 3,500 the same 8 lose it, so that run needed both parts. None of it shows that the answer then puts a
   JAK inhibitor first, and no model was asked in building it. The nine-run take for that was approved on 1 Dec
   ("Yes") and its mark was written first (68a1241, under "The sixth re-take (1 Dec)" above): the mark of the fifth
   re-take word for word, and (xi), a search with no number returns 8 papers and every search a thread ran is sent to
   it whole, read off the saved prompt lengths. It did not pass (1 Dec; the result is there). A JAK inhibitor is the
   first treatment in 3 of 3 p061 runs and every search was read whole, but (i) does not hold on p061: r2 puts circuit
   2 firmly first, r3 circuit 1, r1 neither. Three more items are missed in one p064 run each: (ii)(b) in r2 and
   (viii) in r3 on a reading of one sentence, (xi)(a) in r1 by the letter (a search refused by the literature
   service). `ruled_out` 29 has no passing take. Two cold readings before the commit; what each found and what was
   done about each point is in the commit message. Left for the user by this build, and none started: (i) `ruled_out`
   alone has a new number, which is short of S5: the threads of twelve other stages run through the same code
   (dossier, check, investigate, chase, linkage, revise, circuits, refine, drylab, experiment, therapy, novelty), and
   their numbers are owed at the merge, where whether those stages are run again for published studies is the user's
   decision; the check threads of a conference read a search the same way, and a conference has no number; (ii) every
   other reader is shown a search as before (the stress tests' read-out at 2,000 characters; the digests at 1,200 to
   6,000), and some cut with no line to say so: the revision of the answer reads each check the answer named at 2,500
   characters, the judge of either debate reads its cards at 2,500, and three prompts end their whole block of results
   at a fixed length (the read-out of the stress tests at 90,000 characters, the revision of the answer and the
   evidence of a mechanism card at 60,000); (iii) the number stays the model's to choose (it asked for 8 in 499 of its
   552 searches), and a floor is the user's to add; (iv) four things in the built rule are not in the wording the user
   approved, came up in building it and in the two readings, and are the user's to strike: the limit for one search,
   the 5 kept for the scout and for a debate, the clause on the tool's other name, and the list of other readers. Not
   checked: whether a local model's context window holds several whole searches, and whether the changed prompt of the
   scout's reader misses the reply cache on a rerun. Not changed: which papers come first (in the 17 saved p061 runs
   that found the report it stands second to eighth of 8, by the wording) and which two sentences of a paper are
   shown. Read-only figures in `runs/_probes/roles_rule_20261124/` (`search_guard.out` before,
   `search_guard_after.out` on the built code). One choice that the reviews raised is the user's, and is built as
   "either" says: a reader's reading that counts FOR another mechanism on the note makes both bench-backed, and the
   rule then says nothing for that pair (SPEC E11, the tie's second part, (c)); the other way, in which the tie wins,
   would make a wrong tie decisive; no saved decision has the case. Open, for the user, and none started: E12's two
   points left as they are (a result only "seen together" has the standing of one that tested the step; a response
   reported in patients for another mechanism does not come ahead of a bench result from another species or tissue);
   the number checks that every stage shares still test substrings and read no number written against its unit (E12,
   limit 3). A second cold review of the whole branch ran on 4 Dec and is recorded under the result of the sixth
   re-take ("Cold review of the whole branch, the second"); nothing was fixed. The tests for the 20 places it found
   where the code can change and no test fails were written on 5 Dec and are recorded after it ("Tests for the 20
   places"): each of the 20 changes now fails a test, and no code or rule changed. The findings that the rules already
   covered, and the five points the tests turned up, were fixed on 7 Dec (aab7b18, `ruled_out` 30) and are recorded
   after that ("The review's findings that the rules already covered are fixed"). Open, for the user, and none
   started: the five rules whose wordings are drafted there, and the page work for A8.

## Data hygiene

- p033 revision 2 work is uncommitted in `Projects`:
  - the gene-space merge mode in cl_analysis;
  - `scripts/widen_gene_space.py`;
  - the `run_study.py` empty-group skip.
- Mechanist jobs 9866735, 9866737 and 9870704 ran on a half-rebuilt p033. Do not use them.
- `Projects/p043/Results/adhoc_bueno_beti_macrophage/myeloid_cells.h5ad` was written into Results, against the
  read-only rule. Move it under `runs/annotations/` or delete it.
- The Mechanist adapter ignores the filled-zero record, and RD21L Ensembl-ID matching is still to do.

## Not built (from SPEC)

- Blinded scientist read of the top three (B6).
- Held-out benchmark cases outside p033/p043/p061 (B5). The target is 8-10 public skin studies, each failing the
  memory probe before it is admitted.
- Per-link literature search (E7).
- Develop-before-judge in the pipeline (C3).
- The recruiter chain for "why are these cells here" (C1), proposed in the p043 session.
