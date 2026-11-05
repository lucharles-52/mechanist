# Redesign: Mechanist's logic, phase by phase (started 2026-11-05)

Branch `redesign` (worktree `mechanist-redesign`), cut from `no-weak-demotions` at adb332c (main plus the S7 clean
builds, the thread fixes, the probes and this plan; `fix-group-order` is already inside) with `study-figures` merged
in. All redesign work happens here; nothing is merged in from other branches piecemeal. `scientist-personas` (26 Oct,
never merged) is left out: it predates main and its rules are carried by the pi-ready skill and the phases below.

Worked through with the user one phase at a time. Each phase records what it does today, what goes wrong (with run
g1, `bench_p033_cxcl13_discover_20261104g1`, as the example) and what was decided. Builds on REBUILD.md; where they
disagree, this file is newer.

Why: on round g's own evidence the model reasons backward to the right receptor every time, and reaches the lab's
answer once asked what started the process (STATUS, framing probe, 5 Nov). The pipeline reasons forward from lists
(ligands, receptors, the field's account) and selects by vote, so that reasoning is not kept.

## Phase 1: what the run sets out to explain (decided)

Today: nothing decides it. The run starts from the field's account (dossier) and the panel's proposals; the data's
differences (23,081 rows in g1) are first shown whole to the circuit builder, stage 16 of 23. g1's most striking
stromal finding (fibroblast CXCL13, 29-43% of cells in PG against 0-3% in Sweet) had its cause first asked at chase.

Decided:
1. Code ranks the differences that set the disease apart from the comparator AND from normal tissue.
2. Each is compared with the field's account in both directions, on two questions (is the difference known; is its
   cause known):
   - seen, known, cause known: affirmation. Not explained again; kept as a positive control for the evidence policy.
   - seen, known, cause unknown: a puzzle.
   - seen, not in the field's account: a surprise, a puzzle ranked highest. Labelled "not found", not "new"; the
     novelty stage judges newness.
   - known, not seen: a missing expectation; a puzzle or a stated limit of the data (cells, compartment, treatment).
   A difference from normal only is usually shared by every lesion and is not a surprise.
3. The model picks the 3-5 puzzles most worth explaining and writes each as a "why" question. The submitter's
   question, when there is one, is answered first and the puzzles serve it.
4. Everything after this phase exists to answer those questions, backward.

### Phase 1 build (`src/mechanist/puzzles.py`, `mechanist puzzles --source <run>`)

Inputs, all existing records: `Toolbox.striking` (genes beyond every sample of every other group, sample-wide and
ambient genes left out), separated composition findings, the dossier items numbered by `agents.run_items` (D01...),
the data check's `expected_absent` (M01...), the phenotype and the submitter's question. One model call; code decides
everything it can:
- PZ1. Each difference (X01...) is shown with all three groups, per sample, from the findings rows.
- PZ2. The class comes from the model's citations, checked by code: a difference is known only if it cites a D item
  that exists, and its cause is known only if it cites one for the cause. Both: affirmation. Known only: open. None:
  surprise ("not found in the field's account"). An invented id counts as no citation.
- PZ2a. Known is checked against the literature, not only the dossier (decided with the user, 5 Nov; on p033 a
  32-item dossier affirmed none of 88 differences). The framing call nominates up to 8 candidate puzzles and the
  words the literature uses for the disease (used when the config sets no `disease_terms`). For each candidate code
  searches Europe PMC for the observation's gene with the disease (the run's literature tool: the blinded source
  paper excluded, study identifiers refused). A second call reads each candidate's retrieved papers and cites a PMID
  for "known" and for "cause known"; a PMID that was not retrieved for that candidate counts as no citation. A
  candidate that turns out an affirmation is dropped and the next one takes its place.
- PZ3. 3-5 puzzles. Each is one observation (decided with the user, 5 Nov): one X or M id that exists and is not an
  affirmation or a limit, asked as a "why" question that names the observation's gene or feature and puts no
  mechanism in the question. Up to three other differences in the same cells may stand beside it as context; ids in
  other cells, invented ids and a question that does not name its observation are dropped. (First version bundled
  12-22 differences per puzzle and framed fibroblast CXCL13 as "why do PG lesions build a B-cell follicle program",
  which already leans to B cells.)
- PZ6. A program becomes the puzzle when code finds a strong one (decided with the user, 5 Nov), selectively: a
  member is a gene beyond every comparator and normal sample in the same cell type, switched on in the same cells as
  the anchor (in every disease sample: at least 2x as common in anchor-positive as in anchor-negative cells, in at
  least 20% of the anchor's cells, and double-positive in at least 5% of all cells); at least 3 members make a
  program, at most 6 are kept; fewer stay beside the puzzle as partners. (First version used observed/expected
  double positives, which is capped at 1/(share of anchor cells): CXCL13 in 42.5% of PG4L fibroblasts could never
  reach 2x, and no program was found anywhere on p033.) The question is then written by
  code in fixed words naming only the genes ("Why do the disease's fibroblasts switch on CXCL13 together with A, B
  and C in the same cells, when the comparator's and normal fibroblasts do not?"), so no label for the program enters
  it. Below that bar the puzzle stays one observation.
- PZ4. The submitter's question, when given, is P1, verbatim; the puzzles follow.
- PZ5. Each M item is marked a puzzle or a limit of the data, with the reason.
Output `puzzles.json` in the run folder: differences with classes, missing expectations, puzzles.
Acceptance on p033 (g1's records): fibroblast CXCL13 is a puzzle, shown with PG, Sweet and Control.

First runs on p033 (5 Nov, `runs/redesign_p033_puzzles_g1`):
- Run 1 failed acceptance: CXCL13 was not among the 40 differences. `striking` ranks by gap in points and kept 4 per
  lineage; CXCL13 was 16th of 338 raised fibroblast genes (INHBA, EGFL6, WNT5A, WNT2 first). Fixed by `by_fold`: each
  lineage also gives its top genes by fold, so a gene switched on only in the disease is kept.
- Run 2 passes: X45 "Fibroblast CXCL13 up in PG ... PG 1045.5, 643.7; Control 0.1-1.1; Sweet 2.1-16.0", in P1.
- Still weak: (a) puzzles are lineage bundles of 12-22 differences, and P1 is framed as "why do PG lesions build a
  B-cell follicle program", which already leans to B cells; (b) all 88 differences read "surprise": the dossier
  (32 items) states almost nothing at gene level, so it cannot affirm a difference.
- Run 3, one observation per puzzle (PZ3): P1 "Why do dermal fibroblasts in both PG lesions express CXCL13 at high
  levels (about 640-1050) when fibroblasts from Sweet's syndrome (2-16) and normal skin (≤1) barely express it?" is
  the answer key's puzzle, asked without a mechanism. P2 macrophage MMP12, P3 neutrophil PI3, P4 neutrophil HSPA1A
  lower than Sweet (a heat-shock gene, possibly dissociation stress: a job for the artefact check), P5 no PG-specific
  neutrophil MMP9 (a missing expectation). Still open: (b), the dossier cannot affirm gene-level differences.
- Run 5, known checked in the literature (PZ2a; run 4 read the wrong Toolbox attribute and searched nothing, now
  marked in the output): 7 candidates searched with "pyoderma gangrenosum", 1-5 papers each. None reports its
  observation in PG (CXCL13: reviews of tertiary lymphoid structures and hidradenitis; PI3: elafin in keratinocytes,
  PG skin only as a positive control; MMP12: one hidradenitis paper), so all five puzzles stay surprises, now on
  evidence. P1 is still fibroblast CXCL13.
- Programs (PZ6), run 7: P3 "Why do PG Fibroblast cells switch on EGFL6 together with SP6, NOS1AP, CXCL5, SEZ6L2,
  ADAMDEC1 and CHI3L2 in the same cells, when Control and Sweet Fibroblast cells do not?" and P4 macrophage MMP12
  with CYP27B1, GPR68 and S1PR2. P1 CXCL13 stays one observation with CXCL5 as its partner (in 66-69% of CXCL13+
  fibroblasts; DSC2 and the likely contaminants TREM1 and KCNJ6 fall below the 20% coverage bar). Neutrophil PI3 has
  one partner (SLPI) and no program.

## Phase 2: proposing explanations (decided in part)

Today: five specialists propose whole mechanisms before any "why" is asked; g1's five candidates mostly described
what cells do (a CXCL5 recruitment loop, CXCL13+ organiser fibroblasts attracting B cells), not why they got that
way. The builder later joins everything forward into circuits that share most of their parts.

Decided:
1. Explanations are built per puzzle, backward: what is known to cause this observation (any tissue); which routes
   leave their footprint here; which of their ligands are raised in senders present early; does the order of events
   work; commit to a lead and a rival with a different starter.
2. The circuit is the story the run exists to tell, so it is built afterwards, critically, from the puzzle
   explanations (phase 4), not merged or voted from pieces.

3. Choosing among explanations for one puzzle: each is scored on explicit criteria (known cause of this response,
   a composed bridge allowed if named; footprint in the responders; ligand raised in a sender beyond comparator and
   normal; sender present before the response; puzzles explained), with code checking what it can. The specialists,
   having proposed apart, then debate the lead and the strongest rival head to head on those criteria. The judge
   keeps room for judgment: it may rank against the criteria, but says which criterion it overrides and why, on the
   page. Ties are kept and handed to the experiment. No votes.
   - Guard against a debate that performs: a message must change a criterion's reading, bring a result, or ask for
     a check; otherwise it is not posted (as in the conference, REBUILD 8b).

## Phase 3: testing (decided)

Today: six stages (investigate, synthesize, critique, chase, linkage, revise), about half of g1's six hours, before
any circuit exists. Narrow threads that cannot see each other, results cut at 3,500 characters (how LIGHT went
missing, REBUILD 8a), PI rounds, and a ledger the builder reads much later. g1's best reasoning (LTβR for CXCL13)
sat in that ledger and was not used.

Decided:
1. Before the debate, code runs the standard checks for every criterion of every explanation: the sender screen
   (each ligand per sending cell type, disease vs comparator vs normal, per sample, with cell counts), the receptor
   and the route's footprint in responding vs non-responding cells, and the per-sample link between sender and
   response. These are the checks nobody asked for when LIGHT was missed.
2. During the debate, tests are run on demand: a member challenging a criterion asks for a check, the analyst runs
   it with the data tools, and the result comes back into the debate as a card that changes the criterion's reading.
3. Literature checks run the same way, per step ("does this route induce this gene?"), allowing a composed bridge.
4. No result is cut silently: a card that must be shortened names what it left out.

## Phase 4: building the circuit (decided)

Today: curator, five builders, a three-legs check, a critic, and merging of every piece two attempts found. g1's lead
circuit has 20 edges, gene-list edges ("IL1A/IL1B/TNF → IL1R1/IL1RAP/TNFRSF1A → CXCL5/CXCL13/RELB"), and its three
alternatives share 11 links.

Decided:
1. The players are the puzzle explanations from phase 2. A configuration is one way of arranging them: joined into one
   mechanism where one explanation's output is another's input, or side by side as parallel processes. Each
   configuration is an alternative; so is a different starter. Configurations are shown side by side.
2. Every join is a claim with its own test (for example: do samples with more CXCL13+ fibroblasts have more CXCR5+ B
   cells?). Keeping two processes apart is a claim too.
3. One signal per edge. A story starts with the first event and ends at the phenotype; every recruited cell has a
   recruiter; clinical features it does not reach are named as gaps.
4. Parts every configuration shares are drawn once, as common ground.
5. Ranking is by what is most likely true: the phase 2 criteria for each part and the tests of each join, a
   head-to-head debate, and the judge's stated call. Where the data cannot separate two configurations, they tie and
   the experiment decides.
6. A last critical pass: the specialists attack the lead configuration's weakest join; that join becomes the first
   experiment.

## Phase 5: experiments and treatments (decided)

Today: derived mechanically. g1 planned 14 broad experiments, each testing a whole circuit at once, and ranked
drug-database hits by how many circuits hold the target gene (marimastat first).

Decided:
1. Experiments are a short ordered plan; each says which configuration it would rule out. The first tests the lead's
   weakest join or separates the top two (p033: patient fibroblasts + TNF, LIGHT or both; then with the patient's
   neutrophils ± LTβR blockade).
2. Treatments are reasoned from the configurations: for each, the node it hits, which configurations hold that node,
   the drug, and the clinical evidence in this disease.
3. Be bold: the lead configuration's specific node ranks first (p033: LIGHT/LTβR blockade, e.g. quisovalimab), as both
   a treatment hypothesis and a test of the mechanism. The node every likely configuration shares follows as the
   robust option (p033: TNF blockade, with trial evidence in PG), marked as such.

## Build order and test (proposed)

The case conference (REBUILD 8b: proposals made apart, the starter step, cards, a moderator) already has most of
phases 2-3; this is closer to evolving it than the staged pipeline.
1. Phase 1, the puzzles: code ranks differences against comparator and normal, classifies them against the field's
   account, the model writes the "why" questions.
2. Phases 2-3: per-puzzle backward explanations, standard checks by code, criteria, the head-to-head debate.
3. Phase 4: configurations, joins as claims, the last critical pass.
4. Phase 5: the plan and the bold treatment ranking.
Each step is tested on p033's frozen g1 evidence and graded against `benchmarks/answer_keys/p033.md`, then on a
held-out case that fails the memory probe (SPEC B5; none chosen yet).
