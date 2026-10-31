# Mechanist releases

Every run records the version and the exact code that built it (`runs/<run>/code.json`, and a `code` event in
`events.jsonl`); every page says "Built with Mechanist <version>" in its footer. Runs made before 0.4 carry no stamp.

## Unreleased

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
