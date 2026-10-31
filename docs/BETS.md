# Bets: an agent that makes calls and can be wrong

Status: design, 2026-10-26. Revised 2026-10-31: probabilities and calibration scoring are dropped. A bet is the
top-ranked hypothesis, why it ranks first, what would kill it and the cheapest test, with ranked runners-up kept live.
Forcing a number pushed agents to turn weak evidence into strong disbelief (146 of 167 demotions across eight studies
rested on a weak test), and scoring against bench outcomes would judge the tool by a lab's throughput. Quality is
checked instead by rediscovery: known-answer cases the run must rank in its top three and never kill
(benchmarks/rediscovery). Sections below that rely on `p` or calibration are superseded.

Decided 2026-10-31, after review:
- **Rank and standing are kept apart** (revised later on 2026-10-31; `agents.EVIDENCE_POLICY`, every stage). Only
  the researcher's bench results (`lab_results`) or a retrieved paper change whether a link stands (reject, set aside,
  rule out). A negative from this data lowers rank only with a positive control: a cited result in which the same
  measurement detects the response where it is expected; without one it is "not distinguished". Support in the data
  raises rank, labelled with what it rests on. (The first version, "the data never demote", left support able to
  accumulate while no result could lower a hypothesis.)
- **Bench notes:** the bench step is taken as true; the run checks only whether it applies in this tissue (source and
  receptor present), and says "not shown in this tissue" when it does not.
- **Stop rule** (`stop_rule: rank`, replacing the value-of-information rule): a PI review of the chase, circuits,
  dry-lab or refine stage is progress when the ranking of readings changed (a reading moved, came in or went out;
  rewording does not count) or a test was run that splits two readings (in the dry lab, a test that bears on two
  circuits with different outcomes; in the chase, a newly settled causal step stands in). Reviews without progress
  close the stage (`no_progress_limit`), under the existing caps.
- **Rediscovery** has two tiers, reported apart: `dont_kill` (circuits kept, the stages after them rerun) and
  `discover` (everything after the findings rerun, no bench note, source paper excluded, no pooling). A mechanism is
  a set of circuit edges, matched on the edges' fields, never on titles or summaries. p033 is held out: it is the
  study the prompts were tuned on. Cases to add: 8-10 public skin studies whose mechanism a later paper proved.
- **Counterweight:** rediscovery only penalises losing a known answer, so a run that keeps everything alive passes.
  The guard is a blinded read by the study's scientist: code renders each version's top three hypotheses and their
  tests in one neutral format, in random order; the scientist picks the list they would rather test and flags any
  they would discard. (Not built yet.) Builds on ARCHITECTURE.md (the staged workflow) and VERSIONS.md (refining after new input).

## The problem

Mechanist is built to avoid being wrong, and it succeeds by saying less. Every pressure in the workflow points the
same way:

- **Every objection kind penalises claiming too much.** `overreach_level`, `unsupported_step`, `not_specific`,
  `small_n`, `alternative`, `confound`. None penalises claiming too little. An agent learns that the safe move under
  review is to retreat to what is already shown.
- **Consensus filters out the bold reading.** Circuits are drawn from links most builders chose (0.4.1). A reading
  only one builder found is listed under the circuit, not drawn, even when it is the one worth testing.
- **"Uncited claims are dropped"** treats a labelled hypothesis like a factual error. The rule is right for facts and
  wrong for bets.
- **Progress is counted as new tests.** The PI gate keeps a stage open while reviews bring new tests or predictions,
  and the chase counted a newly opened step as progress. The uncapped chase ran fifteen rounds without its depth
  score moving. Running another analysis is always available and always looks like work; committing to a view never
  counts.
- **A version replaces, it does not update.** When new input arrives, refine returns new circuits. Nothing records
  that a reading was held at one strength and moved to another, or why. Reversals look like the model was wrong
  before, so the cheap defence is to never hold a strong view.
- **`confidence` is free text.** It cannot be scored, compared across versions, or checked against what the bench
  later found.

The result is the behaviour a scientist experiences as unhelpful caution: every possibility listed and weighted
equally, conclusions that end in "the data cannot say", and new analyses offered in place of a view. A session on a
study with three patients showed the same pattern in a human-facing assistant, and it was the scientist, not the
assistant, who supplied each step that moved the work forward: that an early lesion might show the order of events,
that the decisive comparison was a chronic wound that never becomes the disease, that the patients had to share a
programme rather than a gene. An assistant whose job is to propose mechanisms should have proposed those.

## The idea in one paragraph

Every circuit becomes a **bet**: a committed reading with a probability, the observation that would kill it, and the
cheapest test that could. The bet is stated **before** tools run, and tools are spent trying to kill it, not to
postpone it. One builder's job is to argue the strongest reading the others did not reach, and its best reading is
always drawn. The PI can object to a hedge as well as to an overreach. Each bet's probability moves with each result in
a **belief ledger**, so a reversal is a visible, justified update instead of a silent replacement. When the bench
reports back (VERSIONS.md), Mechanist is scored on **calibration**: a bet held at 30% that turned out wrong was a good
call; a run that never commits cannot be scored at all, and ranks below one that does.

## Facts and bets are different objects

The hard rule stays for facts: a statement about this data needs a result or finding id, a statement about the
literature needs a checked citation. A bet is a different object with its own requirements:

| | Fact | Bet |
|---|---|---|
| Says | what the data or literature show | what we think is going on, beyond what is shown |
| Needs | a result id or a checked citation | a probability, a kill criterion, a cheapest test |
| Wrong when | it misstates the evidence (dropped by code) | the kill criterion is met (scored, not dropped) |
| Shown as | evidence | the lead of the page |

A bet may rest on facts, and its links keep their evidence grades (bench, refuted, observed, likely, analogy,
speculative). What a bet adds is commitment: how likely the whole reading is, and what would end it.

## Data model

`Circuit` gains:

```python
p: float                    # probability the reading is substantially right, 0-1, the author's own number
kill: list[dict]            # [{"observation": str, "in_this_data": bool, "test": str}] what would end it
cheapest_test: str          # the single test with the most information per unit cost
contrarian: bool = False    # drawn from the contrarian builder (below)
```

`confidence: str` stays for prose, but `p` is what code reads. A new record, `BeliefUpdate`, one per change to `p`:

```python
class BeliefUpdate(BaseModel):
    circuit: str                # circuit title (stable across versions)
    stage: str                  # where it moved: circuits, drylab, refine, ...
    p_before: float
    p_after: float
    because: list[str]          # result, finding or X ids that moved it
    reason: str                 # one sentence
```

`belief.jsonl` in each run folder holds the ledger; a version inherits its parent's ledger and appends to it.

## Stage changes

**1. Bet before tools (circuits, chase, drylab).** The builder's first turn, before any tool call, states its bet:
the reading, `p`, the kill criteria and the cheapest test. Its tool calls must then name which kill criterion each
one tests. Code checks both: a builder answer without a prior bet, or a tool call that tests no stated criterion, is
an objection. This turns tool use from exploration into attempted falsification.

**2. The contrarian builder.** One of the five builders gets a different brief: produce the strongest reading that
contradicts the others' likely consensus, held to the same evidence rules. Its best circuit is always drawn, marked
contrarian, with its own `p` and kill criteria, whatever the vote. If the vote later agrees with it, the mark is
dropped. This is the protected slot for the call a majority would filter out.

**3. Two new objection kinds.** `no_commitment`: a stage answer that lists possibilities without ranking them, gives
every circuit the same `p`, grades every link speculative, or ends without a bet. `not_falsifiable`: a circuit whose
kill criteria could not be observed by any test, or whose predictions do not differ from the next circuit's (the
refine stage already objects when circuits "make no prediction that would tell it apart"; this makes it general).
The PI may raise both, and code raises `no_commitment` when every circuit's `p` is within 0.1 of the others.

**4. A value-of-information stop rule.** Before another tool call in the chase or a gate round, the agent states
which bet it would move and by roughly how much. A call expected to move no `p` by more than a set amount (config
`voi_min`, default 0.1) is not run, and the stage commits. Gate progress counts **`p` moved by evidence**, not tests
opened, so a stage that keeps testing without changing any belief closes as stalled.

**5. The belief ledger in refine.** Refine reads the parent's bets and returns, for each X item, which bets it moves
and to what `p`, with the ids that moved it. A circuit dropped in a version is a bet whose `p` fell below a floor, and
the ledger says which item did it. Large moves (above 0.3) need a written reason the PI reviews.

**6. A confound sheet before circuits.** Code builds, per sample: treatment and timepoint (from the study's
metadata), platform and pipeline settings (chemistry; intronic-read fraction where Cell Ranger reports it), a
handling-stress score, ambient contamination from lineage markers out of place, a long-gene bias test against the
reference group, and donor identity from genotypes where reads exist (two samples from one donor must be known before
they count as two patients). Every unknown becomes a named risk the builders must address in their kill criteria,
and a short list of questions goes to the scientist through the live inbox (LIVE.md).

**7. The counterfactual comparator.** Before circuits, the investigator names the closest condition with the same
insult and a different outcome (the wound that heals, the infiltrate that resolves), and the findings stage pulls it
from the study's groups or the lab's other data when it exists. Bets must say what they predict there.

## Scoring: calibration, not being right

When a version brings bench results (VERSIONS.md), code scores each bet that a result bears on: Brier score on `p`
against the outcome (refuted 0, bench 1, mixed 0.5, inconclusive not scored). Per run and over time:

- **calibration**: of bets held at about 30%, did about 30% hold;
- **commitment**: share of circuits with `p` outside 0.3-0.7, and share of runs whose top bet differs from the
  consensus reading;
- **information**: how much each bench result moved the ledger.

A run with well-calibrated, committed bets ranks above one with cautious, uniform ones, even when the cautious run had
fewer wrong calls. This is the incentive that makes being wrong safe.

## The page

The first thing on the overview: **"Our bet"** — the top circuit's reading, its `p`, what would prove it wrong, and the
cheapest test. Then the contrarian bet beside it. Evidence, circuits and experiments follow. The Reasoning view shows
the belief ledger as a timeline: each bet's `p` across stages and versions, with the result that moved it.

## How we will know it worked

On studies with bench results already in (p033 v2), rerun the circuit stage with and without bets and compare:

1. Do the bets commit? Spread of `p`, share of non-consensus top bets, share of answers the PI marks `no_commitment`.
2. Are the kill criteria testable, and is the cheapest test cheaper than the plan's first experiment?
3. Calibration against the bench results the study already has.
4. Blinded reading by the study's scientist: which run proposed the hypotheses worth testing.

## Not in this step

- Scoring across studies (one calibration curve for Mechanist as a whole) waits for enough bench results.
- Asking the scientist questions mid-run beyond the confound sheet.
- Changing the evidence grades on links; bets sit above them.
