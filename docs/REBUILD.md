# Rebuild: a case conference that reasons from the puzzle

Status: plan, 2026-10-31; revised the same day after a second review (ChatGPT): the baseline is the repaired
pipeline, patient puzzles provoke explanations, composition is provenance not a grade, arrival order is a question,
development is protected, and the comparisons claim less. Builds on BETS.md (committing to a call) and on the
evidence work of 31 October (preflight, one evidence policy, controlled re-ranking). Section 9 lists the decisions;
M0 is under way.

## 1. What Mechanist is for

Mechanist explains one patient's disease, or a few patients', well enough to choose an informative experiment and to
rank treatment options. Few samples are its operating setting, not a limitation to apologise for. A finding is
valuable when it explains this case: an unusual cell state, an unexpected sender, a combination of signals, the
reason a treatment failed. A universally new pathway is optional.

The question every change is judged by:

> Does Mechanist use this patient's evidence to choose a better experiment and a better-supported treatment than the
> diagnosis and the general literature alone would?

A good run can end with "these two explanations remain; this experiment on the patient's own cells tells them apart".
That is a result, not a failure to conclude.

## 2. What is wrong now

Four problems, kept apart because each needs a different fix.

**2a. The leap is made and then taken away (p033, run V04, 21 October).**
- In the investigation, a thread about neutrophils found TNFSF14 (LIGHT) above every Sweet and Control sample (R5217).
  The threads asking what induces fibroblast CXCL13 (Q14, Q28, Q35) never tested LIGHT, and declared the step
  "EXHAUSTED for TNF/IL-1/OSM/LTB". Q35 could not read the upstream screen's sender list: it was truncated.
- At the circuits stage the hypothesizer, holding the whole difference account, proposed "a lymphotoxin/LIGHT-driven
  immune-organiser fibroblast" as its first circuit (attempt 2).
- Its literature searches asked for one paper naming LIGHT, LTβR, fibroblasts, CXCL13 and tertiary lymphoid
  structures together and found none, so the edge had no precedent. The leap combines two known facts (LIGHT acts
  through LTβR; LTβR on stromal cells induces CXCL13); no single abstract states both.
- The PI asked for a correlation across 11 samples, mostly other diseases, and to "fix the ranking" because the
  circuit did not produce the ulcer. LIGHT fell to rank 3, then to a loop that re-feeds fibroblasts after B cells
  arrive. The final synthesis kept it as a phrase inside a macrophage IL-1α edge. The published circuit now starts
  with "lymphoid-initiated" stromal conversion: B cells starting the process that recruits B cells.

So for this case the model could invent the explanation; the process around it failed to develop and keep it.
That shifts the diagnosis: the first fixes are to what the agents see and to what selection removes, and a new
orchestration has to beat a pipeline with those fixes. Whether this holds in other cases is the first thing to
measure (section 6, D2).

**2b. Facts that must meet never do.** The investigation splits work into narrow threads; the one agent that sees
everything comes last. Nobody asks what started a process and what keeps it going, or which sequences of events are
compatible with what is known (no prompt mentions arrival or order of events), so timing never shapes a reading.

**2c. Effort goes to reviewing answers, not to choosing what to learn next.** About twenty stages run in a fixed
order with a PI gate after most. The PI audits and issues work orders; analysts log tool calls; nobody replies to
anybody. A late conclusion cannot reopen earlier work (a claim reinstated in 7b never reaches the circuits,
experiments or treatments). The specialist roles have titles but do not change each other's proposals. This is what
feels unnatural: contributions have no continuity and no consequence.

**2d. No outside score.** Rules were tuned by reading pages: majority vote, then demotion rules, then "never demote",
then controls. Each critique became a rule; rules piled up and contradicted each other (the investigator's method
text is about 12,000 characters). The refereeing improved; the ideas did not.

Also true, and not a fault of the design: the dataset has an information limit. Several mechanisms can explain the
same footprint, and reviewing the same observations again cannot separate them. New information has to come from
the patient's own cells or the clinical course.

## 3. Principles

1. **Start from the puzzle, not the graph.** A few consequential observations that are hard to explain together,
   clinical ones included, set the work.
2. **Patient puzzles provoke explanations; biological knowledge supplies mechanisms and constrains their
   plausibility; further evidence develops or challenges them.** At least one first proposal is made from the
   patient's puzzle alone, before the agent sees the disease's usual account or the other candidates, so the problem
   can still be reframed.
3. **Whole explanations compete, judged by what they explain and predict.** Not by counting supported edges,
   recurring arms or votes. Each question gets its own ranking, so an explanation of how the B-cell niche started does
   not compete with an explanation of the ulcer.
4. **A missing cause is allowed when it earns its place, and a promising explanation is developed before it is
   judged.** An unmeasured state, an earlier trigger, a feedback loop, a change in receiver competence: tagged
   speculative, kept eligible. Before selection can remove an explanation, it gets its strongest plausible version,
   its inferred bridge named, a distinctive prediction and a test.
5. **Every contribution says what was learned and what happens next.** Confirming the current assessment, finding
   that a test cannot tell two explanations apart, or a contradiction that dissolves on clarification all count.
   Novelty is not required; filler is not allowed.
6. **Rules that code can check live in code.** References, numbers and record structure are checked by code.
   Judgements code cannot make (is this control relevant, does this result transfer to these cells, what is the
   causal scope) keep short, explicit guidance and are reviewed.
7. **Claims carry their scope.** "In this patient" and "in this disease" are different claims with different
   evidence (section 5).
8. **The next experiment is the product.** Computation stops when the most informative next step needs new evidence.

## 4. The new loop

```
intake ─> puzzle ─> ideas (diverge) ─> conference rounds (converge) ─> plan ─> [result arrives] ─> revise
  │          │            │                    │                          │                       │
case file  3-7 puzzles  whole explanations   live comparison updated    experiments ×            everything that
+ reference + constraints from knowledge,    by every turn; the         explanations ×           depends on the
deviations               evolved, protected  analyst runs decisive      predicted outcomes,      changed belief is
                         contrarian slot     checks with the tools      frozen; treatments       redone
```

1. **Intake.** A question contract: the phenotype to explain, against which comparator, this patient or the
   disease, initiation or persistence or treatment response, which experimental systems exist (patient fibroblasts,
   blood, explants). A case file: clinical course, pathology, labs, prior treatments and responses, sampling context,
   lab results. The single-cell observations, including each cell type's deviation from a population reference
   (public healthy skin and the closest diseases), not only from the study's few comparator samples.
2. **Puzzle.** One agent with the whole case file names 3-7 puzzles: what is surprising, why, and what any
   explanation must account for. Timing is asked as a question: which initiating populations and sequences are
   compatible with the evidence, and what is known about timing (the clinical course, a lesion's age). Only
   established timing is a constraint; a cross-sectional sample usually leaves several sequences open (an initial
   population can start an amplifying loop, as B cells inducing CXCL13-making stromal cells has been shown to do
   elsewhere).
3. **Ideas, diverging.** One proposal is made from the puzzles alone, before the usual account of the disease is
   shown. Then specialists propose whole explanations from their knowledge, each saying which puzzles it makes
   expected. Then the candidate space is widened on purpose (after the evolution step of Google's
   Co-Scientist): combine two explanations, simplify one, reverse a causal direction, propose an earlier trigger that
   is no longer present, a self-maintaining state, a shared upstream cause, a compensatory response mistaken for a
   driver. One slot is protected for the strongest reading the others did not reach (BETS.md's contrarian, never
   built). Protection means development, not a paragraph: each promising explanation is worked up (strongest
   version, inferred bridge, distinctive prediction, test) before the rounds can rank it down.
4. **Conference rounds, converging.** A moderator picks the disagreement that matters most for the question. The
   specialist it concerns answers; the analyst runs the check that could settle it, with the existing tools; each
   turn ends with its change to the live comparison (section 5). Rounds stop when the remaining disagreement needs
   new evidence, when one explanation clearly leads, or at the budget.
5. **Plan.** The explanations × experiments × predicted outcomes matrix. Each experiment says what it tests
   (sufficiency, endogenous necessity, order in the pathway, effect on a disease function) and is run first on the
   patient's own cells where possible. Predictions are frozen with a timestamp. Treatments are ranked on their own
   standard: does the patient's disease depend on the target, is the pathway active in this patient's cells, what has
   the patient already failed, exposure and safety, what would show target engagement, and which observation about
   this patient changed the ranking.
6. **Revise.** When a result arrives (the existing refine and version machinery), the comparison is updated and every
   explanation, prediction, experiment and treatment that depends on the changed belief is redone. A failed assay and
   a failed prediction are recorded differently.

## 4a. The conference is a group chat, and the scientist is in it

The conference is a conversation, so it is shown as one: a group chat on its own portal page, where the messages are
the conference itself (not a record rewritten into chat afterwards, as `conversation_view.py` does today), and the
scientist is a member who can speak at any time. What makes it feel real is what makes it scientific: each message
answers or moves another, and the scientist's messages change what happens next.

**What is a message and what is a card** (decided 31 October). The chat is for agents reasoning with each other and
with the scientist. Work is not conversation: literature searches, investigation threads, dry-lab checks and the scan
of differences run as they do now and appear only as one summarised result card under the message that asked for
them ("checked whether CXCL13+ fibroblasts carry a non-canonical NF-kB response: yes in PG4L, not in SweetPat14; 3
results"), details folded. Discussion happens at five moments: framing the case (after the dossier and the check),
ideas (replacing panel and merge), the conference rounds (replacing the PI's chase reviews and the circuit curator,
builders and vote), deciding the plan, and when results come back. The portal shows a run's conference only when it
has these moments: a pipeline log laid out as a chat is not shown there (`scripts/conference_view.py` remains a
developer view of current runs).

**What the page shows**
- Members by role (moderator, clinician, immunologist, tissue biologist, analyst, experimentalist, pharmacologist,
  and you), each labelled as an AI agent except the people. Messages are short, one point each, addressed by role
  ("Analyst, can you check whether…"), and a reply quotes what it answers.
- Under each message, a small mark of what was learned or changed: "ranked LIGHT first for Q1", "added a
  prediction", "chose test T03", "this check cannot split E1 and E2", "confirmed". A message that records nothing
  learned is not posted.
- Data work as attachments, not chat lines: "Analyst ran a within-sample contrast · 2 results", which opens the
  result. While a member works, the page says so ("Analyst is running a check, 40 s").
- Pinned beside the chat: the question, the disagreement being worked on now, the live comparison (leading
  explanations per question, where they differ, the next step), and the plan with its frozen predictions once it
  exists.
- When you come back: "since you left", the changes to the comparison first, then the messages.

**What you can do**
- Write to everyone, or to one member. Add a fact with its source, or a bench result, which counts as bench
  evidence. Propose an explanation: it joins the ideas and is judged like any member's.
- Answer the agents. They can ask you what the data cannot tell them: "Did this patient respond to TNF blockade?",
  "Which came first clinically, the pustule or the ulcer?". A question whose answer would change the plan waits for
  you for a set time, then goes on with its stated default.
- Steer: "move on", "spend more time on Q2", "that is wrong because…", or pause the conference.
- After the run, keep talking: a message then reopens the case as a new version (the refine machinery), so the chat is
  also how results come back.

**What the run does**
- Every turn is written to `conference.jsonl`: speaker, to whom, which message it replies to, the text, its change
  to the comparison, its attachments (result ids), and the time. That file is the run record and the chat.
- The loop reads your messages before every turn, not at stage boundaries as today. The moderator must take up a
  message from you in the next turn; one addressed to a member is answered by that member next. Each message records
  the turn it was read at, so a resumed run reads it at the same place (as `from_stage` does now).
- Your facts go to the case file with their source; your proposed explanations go to the ideas; your answers to the
  agents' questions go to the case file as clinical facts. The evidence rules apply to you as to everyone: a fact
  is cited, a steer is weighed against the data, never obeyed against it.

**How messages travel.** Nothing connects into the cluster, so the chat uses the route LIVE.md set up: the portal
writes to Box (`inbox/mechanist_chat/<run>/`), the relay beside the run pulls it, and pushes the conference back to
Box for the page to read. Today the relay runs every 30 seconds, so a message takes about a minute each way. For a
chat that is too slow while someone is watching: the relay should poll every few seconds while the page reports a
viewer and fall back to 30 seconds when nobody is (within Box's rate limits). An agent's turn takes 20-60 seconds of
model time, so the conference moves at the pace of a slow, thoughtful chat; that is honest and fine.

A faster route exists (tested 31 October): a compute node reaches the portal machine over HTTPS (port 443, behind
Caddy with its own local certificate authority) but not over SSH (the connection times out, as with Novogene); the
login nodes reach it over SSH. So the relay inside the job can post each new message to an authenticated ingest
route on the portal and fetch the scientist's messages from it every second or two, and the portal streams to open
pages. That needs a token (chmod 600 on Betty, in the portal's environment), the Caddy root certificate pinned in the
relay, size limits, writes confined to the run's own feed, and Box kept as the fallback when a post fails. Portal
changes are deployed over SSH from a login node.

**Where the page lives.** Writing needs the portal (it holds who may write: the study's owners, editors and admins,
as LIVE.md says). The finished conference is also exported as a read-only page that opens as a file, like every
other Mechanist page (PRODUCT.md). No patient identifiers, ever: members and messages use sample and donor codes.

## 5. The records

| Record | Holds |
|---|---|
| Case file | Question contract; clinical facts; lab results; observations with scope (observed in this patient, inferred, external) |
| Puzzle | The observation, why it is surprising, what any explanation must account for (comparator differences, recruiters), the open timing question (which sequences fit), and only established timing as a constraint |
| Explanation | The one change in the model; how each puzzle becomes expected; what stays awkward; assumptions, each tagged established, by composition, or speculative; predictions beyond the data used; how it differs from its strongest rival; scope |
| Live comparison | Leading explanations per question; where their predictions differ; which difference matters for the question or the treatment; what can be learned next; what changed after the last result |
| Turn (a chat message) | Speaker, to whom, the message it replies to, free text, then what was learned and what happens next: a prediction added, a rank moved with the reason, a test chosen or found unable to split, a check that confirmed the assessment, a contradiction resolved, a reframing, an experiment proposed; attachments (result ids). Code checks references and that the record is complete. The scientist's messages are turns too, with kind (fact with source, bench result, proposed explanation, answer, steer) |
| Plan | Experiments × explanations × predicted outcomes, claim type, system, frozen time; treatments with their reasons |

The evidence ledger stays. It becomes a service the conference calls (is this number in a result, is this id real,
is this control valid, which links have a paper) instead of a set of rules every prompt must carry.

Evidence by scope: in this patient, a within-patient test with a positive control can set an explanation aside for
this patient. For the disease, only bench results or the literature change a claim's standing.

Composition is provenance, not a grade. "LIGHT acts through LTβR" (paper A) plus "LTβR on stromal cells induces
CXCL13" (paper B) justifies investigating the composed explanation; each link is searched separately, so no single
abstract has to state the whole mechanism. Whether the two connect in these cells under these conditions is an
inferred bridge, named as an assumption. Applicability is graded apart from provenance: a well-matched composed
explanation can deserve more attention than a direct precedent from an incompatible context.

## 6. How we test it

**Diagnostics first (before building).**
- **D1. Leap probe** (a development probe, not a measure of general insight). One strong model, p033's case packet
  (difference account, dossier, clinical description, lab note), the question "why is CXCL13 high in fibroblasts?",
  five independent samples, three framings: today's rule text; a plain question; the puzzle and timing framing.
  Count mechanistically equivalent proposals (any LTβR ligand from an early myeloid sender counts as the same idea),
  and read the reasoning, not only the hit rate. It shows how framing changes what is available, nothing more.
- **D2. Retention audit.** For every case with a known human insight, code searches each stage's record, before and
  after curation, voting and synthesis, for the idea. Outcome per case: never appears, appears and disappears, or
  appears but is never developed into predictions. Tells us whether to fix invention, retention or development.
- **D3. Repair the current pipeline first** with the two fixes the trace found: the truncated sender list in the
  upstream screen, and inducer threads that cannot see which ligands are up in other cell types. With the evidence
  policy of 31 October, this repaired pipeline is the baseline every comparison uses, so the conference cannot win
  just by seeing information the old investigator never saw. M0 may conclude that targeted repairs recover much of
  what was lost; section 7's retirements depend on the results.

**Comparison (after the prototype).** Every full-data arm gets the same complete case packet (evidence ledger,
clinical description, puzzles' source observations, lab notes), the same question, budget and tools: (a) the
repaired current pipeline, (b) one capable investigator working alone, (c) the case conference. A fourth arm, (d),
gets only the diagnosis and the literature. A scientist reviews the outputs blind for: a valid prediction that tells
the leading explanations apart; a feasible, informative next experiment; whether the explanation is the one they
would pursue; whether they would act on the treatment ranking. Readings, kept modest:
- (b) beats (a): the orchestration loses reasoning. (c) beats (b): how work and objections move between agents
  matters. If (b) matches (c) at lower cost, adopt the simpler arrangement.
- (d) matching the others does not prove the data went unused (the patient may support the usual explanation): each
  arm states which observations changed or confirmed its decision.
- All arms ending at the same uncertainty suggests, but does not prove, an information limit: they may share a missed
  analysis.

The first prototype has one capability to show: a promising, partly inferred explanation gets enough development to
produce a useful prediction, survives inappropriate filtering, and shapes the next experiment.

**Benchmarks kept and extended.** Rediscovery (dont_kill and discover tiers, matched on circuit edges) plus decoy
cases (a well-known mechanism that is wrong here). p033, p043 and p061 are development cases: they are used to build
and are never the evidence that it works. Held-out cases are named and frozen before any conference output on them is
read: other studies, and the lab's index patients with known treatment responses. "Unpublished" does not rule out
leakage through case notes, earlier runs or pooled attempts, so held-out runs use no pooling and no earlier run's
records. Cost and time per run are recorded beside every score.

**Prospective.** Before the lab's next experiment on p033 (for example LIGHT, TNF and both on patient fibroblasts, then
blocking LTβR or LIGHT in a co-culture with the patient's neutrophils), the run freezes its predictions. When the
result comes back through refine, three things are scored apart: the frozen prediction (right or wrong), the
interpretation of the result (a valid result can leave several explanations viable), and the decision that follows
(the next experiment and the treatment ranking). Patient-cell results and clinical outcomes are separate endpoints.

## 7. Keep, change, retire

| Part | Decision |
|---|---|
| Adapters, findings scan, data tools, `compute` sandbox | Keep |
| Citation, number and control checks; scope-aware evidence policy | Keep, as a service the conference calls |
| Knowledge base, literature search | Keep; search each link separately; credit composition |
| Preflight, frozen code copies, stage cache, back-update | Keep |
| Versions, refine, live inbox | Keep; they become the experiment-result loop |
| Report and site builders | Adapt to puzzles, explanations, the comparison and the plan |
| Dossier, novelty | Keep as background and as a step after the plan |
| Panel → generate → candidates → scout → investigate → synthesize → critique → chase → linkage → revise | Replace with intake, puzzle, ideas, conference, if the comparison favours it |
| Circuit attempts → curator → builders → vote → merge | Replace with whole-explanation comparison, if the comparison favours it; voting kept only as a measure of reproducibility |
| Dry lab, ruled out | Fold into the conference: checks run when a disagreement needs them; a reversal reopens the comparison |
| Prompt rule blocks (METHOD, GATE, NEGATIVE_EVIDENCE, …) | Shorten into role briefs; what code can check moves to code, judgement calls keep brief guidance |

Every replacement above is conditional on section 6: if the repaired pipeline, or one investigator, does as well,
that is what we keep.

The current pipeline stays in production on main until the conference beats it in the comparison. The conference
is built beside it (`workflow: conference`), on its own branch, reusing the modules above.

## 8. Milestones

| | What | Gate to go on |
|---|---|---|
| M0 | D3 (repair) first, then D2 and D1 on p033, p043, p061 | We know which of invention, retention or development fails, how framing changes what the model proposes, and whether the repairs alone recover much of it |
| M1 | Conference prototype on p033's frozen ledger, one question ("why is CXCL13 high in fibroblasts?"): puzzle, ideas, rounds, plan with frozen predictions; shown in the group-chat page, with you taking part live (first through a local inbox, then through Box). Before code: a mockup of the page with an illustrative p033 exchange, to agree on the feel | The three-arm comparison (plus the diagnosis-only arm), reviewed blind by you and one other scientist; the conference must at least match the single investigator |
| M2 | Personalisation: case-file intake from the submission, population-reference deviations, scope-aware evidence, treatment ranking with "which observation changed it"; run on p033 and p061 | Scientist review prefers its experiment and treatment choices to the diagnosis-only arm |
| M3 | Full workflow: several questions per case, revision when a result arrives, adapted site; benchmark on rediscovery, decoys and the lab's index patients | Better than the current pipeline on the benchmark at a stated cost |
| M4 | Prospective: frozen predictions before the lab's next p033 experiment; result through refine | The revision is the one a scientist would make, and the next experiment chosen is better than before |

## 8a. M0 results (31 October)

**D3, the repairs.** The p033 investigation did not miss LIGHT by reasoning: it never saw it. The upstream screen the
analyst ran (R5307) ranked "TNFSF14 from Macrophage → LTBR" fifth of 34 senders, at character 4,659 of the result;
threads see the first 3,500 characters, and the receptor lists came first, so the analyst saw only "LTB from B cell".
The screen now leads with the ranked senders (with every cell type that also raises each ligand: "TNFSF14@Macrophage
(+Neutrophil)"), truncation names the items it cuts, and every question about a cause gets the list of signals the
disease raises beyond every comparator. Checked on p033's data: LIGHT is now within what a thread sees.

**D2, the retention audit** (structured records only; development cases):

| Case | Runs | Where the idea first appears | How it ends |
|---|---|---|---|
| p033: neutrophil or myeloid LIGHT → fibroblast LTβR → CXCL13 | 32 | Never in the investigation; from the circuit attempts on (15 runs) | The run's own reasoning: secondary or buried (V04, cell roles) or dropped (S1, no pooling). Kept in the title only in versions after the bench note (edge status bench) and in some circuit experiments |
| p043: macrophages recruit the first T cells with interferon-independent chemokines | 15 | Never in 10 runs; once in 5, as one candidate lumped with CXCL9/10 and "weakened" on a specificity-only test (adjusted p 1.0 against the other granulomas) | Never reaches the ledger |
| p061: JAK-STAT signalling in the expanded T cells | 11 | In the investigation in every run (supported in some) | Reaches the ledger, an attempt and a curated arm; lost at the drawing in 10 of 11 (the arm is wired in, but the step naming STAT is not drawn; IL15 → IL2RB stays, without naming JAK-STAT) |

Three cases, three failure points: invention (p043: the question was never asked), invention through missing
information plus selection (p033), and retention at the drawing (p061). No single change fixes all three, which is
why the comparison has to include the repaired pipeline.

**D1, the leap probe on p033** (`scripts/leap_probe.py`; one model call per sample, no tools; packet = phenotype,
the run's dossier, the difference account; the bench note left out; answers in `runs/_probes/leap_p033_20261031/`).

| Framing | Samples naming a neutrophil or myeloid LTβR ligand | Ranked first | Precise idea (LIGHT on LTβR, apart from TNF) | Asks what started the loop |
|---|---|---|---|---|
| Today's investigator rules | 5 / 5 (mostly "TNF-superfamily ligands including LIGHT") | 1 (a hybrid with B/T cells) | 1 | 0 |
| Plain question | 1 / 5 | 0 | 0 | 0 |
| Puzzle and timing ("ask what started it and what keeps it going") | 3 / 5 | 0 | 1 | 0 |
| Starter: "a self-sustaining loop needs a starter; say what produced the first of the signal before the recruited cells were there" | 5 / 5 | **5** | 5 | 5 |

Every framing without the starter step led with B- and T-cell lymphotoxin and stopped at the loop ("CXCL13 recruits
more B cells that supply more lymphotoxin") without asking how it began; one sample argued the other way ("Sweet has
neutrophils but lacks this program, so the driver must be the lymphoid compartment"), without using that PG
neutrophils, unlike Sweet's, raise TNFSF14. With the starter step all five ranked first: neutrophil or myeloid LIGHT
(with TNF) starts CXCL13 through LTβR, and lymphotoxin from the recruited B cells keeps it going; TNF alone was the
runner-up in all five.

What this does and does not show. The model has the knowledge and the data to make the leap; a general instruction
to "ask what started it" did not trigger it, and one specific reasoning step, phrased for any disease and naming no
gene, did. The starter framing was written after seeing the scientist's reasoning on this case, so it may be tuned to
p033; it must be tried on held-out cases, and on decoys where a lymphoid-first loop is the right answer, before it
counts. It is a step to build into the puzzle stage (every proposed loop names its starter), not a rule.

**A second structural finding.** p043's difference account is empty in every run: with 22 sarcoidosis patients, no
gene puts every patient beyond every comparator sample, so the circuits were built with no difference account at all.
The full-separation scan cannot be the main entry point for larger studies (section 3, principle 2; review point 2):
donor-aware effects have to feed the puzzle. The p043 probe waits on that packet.

**The donor-aware account on p043** (built 31 October; three passes on the reviewed object in a large-memory job,
`runs/_probes/p043_account/`). The old account was 346 characters and empty. The new one finds:
- one gene that differs as a whole against both comparators: CHN1 in T cells (AUC 0.86; median 24% of cells against
  10% and 8%); no lineage or state share passes;
- in a subset of the patients, beyond every comparator sample: fibroblast CXCL13 and FDCSP in 6 of 22 (the
  lymphoid-organiser stroma the study's question is about, as on p033), myeloid CHIT1 in 6 of 21 with CCL17 and CCL18
  (chitotriosidase is a known sarcoidosis marker), and an interferon-gamma-like response (MHC class II, IDO1, GBP1/2,
  ISG15) in epithelial and neural cells;
- 369 genes set aside as likely carried over from other cells. The first pass listed T-cell genes (TRBC, CD3, GZM,
  CXCR3) "in" fibroblasts, endothelium and epithelium of the T-cell-rich patients; the filter now runs on the patients
  who carry each change, with a 10% floor because many T-cell and macrophage genes are made by under half of their own
  cells. Endothelial CSF2 (11 of 22) is still listed and is probably T-cell carry-over below that floor.
The subset tier is where personalised leads live: each gene comes with the patients who carry it, so the next step is
to ask what else those patients share.

**What M0 says to do next.**
1. The repairs (D3) are in; they would have let the p033 investigation see LIGHT. Rerun p033 on the repaired pipeline
   as the baseline arm.
2. Build the starter step into whatever generates explanations (the puzzle stage, or, in the repaired pipeline, the
   circuit hypothesizer and the upstream thread method), and test it on held-out cases and decoys.
3. Fix the p061 loss at the drawing (draw an arm's named signalling step when the arm is wired), a retention fix that
   does not depend on the conference.
4. Give studies with many patients a donor-aware difference account (pseudobulk effects across donors), so the
   puzzle has something to start from.

## 8b. M1, the conference prototype (built 31 October)

- **The conference** (`src/mechanist/conference.py`, prompts at the end of `agents.py`; `mechanist conference
  --source <run> --run-id <id> --question "..."`). Members: moderator, clinician, immunologist, tissue biologist,
  Fresh eyes (proposes from the puzzles before seeing the dossier, then holds the protected place), analyst,
  experimentalist, and the scientist. Every member gets the same system text and case packet (the question as a
  contract, the phenotype, the findings digest and check, the difference account, the raised signals, the frozen
  evidence ledger of the source run through revise, then the dossier), so the prompt cache covers it; who speaks and
  why comes last. The schedule: framing (opening, puzzles), ideas (Fresh eyes, three specialists, the moderator's
  widening question with the loop-starter step, the answer, the field set and the first disagreement), up to five
  rounds (answer, rival, close; the moderator may stop after two), the plan (experiments that at least two
  explanations predict differently, treatments, close; predictions frozen).
- **What code checks.** Every turn's structured part is applied to the live comparison and marks what it changed;
  a turn that changes nothing, or cites an id the conference does not have, is sent back once, then dropped. Lowering
  an explanation goes through `evidence_verdict` (a positive control for these patients, bench or a retrieved paper
  for the disease); without one the explanation stays, marked. Checks run as one investigation thread with the
  tools and come back as a card under the asking turn; the analyst then reads it into the discussion. The
  scientist's messages are read before every turn and answered next (by the member addressed, else the moderator);
  a question to the scientist waits up to three minutes while someone has the page open. A resumed conference
  replays its record.
- **The route.** The relay posts each new turn to the portal every two seconds over HTTPS (pinned Caddy root,
  token in `~/.config/mechanist/portal_token`, settings in `~/.config/mechanist/portal.json`), and the reply carries
  the scientist's messages; a conference is not pushed to Box as a pipeline run's live picture. Portal side:
  `Projects` branch `portal-conference` (`app/conference.py`, `app/static/conference.html`, a link in the study's
  Mechanist tab; long polling, so each turn shows within a second or two).
- **First run:** p033, from T1031's ledger, "Why do fibroblasts in PG lesions make far more CXCL13 than in Sweet
  syndrome or normal skin, and what induces it?" (job 9849435; 33 turns, 7 checks, 29 minutes; live on the portal
  from turn 13). It did not reach LIGHT, though TNFSF14 was in the difference account (neutrophils) and in the ledger
  (Q23: macrophage TNFSF14 above every Sweet and Control sample). It led with a premise challenge: CXCL13 and the
  B-cell niche as features of a microbe-exposed ulcer bed (Sweet lesions do not ulcerate), then primed stroma, an
  abortive organizer program and systemic B-cell drive; it stopped after two rounds with the split needing new
  evidence (border against base biopsies, a non-PG ulcer, fibroblasts from each disease given the same input).
  Faults to fix: the moderator aimed the loop-starter question at the B-cell loop, never at what first induced the
  fibroblast CXCL13, so the starters stayed IL-1/TNF, which the conference's own puzzle says Sweet shares; round
  turns added experiments that the plan then repeated (X1/X4, X2/X3); the biopsy-site question to the scientist was
  asked three times; checks with several parts often ended partial or unanswered. The repaired pipeline (T1031) kept
  neutrophil/macrophage LIGHT in its top circuit (5 of 5 builders), so on this case M1 does not yet match it.
- **The four fixes** (31 October): a starter step after the widening puts the loop-starter question about every
  explanation, with code's reading of each first signal against the ligands raised beyond every comparator (and,
  since, only in the cells the starter names), and the moderator ranks by start and upkeep; experiments only in the
  plan, without repeats; a question to the scientist that repeats an open one (word overlap 0.38, calibrated on M1)
  is sent back; a check of more than two sentences, 45 words, one question or with steps is sent back.
- **Rerun** (p033_conference_M1b, job 9851515; 44 turns, 8 checks, all five rounds, 37 minutes). Experiments came
  only from the plan (X1-X4, no repeats); two questions to the scientist instead of five; checks 2 answered, 4
  partial, 2 no answer (M1: 1, 4, 2). The starter step gave a starter to four of the five explanations (it skipped
  the clinician's) and produced a new leading reading: an autocrine WNT2/WNT5A, SP6/RUNX2/LEF1 fibroblast substate,
  raised beyond every comparator, that SSP3's equally collagen-rich fibroblasts lack. It still did not reach LIGHT:
  TNFSF14 (neutrophils, PG-specific) was one of 87 raised ligands and nobody went through the neutrophil list. Its
  plan does contain the experiment that would show LIGHT (LTBR-Fc in a PG explant, an LTBR agonist on patient
  fibroblasts), but reads LTBR signalling as B-cell lymphotoxin.
- **The repaired pipeline, end to end** (T1031, 5 h 26 min, retention audit 31 October): buried. Four of five circuit
  attempts raised neutrophil LIGHT, all five builders kept it, and the top circuit carries "Neutrophil → TNFSF14 →
  LTBR/HVEM → CXCL13" as a likely edge; after the dry lab the circuit's title and summary no longer name it, and no
  experiment perturbs LIGHT (the nearest tests IL-1/TNF blockade). Retention now holds; development is what fails.
- **Proposals made apart** (M1c and M1d, same code but for M1c's id bug; scored with `retention_audit --conference`):
  M1c ranked 2 of 12 (Fresh eyes and the tissue biologist each proposed neutrophil LIGHT on fibroblast LTβR, the
  latter after checking the puzzle against the raised-signals list; all four planned experiments make a prediction
  for it); M1d never (its four proposals went to activin, lymphotoxin and IL-1/TNF). Two of eight separate proposals
  reached LIGHT, against five of five leap-probe samples with the starter framing on a smaller packet (phenotype,
  dossier, difference account; no ledger). The effect is not reliable on p033, and the large ledger may be what
  dilutes it. The code was frozen here (8feba6b) and run unchanged on p061 and p043 (jobs 9860068, 9860070).
- **Held-out runs on the frozen code** (scored by `retention_audit --conference`, written before they were read):
  - **p043** (sarcoidosis, "what recruits the T cells"): ranked 8 of 10 for the exact chemokines, but its
    FIRST-ranked explanation answers the same arrival-order critique by another route: the CXCL9/CXCL10/CXCR3 loop,
    with the first CXCL9/10 made by resident dermal macrophages through an innate TNF/NF-kB or type I IFN route,
    before any T-cell IFN-g. The starter rule did its job; the scorer's gene-level match undersells it. The
    submitter's own B-cell/TLS reading came last of ten.
  - **p061** (DRESS, one patient, the submitter's own question): never. JAK-STAT is discussed in four messages and
    ranked second among treatments, but no explanation carries it, because every receiving step the conference
    tested failed (STAT5 down in IL2RB+ cycling cells, STAT3 flat in IL22RA1+/IL20RA+ cells, JAK-STAT flat in IL26+
    cells). It led instead with a TCR/NFAT, calcineurin-dependent T-cell engine, which fits this patient's recorded
    course (cyclosporine worked; steroids, etanercept, IVIG and mycophenolate did not). Kim et al. reached JAK-STAT
    from an untreated biopsy; this one was taken on cyclosporine, so the case may be unfair to a run given only the
    treated sample.

## 8c. The upstream screen before the proposals (1 November)

The conference chose among the signals the ledger had already tested. Measured on p033: in the ~148,000-character
packet, LTB appears 68 times, IL1A 45 and INHBA 28, each with worked per-sample analyses; TNFSF14 appears twice,
both times as a bare list entry, and never in the ledger (its one discussion, Q23's curated screen naming macrophage
TNFSF14, sits at character 1,073 of a 1,357-character answer and is cut at any cap). The fix (0f55a09) runs the
analyst's `upstream_screen` by code when the question asks what induces a named gene in a named cell type and posts
it as a card after the framing, before anyone proposes; plus one line of evidence policy: judge a signal per sending
cell type, with how abundant those cells are, since a whole-tissue total answers a different question.

Two replicates on p033 (F2a, F2b), same code, same question:

| | separate proposals naming LIGHT | final rank | experiments for it |
|---|---|---|---|
| M1, M1b, M1d (before) | 0 of 4 each | never | - |
| M1c (before) | 2 of 4 | 2 of 12 | all 4 |
| F2a | 2 of 4 (2 more adopted it later) | **1 of 9 (first)** | all 4 |
| F2b | 4 of 4 | 6 of 10 | none |

Invention is fixed: 6 of 8 separate proposals across the two replicates name LIGHT as the starter, against 2 of 8
before, and every explanation carrying it was proposed independently by two to four members. Selection is not.
F2a's moderator ranked it first ("the only extrinsic starter raised beyond SSP3 in the cells named"); F2b's ranked
the autocrine activin/WNT accounts first, reading "a starter raised beyond every comparator in the responding cells"
as satisfied by an autocrine signal, which it trivially is, while macrophage TNFSF14 (PG4L 5.6%, SweetPat14 19.5%
against Sweet max 3.3% on the screen) meets the same test and was never weighed that way. The next question is
selection, not invention.

**The ranking fix** (bc69016, 1 November): a starter whose sending cells are the responding cells is marked
AUTOCRINE (part of the program it is meant to start, so it needs its own cause); the live comparison lists every
explanation's starter side by side with code's reading; and before ranking, the moderator is told to compare the
leader's starter with the others' on the same test and not to call one "the only" starter meeting a test others
also meet. Two further replicates (F3a, F3b):

| | separate proposals naming LIGHT | final rank | experiments for it |
|---|---|---|---|
| F2a, F2b (screen only) | 2 of 4, 4 of 4 | 1 of 9, **6 of 10** | all 4, none |
| F3a, F3b (with the ranking fix) | 2 of 4, 4 of 4 | **3 of 11, 2 of 10** | 3 of 3, 3 of 3 |

Across four replicates every run now carries it; with the fix both rank it in the top three with experiments that
test it, where before one replicate buried it sixth with none. F3b's moderator ranked on the new terms explicitly
("E10/E7/E3 keep a non-autocrine starter raised in its sender ... E9/E1 trail as senderless/autocrine"), and its
leader is an intrinsic-substate account whose own starter line reads "no non-autocrine starter available" —
honest, and the kind of claim the plan's experiments can now separate. What still wins on p033 is a fibroblast
competence account; the conference cannot split competence from an engaged lymphotoxin route in these data, which
is what its frozen experiments are for.

## 9. Decisions needed

- **Treatment recommendations.** AGENTS.md says therapeutic text is never a recommendation for a patient. If the
  output is to inform a specific patient's treatment, that rule changes, with clinician sign-off and labelling, and
  possibly IRB or clinical-decision-support review. Until decided, the plan ranks treatment hypotheses for the
  treating clinician.
- **Cases.** Which lab patients have known treatment responses or bench results that can serve as unpublished
  benchmark cases.
- **Reviewers.** Who besides you reviews the blind comparisons.
- **Population reference.** Which public skin atlases to map patients onto (for example healthy, atopic dermatitis
  and psoriasis skin from Reynolds et al., Science 2021), and whether data on neutrophilic dermatoses exists.
- **Budget.** Model time for the diagnostics and the comparison, which run on the lab's Claude seats.
- **The portal.** The web app runs on the lab machine (`sati`, FastAPI under Caddy); who builds the group-chat page
  there, and whether to use the direct HTTPS route or Box polling (section 4a).
- **Baseline.** Commit the 31 October evidence work (preflight, policy, controlled re-ranking) as the pipeline the
  conference is compared against, with the four queued benchmark reruns as its pre-policy reference.

## 10. Risks

- **Invented mechanisms.** Allowing missing causes invites confabulation. Answer: every assumption is tagged, every
  explanation must predict something beyond the data used to build it, and the comparison rewards distinctive
  predictions, not elaborate stories.
- **Cost.** Conference rounds are model calls. Answer: the budget is part of the comparison, and rounds stop when the
  next step needs new evidence.
- **Judging by taste again.** Answer: blind review by more than one scientist, the diagnosis-only arm, decoys, and the
  prospective experiment as the score that cannot be argued with.
- **A chat that performs instead of reasons.** Agents that sound like colleagues can still say nothing. Answer: a
  message is posted only with its change to the comparison, and the blind review judges the plan, not the tone.
- **The scientist steering the answer.** A live participant can lead the team to their own idea. Answer: a steer is
  weighed, never obeyed against the data; the run records which conclusions moved after a message from you; the
  comparison arms run without you.
- **Overfitting to p033.** Answer: p043 and p061 in every milestone; p033 is where the prototype starts, not where it
  is judged alone.
