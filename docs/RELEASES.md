# Mechanist releases

Every run records the version and the exact code that built it (`runs/<run>/code.json`, and a `code` event in
`events.jsonl`); every page says "Built with Mechanist <version>" in its footer. Runs made before 0.4 carry no stamp.

## 0.4.1 (2026-10-21, under test)

- **Chase capped at 5 rounds** (was 4 in 0.4). An uncapped chase was tried and stopped: on p033 the PI's depth score
  for every core link stayed at 3 of 7 (co-occurrence) from round 2 to round 15, and on p061 it did not pass the capped
  run. The extra rounds only tested rivals and corrected overclaims, and the run never stopped on its own, because
  opening a new step counted as progress. The coverage pass stays.
- **The vote decides; one author's circuit is shown** (`circuit_view: attempt`). Curator (three runs), five builders
  and the PI work as in 0.4, but only to decide which mechanism wins and which links recur. For each voted reading the
  page shows the run's own attempt circuit that best carries it, as its author wrote it. Links most builders chose
  that the circuit leaves out are listed under it ("also supported"); contested steps are noted.
- Since 0.4: a failed curator or builder stops the run; cell names mapped to the data's lineages before each check;
  links drawn one per step, majority links only.
- Test plan and rubric: docs/tests/0.4.1_rubric.md.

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
