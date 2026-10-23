# Mechanist in plain terms

Mechanist takes one finished single-cell skin study and asks: **what disease mechanism best explains what we see in
these cells, and how would we prove it?** It answers with a small set of competing mechanisms (circuits), the
experiments that would tell them apart, and the treatments each one suggests. Every claim on the page points to the
data query or the paper it rests on.

It is a research tool. Nothing it writes is a recommendation for a patient.

## What goes in, what comes out

**In:** a reviewed study from the pipeline (skinpipe): the cell atlas, the disease vs comparison groups (for example
PG vs Sweet vs healthy skin), and the reviewed cell-type labels. Mechanist only reads the study; it never changes it.

**Out:** a website for the study with four views.
- **Overview:** the leading circuits, drawn cell to cell, with how each produces the disease.
- **Experiments:** for each circuit, a sequence of bench experiments, in the order a lab would run them.
- **Treatments:** drugs that would break a step of a circuit, sorted by evidence, marked broad or specific.
- **Reasoning record:** every question asked, every data query run (re-runnable), every review.

## Who does the work

Mechanist is a team of AI agents with fixed jobs, plus ordinary code that does everything code can do.

| Role | Job |
|---|---|
| **Code** | Loads the data, computes the differences between groups, runs every data query, checks every citation, drops claims with no evidence, ranks experiments and drugs. |
| **Literature agent** | Writes the disease dossier from published papers: what the disease looks like and what is known about its causes. |
| **Specialist panel** | Five experts (tissue, adaptive immune, innate immune, clinical pathology, a data sceptic) each propose mechanisms independently. |
| **Investigator** | Asks focused questions of the data (where is this gene, who makes the signal, who has the receptor, does it differ from the comparators) and answers from tool results only. |
| **Critic** | Reads the current model and asks the questions it has not answered. |
| **Circuit builder** | Turns the verified pieces into whole cell-to-cell circuits that end at the disease. |
| **Principal investigator (PI)** | Reviews each stage before the run moves on, and sends work back when it is not good enough. |
| **Experimentalist, pharmacologist** | Design the experiments and find the drugs for each circuit. |

Agents never talk to each other directly. Each one reads the records the previous stage wrote and writes its own.

## The run, step by step

1. **Read the study** (code). Load the data and compute what differs between the disease and the comparators.
2. **Dossier** (literature agent, PI review). What is known about this disease, item by item (D01, D02, ...).
3. **Do we see it?** (investigator, PI review). Check each dossier item against this study's cells.
4. **Propose** (panel). Candidate mechanisms from each specialist; the PI merges them.
5. **Scout** (literature). For each proposed link, is it supported in published work?
6. **Investigate** (investigator, several rounds). Test each mechanism step against the data, following up on what
   each answer raises.
7. **Critique and chase** (critic, investigator, PI). Find the gaps and go back to the data until the PI is
   satisfied.
8. **Evidence ledger.** One record of every link with its evidence, and which disease features it explains.
9. **Circuits** (circuit builder, PI review). Assemble the verified pieces into two to four competing circuits.
10. **Step cards.** One card per circuit step: sender cell, signal, receptor, receiving cell, effect, evidence.
10a. **Dry-lab completion** (computational analyst, PI review). Every analysis of this dataset the run named but did not
    do (missing links, decisive observations the data can make, "untested" notes, the PI's demands) is run now with the
    full data toolset, before anyone plans lab work.
11. **Experiments** (experimentalist, PI review). A plan per circuit; each experiment says what it would show.
12. **Treatments** (pharmacologist, PI review). Drugs for circuit steps and cell types, checked against a drug
    database.
13. **Novelty and publishability** (senior author, PI review). Code searches every piece of the circuits (whole
    circuits, links, genes) with and without the disease; the senior author grades what is already published, what
    is new as a whole, the publishable claims and the experiments a paper would need.
14. **Website** (code). Published to the study's report on the portal.

A run takes a few hours on one compute node. Each stage saves its output, so a rerun only redoes stages whose inputs
changed.

## How it keeps itself honest

- **Evidence is graded, not voted.** Each link is tagged observed (seen in this data), likely, analogy (known
  elsewhere), or speculative. Code downgrades a tag that its citations do not support.
- **No p-values with two samples.** Tools report whether every disease sample sits above or below every comparator
  sample, and how many cells that rests on.
- **Artefacts are checked.** Sequencing depth, ambient RNA and platform differences are tested before a difference
  counts.
- **Prompts are generic.** No prompt names a disease, gene, pathway or drug, so the agents cannot be steered to an
  expected answer.
- **Everything is recorded.** Every model call, data query and literature search is logged and can be re-run.

## The known weakness: circuits vary from run to run

The data checks are reproducible, but the circuit step is not. The circuit builder runs three times independently
(three attempts) and the results are merged. The attempts usually find the **same pieces** (arms) but **join them
differently**, so the merge can pick a different story each run. And earlier stages explore in different directions,
so one run may never ask about a piece another run found.

## What is being tested now (not yet in production)

These changes live on the `arms` branch and publish nothing until reviewed.

- **Coverage check** (code). Before the circuits, code lists the biggest differences in each cell type and sends the
  investigator back to any the run never examined. This stops a run from missing a piece by chance.
- **Pooling.** The circuit step also reads the attempts from earlier runs of the same study, so a study run three
  times has twelve attempts to agree over, not three. It reads those runs' saved files in place; nothing is copied,
  so it costs no extra storage.
- **Arms merge.** Keep every piece (arm) that at least two attempts found. Pieces that do not connect stay in the
  same hypothesis as parallel arms, rather than being dropped or demoted. Alternative hypotheses differ in their root
  or in how the arms are wired.
- **Split circuit building.** Instead of one agent doing everything, a curator lists the arms, a builder wires them
  into stories, code checks every cell-to-cell link on three legs (the sender makes the signal, the receiver has the
  receptor, the receiver shows the response), and a critic sends it back until the story is complete and logical.
- **Planned next:** the critic becomes the PI for this step and also judges the science, with a check of each link
  against known ligand–receptor and pathway tables and a literature agent for links those tables do not cover.

## Where to look

- `docs/ARCHITECTURE.md`: the full design and its history.
- `docs/LIVE.md`: talking to a run while it is going.
- `docs/VERSIONS.md`: how a study's published versions are kept.
