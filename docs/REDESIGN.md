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

### Phases 2-3 build (`src/mechanist/explain.py`, `mechanist explain --source <run> --puzzles <run>`)

Per puzzle, on the same records phase 1 read. Ligand-receptor pairs enter here, as part of an explanation, not as
puzzles (a pair already claims one cell signals to another; decided with the user, 5 Nov).
- EX1. The case for one puzzle, put together by code before anyone proposes: the observation per sample; the
  upstream screen (`Toolbox.upstream_screen`: the gene's activating TFs on the cell, the receptors on the cell with
  routes to them, the ligands raised in a sender); what is known to induce the gene in any tissue (Europe PMC, the
  run's literature tool, PMIDs kept); and every signal the disease raises beyond every comparator. A puzzle without
  a gene raised in a cell type (the submitter's question, a missing expectation, a loss) is marked "not explained
  in this build", not dropped.
- EX2. Proposals apart: each specialist (clinician, immunologist, tissue, outsider) sees the case, none sees another's,
  and proposes up to 2 explanations, backward, in one form: the signal that induces the observation, the cells that
  send it, the receptor on the responding cells, the route to the gene; known (a PMID from this puzzle's papers, or
  a composed bridge naming each step with its PMID); the footprint (2-6 other genes the route switches on in the
  responding cells); the starter (why the senders are there before the response); the other puzzles it explains.
- EX3. Explanations with the same signal from the same sender are merged, proposers kept.
- EX4. The standard checks, by code, for every explanation (phase 3.1): sender (each signal gene per cell type per
  sample, with cell counts; read as beyond every comparator and normal sample in the named sender, raised but
  overlapping, or not raised; the strongest other sender named); receptor (on the responding cells per sample, and
  in observation-positive against observation-negative cells of the disease); footprint (in observation-positive
  against -negative cells, and per group); link (per sample, the signal in its sender against the observation, with
  the null of disease-up genes); literature (a cited PMID counts only if retrieved; code also searches "<signal>
  <gene>" so the step is checked even when the proposer cited nothing).
- EX5. Criteria, each read met / partly / not met / not checked, with the result behind it: known cause, receptor,
  footprint, sender raised, link, sender early (the proposer's claim with its citation; marked judgment), other
  puzzles explained.
- EX6. Head to head: code takes the lead and the strongest rival with a different starter by criteria met. The
  specialists debate them in up to 2 rounds; a message is posted only if it changes a criterion's reading (with a
  result or PMID), brings a result, or asks for a check. A check is run at once by code with the data tools and
  posted in full as a card (a card that is shortened says what it left out).
- EX7. The judge ranks the explanations. Where its ranking goes against the criteria it names the criterion and why.
  A tie is kept and goes to the experiment, with the observation that would split them. No votes.
Output `explanations.json` in the run folder. Acceptance on p033 (g1's records), graded against the answer key: for
P1 (fibroblast CXCL13) the lead or the rival is myeloid TNF/IL-1 with LIGHT through LTβR, and the standard checks
in section 4 of the key are on the page.

First runs on P1 (5 Nov 2026; `runs/redesign_p033_explain_g1`, `_g2`). Acceptance is **partly met**.
- g1 ran without the knowledge base: this worktree has no `kb/` data, and the run fell back silently. The lead was
  macrophage IL1A, with link met (0.67, within Sweet 0.56, 6% null). The rival was neutrophil LTB/LTA via LTβR. LIGHT
  from neutrophils came 4th. The run now stops when the knowledge base is missing (`--kb-dir`).
- g2 ran with the knowledge base. The lead was B-cell LTB (+LIGHT) via LTβR (link 0.87, 3% null). The rival was
  neutrophil LIGHT + OSM via LTβR/OSMR. The rival is myeloid LIGHT via LTβR, but neither run paired it with TNF or
  IL-1. TNF and IL1B were never proposed, although both are in the screen. The lead is the key's lymphoid-initiated
  rival. Its link likely follows B-cell abundance (57% vs 23% of cells in the two PG samples); the judge said so,
  but still ranked it first.
- Section 4 of the key: per-sender, per-sample percentages with cell counts are present, and so are receptors in
  CXCL13+ vs CXCL13− fibroblasts and the per-sample link with a null. "n of N patients" is not stated as such.
- The debate behaved as intended. Every post brought a check or a reading change with a card. Single-gene
  footprint readouts (NFKB2, CCL19, SOCS3, MMP3) were at chance for both routes, so no footprint separates them.
  Two agent checks failed on argument form (a comma list passed as one gene; `covary` given four named args).
- Open: lead flips between runs, a link confounded by sender abundance, an IL-1/TNF + LIGHT pairing that no proposer
  makes, near-duplicate explanations (LTB+LTA vs LTB+LIGHT from B cells).

Fixes after g2 (5 Nov 2026):
- **Link.** "Met" now also needs the link to hold within a group (rho >= 0.3 in a group of >= 4 samples). Code also
  correlates the sender's share of cells with the observation. If that share tracks the observation as well as the
  signal does, and the signal adds nothing once the share is held constant (partial rho < 0.3), the link is
  "partly: follows sender abundance".
- **EX3b.** Screen candidates that no specialist proposed are checked like the rest, as proposer "screen": up to 10,
  other cells first, at most 3 of the responding cell's own ligands.
- **Check arguments.** Cards accept the argument forms agents send: comma lists, and `covary` given gene and
  lineage separately.

g3 (`runs/redesign_p033_explain_g3`): **acceptance met on P1**.
- The rival is the key's answer: macrophage IL1A + LIGHT + TNF, proposed by the clinician and the immunologist.
- The lead is B-cell LTB via LTβR, the key's lymphoid-initiated rival. Its link held within Sweet (0.70). B-cell share
  tracked CXCL13 at only 0.48, so the abundance rule did not apply; the data do not show that confound here.
- The judge kept the two apart with the test that splits them: early pathergy lesions before the B-cell influx, and
  fibroblast co-culture with LTβR-Fc, anti-LIGHT or IL-1R blockade. That is the key's own discriminating
  experiment.
- The lead was B-cell LTB in 2 of 3 runs (g1 led with macrophage IL1A, without the knowledge base).
- The screen added 10 explanations. 8 were the fibroblast's own ligands (WNT2, POSTN, ...), which the judge read as
  program members, not inducers; hence the cap of 3. g3 ran before that cap and before the last argument form
  (`ligand/sender/gene/lineage`), which failed one card.

g4, all puzzles (`runs/redesign_p033_explain_g4`, 5 Nov 2026):
- **P1:** the lead is B-cell LTB via LTβR (3 of 4 runs). The rival is neutrophil LIGHT + IL1A + TNF via
  LTβR/IL-1R1/TNFR1: the key's myeloid route again, so acceptance holds.
- **P2:** a "down" puzzle, not explained in this build.
- **P3:** fibroblast EGFL6 program. Lead neutrophil OSM (link 0.88, within Sweet 1.00), rival macrophage IL1A. There
  are no screen candidates, because no curated TF reaches EGFL6.
- **P4:** macrophage MMP12 program. Fibroblast INHBA and B-cell LTB are kept as a tie, with neither footprint above
  chance.
- **P5:** B-cell TNFRSF13C. The debate found that the premise fails: the "B cell" cluster in Sweet and Control is
  mostly not B cells (CD79A 0–22%, CD19 near 0, against 81–92% CD79A in PG). In the few true B cells there,
  TNFRSF13C is present. The excess therefore reflects mature B cells being present, not BAFF-R being switched on.
  The judge said so but still ranked explanations.
  - Open: a puzzle needs a "premise fails" outcome.
  - Phase 1 should check lineage purity (marker genes in the cluster per group) before a difference becomes a
    puzzle.
- **Judge on screen candidates:** the judge ranked proposed explanations above screen candidates with higher scores
  without naming an override (10 unstated in P5, 1 in P1).
  - Open: the judge prompt should say that screen candidates are ranked by the same criteria.
- **Check arguments:** two cards failed on yet more `covary` argument names (`target`, `target_gene`,
  `target_lineage`). They are now accepted.

After g4: two fixes.
- **EX0, premise check (code).** Before proposing, the observed cell type is checked group by group.
  - Lineage markers come from the data, not from a fixed list: the lineage's top 8 marker genes.
  - A true cell carries at least 2 of them.
  - For each group the check reports purity and the gene's detection rate, both in all cells and in true cells. True
    cells must number at least 20 to be read.
  - Fails: a comparator sample has as large a share of true cells expressing the gene as the lowest case sample.
    explain stops with status "premise fails" and proposes nothing.
  - Questionable: a comparator's purity is under half the case's, or it has too few true cells. The reading goes into
    the case, and the judge must rule on it.
  - The judge returns a premise verdict. It may rule "fails" only by citing cards that ran; otherwise the verdict
    reverts to "holds" and is marked unsupported.
- **EX7, screen candidates.** The judge prompt now ranks screen candidates by the same criteria as the rest. Placing
  one below an explanation with weaker checks is an override and must be named.

g5, P1 and P5 rerun (`runs/redesign_p033_explain_g5`, 5 Nov 2026):
- **P5, premise questionable.** The "B cell" cluster is 96% true B cells in PG, 23% in Sweet and 3% (13 cells, too
  few to read) in Control. Among true B cells TNFRSF13C is detected in 53% in PG against 18% in Sweet.
  - The judge ruled the premise holds in a narrowed form. Most of the gap is composition. A card restricted to true B
    cells left a 2–3 fold per-cell excess over Sweet, not about 10 fold.
  - Lead: fibroblast CXCL13 drawing B cells in (rho 0.93 with TNFRSF13C), which ties P5 to P1. Rival: macrophage
    TGFB1, a screen candidate.
- **P1:** the premise holds (fibroblast purity 96–100% in every group). The lead is B-cell LTB again (4 of 5 runs).
  The rival is neutrophil LTB + LIGHT, with only part of the key's myeloid route (no IL1A/TNF this time).
- **Screen candidates:** 0 unstated overrides in either puzzle, against 10 and 1 in g4. The screen candidates sit
  inside the ranking.
- Caveats:
  - One data-derived B-cell marker was XIST, which is sex-linked. Fixed: lineage markers now leave out sex-linked
    genes (`findings.SEX_GENES`); CD37 replaces XIST. Rechecked on p033: P1 still holds; P5 is still questionable,
    with Sweet's B-cell purity at 35% (was 23%) and TNFRSF13C in 12% of its true B cells against 53% in PG.
  - The judge's verdict has no "narrowed" option, so a premise that partly holds reads as "holds".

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

### Phase 4 build (`src/mechanist/configure.py`, `mechanist configure --source <run> --explanations <run>`)

CF steps, in order:
1. Players: each explained puzzle's lead and rival (id `P1:E1`). A puzzle that is not explained, or whose premise
   fails, gives a note instead.
2. Four members propose configurations apart, which are merged: parts (one signal per part), joins ("feeds": a
   responding cell's output is another part's signal; "recruits": a chemokine draws in a named cell type of another
   part), apart claims, a starter, gaps and puzzles left out.
3. Code tests every distinct join once (J ids):
   - feeds: the link check on the output against the receiving part's observation;
   - recruits: the receptor on the recruited cells, plus the chemokine against their share of the tissue, across
     samples and within each group;
   - apart: the two outputs do not move together within groups.
4. Code checks the rules:
   - every raised recruited cell has a recruiter, or is named in gaps;
   - no puzzle is left out silently;
   - the starter has no join into it;
   - every part is joined or kept apart.
   Score = the players' explanation scores + join points (met 2, partly 1) − 2 per broken rule.
5. Lead-against-rival debate: one check per member per round. A reading changes only with a card that ran.
6. The judge ranks. A configuration placed above a higher-scoring one without a stated reason is recorded as an
   unstated override.
7. Last pass: four attacks on the lead, then the lead's weakest join, which gives the first experiment.

**p033 g1** (`runs/redesign_p033_configure_g1`, on explain g6; graded against `benchmarks/answer_keys/p033.md`):
- **Inputs.** 4 of 5 puzzles explained; P2 (neutrophil HSPA1A) was not explained in this build. There were 8
  configurations and 15 joins. The judge made 0 unstated overrides, and every configuration named its gaps.
- **Lead K3 (39): B-cell lymphotoxin turns fibroblasts into CXCL13+ organizers, which recruit more B cells.**
  This is the key's third rival (lymphoid-initiated). The configuration names the arrival question as a gap ("what
  first brings B cells, or first switches on CXCL13, is not shown"). Under the 31 Oct rule that is allowed: arrival
  order is a question, not an exclusion.
- **Rival K6 (34): innate IL-1 switches on fibroblast CXCL13, which then recruits the B cells.** This is the key's
  IL-1 arm, which earns partial credit.
- **First experiment.** It attacks J10, the claim that the CXCL13 program and the OSM-driven EGFL6/CXCL5 program are
  separate:
  - fibroblasts stimulated with LTα1β2/LTβR agonist, IL-1α, TNF or OSM;
  - PG explants given LTβR-Fc, anakinra, anti-TNF or anti-OSM;
  - read out CXCL13 with EGFL6/CXCL5 per cell, plus p52/RELB against p65.
  This is close to the key's decisive experiment, except that LIGHT is not named.
- **Missed.**
  - LIGHT and TNF never reach a configuration. Neutrophil LIGHT (P1 E2-E4, scores 7) and macrophage LIGHT (P5 E2)
    lost the lead and rival slots, and only lead and rival become players. That is a Phase 4 design limit, not a
    model error.
  - The CXCL5 → CXCR2 neutrophil loop is only a gap: no recruits join for neutrophils was proposed.
- **Join readings.**
  - Every "B cells recruited by CXCL13" join reads not met: CXCR5 is on 17% of PG B cells, the rho with B-cell
    share is 0.40-0.48, and the within-Sweet rho is negative.
  - CXCL13 feeding B-cell TNFRSF13C reads met (rho 0.93), as does B-cell LTB feeding macrophage MMP12 (rho 0.79).
  - These are correlational. Under the weak-data rule they add rank and never demote.
- **Smoke run on P1+P3 only.** The six-check debate budget ran out before the outsider spoke, which dropped a
  reverse-direction check. The budget is now one check per member per round, and in g1 the outsider's turn ran.

**Also-rans (g2, `runs/redesign_p033_configure_g2`).** After the lead and the rival, each puzzle can take near
rivals. They are taken in the judge's order. Each must bring a signal no chosen player has, score at least the rival's
score − 2, and have a link that is not "not met". The cap is 4 players per puzzle. On p033 this added neutrophil LIGHT
(P1:E4), macrophage TGF-β1, fibroblast activin A and others: 14 players instead of 8.

- The lead is unchanged: K3, B-cell LT organiser. The rival is K5, injury-born IL-1. There were 0 unstated overrides.
- **No configuration used LIGHT.** The reason sits upstream. In Phase 3, P1:E4's "known" criterion reads not met ("no
  retrieved paper shows the step"), while B-cell LTB through the same LTβR → CXCL13 route reads met (PMID 41482555).
  The proposers see LIGHT as a route without literature, and the judge says so: "the only P1 route with literature
  behind it".
- The next fix is therefore in the Phase 3 literature step. A route credited for one ligand of a receptor (LTβR →
  CXCL13) should be searched for every ligand of that receptor (LIGHT, LTα1β2). That is a general retrieval rule
  about shared receptors, not a p033 patch. Then comes a held-out case.

**Literature retrieval fix (explain g8, configure g4).** Two general rules in `explain.literature` and
`knowledge.Literature.search`:

- Searches cover every signal gene (up to 3) and add a route query per receptor ("LTBR CXCL13"). A route paper retrieved
  for any explanation sharing that receptor counts for all of them, read "partly": the route is shown, and that this
  ligand acts through it here is the explanation's claim.
- Europe PMC's relevance ranking favours recent reviews, so direct and route steps also search a pre-2016 window with
  each gene symbol expanded to its protein name and aliases (mygene.info, cached; empty on error).

On p033 (P1, CXCL13): every LIGHT explanation now reads known "partly" via PMID 22044682 (LTβR blockade lowers
CXCL13), neutrophil OSM reads met (PMID 23797667), macrophage IL-1α reads partly via IL1R1 (PMID 27579026). Before,
pure-LIGHT, OSM and IL-1α explanations read "not met". P3's readings are still all "not met" (not yet looked at).

- configure g4: the lead is K1, neutrophil-first (neutrophil LIGHT → fibroblast CXCL13 → B cells, B-cell LTB deepening
  the program), 27. The rival is K2, wound-bed fibroblast plus macrophage IL-1α, 26. The B-cell LT hub (lymphoid
  start) fell to third. 0 unstated overrides.
- Against the p033 key: the lead's starter matches the key's myeloid LIGHT via LTβR, but alone; the key wants TNF/IL-1
  together with LIGHT. The rival is the key's "IL-1α alone" alternative. The split_by (early lesions before B cells;
  LIGHT/LTβR vs IL-1R blockade on PG fibroblasts) is close to the key's decisive experiment. The first experiment
  tests J1 (CXCL13 recruits the B cells), the weakest join, rather than the LIGHT → CXCL13 step.
- This is one case, tuned on. A held-out case comes before any claim.

**P3 and route consistency (explain g9-g11, configure g5-g7).** P3 (fibroblast EGFL6) read "not met" for every
explanation. Its bridge steps were the cause: a proposer writes each step as prose, clipped at 40 characters
("IL1R1/MYD88 -> NF-κB activation in derma"), and Europe PMC ANDs every word, so each step query found nothing.

- Bridge steps now search their gene and pathway symbols, two per side; a side with no symbol keeps two content words.
  Steps also search the pre-2016 window with protein names, and bridge ends keep 80 characters. In g9 every P3 step
  query returns papers. Every P3 explanation still reads "not met": the last step, any signal or state inducing EGFL6,
  has no retrieved paper. Probes of Europe PMC (EGFL6 with fibroblast, TGF-β, STAT3, hypoxia) find no inducer either,
  so this reading looks right. EGFL6's inducer is unknown in the literature, which also makes it a candidate for what
  is new.
- g9 showed a second problem. Neutrophil LIGHT went back to "not met" because the reader cited the LTβR paper under no
  explanation. The reader now answers once per receptor ("routes", prompt v42), and code applies that answer to every
  explanation through the receptor. A paper counts if it was retrieved for any explanation acting through that receptor:
  in g10 the reader named PMID 19139167 (LTβR signalling induces CXCL13 in aortic smooth muscle), which had surfaced
  under a sibling receptor's query (TNFRSF1A) and was refused.
- g11 reran g10 from g10's LLM cache, so only code differs. Every LTβR-ligand explanation in P1 (neutrophil and
  macrophage LIGHT) reads "partly". configure g7: the lead is K3, innate-first (neutrophil OSM → fibroblast → activin A
  → MMP12 macrophages → B-cell LT loop), 38. The rival is K5, macrophage IL-1 → fibroblast CXCL13 → B cells, 40. No
  configuration took LIGHT this time: P1's LIGHT explanations scored 8, under the B-cell LT and OSM explanations at
  9-10. Across g4, g5 and g7 the lead's starter moved between neutrophil LIGHT, macrophage LIGHT/IL-1 and neutrophil OSM.
  That is run-to-run variance in proposals and judging, not a retrieval effect.

**Steadier starters (explain g12a-c, configure g8a-c).** Two general rules, no case-specific tuning.

- Every signal of a bundle is also checked alone from the same sender. Proposers bundled the same signals differently
  run to run (OSM+IL1A in one, OSM+LIGHT in the next), so a signal's score depended on its company. Single IL1A now
  scores 10 from either neutrophils or macrophages.
- Three repeats of p033 from fresh caches: leads K7 neutrophil OSM relay (38) vs K1 neutrophil OSM+LIGHT (38); K5
  B-cell LT (31) vs K7 neutrophil OSM (28); K4 neutrophil OSM (30) vs K5 macrophage IL-1α (29). Neutrophil OSM sits in
  the lead or rival every time, but the lead's starter still changes, and lead and rival are 0-3 points apart.
- So code now decides the tie (`TIE_MARGIN` = 3): when the judge's lead and rival start differently and their scores
  are within 3 points, the judgment is a tie whatever the judge said, both starters are reported, and the judge's
  `split_by` names the experiment. On p033, repeats b and c would have been ties (repeat a's lead and rival both start
  with neutrophil OSM, so it is not), which is the honest reading: the data do not yet separate an innate
  (neutrophil OSM) from a lymphoid (B-cell LT) or macrophage IL-1 start.

**First held-out case: p061 DRESS (explain g1-g2, configure g1-g2).** Key: JAK-STAT in expanded T cells
(tofacitinib). Not tuned on; judged after the runs.

- g1 exposed a parsing bug: signal fields were upper-cased before symbol extraction, so prose ("WIF1 (loss; a cause
  rather than a ligand)") became signals CAUSE, RATHER..., which bundle singles then scored; and the step regex added
  for bridge queries shadowed the signal regex, splitting HLA-DRA into HLA and DRA. Symbols are now read in the case
  written, and the step regex has its own name. The p033 g12 runs predate this fix.
- Three of five puzzles (P1 keratinocyte S100A7A without IL-23/IL-17, P3 T-cell GZMK loss, P4 fibroblast WIF1 loss)
  are losses or missing expectations, which this build does not explain. Only P2 (T-cell CXCL13) and P5 (pericyte
  TNFRSF11B) had players.
- g2: P2's lead is myeloid antigen presentation (HLA-DRA, HLA-A, CD86 onto TCR/CD28); the route reads "persistent TCR
  -> NFAT/BATF/TOX, with low IL-2/STAT5 tone from cyclosporine -> CXCL13". Configure's lead K1 (11, a judge override
  over three at 14): persistent antigen drives CXCL13+ T cells, which supply TGFB1 to the mural program.
- Against the key: right target cell (T cells), wrong mechanism. JAK-STAT appears only as low IL-2/STAT5 tone, framed
  as a lost brake, and tofacitinib only in a retrieved paper. Judged a miss. Two general gaps it points to: losses are
  not explained (P3's GZMK loss is a T-cell state change), and an intracellular pathway in the target cell has no slot
  in the sender -> signal -> receptor frame unless a cytokine carries it.

**Losses and pathways (explain g3-g5, configure g3-g5 on p061; p033 explain g14-g15, configure g10-g11).**

- Design. An explanation now has a `kind` (signal: a sender's ligand onto a receptor; pathway: an intracellular
  program in the responding cell, named from the PROGENy list or as a TF regulon, with an optional upstream gene and
  sender) and an `effect` (induces or represses). The direction the cause must move follows from both: an inducer
  follows the observation, a repressor or a withdrawn inducer moves against it. For a loss the receptor and footprint
  are read per disease sample in the observation's direction, and the link's gene null uses disease-down genes. A
  pathway's sender criterion is its activity score in the responding cell; its link is that score against the
  observation, capped at partly when the observed gene is itself one of the set's targets. A pathway whose activity
  moves beyond every other sample opposite to its claim is flagged as reversed, so debate and judge see it.
- g3 is void: the prompts carried "such as JAK-STAT" (EXPLAIN) and "e.g. JAK-STAT" (CONFIGURE), the held-out key's
  own pathway. Both removed (v44). Rule kept: prompt examples never name a held-out answer.
- g4 (v44): P3 (GZMK) and P4 (WIF1) losses now explained. P2 led with a TOX/antigen regulon; JAK-STAT was proposed
  only as lost IL-2/STAT5 restraint and refuted, while the data show JAK-STAT activity strongly raised in patient
  T cells. Configure dropped pathway parts named by their TF or upstream gene, so K1 was stromal only.
- Fixes: pathway parts match by TF name, upstream gene or the name asked; "NFkB" resolves to PROGENy before the TF
  set; the reversed flag above.
- g5 against the key: near miss. P2 rival is E4, "cell-intrinsic JAK-STAT (STAT3) activation in lesional T cells,
  driven by IL-6/IL-21" (activity +10.7 vs healthy -5.5 to +4.0; link rho 0.51, partly). The judge led with E2
  (chronic drug-antigen TCR stimulation, TOX-type exhaustion; its footprint x1.93 in CXCL13+ vs CXCL13- T cells
  against x1.06 for random genes) because E4's STAT3 targets sit at chance in CXCL13+ cells and its receptors are
  less frequent there; the split test it names is IL21 enrichment and clonotype sharing. Configure leads (K1/K2 tied
  by code) carry the T-cell arm (TOX regulon, EZH2 regulon) and the stromal Wnt/WIF1 -> mural OPG arm; JAK-STAT is
  not in a configuration because configure takes leads. Right cells, the key's pathway named and kept as rival, not
  led. Not tuned further.
- p033 still behaves: g15 lead K3 (neutrophil LIGHT -> LTB-CXCL13 loop -> activin -> MMP12), and the HSPA1A loss
  premise fails for the same reason in g14 and g15 (a shift toward an HSPA1A-low activated neutrophil state; the
  matched state keeps HSPA1A).
- Still out of scope: missing-expectation puzzles (p061 P1, S100A7A without IL-23/IL-17). Configure joins assume
  induction except where one part's signal is named as feeding another.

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
