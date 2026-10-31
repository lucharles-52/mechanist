# Mechanist releases

Every run records the version and the exact code that built it (`runs/<run>/code.json`, and a `code` event in
`events.jsonl`); every page says "Built with Mechanist <version>" in its footer. Runs made before 0.4 carry no stamp.

## Unreleased

- **Circuit drawing keeps the named JAK-STAT step, and is calmer** (SITE_VERSION 5).
  - A wired arm's step that names the signalling inside its receiving cell (JAK1-3, TYK2 or STAT1-6, after the
    route's first arrow) is drawn when no drawn step between those two cells names JAK-STAT; it never adds a cell or a
    pair of cells (`arms.spine`). p061: the mregDC arm's "IL-15 → IL2RB/IL2RG-STAT5" becomes step 4 of the lead
    circuit and T cells read JAK1/3→STAT5; the retention audit's p061 JAK-STAT case goes from dropped to secondary on
    the redrawn run (`runs/p061_Patient_multi_V04_jak2v4_redraw`). Published studies get the rule by
    `scripts/redraw.py` (no model calls); the circuits stage number is not bumped.
  - Signalling named inside one cell type, or a STAT named with no listed receptor, is drawn on that cell; a link
    naming STAT5 over IL2RB and IL6R reads JAK1/3→STAT5, not JAK1/2/3→STAT3/5.
  - Figures: cells evenly spaced on a clock face from 12 o'clock; steps refuted at the bench are listed with the
    steps, not drawn (a cell left with none goes too); arrows labelled with the signal only (the receptor is in the
    step's detail); the figure opens with nothing highlighted or faded.
  - Fixed: after a redraw, cards and open questions made before it follow their own steps. The published p061 page
    showed the IL-18 card on the IFN-γ step and the fibroblast card on the keratinocyte step; the p044, p047 and p057
    redraw pages showed cards of unrelated steps (those steps now show none). `scripts/redraw.py` reads a version's
    circuits through its rerun chain and refuses a folder that is not empty; `build_site.py --cache DIR` builds a
    preview that writes nothing into the run.
- **A difference account for studies with many patients.** The account (and the coverage check and the agents'
  `lineage_changes`) asked for every disease sample beyond every comparator sample; with 22 sarcoidosis patients that
  never holds, and p043's account was empty in every run. With at least 5 samples in the disease and a comparator,
  it now also lists lineage shares, state shares and genes that differ between the groups as a whole (Mann-Whitney
  across samples; false-discovery rate below 0.05, AUC at least 0.75 and medians at least 5 points of % expressing
  apart, against every comparator), and genes beyond every comparator sample in a subset of the patients (at least 3
  and 20% of them), the leads for patient-specific mechanisms. Samples count once each; no donor pairing is assumed
  (none is recorded for p043). Genes another cell type makes far more, in the patients who carry the change, are set
  aside as likely carry-over and counted. Small studies keep the every-sample rule alone. On p043 the account went
  from empty to one whole-group gene and subset leads including fibroblast CXCL13/FDCSP and myeloid CHIT1.
- **Inducer threads see the senders** (REBUILD.md, M0 D3). The upstream screen now lists every candidate sender first,
  ranked, with each cell type that also raises the ligand, before its long TF and receptor lists: a thread sees only
  the first 3,500 characters of a result, and on p033 the old order put LIGHT (fifth of 34 senders, at character
  4,659) past that cut, so the analyst read only "LTB from B cell". Truncation now names the list items it cuts.
  Every question about what causes something gets the list of signals the disease raises beyond every comparator,
  with the cell types that raise them (on p033: "TNFSF14 (Neutrophil)"), whatever tools the thread calls.
- **Retention audit** (`scripts/retention_audit.py`, `benchmarks/retention/cases.yaml`): where an idea a human
  reached appears in a run's records, stage by stage, and whether it survives (never, dropped, buried, secondary,
  kept), from structured records only.
- **Leap probe** (`scripts/leap_probe.py`): one model call per sample, three framings, the same case packet; counts
  how often an idea is reached and saves every answer.
- **One evidence policy, in every stage that judges evidence** (`agents.EVIDENCE_POLICY`): rank and standing are kept
  apart. Support from this data raises rank, labelled with what it rests on. A negative result from this data lowers
  rank only with a positive control (a cited result in which the same measurement detects the response where it is
  expected); without one it is "not distinguished". Only bench results or a retrieved paper reject, set aside or rule
  out. Read by the investigators, the PI gates and critic, the evidence ledger, the circuit hypothesizer and builders,
  the dry lab, ruled out and the answer; checked by code where verdicts are recorded: thread verdicts on inducers and
  roles gain `not_distinguished`, `basis` and `control` (a data-only "rejected" reads "weakened" with a control, else
  "not distinguished"); the ledger's "contradicted" needs a paper or bench results (else "set aside"); a dry-lab
  "against" needs a control (else "neutral"); ruled out gains "weakened" (argued against here, still a candidate).
  A control belongs to one claim and names the result that detects the response (`id`), what and where (`shows`),
  and how we know the signal acts there independently of that result (`known_by`; a control that vouches for itself
  is circular and refused). A ledger link set aside on data needs such a control too: leaving a link out on an
  uncontrolled negative is objected to whatever it is called ("editorial" set-asides stand). **Controlled negatives
  now move the ranking:** the dry-lab regrade may re-order the circuits, and code accepts a swap only when a test
  supports the circuit moving up and not the other, or a controlled test went against the one moving down; the
  circuits are renumbered (each keeps `rank_before_drylab`), the read-out follows, and the experiments, treatments,
  novelty and the answer read the new order.
  The best-guess ladder puts a perturbation first and weighs relevance to this tissue apart (it had ranked a
  within-sample association above published work). The investigators' rule that an absent pathway footprint "argues
  against every candidate that signals through it" now needs the footprint to show where that pathway is known to act.
  Best-guess bars on the interpretation page ran the wrong way (rung 5, plausibility, was longest); fixed.
- **Preflight** (`mechanist/preflight.py`): before the first stage (and in `run_stage.py`), a run checks the five
  knowledge tables, the literature cache and the study root, and stops with the fix named if one is missing; it writes
  `preflight.json`: resolved config, stages, code, knowledge tables (path, size, columns, sha256), model settings,
  package versions, and the study's files once loaded. A table that lacks the columns the code reads, or has no rows,
  stops the run; an empty literature cache is created (normal on a first run). Warns on the classic workflow or the pre-0.4 merge. Prompted by four
  benchmark reruns that ran on 2026-10-31 with no knowledge base (a worktree has no `kb/*.csv`).
- **Template** (`configs/skinpipe_template.yaml`): the run settings of `configs/request_base_claude.yaml` (staged
  workflow, 0.4 circuit settings); the model stays local by default (AGENTS.md). A test keeps the two in step.
- **Benchmark jobs run from a frozen copy of the code**, taken when `rediscovery.py plan` writes them (as
  `run_mechanist_study_frozen.sh` does), with the knowledge tables copied in. Each copy records its own identity in
  `.code_identity.json` (a sha256 over its code, configs and tables, plus each table's sha256), which the code stamp
  and `preflight.json` carry, so a copy with uncommitted edits is still named exactly. (`.snapshot` is reserved on
  this storage.)
- The seat-reset test used "now" and assumed the next reset is under 24 hours away, which fails the day clocks go
  back; it uses fixed instants.
- **The data never demote; bets without probabilities.** With one or two disease samples, no test in this data lowers
  a circuit edge or rules a link out, however direct: the regrade keeps every edge a test went against, and "ruled
  out" needs the researcher's bench results or a retrieved paper (`test_kind` bench or literature; else "not shown",
  and the claim stays a candidate). The dry-lab read-out still grades each test `direct` or `weak` (correlational,
  under-powered, over-controlled, specificity-only, rare transcript); an edge raised on weak tests says so in its note. Probabilities are
  gone (and with them the `no_commitment` objection): each answer is the top-ranked bet, why it ranks first, and one
  or two runners-up with the test that splits them. An answer in this data never removes a wet experiment. A sentence
  citing a result id the run lacks is dropped. New config `lab_results`: the researcher's own bench work, read by every
  agent as bench evidence. Prompted by an audit that found 146 of 167 demotions across eight studies rested on a weak
  test (2026-10-30).
- **Stop rule: the ranking, not new tests** (`stop_rule: rank`, default; `evidence` keeps the earlier rules). The PI
  loops of the chase, circuits, dry lab and refine count a review as progress only when the ranking of readings
  changed or a test split two readings; naming more tests is not progress.
- **Rediscovery benchmark** (`scripts/rediscovery.py`, `benchmarks/rediscovery/cases.yaml`): tiers `dont_kill` and
  `discover`, reported apart; mechanisms matched on circuit edges; discover reruns are blinded (no bench note, source
  paper excluded, no pooling). Baseline on the published runs: 0 of 2 dont_kill (p033: LTA inducer ruled out, N19),
  0 of 2 discover (not blind; p061's circuits carry no JAK-STAT edge into T cells).
- **Per-cell annotations and copy-number tumour calls.** `runs/annotations/<study>/*.tsv` joined onto the cells;
  tools `cell_annotations`, `annotation_contrast`, annotation-gated `state_markers`; `scripts/cnv_numbat.py` makes
  allele-aware copy-number tumour calls for any study with Cell Ranger BAMs, with artefact rules.
- **Back-update** (docs/BACKUPDATE.md). Per-stage code versions (`stage_versions.py`) recorded with every output; when
  main changes, a git hook queues one Slurm job that brings every published study up to date: stages after the
  circuits rerun and publish automatically as a new version, circuit-changing stages build a candidate for review,
  page-builder changes rebuild the page. `backupdate.py status | approve | reject | rollback`.

- **Stage 7a, dry-lab completion** (docs/ARCHITECTURE.md). After the step cards, code collects every analysis of this
  dataset the run named but did not do (missing links, decisive observations the data can make, "untested" notes,
  the PI's demands); the analyst triages each, every test runs with the full data toolset, a read-out says what each
  found for each circuit, and the PI reviews. The experiment stage gains `covary` and `compute` and may no longer plan
  lab work for a link the data answered unless it says what it adds beyond that answer. `covary` takes `control=`
  (partial correlation).
- **Circuits regraded by the dry-lab tests.** Each edge a test bears on gets a new status and note, summaries that
  said a test was unrun state its result, under code checks; every later stage, the report and the site use the
  regraded circuits.
- **Tools run rather than refuse.** The analysis stack (scanpy, sklearn, statsmodels, decoupler, liana, pydeseq2, …)
  is installed for every run and importable in `compute` (now 15 minutes, 64 GB); literature queries are cleaned, not
  rejected; tool and argument aliases; `lineage_changes` runs on the samples that have the cells; `state_markers`
  takes gene-defined groups; per-sample metadata (platform, chemistry, % intronic reads) via `sample_metadata` and
  `gene_profile(stratify=...)`.
- **Group rank test beside per-sample overlap.** Per-sample tools (gene_profile, lineage and state shares) add a
  two-sided Mann-Whitney test with both medians when the case and the other group each have at least 5 samples, so
  "overlaps" no longer reads as "no difference" for groups that differ as a whole (p043: T-cell LTB).

- **Stage 10, novelty and publishability** (docs/ARCHITECTURE.md). After the treatments, code searches every piece of
  the circuits (whole circuits, links, genes) with and without the disease; a senior-author agent grades what is
  published, what is new as a whole, the publishable claims, recent work and a publishability verdict; code checks
  every citation and verdict; the PI reviews. Shown in `report.md` and in a new "What's new" view on the website.
- Literature results carry Europe PMC's total hit count, and `literature_search` takes `since=YEAR`.

## 0.4.1 (2026-10-21)

0.4's method with the fixes made while rebuilding the studies on it. Every published page (p033, p044, p047, p057,
p061) is built with 0.4.1 from evidence gathered by 0.4 runs; its footer names both.

- **Chase capped at 5 rounds** (was 4). The evidence behind the current pages was gathered with 4; new runs use 5.
- **Circuits drawn from majority links only.** Each link is its own step (links within one cell kept); links half
  the builders or fewer chose are listed under the circuit, not drawn; the driver and effector arms' steps are used
  only when no link covers them. `circuit_view: spine` is now the default.
- **Cell names mapped to the data's lineages** before every check and in the drawing; a bare "Myeloid" lineage is
  drawn as myeloid cells (it was a dashed box).
- **JAK-STAT step drawn where the run named it:** when a link's receptor uses a JAK-STAT pair and the run's own text
  for the link names the kinase or STAT, the receiving cell carries it (e.g. JAK1/2→STAT1). Steps known only from
  receptor biology are not drawn.
- **A failed curator or builder stops the run** instead of falling back to fewer attempts.
- **Blinding:** `literature_exclude` lists PMIDs the literature tool never returns, so a replication cannot read its
  own source paper.
- **Footer:** "Built with" names the version that built the page, then each run it reads and that run's version.
- **Tried and dropped** (docs/tests/0.4.1_rubric.md):
  - *Uncapped chase.* On p033 the PI's depth score for every core link stayed at 3 of 7 (co-occurrence) from round
    2 to round 15; on p061 it did not pass the capped run. The extra rounds tested rivals and corrected overclaims,
    and the run never stopped on its own, because opening a new step counted as progress.
  - *One author's circuit* (`circuit_view: attempt`, kept as an option). It read cleanly but dropped voted core links
    (p033: CXCL13 → CXCR5 and the B/plasma arm; p061: the gamma-chain axis), 5 of 7 rubric items on each.
  - *Simple drawing* (`build_site.py --simple`, kept as an option): main path only, one label per arrow.

## 0.4 (2026-10-21)

The circuit step was rebuilt after a test grid showed that circuits changed from run to run (docs/ARMS.md;
`runs/grid`, the side-by-side page of 21 October).

- **Coverage check.** Before the circuits, code lists each cell type's clearest differences and sends the
  investigator back to any the run never examined. The chase stops after 4 PI rounds.
- **Pooling.** The circuit step reads the attempts of earlier runs of the same study with the same phenotype as well
  as its own three. A first run, with nothing to pool, makes five attempts.
- **Role-split synthesis** (`merge: synthesis`). A curator lists the arms (verified pieces) across the attempts; five
  builders independently wire them into readings with a named driver and a final effector that directly causes an
  observed feature; code keeps the builder run closest to the majority and records how many builders chose each link;
  code checks every link (signal in the sender, receptor on the receiver, response in the receiver; curated
  ligand-receptor pair; literature, graded with a quote); the PI judges the story and the science, at most twice.
- **Readings ranked by plausibility,** not by how little they claim; one negative test lowers a link's confidence
  without unlinking it.
- **Observed phenotype only.** A study's description separates what was observed in its patients from the typical
  features of the candidate diagnoses; circuits end in observed features.
- **Circuits drawn as cells** (`circuit_view: spine`): one arrow per pair of cell types, carrying its signals; steps
  inside a cell are notes on that cell; arms with no link to the circuit's cells are listed beside it. Each arrow
  says how many builders chose it; steps the builders disagreed on are marked contested.
- **Pages:** "Starts with / Ends in" and a plain-language account on every circuit, an About view, and the version
  stamp.

## Before 0.4

Circuits by a vote on whole circuits over three attempts (`merge: circuits`). Pages built before 21 October.
