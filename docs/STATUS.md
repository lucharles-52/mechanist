# Mechanist status, 2026-11-03

This file holds the open threads collected from every Mechanist session before they were archived. Rules live in
SPEC.md; this file lists only work and decisions still pending. Delete an item when it is done.

## Code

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

1. Merge `no-weak-demotions` to main, once the discover reruns are scored.
2. Rerun p061 from the findings stage: superseded by SPEC S7, whose clean reruns run every case from load.
3. Run the GPU recluster of the p033 T-cell and myeloid compartments. Revision 2 collapsed T cells to 4 clusters,
   and five compartment reviews are owed after it.
4. Publish p043 v4 (`runs/p043_drylab_v3.v4/`, macrophage W8/W9), or keep it as a candidate. Its circuits have not
   been redrawn, and circuit 1 still merges CHIT1 and SPP1.
5. Seven back-updated studies each have a circuit review candidate waiting (`backupdate.py approve/reject`), and
   their owners have not been emailed. The p045 email stays held.
6. `check_coherence`'s cap of 9 players: keep it or recalibrate. Five published circuits now exceed it.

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
