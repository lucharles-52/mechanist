"""Orchestrator: a fixed state machine with fingerprinted, resumable stages.

multi:  load -> findings -> generate -> verify_r0 -> investigate -> synthesize -> critique -> chase -> revise -> report
single: load -> findings -> single   -> verify_r0 -> investigate -> synthesize -> report

The investigation is a bounded loop: the investigator asks typed questions with tool calls, code runs the tools, the
investigator answers and asks follow-ups. Code keeps a list of questions that may not be skipped (investigate.py).
In multi mode an independent critic reviews the integrated model and poses new questions, which are chased with the
same tools before the model is revised. Single mode has the same tools, rounds and required questions but no critic.

Each stage writes <stage>.json and records a fingerprint of (stage, code/prompt version, config, upstream
fingerprints) in state.json. A rerun skips stages whose fingerprint is unchanged; LLM calls are additionally cached
by request hash, so an interrupted stage resumes without repeating finished calls.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, model_validator

from mechanist import agents, cellfig, report
from mechanist import build, decide, live, stage_versions, versions
from mechanist import findings as fnd
from mechanist import investigate as inv
from mechanist.adapters import p033, skinpipe
from mechanist.adapters.base import LoadedStudy, group_order, lineages_from_cells
from mechanist.findings import digest_line
from mechanist.knowledge import KB_DIR, KnowledgeBase, Literature, OpenTargets, Trials, cited_pmids
from mechanist.llm import LLMConfig, LoggedLLM, make_backend
from mechanist.records import (
    Candidate,
    Circuit,
    Dataset,
    Finding,
    Hypothesis,
    LitAssessment,
    Objection,
    Persona,
    Question,
    QuestionStatus,
    RoleVerdict,
    Synthesis,
    ToolCall,
    ToolResult,
    role_text,
)
from mechanist.tools import CellData, TissueToolbox, Toolbox
from mechanist.verify import verifier_objections, verify

CODE_VERSION = "0.32.0"
# (projects_root, study, lab_tables=, primary=, **adapter_options)
ADAPTERS: dict[str, Callable[..., LoadedStudy]] = {"p033": p033.load, "skinpipe": skinpipe.load}
STAGES = {"multi": ["load", "findings", "panel", "generate", "verify_r0", "scout", "investigate", "synthesize", "critique",
                    "chase", "revise", "report"],
          "single": ["load", "findings", "single", "verify_r0", "scout", "investigate", "synthesize", "report"],
          # the team workflow: dossier -> do we see it -> candidates -> chase -> experiments -> model, a PI gate after each
          "staged": ["load", "findings", "dossier", "check", "panel", "generate", "candidates", "verify_r0", "scout",
                     "investigate", "synthesize", "critique", "chase", "linkage", "revise", "circuits", "cards",
                     "drylab", "experiment", "therapy", "novelty", "ruled_out", "report"]}
LIT_TOOLS = {"literature_search", "gene_diseases", "find_findings", "known_regulators", "known_pairs", "receptor_paths"}
DOSSIER_TOOLS = LIT_TOOLS | {"trial_search"}  # the dossier also reads what the field is trialling
# fields added after runs began: left out of stage fingerprints while at these defaults, so older runs keep their cache
FP_DEFAULTS = {"study_question": False, "coverage": False, "coverage_limit": 24, "merge": "circuits", "pool_runs": False, "pool_root": "", "pool_max": 9, "parallel_attempts": False, "live": True, "therapy_steps": 6, "therapy_targets": 30, "experiment_papers": 120, "novelty": True, "novelty_steps": 12, "novelty_pieces": 40, "disease_terms": [], "novelty_since": 0, "drylab": True, "drylab_tests": 40, "drylab_candidates": 120, "cell_annotations": [], "ruled_out": True, "ruled_out_items": 24, "lab_results": "", "stop_rule": "rank", "decide": True, "decide_contenders": 5, "decide_reads": 3, "decide_confirm": 2, "tissues": {}}
DRUG_TOOLS = {"literature_search", "gene_diseases", "gene_drugs", "find_findings"}  # experiments and therapy
# the experimentalist also queries the data: a question this dataset can answer is answered in the stage, not planned
EXP_TOOLS = DRUG_TOOLS | {"gene_profile", "coexpression", "lineage_changes", "gene_by_state", "subset_contrast",
                          "program_score", "pathway_footprint", "covary", "compute"}
# the hypothesizer checks its speculation with these (published analogues, a needed receptor or co-occurrence)
CIRCUIT_TOOLS = {"literature_search", "gene_profile", "coexpression", "lineage_changes", "gene_by_state", "find_findings"}
SCOUT_TOOLS = {"literature_search", "known_regulators", "known_pairs", "receptor_paths"}
NOVELTY_TOOLS = {"literature_search", "gene_diseases", "find_findings"}  # the senior author reads, never queries cells
NOVELTY_FIELDS = ("novelty", "novelty_steps", "novelty_pieces", "disease_terms", "novelty_since")


# The artifact sceptic sits on every panel, derived or configured: no panel goes without the non-biological view.
SCEPTIC = Persona(title="Computational biologist", expertise="single-cell data artifacts, batch effects, ambient RNA "
                  "and doublets, composition effects and small-sample statistics",
                  role="propose the non-biological explanations a careful analyst would rule out first", artifacts=True)
# Lineage name keywords -> panel field. Anything unmatched is tissue (structural/parenchymal) biology.
ADAPTIVE = ("b cell", "plasma", "t cell", "t/nk", "cd4", "cd8", "treg", "lymphocyte", "nkt", "b-cell", "t-cell")
INNATE = ("myeloid", "macrophage", "monocyte", "dendritic", "langerhans", "neutrophil", "granulocyte", "mast",
          "eosinophil", "basophil", "nk", "ilc", "innate", "mono/mac", "pdc", "cdc")
MAX_NAMED = 8  # lineages named per persona


def _has_word(text: str, keys) -> bool:
    """Keyword as a whole word ("t cell" must not match "mast cell")."""
    return any(re.search(rf"(^|[^a-z0-9]){re.escape(k)}($|[^a-z0-9])", text) for k in keys)


def derive_panel(cell_types: list[str], disease: str, others: list[str], reference: str) -> list[Persona]:
    """Specialists for THIS study: one per field that has lineages in the data (named in the persona), a clinician
    for the disease and its comparators, and the artifact sceptic. Lineages, not a fixed list, decide who sits."""
    fields: dict[str, list[str]] = {"tissue": [], "adaptive": [], "innate": []}
    for ct in sorted(set(cell_types)):
        low = ct.lower()
        if _has_word(low, ADAPTIVE):
            fields["adaptive"].append(ct)
        elif _has_word(low, INNATE):
            fields["innate"].append(ct)
        else:
            fields["tissue"].append(ct)

    def named(lins):
        return ", ".join(lins[:MAX_NAMED]) + (f" and {len(lins) - MAX_NAMED} more" if len(lins) > MAX_NAMED else "")
    panel = []
    if fields["tissue"]:
        panel.append(Persona(title="Tissue biologist", expertise=f"the structural and parenchymal cells of this "
                             f"tissue ({named(fields['tissue'])}): their states, the signals they make and receive, "
                             f"barrier function, vasculature and tissue remodelling"))
    if fields["adaptive"]:
        panel.append(Persona(title="Adaptive immunologist", expertise=f"lymphocytes ({named(fields['adaptive'])}): "
                             f"activation, antigen presentation, lymphoid organisation, cytokine and antibody "
                             f"responses"))
    if fields["innate"]:
        panel.append(Persona(title="Innate immunologist", expertise=f"innate immune cells "
                             f"({named(fields['innate'])}): recruitment, inflammatory cytokines and chemokines, "
                             f"effector programs and tissue damage"))
    comp = ", ".join([*others, reference]) or "the comparison groups"
    panel.append(Persona(title="Clinical pathologist", expertise=f"the clinical and histological phenotype of {disease} "
                         f"compared with {comp}, its known pathogenesis, and the diseases it is mistaken for"))
    return panel + [SCEPTIC]


def study_panel(cfg_panel: list[Persona] | None, cell_types: list[str], disease: str, groups: list[str],
                reference: str) -> list[Persona]:
    """The configured panel (with the sceptic added if it lacks one), or one derived from the study. [] = no panel."""
    if cfg_panel is None:
        return derive_panel(cell_types, disease, [g for g in groups if g not in (disease, reference)], reference)
    if cfg_panel and not any(p.artifacts for p in cfg_panel):
        return [*cfg_panel, SCEPTIC]
    return list(cfg_panel)


class RunConfig(BaseModel):
    study: str  # pNNN
    adapter: str = "skinpipe"  # skinpipe (any current reviewed study) | p033 (legacy)
    projects_root: str = "/vast/projects/thl/understanding-mole/Projects"
    disease: str  # the primary disease group, named as in the study's groups
    # Adapter settings, e.g. skinpipe: compartment, reference, groups ({raw analysis_group: short name}), comparison,
    # route. See the adapter's load().
    adapter_options: dict = {}
    # SPEC I4: several tissues in one run. {name: {"adapter_options": {...}, "study": ..., "adapter": ...}}; each
    # tissue is loaded and tested against its own reference, the model stages see all of them. Empty: one tissue,
    # read from study/adapter/adapter_options as before.
    tissues: dict[str, dict] = {}
    disease_phenotype: str = ""
    mode: Literal["multi", "single"] = "multi"
    n_hypotheses: int = 3
    # threads: each question is one investigator's tool loop (sees every result before the next call); a planner
    # picks a few deep threads per round. rounds: the older batch protocol (all questions answered in one call).
    investigation: Literal["threads", "rounds"] = "threads"
    # staged: the team workflow with a PI gate after every stage (multi mode); classic: the earlier stage list
    workflow: Literal["staged", "classic"] = "classic"
    dossier_steps: int = 12  # literature calls per dossier round
    check_threads: int = 5  # stage 2 threads
    experiment_steps: int = 14  # literature calls per experimentalist round
    experiment_data_steps: int = 8  # extra calls per round for questions this dataset answers (not planned as experiments)
    experiment_papers: int = 120  # papers already retrieved, shown to the experimentalist (perturbations first)
    therapy_steps: int = 6  # the pharmacologist's own checks per round (drug lookups and searches beyond the targets')
    therapy_targets: int = 30  # circuit genes whose drugs are looked up by code before the pharmacologist writes
    drylab: bool = True  # stage 7a: run every analysis of this dataset the run named but did not do (staged workflow)
    drylab_tests: int = 40  # dry-lab tests run per round (a guard against a runaway triage, not a budget)
    drylab_candidates: int = 120  # unrun-test candidates shown to the triage (missing links, questions, notes, demands)
    ruled_out: bool = True  # stage 7b: every explanation the run argued against, stress-tested in the data (staged)
    ruled_out_items: int = 24  # rejections stress-tested, most direct first (hypotheses, roles, set-aside links, ...)
    decide: bool = True  # the decision before the answer (SPEC A): roles, then every pair of contenders decided
    decide_contenders: int = 5  # mechanisms seated: every circuit, then the read-out's standing mechanisms
    decide_reads: int = 3  # times each reader's thread is written up, a reading that counts in any of them kept (A4); and the most write-ups asked of an advocate before it counts as not heard (A3)
    decide_confirm: int = 2  # times the top pair is asked again, in both seats, to say whether first place is firm (A7)
    novelty: bool = True  # stage 10: what is new and publishable (staged workflow); false leaves the stage out
    novelty_steps: int = 12  # the senior author's own searches per round, beyond the code's sweep
    novelty_pieces: int = 40  # circuit pieces (whole circuits, links, genes) code searches before the author reads
    disease_terms: list[str] = []  # words the literature uses for the disease (e.g. dermatofibrosarcoma); default: disease
    novelty_since: int = 0  # 'recent' = published this year or later; 0: two years before today
    linkage_steps: int = 10  # literature / Open Targets calls per link in the disease-linkage stage
    circuit_steps: int = 8  # the hypothesizer's checks per round (literature, a receptor, a co-occurrence)
    # 2026-10-18: the circuits stage is back to v29 by default (the sweep handed the hypothesizer framings to chase,
    # and the baseline tier doubled the difference account with noise); both stay available as switches
    circuit_sweep: int = 0  # targeted literature queries after each first draft, aimed at its open steps (off by default)
    circuit_attempts: int = 3  # independent circuit attempts, merged by a consensus pass (1: a single attempt)
    circuit_review_cap: int = 6  # PI reviews of the circuits at most (progress counts only established steps)
    difference_baseline: bool = False  # the difference account's PERTURBED FROM <healthy> BUT NOT SPECIFIC tier
    linkage_links: int = 8  # links of the model placed in the wider disease context
    no_progress_limit: int = 3  # PI reviews in a row without progress (see stop_rule)
    # what counts as progress where a stage holds ranked readings (chase, circuits, dry lab, refine). "rank": the
    # ranking changed (a reading moved, came in or went out), or a test was run that splits two readings; new tests
    # alone are not progress (docs/BETS.md, 2026-10-31). "evidence": the earlier rules (chase_progress, new tests,
    # established edges). Other gates (dossier, experiments, treatments, novelty) keep their own progress counts.
    stop_rule: Literal["rank", "evidence"] = "rank"
    gate_cap: int = 40  # reviews per gate: a guard against a broken loop, not a design limit
    # chase (staged): what counts as progress for the stop rule. "model": the integrated model gained tested steps or
    # depth over its best so far (a PI that always finds more to ask cannot keep the loop alive); "pi": the PI's own
    # counts of new tests and predictions. chase_max_rounds: 0 = no cap (default 5: deeper rounds stopped firming links, 2026-10-21).
    # what counts as progress in a chase round with stop_rule "evidence": "steps" (a causal step newly settled on data
    # or literature), "model" (the interim model gained tested steps or depth), "pi" (the PI named new tests). With
    # stop_rule "rank": the model or its ranked alternatives changed, or a causal step was newly settled (the chase's
    # tests are not tied to one reading, so a settled step stands in for a test that splits two)
    chase_progress: Literal["steps", "model", "pi"] = "steps"
    chase_max_rounds: int = 5
    # prompt budgets (characters) for the investigation log and the cited results shown to the synthesizer, the PI
    # and the critic, so a long investigation never overflows the model's context (the synthesis then fails)
    log_budget: int = 120_000
    results_budget: int = 90_000
    thread_rounds: int = 3
    threads_per_round: int = 4
    thread_steps: int = 8  # tool calls per thread
    thread_workers: int = 4  # threads run in parallel against the same model server
    thread_result_cap: int = 3500  # characters of a tool result shown to its thread (a literature search: E13 b)
    chase_thread_rounds: int = 1  # after the critique: its questions as threads, then planner rounds
    pi_rounds: int = 1  # PI review rounds: critique -> chase its demands -> re-synthesise -> next review
    investigate_rounds: int = 8  # rounds protocol: the last round only answers
    missing_shown: int = 12  # required topics shown per round, key mediators first
    # Hand-made tables from an earlier investigation of the same hypotheses (circular): its curated gene panel and
    # signature findings, ambient gauge and the fibroblast_programs tool. Off: per-sample findings are genome-wide.
    lab_tables: bool = False
    questions_per_round: int = 8
    calls_per_question: int = 3
    critic_questions: int = 6
    chase_rounds: int = 2
    max_revisions: int = 1  # 0 skips critique/chase/revise
    investigate_digest: int = 60  # findings shown to the investigator (it can search the rest)
    knowledge: bool = True  # curated databases in kb/ (offline)
    literature: bool = True  # Europe PMC search; only gene/cell/pathway words leave the cluster
    kb_dir: str | None = None
    scout: bool = True  # check hypotheses against prior work and add literature-inspired hypotheses
    # Multi mode: specialists propose hypotheses in parallel, the PI merges. None: derived from the study's lineages,
    # disease and groups (derive_panel); a list: these specialists (the artifact sceptic is added if missing);
    # []: no panel (a single generator proposes, still with a non-mechanistic alternative).
    panel: list[Persona] | None = None
    panel_hypotheses_each: int = 2
    panel_temperature: float = 0.8  # creative, independent proposals (Virtual Lab: parallel meetings)
    merge_temperature: float = 0.2  # consistent merge by the PI
    guidance: str = ""  # high-level direction from the human researcher, shown to every agent
    # what the researcher's own lab has shown (free text): bench evidence every agent reads; the bench step is taken as
    # true, and the run checks only whether it applies in this tissue (agents.NEGATIVE_EVIDENCE)
    lab_results: str = ""
    # cohort: the disease group is a disease. index_patient: it is one patient (or a few) whose diagnosis is uncertain,
    # the comparators are the closest known diseases, and the aim is that patient's own mechanism (agents.INDEX_PATIENT)
    design: Literal["cohort", "index_patient"] = "cohort"
    # give every stage the submitter's question (metadata/submission.yaml). Off by default: a blinded run's submission
    # can name the answer. While off it is left out of the stage fingerprints, so runs that predate it keep their cache.
    study_question: bool = False
    coverage: bool = False  # after the chase, examine every top striking difference no question reached (docs/ARMS.md)
    coverage_limit: int = 24
    merge: str = "circuits"  # circuits (vote on whole circuits) | arms (vote on arms, build integrated readings) |
    # synthesis (arms by a curator, wired by a builder, every link checked by code and the literature, judged by the PI)
    pool_runs: bool = False  # the arms merge also reads the circuit attempts of earlier runs of the same study
    pool_root: str = ""  # where those runs are (default: this run's own run root)
    pool_max: int = 9  # earlier attempts at most, besides the run's own
    parallel_attempts: bool = False  # run the circuit attempts side by side
    literature_exclude: list[str] = []  # PMIDs the literature tool never returns (a blinded replication's source paper)
    # per-cell annotation tables (cell id, then columns such as a copy-number tumour call); runs/annotations/<study>/
    # is read too (scripts/cnv_numbat.py writes there)
    cell_annotations: list[str] = []
    structured_edges: bool = False  # attempts give each edge in a structured form (kind, sender, signal, receiver, ...)
    builder_votes: int = 5  # merge=vote: independent builder runs on the voted links
    builders: int = 1  # merge=synthesis: independent first-round builder runs, the lead taken from their majority
    curators: int = 1  # merge=synthesis: independent curator runs; arms two of them find are kept
    first_run_attempts: int = 0  # with pool_runs and no earlier run to pool: this many attempts (0: circuit_attempts)
    circuit_view: str = "spine"  # spine (default since 0.4.1): the reading drawn as cells | arms: every arm's steps |
    # attempt: for each voted reading, the run's own attempt circuit that best carries it, as written (0.4.1)
    live: bool = True  # read messages sent from the portal while the run goes, and reply (docs/LIVE.md)
    scout_searches_per_hypothesis: int = 3
    scout_searches_total: int = 10
    scout_new_hypotheses: int = 2
    findings: fnd.FindingsConfig = fnd.FindingsConfig()
    llm: LLMConfig = LLMConfig()

    @model_validator(mode="after")
    def _one_way_to_name_the_data(self):
        if self.tissues and self.adapter_options:
            raise ValueError("tissues: put adapter_options inside each tissue, not at the top level")
        for name, t in self.tissues.items():
            if name != name.strip().lower() or not name.strip():
                raise ValueError(f"tissues: name {name!r} must be lowercase with no spaces at the ends "
                                 "(the agents name tissues in lowercase)")
            extra = set(t or {}) - {"adapter_options", "study", "adapter"}
            if extra:
                raise ValueError(f"tissues.{name}: unknown key(s) {', '.join(sorted(extra))} "
                                 "(allowed: adapter_options, study, adapter)")
        return self

    @classmethod
    def from_yaml(cls, path: Path) -> RunConfig:
        return cls.model_validate(yaml.safe_load(path.read_text()) or {})


def _dump(obj):
    if isinstance(obj, BaseModel):
        return obj.model_dump()
    if isinstance(obj, list):
        return [_dump(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _dump(v) for k, v in obj.items()}
    return obj


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


class Runner:
    def __init__(self, cfg: RunConfig, run_dir: Path, llm_backend=None, cells: CellData | dict | None = None,
                 lit_fetch=None, ot_fetch=None):
        self.cfg = cfg
        inv.MIN_N = 1 if cfg.design == "index_patient" else 2  # one patient: every group comparison is per sample
        self.dir = run_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.fps: dict[str, str] = {}
        self._studies: dict[str | None, LoadedStudy] = {}
        self._backend = llm_backend
        self._llm: LoggedLLM | None = None
        # one CellData, or {tissue: CellData} for a run with several tissues
        self._cells_by: dict = (dict(cells) if isinstance(cells, dict) else
                                {(next(iter(cfg.tissues)) if cfg.tissues else None): cells} if cells is not None else {})
        self._toolbox: Toolbox | None = None
        self._lit_fetch = lit_fetch
        self._ot_fetch = ot_fetch
        self._deferred: list[dict] = []  # asks for an exhausted step that named no new kind of test
        self._order: list[str] = []  # the run's stages in order, once run() starts (messages are delivered by it)
        self._current = ""
        self._notes = [m for m in live.thread(self.dir) if m["from_stage"]]  # messages already delivered (resume)
        (self.dir / "config.yaml").write_text(yaml.safe_dump(cfg.model_dump(), sort_keys=False))

    # ---- plumbing -------------------------------------------------------------------------------------------
    def event(self, **kw):
        kw["time"] = dt.datetime.now().isoformat(timespec="seconds")
        with (self.dir / "events.jsonl").open("a") as fh:
            fh.write(json.dumps(kw) + "\n")

    @property
    def llm(self) -> LoggedLLM:
        if self._llm is None:
            self._llm = LoggedLLM(self._backend or make_backend(self.cfg.llm), self.dir)
        return self._llm

    @property
    def tissues(self) -> list[str]:
        """The run's tissues in config order (SPEC I4); empty for a one-tissue run."""
        return list(self.cfg.tissues)

    def _tissue(self, tissue: str | None) -> str | None:
        if not self.tissues:
            return None
        return self.tissues[0] if tissue is None else tissue

    def study(self, tissue: str | None = None) -> LoadedStudy:
        """The loaded study; with several tissues, the named one (default: the first)."""
        tissue = self._tissue(tissue)
        if tissue not in self._studies:
            spec = self.cfg.tissues.get(tissue) or {} if tissue else {}
            adapter, study = spec.get("adapter", self.cfg.adapter), spec.get("study", self.cfg.study)
            opts = spec.get("adapter_options", {}) if tissue else self.cfg.adapter_options
            if adapter not in ADAPTERS:
                raise ValueError(f"unknown adapter {adapter!r}; adapters: {', '.join(ADAPTERS)}")
            s = ADAPTERS[adapter](Path(self.cfg.projects_root), study, lab_tables=self.cfg.lab_tables,
                                  primary=self.cfg.disease, **opts)
            ds = s.dataset
            where = f"{ds.study}" + (f" ({tissue})" if tissue else "")
            if self.cfg.disease not in ds.groups or self.cfg.disease == ds.reference_group:
                raise ValueError(f"{where}: disease {self.cfg.disease!r} must be a non-reference group; groups: "
                                 f"{', '.join(ds.groups)} (reference {ds.reference_group})")
            if s.cells is not None:  # per-cell labels made outside the pipeline (copy number, ...)
                found = sorted((self.dir.parent / "annotations" / study).glob("*.tsv"))
                s.cells.annotations = [Path(p) for p in self.cfg.cell_annotations] + found
            self._studies[tissue] = s
        return self._studies[tissue]

    def cells(self, tissue: str | None = None) -> CellData | None:
        """The reviewed single-cell object, loaded once and shared by the findings scan and the tools."""
        tissue = self._tissue(tissue)
        if self._cells_by.get(tissue) is None and self.study(tissue).cells is not None:
            self._cells_by[tissue] = CellData(self.study(tissue).cells)
        return self._cells_by.get(tissue)

    @property
    def _cells(self) -> CellData | None:
        return self._cells_by.get(self._tissue(None))

    @property
    def kb_dir(self) -> Path:
        return Path(self.cfg.kb_dir) if self.cfg.kb_dir else KB_DIR

    def preflight(self, stages: list[str]) -> dict:
        """Check the run's resources and record what it runs with (preflight.json); a missing resource stops the run
        here, before any model call (mechanist/preflight.py)."""
        from mechanist import preflight
        rec = preflight.check(self.cfg, self.kb_dir, stages)
        preflight.write(self.dir, rec)
        self.event(stage="run", action="preflight", ok=rec["ok"], problems=rec["problems"], warnings=rec["warnings"])
        if not rec["ok"]:
            raise preflight.PreflightError("preflight failed:\n- " + "\n- ".join(rec["problems"]))
        return rec

    def toolbox(self, fs: list[Finding]) -> Toolbox:
        if self._toolbox is None:
            s = self.study()
            kb_dir = self.kb_dir
            kb = KnowledgeBase(kb_dir) if self.cfg.knowledge else None
            if kb is not None and not kb.available:
                self.event(stage="toolbox", action="knowledge base missing", path=str(kb_dir))
                kb = None
            lit = trials = None
            if self.cfg.literature:
                every = [self.study(t) for t in self.tissues] or [s]
                forbidden = {self.cfg.study, *(st.dataset.study for st in every),
                             *(x for st in every for ss in st.dataset.groups.values() for x in ss)}
                lit = Literature(kb_dir / "lit_cache", forbidden, self.dir / "external_queries.jsonl",
                                 fetch=self._lit_fetch, exclude=set(self.cfg.literature_exclude))
                trials = Trials(lit, fetch=self._lit_fetch)
            ot = (OpenTargets(kb_dir / "lit_cache", lit, self.dir / "external_queries.jsonl", fetch=self._ot_fetch)
                  if lit is not None else None)
            def box(tissue):
                st = self.study(tissue)
                mine = [f for f in fs if f.tissue == tissue] if tissue else fs
                return Toolbox(st, mine, cells=self._cells_by.get(self._tissue(tissue)), kb=kb, literature=lit,
                               lab_tables=self.cfg.lab_tables, opentargets=ot, trials=trials, primary=self.cfg.disease,
                               expression_loader=lambda: fnd.load_expression(st, self.cfg.findings,
                                                                             cells=lambda: self.cells(tissue)))
            self._toolbox = TissueToolbox({t: box(t) for t in self.tissues}) if self.tissues else box(None)
            self._toolbox.on_result = self.llm.transcript.tool
        return self._toolbox

    def stage(self, name: str, deps: list[str], fn: Callable[[], object], always: bool = False):
        cfg = self.cfg.model_dump(exclude={"llm": {"timeout"}, "parallel_attempts": True,  # how, not what
                                           **{k: True for k, v in FP_DEFAULTS.items() if getattr(self.cfg, k) == v},
                                           # stage 10's settings change only stage 10 (and the report that reads it)
                                           **({k: True for k in NOVELTY_FIELDS} if name not in ("novelty", "report") else {})})
        sv = stage_versions.version_of(name)
        tree = build.tree()  # SPEC S7: a stage made by other code is never reused, whatever its numbers say
        fp = _sha({"stage": name, "code": CODE_VERSION, "prompts": agents.PROMPT_VERSION, "tree": tree, "config": cfg,
                   "deps": [self.fps[d] for d in deps], **({"stage_version": sv} if sv != 1 else {})})
        out = self.dir / f"{name}.json"
        prev = self.state.get(name, {})
        notes = live.applied(self._notes, name, self._order)
        if notes:  # messages from the portal this stage reads (only then, so a run without any keeps its fingerprints)
            fp = _sha([fp, live.fingerprint_part(notes)])
        if not always and prev.get("fingerprint") == fp and prev.get("status") == "complete" and out.exists():
            self.fps[name] = prev["output_sha256"]
            self.event(stage=name, action="skip", fingerprint=fp[:12])
            return json.loads(out.read_text())
        self.event(stage=name, action="start", fingerprint=fp[:12])
        data = _dump(fn())
        text = json.dumps(data, indent=1, default=str)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(text)
        os.replace(tmp, out)
        self.fps[name] = _sha(text)
        self.state[name] = {"fingerprint": fp, "status": "complete", "output_sha256": self.fps[name],
                            "finished": dt.datetime.now().isoformat(timespec="seconds"), "stage_version": sv,
                            "tree": tree}
        self.state_path.write_text(json.dumps(self.state, indent=1))
        self.event(stage=name, action="end", output=out.name)
        return data

    def run(self, stop_after: str | None = None) -> Path:
        stages = STAGES["staged" if self.cfg.mode == "multi" and self.cfg.workflow == "staged" else self.cfg.mode]
        if self.cfg.max_revisions == 0:
            stages = [s for s in stages if s not in ("critique", "chase", "revise")]
        if not self.cfg.novelty:
            stages = [s for s in stages if s != "novelty"]
        if not self.cfg.drylab:
            stages = [s for s in stages if s != "drylab"]
        if not self.cfg.ruled_out:
            stages = [s for s in stages if s != "ruled_out"]
        ctx: dict = {"stages": stages}
        self._order = list(stages)
        (self.dir / "stages.json").write_text(json.dumps(self._order))
        self.preflight(stages)
        from mechanist import code_stamp  # which version and code built this run (stamped on its pages)
        stamp = code_stamp()
        self.event(stage="run", action="code", **stamp)
        (self.dir / "code.json").write_text(json.dumps(stamp, indent=1))
        replier = None
        if self.cfg.live and self._backend is None:  # a test backend gets no reply thread
            replier = live.Replier(self.dir, self.cfg.llm, self.cfg.disease_phenotype)
            replier.start()
        try:
            for name in stages:
                self._current = name
                if self.cfg.live and self.state.get(name, {}).get("status") != "complete":
                    # a stage not yet done reads every message that arrived before it starts (its context is built at
                    # the top of its method, so this comes first); a finished stage keeps what it read
                    before = len(self._notes)
                    self._notes = live.take(self.dir, name)
                    if len(self._notes) != before:
                        self.event(stage=name, action="messages", ids=[m["id"] for m in self._notes[before:]])
                ctx[name] = getattr(self, f"_s_{name}")(ctx)
                if name == "load":  # the study's files (path, sha256) join the run's preflight record
                    from mechanist import preflight
                    preflight.add_dataset(self.dir, ctx[name])
                if name == "drylab":  # every later stage reads the circuits as the dry-lab tests left them
                    inv.apply_regrade(ctx)
                if name == stop_after:
                    break
        finally:
            if self.cfg.live:
                live.arrivals(self.dir)  # a message that came after the last stage is still on the record
            if replier is not None:
                replier.once()  # answer anything that came in during the last stage
                replier.stop.set()
        return self.dir

    # ---- helpers --------------------------------------------------------------------------------------------
    def _findings(self, ctx, n: int | None = None) -> tuple[Dataset, list[Finding], str]:
        ds = Dataset.model_validate(ctx["load"])
        fs = [Finding.model_validate(f) for f in ctx["findings"]["findings"]]
        ids = ctx["findings"]["digest_ids"]
        shown = [f for f in fs if f.id in set(ids)]
        if n is not None:
            shown = sorted(shown, key=lambda f: -f.priority)[:n]
            shown.sort(key=lambda f: f.id)
        if self.tissues and ctx["load"].get("tissues"):  # SPEC I4: every tissue, each with its own groups
            by = ctx["findings"].get("chance_by_tissue") or {}
            context = agents.tissues_context(
                {t: (Dataset.model_validate(d), [f for f in shown if f.tissue == t], by.get(t) or {})
                 for t, d in ctx["load"]["tissues"].items()})
        else:
            context = agents.build_context(ds, shown, ctx["findings"]["chance_separations"])
        if ctx.get("dossier"):
            context += "\n\nPathology dossier (stage 1, from the literature):\n" + agents.dossier_text(
                ctx["dossier"].get("dossier") or {})
        if ctx.get("check"):
            context += "\n\nDo we see the pathology? (stage 2):\n" + agents.check_text(ctx["check"].get("summary") or {})
        if self.cfg.design == "index_patient":
            context += "\n\n" + agents.INDEX_PATIENT.format(patient=self.cfg.disease)
        if self.cfg.guidance.strip():
            context += f"\n\nGuidance from the human researcher: {self.cfg.guidance.strip()}"
        context += agents.lab_text(self.cfg.lab_results)
        notes = live.notes_text(live.applied(self._notes, self._current, self._order))
        if notes:
            context += "\n\n" + notes
        return ds, fs, context

    def _base_hyps(self, ctx) -> list[Hypothesis]:
        if ctx.get("candidates"):  # stage 3 after the PI's gate
            return [Hypothesis.model_validate(h) for h in ctx["candidates"]["hypotheses"]]
        key = "single" if self.cfg.mode == "single" else "generate"
        return [Hypothesis.model_validate(h) for h in ctx.get(key) or []]

    def _hyps(self, ctx) -> list[Hypothesis]:
        """Starting hypotheses plus any the literature scout proposed."""
        extra = [Hypothesis.model_validate(h) for h in (ctx.get("scout") or {}).get("new_hypotheses", [])]
        return self._base_hyps(ctx) + extra

    def _prior_work_text(self, ctx) -> str:
        sc = ctx.get("scout") or {}
        if not sc.get("assessments") and not sc.get("new_hypotheses"):
            return ""
        lines = ["", "", "Prior work found by the literature scout (other studies; results can be cited by id):"]
        for a in sc.get("assessments", []):
            lines.append(f"- {a['hypothesis_id']} {a['step_id']}: {a['support']}{'' if a['verified'] else ' (unverified)'}"
                         f" [{', '.join(a['result_ids'])}; PMID {', '.join(a['pmids']) or '-'}] {a['note'][:200]}")
        for h in sc.get("new_hypotheses", []):
            lines.append(f"- new lead {h['id']} from the literature: {h['title']} [{', '.join(h['inspired_by'])}]")
        return "\n".join(lines)

    def _s_scout(self, ctx):
        _ds, fs, _ = self._findings(ctx)
        hyps = self._base_hyps(ctx)

        def fn():
            empty = {"results": [], "assessments": [], "new_hypotheses": [], "verification": []}
            tb = self.toolbox(fs)
            if not self.cfg.scout or not (set(tb.tools) & SCOUT_TOOLS) or not hyps:
                return empty
            results: list[ToolResult] = []
            plan = agents.scout_plan(self.llm, self.cfg.disease_phenotype or "(not given)", hyps,
                                     self.cfg.scout_searches_per_hypothesis, self.cfg.scout_searches_total)
            for p in plan:
                tool = str(p.get("tool", ""))
                if tool in SCOUT_TOOLS and tool in tb.tools:
                    args = dict(p.get("args") or {})
                    if tool == "literature_search":
                        args.setdefault("n", 5)  # the plan is not shown the tool's description: 5 as before (E13 a)
                    results.append(tb.run(ToolCall(tool=tool, args=args), f"R{len(results) + 1:04d}"))
            ok = {r.id: r for r in results if r.ok}
            read = agents.scout_read(self.llm, hyps, list(ok.values()), self.cfg.scout_new_hypotheses)
            assessments = [self._check_assessment(a, ok) for a in read["assessments"]]
            assessments = [a for a in assessments if a is not None]
            new, ver = [], []
            for raw in read["new_hypotheses"]:
                try:
                    h = Hypothesis.model_validate({**raw, "disease": raw.get("disease") or self.cfg.disease})
                except (ValueError, TypeError):
                    continue
                h.inspired_by = [i for i in (inv.normalize_id(x) for x in h.inspired_by) if i in ok]
                if not h.inspired_by:
                    continue  # a literature-inspired lead must point at something actually retrieved
                retrieved = {p["pmid"] for i in h.inspired_by for p in ok[i].data.get("papers", [])}
                h.pmids = [p for p in h.pmids if p in retrieved]
                h.id, h.author = f"L{len(new) + 1}", "literature_scout"
                for j, st in enumerate(h.steps, 1):
                    st.id = f"{h.id}.S{j}"
                    st.finding_ids = [inv.normalize_id(x) for x in st.finding_ids]
                v = verify(h, fs)
                ver.append({"hypothesis_id": h.id, "verification": v,
                            "objections": verifier_objections(h, v, fs, self._datasets())})
                new.append(h)
            return {"results": results, "assessments": assessments, "new_hypotheses": new, "verification": ver}
        return self.stage("scout", ["verify_r0"], fn)

    def _check_assessment(self, a: dict, ok: dict[str, ToolResult]):
        try:
            la = LitAssessment.model_validate({**a, "result_ids": [inv.normalize_id(x) for x in a.get("result_ids")
                                                                  or []],
                                               "pmids": [str(x).replace("PMID", "").strip() for x in a.get("pmids")
                                                         or []]})
        except (ValueError, TypeError):
            return None
        cited = [i for i in la.result_ids if i in ok]
        retrieved = {p["pmid"] for i in cited for p in ok[i].data.get("papers", [])}
        text = " ".join(ok[i].summary for i in cited).lower()
        quote = " ".join(la.quote.split()).strip(' "\'').lower()
        problems = []
        if la.support != "not_found" and not cited:
            problems.append("cites no retrieved result")
        if any(p not in retrieved for p in la.pmids) and any(ok[i].tool == "literature_search" for i in cited):
            problems.append("PMID not in the cited search")
        if quote and quote not in " ".join(text.split()):
            problems.append("quote not found verbatim")
        if problems:
            la.verified = False
            la.note = f"[unverified: {'; '.join(problems)}] {la.note}"
            la.support = "not_found" if "cites no retrieved result" in problems else la.support
        la.result_ids = cited
        return la

    def _new_question(self, raw: dict, n: int, asked_by: str, rnd: int, results: list[ToolResult],
                      tb: Toolbox) -> Question | None:
        try:
            kind = inv.normalize_kind(raw.get("kind"))
            q = Question(id=f"Q{n:02d}", kind=kind, text=str(raw.get("text", "")).strip(),
                         cells=[str(x) for x in raw.get("cells") or []], genes=[str(x) for x in raw.get("genes") or []],
                         hypothesis_ids=[str(x) for x in raw.get("hypothesis_ids") or []],
                         parent_id=raw.get("parent_id"), asked_by=asked_by, round=rnd,
                         calls=[ToolCall(tool=str(c.get("tool", "")), args=dict(c.get("args") or {}))
                                for c in (raw.get("calls") or [])[: self.cfg.calls_per_question] if isinstance(c, dict)])
        except (TypeError, ValueError, AttributeError):
            return None
        if not q.text:
            return None
        for call in q.calls:
            r = tb.run(call, f"R{len(results) + 1:04d}")
            results.append(r)
            q.result_ids.append(r.id)
        return q

    def _apply_answers(self, qs: list[Question], answers: list[dict], results: list[ToolResult],
                       fs: list[Finding] | None = None) -> list[Objection]:
        by_id = {q.id: q for q in qs}
        ok = {r.id for r in results if r.ok}
        res = {r.id: r for r in results}
        fby = {f.id: f for f in fs or []}
        rejected: list[Objection] = []
        for a in answers:
            if not isinstance(a, dict):
                continue
            q = by_id.get(str(a.get("question_id", "")).strip())
            if q is None or q.status != "open":
                continue
            if not inv.answer_matches(q, list(a.get("answer_ids") or []), str(a.get("answer", "")), ok):
                rejected.append(Objection(target=q.id, kind="unsupported_step", source="verifier",
                                          text=f"Answer rejected: it does not use this question's data or name its "
                                               f"genes/cells (likely filed under the wrong id): "
                                               f"{str(a.get('answer', ''))[:160]}"))
                continue
            text = str(a.get("answer", "")).strip()
            ids = [inv.normalize_id(x) for x in a.get("answer_ids") or []]
            cited = [i for i in ids if i in ok or i in fby]
            if q.result_ids and not any(r in ok for r in q.result_ids) and not cited:
                # every tool call failed and nothing else is cited: whatever the model wrote is not from data
                q.status, q.conclusion, q.answer_ids = "unanswerable_with_data", "none", []
                q.answer = "All tool calls for this question failed; no answer from data."
                rejected.append(Objection(target=q.id, kind="unsupported_step", source="verifier",
                                          text=f"Answer discarded: its tool calls failed, so it cannot rest on data: "
                                               f"{text[:160]}"))
                continue
            st = a.get("status")
            q.status = st if st in get_args(QuestionStatus) and st != "open" else "partial"
            q.decisive_observation = str(a.get("decisive_observation") or "").strip()[:400]
            ob = str(a.get("observable_here") or "").strip().lower()
            q.observable_here = ob if ob in ("yes", "no", "other_data") else ""
            q.answer = text
            q.answer_ids = ids
            c = a.get("conclusion")
            q.conclusion = c if c in ("observed", "literature", "inferred", "none") else "inferred"
            q.prior_knowledge = [str(x) for x in a.get("prior_knowledge") or []]
            thread = list(dict.fromkeys([*q.result_ids, *cited]))

            def judged(x: dict, what: str, thread=thread, qid=q.id) -> dict:
                """The verdict under the evidence policy; a changed one is noted and objected to."""
                v, basis, control, note = inv.evidence_verdict(x.get("verdict"), x.get("basis"), x.get("control"),
                                                              thread, res, self.cfg.lab_results,
                                                              str(x.get("quote") or ""))
                if note:
                    rejected.append(Objection(target=qid, kind="overreach_level", source="verifier",
                                              text=f"{what}: {note} (agents.EVIDENCE_POLICY)."))
                given = str(x.get("verdict") or "").strip().lower()
                quote = inv.quoted_passage(x.get("quote")) if basis in inv.STANDING_BASES else ""
                return {"verdict": v, "basis": basis, "control": control, "given": given if note else "",
                        "quote": quote}
            q.candidates = []
            for c in a.get("candidates") or []:
                if not isinstance(c, dict) or not str(c.get("ligand", "")).strip():
                    continue
                q.candidates.append(Candidate(
                    ligand=str(c["ligand"]).strip(), sender=str(c.get("sender") or ""),
                    receptor=str(c.get("receptor") or ""), reason=str(c.get("reason") or ""),
                    **judged(c, f"candidate {str(c['ligand']).strip()}")))
            q.roles = []
            for ro in a.get("roles") or []:
                if not isinstance(ro, dict) or not str(ro.get("cell") or (q.cells[0] if q.cells else "")).strip():
                    continue
                cell = str(ro.get("cell") or q.cells[0]).strip()
                q.roles.append(RoleVerdict(
                    cell=cell, role=ro.get("role"), state=str(ro.get("state") or ""), reason=str(ro.get("reason") or ""),
                    **judged(ro, f"role {ro.get('role')} of {cell}")))
            sources = [res[i].summary for i in {*cited, *q.result_ids} if i in res and res[i].ok]
            sources += [digest_line(fby[i]) for i in cited if i in fby]
            known_pmids = {p["pmid"] for i in {*cited, *q.result_ids} if i in res and res[i].ok
                           for p in res[i].data.get("papers", [])}
            fake = [p for p in cited_pmids(text) if p not in known_pmids]
            if fake:
                q.answer += f" [verifier: PMIDs not among the retrieved papers it cites: {', '.join(fake)}]"
                rejected.append(Objection(target=q.id, kind="invalid_citation", source="verifier",
                                          text=f"PMIDs not retrieved by a cited literature search: {', '.join(fake)}."))
            bad = inv.untraceable_numbers(re.sub(r"PMID[:\s]*\d+", " ", text), sources)
            if bad:
                q.conclusion = "inferred" if q.conclusion == "observed" else q.conclusion
                q.answer += f" [verifier: not found in the cited data: {', '.join(bad)}]"
                rejected.append(Objection(target=q.id, kind="unsupported_step", source="verifier",
                                          text=f"Numbers not found in the cited data: {', '.join(bad)}."))
        return rejected

    def _sample_ids(self) -> set[str]:
        return {x for t in (self.tissues or [None]) for ss in self.study(t).dataset.groups.values() for x in ss}

    def _datasets(self):
        """The Dataset, or {tissue: Dataset} with several tissues (SPEC I4: the verifier judges each tissue apart)."""
        return {t: self.study(t).dataset for t in self.tissues} if self.tissues else self.study().dataset

    def _chain_ctx(self) -> dict:
        if self.tissues:  # SPEC I4: each tissue's chain is judged against its own groups and reference
            return {"case": self.cfg.disease, "tissues": {
                t: {"groups": self.study(t).dataset.groups, "reference": self.study(t).dataset.reference_group}
                for t in self.tissues}}
        ds = self.study().dataset
        return {"groups": ds.groups, "case": self.cfg.disease, "reference": ds.reference_group}

    def _missing_text(self, reqs, qs, results, tb) -> list[str]:
        """Required topics not yet asked and upstream chains not yet complete, most important first."""
        label = {1: "[KEY] ", 2: "", 3: "[lower priority] "}
        items = [(r.priority, f"{label[r.priority]}{r.text}") for r in inv.missing(reqs, qs)]
        items += [(r.priority, (f"{label[r.priority]}{r.text} — asked, but the upstream chain is incomplete: next, "
                               f"{hint} (as a follow-up)"))
                  for r, hint in inv.untested_upstream(reqs, qs, results, self._strict_chain(tb), self._chain_ctx())]
        items += [(r.priority, t) for r, t in self._function_gaps(reqs, qs, results, tb)]
        return [t for _, t in sorted(items, key=lambda x: x[0])][: self.cfg.missing_shown]

    @staticmethod
    def _strict_chain(tb: Toolbox) -> bool:
        """Require the full gene -> TF -> receptor -> ligand chain when the curated tools exist."""
        return {"known_regulators", "receptor_paths"} <= set(tb.tools)

    @staticmethod
    def _strict_function(tb: Toolbox | None) -> bool:
        """Require the function chain (states, changes, program, roles judged) when the single-cell tools exist."""
        return tb is not None and {"state_composition", "lineage_changes"} <= set(tb.tools)

    def _function_gaps(self, reqs, qs, results, tb) -> list[tuple]:
        """Key function questions asked but not settled: (requirement, text naming the next step of its chain)."""
        if not self._strict_function(tb):
            return []
        return [(r, f"REQUIRED: {r.text} — asked, but the function chain is incomplete: next, {hint} (as a follow-up)")
                for r, hint in inv.untested_function(reqs, qs, results) if r.priority <= 2]

    def _admit(self, raws: list, qs: list[Question], max_q: int, rnd: int) -> tuple[list, int]:
        """Chasing quota: from the second round on, at least half of the new questions must follow up an existing
        question (parent_id). New-topic questions beyond the number of follow-ups are dropped."""
        raws = [r for r in raws if isinstance(r, dict)][:max_q]
        if rnd <= 1 or not qs:
            return raws, 0
        ids = {q.id for q in qs}
        follow = [r for r in raws if str(r.get("parent_id") or "").strip() in ids]
        new = [r for r in raws if str(r.get("parent_id") or "").strip() not in ids]
        keep = follow + new[: len(follow)]
        return keep, len(new) - min(len(new), len(follow))

    def _loop(self, ctx, qs: list[Question], results: list[ToolResult], rounds: int, max_q: int, asked_by: str,
              tag: str) -> tuple[list[Question], list[ToolResult], list[Objection]]:
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        context += self._prior_work_text(ctx)
        tb = self.toolbox(fs)
        hyps = self._hyps(ctx)
        reqs = self._reqs(ctx, hyps)
        rejected: list[Objection] = []
        for rnd in range(1, rounds + 1):
            missing = self._missing_text(reqs, qs, results, tb)
            by_id = {r.id: r for r in results}
            reply = agents.investigate_round(
                self.llm, f"{tag}:r{rnd}", context, self.cfg.disease_phenotype or "(not given)", hyps,
                tb.catalog_text(), agents.log_text(qs), agents.open_text(qs, by_id), missing, rnd, rounds, max_q)
            rejected += self._apply_answers(qs, reply["answers"], results, fs)
            accepted, dropped = self._admit(reply["questions"], qs, max_q, rnd)
            for raw in accepted:
                q = self._new_question(raw, len(qs) + 1, asked_by, rnd, results, tb)
                if q is not None:
                    qs.append(q)
            self.event(stage=tag, action="round", round=rnd, questions=len(qs), results=len(results),
                       dropped_new_topics=dropped)
        known = inv.known_ids({f.id for f in fs}, results)
        return qs, results, rejected + inv.check_answers(qs, known)

    # ---- investigation threads -----------------------------------------------------------------------------
    def _thread_question(self, raw: dict, n: int, asked_by: str, rnd: int, qs: list[Question]) -> Question | None:
        try:
            parent = str(raw.get("parent_id") or "").strip() or None
            q = Question(id=f"Q{n:02d}", kind=inv.normalize_kind(raw.get("kind")), text=str(raw.get("text", "")).strip(),
                         cells=[str(x) for x in raw.get("cells") or []], genes=[str(x) for x in raw.get("genes") or []],
                         hypothesis_ids=[str(x) for x in raw.get("hypothesis_ids") or []],
                         parent_id=parent if parent in {x.id for x in qs} else None, asked_by=asked_by, round=rnd,
                         why=str(raw.get("why") or ""))
        except (TypeError, ValueError, AttributeError):
            return None
        if not q.text:
            return None
        q.step, q.step_label = inv.assign_step(raw.get("step"), qs)
        if q.step and inv.is_exhausted(q.step, qs) and not str(raw.get("new_approach") or "").strip():
            # the data already ran out on this step and the ask names no new kind of test: its best guess stands
            self._deferred.append({"step": q.step, "label": q.step_label, "text": q.text, "asked_by": asked_by})
            self.event(stage="threads", action="deferred", step=q.step, asked_by=asked_by, text=q.text[:200])
            return None
        return q

    def _review(self, ans: dict, q: Question, own: list[ToolResult], execute, tb: Toolbox) -> str | None:
        """System review of a thread's answer before it is final: 'supported' verdicts that rest on no
        discriminating test (inv.test_validity), and a literature search for each supported link if the thread ran
        none. Facts the thread must weigh, not a verdict."""
        sup = [c for c in ans.get("candidates") or [] if isinstance(c, dict)
               and str(c.get("verdict", "")).lower() == "supported" and str(c.get("ligand", "")).strip()][:3]
        if not sup:
            return None
        gene = q.genes[0] if q.genes else ""
        cell = q.cells[0] if q.cells else None
        notes = []
        for c in sup:
            keys = {p for p in re.split(r"[_/\s,+()]+", f"{c.get('ligand', '')} {c.get('receptor', '')}".upper()) if p}
            ok, why = [], []
            for r in own:
                if r.ok and r.tool not in ("upstream_screen", "literature_search"):
                    v, reason = inv.test_validity(r, keys, gene, cell)
                    (ok if v else why).append(r.id if v else f"{r.id}: {reason}")
            if not ok:
                notes.append(f"- Your 'supported' verdict for {c['ligand']} rests on no test that can tell it from its "
                             f"rivals in this thread ({'; '.join(why[:3]) or 'no test was run'}). Call it "
                             f"'untested', or say what discriminating evidence supports it.")
        if "literature_search" in tb.tools and not any(r.tool == "literature_search" for r in own):
            word = re.sub(r"[^A-Za-z ]", " ", cell or "").strip()
            for c in sup[:2]:
                lig = (re.findall(r"[A-Za-z0-9-]+", str(c["ligand"])) or [""])[0]
                query = " ".join([lig] + [x for x in (gene, word) if x and x.upper() != lig.upper()])
                r = execute("literature_search", {"query": query, "n": 4})
                notes.append(f"- Literature for {lig} -> {gene or 'this program'}" + (f" in {cell}" if cell else "")
                             + f": [{r.id}] " + (agents.clip(r.summary, 1500) if r.ok else f"search failed: {r.summary[:200]}"))
        if not notes:
            return None
        return ("REVIEW from the system before your answer is final (checks, not the user):\n" + "\n".join(notes)
                + "\n\nGive your final answer in the answer form. Keep or revise each verdict in light of this. A "
                  "paper that tested the link and found against it can reject it (quote its sentence); a search that "
                  "found nothing on the link lowers nothing: say it is unreported in this cell type. Cite result ids "
                  "you use.")

    def _thread_loop(self, ctx, qs: list[Question], results: list[ToolResult], rounds: int, per_round: int,
                     asked_by: str, tag: str, seeds: list[dict] | None = None, hyps: list[Hypothesis] | None = None
                     ) -> tuple[list[Question], list[ToolResult], list[Objection]]:
        """Plan a few threads, run each as its own tool loop (in parallel), check every answer, repeat. Coverage of the
        required topics is shown to the planner as information; nothing is forced."""
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        context += self._prior_work_text(ctx)
        tb = self.toolbox(fs)
        if tb.has_cells:
            _ = tb.cells  # load once, before threads share the toolbox
        hyps = self._hyps(ctx) if hyps is None else hyps
        reqs = self._reqs(ctx, hyps)
        phen = self.cfg.disease_phenotype or "(not given)"
        rejected: list[Objection] = []
        for rnd in range(1, rounds + 1):
            if rnd == 1 and seeds:
                raws = seeds[:per_round]
            else:
                miss = sorted((r for r in inv.missing(reqs, qs) if r.priority <= 2), key=lambda r: r.kind != "output")
                gaps = [("REQUIRED: " if r.kind == "output" else "") + r.text for r in miss]
                gaps = (gaps + [t for _r, t in self._function_gaps(reqs, qs, results, tb)])[: self.cfg.missing_shown]
                raws = agents.plan_threads(self.llm, f"{tag}:plan{rnd}", context, phen, hyps, self._short_log(qs),
                                           gaps, per_round, rnd, rounds, agents.open_leads(qs),
                                           agents.cross_patterns(qs))
            new = []
            for raw in raws:
                q = self._thread_question(raw, len(qs) + 1, asked_by, rnd, qs)
                if q is not None:
                    qs.append(q)
                    new.append(q)
            if not new:
                break
            # each thread gets its own block of result ids, so ids (and the request cache) do not depend on timing
            base = max([int(r.id[1:]) for r in results if r.id[1:].isdigit()] + [0]) + 1
            block = self.cfg.thread_steps + 2
            log = self._short_log(qs)
            by_id = {q.id: q for q in qs}
            catalog = tb.catalog_text()
            signals = tb.raised_signals(self.cfg.disease)

            def work(item, base=base, block=block, log=log, by_id=by_id, catalog=catalog, signals=signals):
                k, q = item
                own: list[ToolResult] = []

                def execute(tool, args):
                    r = tb.run(ToolCall(tool=tool, args=args), f"R{base + k * block + len(own):04d}")
                    own.append(r)
                    return r
                system, user = agents.thread_prompt(context, phen, hyps, catalog, log, q, by_id.get(q.parent_id or ""),
                                                    self.cfg.thread_steps,
                                                    signals if inv.asks_upstream(q) else "")
                ans, steps = agents.run_thread(self.llm, f"{tag}:{q.id}", system, user, execute,
                                               self.cfg.thread_steps, self.cfg.thread_result_cap,
                                               review=lambda a: self._review(a, q, own, execute, tb),
                                               refusal_ends_thread=True)  # SPEC L2
                return q, ans, steps, own
            with ThreadPoolExecutor(max_workers=max(1, self.cfg.thread_workers)) as ex:
                done = list(ex.map(work, enumerate(new)))
            for q, ans, steps, own in done:
                results.extend(own)
                q.result_ids = [r.id for r in own]
                q.calls = [ToolCall(tool=r.tool, args=r.args) for r in own]
                q.steps = steps
                if ans is None:
                    q.status, q.answer, q.conclusion = "partial", (
                        "The model's safety filter refused a step of this thread; it ended without an answer."
                        if any(s.get("refused") for s in steps) else "The thread ended without an answer."), "none"
                    continue
                q.follow_ups = [str(x) for x in ans.get("follow_ups") or []][:5]
                rejected += self._apply_answers(qs, [{**ans, "question_id": q.id}], results, fs)
                if q.status == "open":  # the answer failed the checks; keep it visible, marked
                    q.status, q.conclusion = "partial", "none"
                    q.answer = "[rejected by the answer checks] " + str(ans.get("answer", ""))[:800]
            results.sort(key=lambda r: int(r.id[1:]) if r.id[1:].isdigit() else 0)
            self.event(stage=tag, action="threads", round=rnd, threads=[q.id for q in new], questions=len(qs),
                       results=len(results))
        known = inv.known_ids({f.id for f in fs}, results)
        return qs, results, rejected + inv.check_answers(qs, known)

    # ---- stages ---------------------------------------------------------------------------------------------
    def _s_load(self, ctx):
        # Always re-read: the dataset fingerprint (file hashes) decides whether anything downstream reruns.
        def dump(ds):
            # without study_question the question is left out entirely, so the record (and every fingerprint) is unchanged
            return ds.model_dump(exclude=set() if self.cfg.study_question else {"question"})

        def fn():
            out = dump(self.study().dataset)
            if self.tissues:  # SPEC I4: the first tissue stays the top-level record, so one-tissue readers still work
                out["tissues"] = {t: dump(self.study(t).dataset) for t in self.tissues}
                seen: dict[str, str] = {}
                for t, d in out["tissues"].items():  # a sample is one tissue's: shared names would merge the tissues
                    for s in {x for ss in d["groups"].values() for x in ss}:
                        if s in seen:
                            raise ValueError(f"sample {s!r} is in tissue {seen[s]!r} and tissue {t!r}; "
                                             "each tissue needs its own sample names (SPEC I4)")
                        seen[s] = t
            return out
        return self.stage("load", [], fn, always=True)

    def _s_findings(self, ctx):
        def one(tissue):
            s, fc, lab = self.study(tissue), self.cfg.findings, self.cfg.lab_tables
            expr = fnd.load_expression(s, fc, cells=lambda: self.cells(tissue))
            self.event(stage="findings", action="expression", source=expr.label if expr else None,
                       genes=len(expr.genes) if expr else 0, lineages=expr.lineages if expr else [],
                       **({"tissue": tissue} if tissue else {}))
            kb = KnowledgeBase(self.kb_dir) if self.cfg.knowledge else None
            kb = kb if kb is not None and kb.available else None  # gene roles and target-gene scores need it
            fs = fnd.build_findings(s, fc, expr, lab_tables=lab, primary=self.cfg.disease, kb=kb)
            if not fs:  # p061 wrote an empty list from a 19,012-gene object and every later stage ran blind
                self.event(stage="findings", action="none", genes=len(expr.genes) if expr else 0,
                           lineages=expr.lineages if expr else [], **({"tissue": tissue} if tissue else {}))
            return fs, fnd.digest(fs, fc), fnd.expected_chance_separations(fc, s, expr, lab, self.cfg.disease)

        def fn():
            if not self.tissues:
                fs, dg, chance = one(None)
                return {"findings": fs, "digest_ids": [f.id for f in dg], "chance_separations": chance}
            # SPEC I4: each tissue scanned against its own reference; ids renumbered so they stay unique
            fs, shown, by = [], set(), {}
            for tissue in self.tissues:
                tf, tdg, chance = one(tissue)
                keep = {f.id for f in tdg}
                for f in tf:
                    old = f.id
                    f.tissue = tissue
                    f.id = f"F{len(fs) + 1:04d}"
                    fs.append(f)
                    if old in keep:
                        shown.add(f.id)
                by[tissue] = chance
            return {"findings": fs, "digest_ids": [f.id for f in fs if f.id in shown],
                    "chance_separations": by[self.tissues[0]], "chance_by_tissue": by}
        return self.stage("findings", ["load"], fn)

    def panel(self, ctx) -> list[Persona]:
        ds, fs, _ = self._findings(ctx)
        cells = [c for f in fs for c in (f.cell_type, f.target_cell_type) if c]
        for tissue in self.tissues or [None]:  # SPEC I4: every tissue's lineages
            spec = self.study(tissue).cells
            if self.cfg.panel is None and spec is not None and Path(spec.path).exists():
                cells += lineages_from_cells(spec)  # every lineage of the study, not only those with findings
        groups = group_order(ds.groups, ds.reference_group, self.cfg.disease)
        return study_panel(self.cfg.panel, cells, self.cfg.disease, groups, ds.reference_group)

    def _s_panel(self, ctx):
        _, _, context = self._findings(ctx)
        panel = self.panel(ctx)

        def fn():
            self.event(stage="panel", action="personas", panel=[p.model_dump() for p in panel])
            return {p.title: agents.panel_propose(self.llm, p, context, self.cfg.disease, self.cfg.panel_hypotheses_each,
                                                  self.cfg.panel_temperature, self.cfg.disease_phenotype or "(not given)")
                    for p in panel}
        return self.stage("panel", ["findings"], fn)

    def _s_generate(self, ctx):
        _, _, context = self._findings(ctx)
        if not ctx.get("panel"):
            return self.stage("generate", ["findings"],
                              lambda: agents.generate(self.llm, context, self.cfg.disease, self.cfg.n_hypotheses))
        proposals = {k: [Hypothesis.model_validate(h) for h in v] for k, v in ctx["panel"].items()}
        return self.stage("generate", ["panel"], lambda: agents.merge_proposals(
            self.llm, context, self.cfg.disease, proposals, self.cfg.n_hypotheses, self.cfg.merge_temperature,
            self.cfg.disease_phenotype or "(not given)"))

    def _s_single(self, ctx):
        _, _, context = self._findings(ctx)
        return self.stage("single", ["findings"],
                          lambda: agents.single_agent(self.llm, context, self.cfg.disease, self.cfg.n_hypotheses))

    def _s_verify_r0(self, ctx):
        src = "single" if self.cfg.mode == "single" else "candidates" if ctx.get("candidates") else "generate"
        ds, fs, _ = self._findings(ctx)
        hyps = self._base_hyps(ctx)

        def fn():
            out = []
            for h in hyps:
                v = verify(h, fs)
                out.append({"hypothesis_id": h.id, "verification": v,
                            "objections": verifier_objections(h, v, fs, self._datasets())})
            return out
        return self.stage("verify_r0", [src, "findings"], fn)

    def _s_investigate(self, ctx):
        who = "single_agent" if self.cfg.mode == "single" else "investigator"

        def fn():
            start = [ToolResult.model_validate(r) for r in (ctx.get("scout") or {}).get("results", [])]
            first: list[Question] = []
            if ctx.get("check"):  # the chase builds on stage 2: its questions are in the log, its results citable
                first = [Question.model_validate(q) for q in ctx["check"]["questions"]]
                start += [ToolResult.model_validate(r) for r in ctx["check"]["results"]]
            if self.cfg.investigation == "threads":
                qs, results, objs = self._thread_loop(ctx, first, start, self.cfg.thread_rounds,
                                                      self.cfg.threads_per_round, who, "investigate")
            else:
                qs, results, objs = self._loop(ctx, [], start, self.cfg.investigate_rounds,
                                               self.cfg.questions_per_round, who, "investigate")
            reqs = self._reqs(ctx)
            return {"questions": qs, "results": results, "coverage": inv.coverage(reqs, qs, results, self._strict_chain(self._toolbox),
                                                                          self._chain_ctx(),
                                                                          self._strict_function(self._toolbox)),
                    "answer_objections": objs}
        return self.stage("investigate", ["scout"], fn)

    def _missing_texts(self, ctx, qs: list[Question]) -> list[str]:
        """Required questions never asked, the output questions first and marked REQUIRED."""
        miss = sorted(inv.missing(self._reqs(ctx), qs), key=lambda r: (r.kind != "output", r.priority))
        return [("REQUIRED: " if r.kind == "output" else "") + r.text for r in miss][: self.cfg.missing_shown]

    EXPANDED_MIN = 0.05  # a cell type whose share of the disease samples is at least 5 points above the reference

    def _reqs(self, ctx, hyps: list[Hypothesis] | None = None) -> list:
        """The required questions: from the hypotheses, plus the output of every cell type the disease expands."""
        if getattr(self, "_expanded", None) is None:
            fs = [Finding.model_validate(f) for f in ctx["findings"]["findings"] if f.get("kind") == "composition"]
            self._expanded = sorted({f.cell_type for f in fs if f.direction == "up" and f.case == self.cfg.disease
                                     and abs(f.effect) >= self.EXPANDED_MIN})
        return inv.requirements(self._hyps(ctx) if hyps is None else hyps, self._expanded)

    def _investigation(self, ctx, name: str) -> tuple[list[Question], list[ToolResult]]:
        d = ctx[name]
        return [Question.model_validate(q) for q in d["questions"]], [ToolResult.model_validate(r) for r in d["results"]]

    def _log_with_patterns(self, qs: list[Question]) -> str:
        """The investigation log with cross-thread patterns, within log_budget: full answers if they fit, else
        shortened answers, else the most recent questions (earlier ones are named, and summarised in stage 2)."""
        pats = agents.cross_patterns(qs)
        tail = ("\n\nPATTERNS ACROSS THREADS (computed from the verdicts):\n" + "\n".join(f"- {p}" for p in pats)
                if pats else "") + self._steps_tail(qs)
        budget = self.cfg.log_budget - len(tail)
        log = agents.log_text(qs)
        if len(log) > budget:
            log = agents.thread_log(qs, cap=300)
        return self._trim(log, qs, budget) + tail

    def _short_log(self, qs: list[Question]) -> str:
        """The log the planner and each thread see (shortened answers), within half the log budget."""
        tail = self._steps_tail(qs)
        return self._trim(agents.thread_log(qs), qs, self.cfg.log_budget // 2 - len(tail)) + tail

    @staticmethod
    def _steps_tail(qs: list[Question]) -> str:
        txt = inv.steps_text(qs)
        return f"\n\nCAUSAL STEPS (each question's step; EXHAUSTED = the data could not settle it):\n{txt}" if txt else ""

    @staticmethod
    def _trim(log: str, qs: list[Question], budget: int) -> str:
        if len(log) > budget:
            lines, kept, size = log.splitlines(), [], 0
            for ln in reversed(lines):
                if size + len(ln) + 1 > budget - 400:
                    break
                kept.append(ln)
                size += len(ln) + 1
            dropped = [q.id for q in qs if q.status != "open"][: len(lines) - len(kept)]
            log = (f"[{len(dropped)} earlier questions not shown for length ({dropped[0]}-{dropped[-1]}); the stage 2 "
                   f"summary in the context covers the pathology check]\n" + "\n".join(reversed(kept)))
        return log

    def _budget_results(self, results: list[ToolResult]) -> list[ToolResult]:
        """Cited results within results_budget, most recent first (the deepest work), shown in id order."""
        out, size = [], 0
        for r in sorted(results, key=lambda r: r.id, reverse=True):
            n = min(len(r.summary), 1500) + 200
            if size + n > self.cfg.results_budget:
                continue
            out.append(r)
            size += n
        return sorted(out, key=lambda r: r.id)

    def _synth(self, ctx, qs, results, objections: str, tag: str, author: str):
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        cited = {i for q in qs for i in q.answer_ids}
        shown = self._budget_results([r for r in results if r.id in cited and r.ok])
        syn = agents.synthesize(self.llm, tag, context, self.cfg.disease_phenotype or "(not given)", self._hyps(ctx),
                                self._log_with_patterns(qs), agents.results_text(shown, cap=1500), objections, author)
        if syn is None:
            return {"synthesis": None, "objections": []}
        lit_ids = {r.id for r in results if r.ok and r.tool == "literature_search" and r.data.get("papers")}
        objs = inv.check_synthesis(syn, inv.known_ids({f.id for f in fs}, results), {q.id for q in qs}, lit_ids)
        if tag.startswith("revise") and self.staged:
            objs += inv.check_phenotype(syn, [i for i, _, _ in self._phenotype_items(ctx)])
        retrieved = {p["pmid"] for r in results if r.ok for p in r.data.get("papers", [])}
        text = json.dumps(syn.model_dump())
        fake = sorted({p for p in cited_pmids(text) if p not in retrieved})
        if fake:
            objs.append(Objection(target="model", kind="invalid_citation", source="verifier",
                                  text=f"PMIDs never retrieved in this investigation: {', '.join(fake)}."))
        return {"synthesis": syn, "objections": objs}

    def _s_synthesize(self, ctx):
        qs, results = self._investigation(ctx, "investigate")
        author = "single_agent" if self.cfg.mode == "single" else "synthesizer"
        return self.stage("synthesize", ["investigate"], lambda: self._synth(ctx, qs, results, "", "synthesize", author))

    def _s_critique(self, ctx):
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        qs, results = self._investigation(ctx, "investigate")
        syn = ctx["synthesize"]["synthesis"]

        def fn():
            if syn is None:
                return {"verdict": "unsupported", "objections": [], "questions": []}
            missing = self._missing_texts(ctx, qs)
            return agents.critique_model(self.llm, context, Synthesis.model_validate(syn), self._log_with_patterns(qs),
                                         missing, self.toolbox(fs).catalog_text(), self.cfg.critic_questions,
                                         inv.known_ids({f.id for f in fs}, results))
        return self.stage("critique", ["synthesize"], fn)

    def _s_chase(self, ctx):
        _, fs, _ = self._findings(ctx)

        def fn():
            qs, results = self._investigation(ctx, "investigate")
            c0 = ctx["critique"]
            streak = 0 if (c0.get("new_tests") or c0.get("new_testable_predictions")) else 1
            by_rank = self.staged and self.cfg.stop_rule == "rank"
            if self.staged and (by_rank or self.cfg.chase_progress in ("model", "steps")):
                streak = 0
            first = ctx["synthesize"].get("synthesis")
            ranking = inv.synthesis_ranking(Synthesis.model_validate(first)) if first else ()
            best = self._model_score(Synthesis.model_validate(first)) if first else (0, 0)
            reviews = [{"round": 1, "verdict": c0.get("verdict"), "sign_off": bool(c0.get("sign_off")),
                        "depth": c0.get("depth", []), "demands": len(c0.get("questions", [])),
                        "new_tests": c0.get("new_tests", 0),
                        "new_testable_predictions": c0.get("new_testable_predictions", 0), "no_progress": streak}]
            model, stop, seeds = None, "first review only", []
            # staged: no fixed number of PI rounds; stop on sign-off, no demands, or three reviews without progress
            limit = self.cfg.gate_cap if self.staged else self.cfg.pi_rounds
            if self.staged and self.cfg.chase_max_rounds:
                limit = min(limit, self.cfg.chase_max_rounds)
            last_objs = [Objection.model_validate(o) for o in ctx["critique"].get("objections", [])]
            if self.cfg.investigation == "threads":
                seeds = [r for r in ctx["critique"].get("questions", []) if isinstance(r, dict)]
                qs, results, objs = self._thread_loop(ctx, qs, results, self.cfg.chase_thread_rounds,
                                                      max(self.cfg.critic_questions, 1), "critic", "chase", seeds)
                # further PI rounds: re-synthesise what is now known, let the PI review it, chase its demands
                _ds, fs2, context = self._findings(ctx, self.cfg.investigate_digest)
                stop = "round limit"
                steps_before = inv.step_registry(qs)
                for r in range(2, limit + 1):
                    if reviews[-1]["sign_off"] or not reviews[-1]["demands"]:
                        stop = "sign-off" if reviews[-1]["sign_off"] else "no demands"
                        break
                    if self.staged and streak >= self.cfg.no_progress_limit:
                        stop = "no progress"
                        break
                    interim = self._synth(ctx, qs, results, "", f"synthesize:pi{r}", "synthesizer")["synthesis"]
                    if interim is None:
                        stop = "interim synthesis unusable"
                        break
                    model = interim
                    score = self._model_score(interim)
                    improved = score[0] > best[0] or score[1] > best[1]
                    best = (max(best[0], score[0]), max(best[1], score[1]))
                    missing = self._missing_texts(ctx, qs)
                    crit = agents.critique_model(self.llm, context, interim, self._log_with_patterns(qs), missing,
                                                 self.toolbox(fs2).catalog_text(), self.cfg.critic_questions,
                                                 inv.known_ids({f.id for f in fs2}, results), tag=f"critique_model:pi{r}")
                    if by_rank:  # the model or its ranked alternatives changed, or a step was newly settled
                        steps_now, now_rank = inv.step_registry(qs), inv.synthesis_ranking(interim)
                        moved = now_rank != ranking or inv.step_progress(steps_before, steps_now)
                        streak = 0 if moved else streak + 1
                        steps_before, ranking = steps_now, now_rank
                    elif self.staged and self.cfg.chase_progress == "steps":
                        steps_now = inv.step_registry(qs)
                        streak = 0 if inv.step_progress(steps_before, steps_now) else streak + 1
                        steps_before = steps_now
                    elif self.staged and self.cfg.chase_progress == "model":
                        streak = 0 if improved else streak + 1
                    else:
                        streak = 0 if (crit.get("new_tests") or crit.get("new_testable_predictions")) else streak + 1
                    reviews.append({"round": r, "verdict": crit.get("verdict"), "sign_off": crit.get("sign_off"),
                                    "depth": crit.get("depth", []), "demands": len(crit.get("questions", [])),
                                    "new_tests": crit.get("new_tests", 0),
                                    "new_testable_predictions": crit.get("new_testable_predictions", 0),
                                    "no_progress": streak})
                    self.event(stage="chase", action="pi_review", round=r, sign_off=crit.get("sign_off"),
                               demands=len(crit.get("questions", [])))
                    last_objs = crit.get("objections", [])
                    seeds = [x for x in crit.get("questions", []) if isinstance(x, dict)]
                    if crit.get("sign_off") or not seeds or (self.staged and streak >= self.cfg.no_progress_limit):
                        stop = ("sign-off" if crit.get("sign_off") else "no demands" if not seeds else "no progress")
                        break
                    qs, results, more = self._thread_loop(ctx, qs, results, 1, max(self.cfg.critic_questions, 1),
                                                          "critic", f"chase{r}", seeds)
                    objs += more
            else:
                tb = self.toolbox(fs)
                for raw in ctx["critique"].get("questions", []):
                    q = self._new_question(raw, len(qs) + 1, "critic", 0, results, tb)
                    if q is not None:
                        qs.append(q)
                qs, results, objs = self._loop(ctx, qs, results, self.cfg.chase_rounds, 4, "investigator", "chase")
            if self.cfg.coverage and self.cfg.investigation == "threads":
                qs, results, more, cov = self._coverage_pass(ctx, fs, qs, results)
                objs += more
            else:
                cov = None
            objs = [Objection.model_validate(o) for o in ctx["investigate"].get("answer_objections", [])] + objs
            reqs = self._reqs(ctx)
            return {"questions": qs, "results": results, "coverage": inv.coverage(reqs, qs, results, self._strict_chain(self._toolbox),
                                                                          self._chain_ctx(),
                                                                          self._strict_function(self._toolbox)),
                    "answer_objections": objs, "pi_reviews": reviews, "pi_objections": last_objs, "model": model,
                    "stop": stop, "open_demands": [str(x.get("text", "")) for x in (seeds or []) if isinstance(x, dict)],
                    "deferred": list(self._deferred), "striking": cov}
        return self.stage("chase", ["critique"], fn)

    @staticmethod
    def _mentions(gene: str, qs: list[Question], results: list[ToolResult]) -> bool:
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(gene) + r"(?![A-Za-z0-9])", re.IGNORECASE)
        return (any(pat.search(" ".join([q.text, *q.genes])) for q in qs)
                or any(pat.search(json.dumps(r.args)) for r in results))

    def _coverage_pass(self, ctx, fs, qs: list[Question], results: list[ToolResult]):
        """Code's coverage check: the top striking differences (computed, tools.striking) that no question or tool
        call has reached are put to the investigators as questions, a few per round, until each has been examined.
        The investigation is open-ended and path-dependent; without this, a run can miss a real difference simply
        because no question led to it (p044: S1 never looked at ZBP1/MLKL, S3 never at IL-18)."""
        tb = self.toolbox(fs)
        if not tb.has_cells:
            return qs, results, [], None
        items = tb.striking(limit=self.cfg.coverage_limit)
        before = [x for x in items if not self._mentions(x["gene"], qs, results)]
        objs: list = []
        todo = list(before)
        per = max(self.cfg.critic_questions, 4)
        n = 0
        while todo:
            batch, todo = todo[:per], todo[per:]
            n += 1
            seeds = [{"kind": "function", "cells": [x["lineage"]], "genes": [x["gene"]], "hypothesis_ids": [],
                      "text": (f"Striking difference not yet examined: {x['gene']} is {x['direction']} in {x['lineage']} "
                               f"beyond every sample of every other group. Is it real in these cells, what is it doing "
                               f"here, what drives it, and how does it relate to the circuits under consideration?"),
                      "calls": [{"tool": "gene_profile", "args": {"gene": x["gene"], "lineage": x["lineage"]}}]}
                     for x in batch]
            qs, results, more = self._thread_loop(ctx, qs, results, 1, len(seeds), "critic", f"coverage{n}", seeds)
            objs += more
        after = [x for x in items if not self._mentions(x["gene"], qs, results)]
        self.event(stage="chase", action="coverage", striking=len(items), unexamined_before=len(before),
                   unexamined_after=len(after), rounds=n)
        return qs, results, objs, {"items": items, "unexamined_before": [x["gene"] for x in before],
                                   "unexamined_after": [x["gene"] for x in after]}

    @staticmethod
    def _model_score(syn: Synthesis) -> tuple[int, int]:
        """How far the integrated model has got: tested chain steps, and total link depth."""
        return (sum(st.kind == "tested" for lk in syn.links for st in lk.steps),
                sum(lk.depth or 0 for lk in syn.links))

    def _s_revise(self, ctx):
        qs, results = self._investigation(ctx, "chase")
        # answer the latest PI review (the first one when there was only one round)
        objs = [Objection.model_validate(o) for o in (ctx["chase"].get("pi_objections")
                                                      or ctx["critique"].get("objections", []))]
        text = "\n".join(f"- [{o.kind}] {o.target}: {o.text}" for o in objs if o.valid)
        if self.staged and ctx["chase"].get("stop") in ("no progress", "round limit", "gate cap"):
            # the chase stopped improving the model: the data have reached their limit on what is still open
            left = ctx["chase"].get("open_demands") or []
            text += ("\n\nSTUCK: the PI's chase stopped because further rounds no longer improved the model. These "
                     "demands were still open:\n" + "\n".join(f"- {d}" for d in left[:8]) + "\nThe data have reached "
                     "their limit on these points. For every open step give your ranked best guesses now (best_guesses), "
                     "each on the strongest rung of evidence it has, and say plainly in the summary that this is where "
                     "the data ran out.")
        deferred = ctx["chase"].get("deferred") or []
        if self.staged and deferred:
            text += ("\n\nEXHAUSTED STEPS asked again without a new kind of test (not run; give each its ranked best "
                     "guess and its decisive observation as the test):\n"
                     + "\n".join(f"- {d['step']} {d['label']}: {d['text'][:300]}" for d in deferred[:10]))
        results = results + [ToolResult.model_validate(r) for r in (ctx.get("linkage") or {}).get("results", [])]
        text += self._linkage_text(ctx)
        items = self._phenotype_items(ctx) if self.staged else []
        if items:
            text += agents.phenotype_text(items)

        def fn():
            out = self._synth(ctx, qs, results, text, "revise", "reviser")
            if self.staged and out["synthesis"] is not None:
                out = self._final_gate(ctx, qs, results, text, out, [])
            if out["synthesis"] is None and ctx["synthesize"].get("synthesis"):
                # keep the first model rather than losing it; say so in the report
                out = {"synthesis": ctx["synthesize"]["synthesis"], "objections": list(ctx["synthesize"]["objections"])
                       + [Objection(target="model", kind="missing_evidence", source="verifier",
                                    text="The revision could not be parsed; this is the unrevised model.")]}
            return out
        dep = "linkage" if ctx.get("linkage") else "experiment" if ctx.get("experiment") else "chase"
        return self.stage("revise", [dep], fn)

    def _phenotype_items(self, ctx) -> list[tuple[str, str, str]]:
        return agents.phenotype_items((ctx.get("dossier") or {}).get("dossier") or {},
                                      (ctx.get("check") or {}).get("summary") or {}, self.cfg.design)

    def _candidates(self, ctx) -> list[str]:
        """The comparison groups other than the patient and the reference: the candidate diagnoses."""
        load = ctx.get("load") or {}
        out = []
        for ds in (load.get("tissues") or {"": load}).values():  # SPEC I4: every tissue's comparators, once each
            ref = ds.get("reference_group")
            out += [g for g in (ds.get("groups") or {}) if g not in (self.cfg.disease, ref) and g not in out]
        return out

    def _final_gate(self, ctx, qs, results, text, out, experiments):
        """Stage 6: the PI reviews the integrated model; its demands are chased in the data and the model rebuilt,
        until it signs off or three reviews bring no progress."""
        _ds, _fs, context = self._findings(ctx, self.cfg.investigate_digest)
        st = {"qs": list(qs), "results": list(results), "out": out}  # the thread loop appends in place

        def material():
            syn = st["out"]["synthesis"]
            syn.experiments_planned = experiments
            objs = "\n".join(f"- [{o.kind}] {o.text}" for o in st["out"]["objections"]) or "(none)"
            items = {i: (sec, t) for i, sec, t in self._phenotype_items(ctx)}
            fit = {f.item.strip().upper(): f for f in syn.phenotype_fit}
            table = "\n".join(f"- {i} [{sec}] {t[:160]} => " + (f"{fit[i].verdict}: {fit[i].reason}"
                               + (f" (links: {'; '.join(fit[i].links)})" if fit[i].links else "") if i in fit
                               else "NOT ACCOUNTED FOR") for i, (sec, t) in items.items())
            return (("PHENOTYPE ACCOUNTING (how the model ties into the disease):\n" + table + "\n\n" if items else "")
                    + "Integrated model (JSON):\n" + json.dumps(syn.model_dump(), indent=1)[:24000]
                    + "\n\nAutomatic checks on it:\n" + objs)

        def act(demands, n):
            qs2, res2, _more = self._thread_loop(ctx, st["qs"], st["results"], 1, max(self.cfg.critic_questions, 1),
                                                 "critic", f"final{n + 1}", demands)
            asks = "\n".join(f"- [PI] {d['text']}" for d in demands)
            new = self._synth(ctx, qs2, res2, text + "\n" + asks, f"revise:r{n + 1}", "reviser")
            st.update(qs=qs2, results=res2)
            if new["synthesis"] is not None:
                st["out"] = new
        reviews = self._gate(context, "6. Integrated model", material, act, "final", final=True)
        st["out"]["synthesis"].experiments_planned = experiments
        return {**st["out"], "final_reviews": reviews, "final_questions": st["qs"][len(qs):],
                "final_results": st["results"][len(results):]}

    # ---- the staged workflow: a PI gate after every stage -------------------------------------------------------
    @property
    def staged(self) -> bool:
        return self.cfg.mode == "multi" and self.cfg.workflow == "staged"

    def _gate(self, context: str, stage: str, material: Callable[[], str], act: Callable[[list[dict], int], None],
              tag: str, final: bool = False, progress: Callable[[], int] | None = None,
              real: Callable[[], tuple] | None = None, cap: int | None = None,
              ranked: Callable[[], tuple] | None = None, splits: Callable[[], int] | None = None) -> list[dict]:
        """The PI reviews a stage until it passes, signs off (final stage only), has no demands, or three reviews in a
        row bring no new test and no new testable prediction. No fixed number of rounds; gate_cap guards a broken
        loop. act(demands, n) does the stage's work on the demands. progress() (literature stages) counts new
        evidence the stage now cites, so a dossier that improves through searches is not closed as stalled.
        real() (circuits): a score of what the stage has actually established (e.g. observed edges); when given, a
        review counts as progress only if the score rose since the best so far, whatever new tests the PI names.
        cap: this gate's own review limit (below gate_cap).
        ranked() (stages holding ranked readings, with stop_rule "rank"): the readings in rank order; a review counts as
        progress only if the ranking changed since the last review, or splits() counts new tests that split two
        readings. This takes the place of real() and progress()."""
        reviews: list[dict] = []
        streak = 0
        by_rank = ranked is not None and self.cfg.stop_rule == "rank"
        best = real() if real is not None else None
        last = ranked() if by_rank else None
        phen = self.cfg.disease_phenotype or "(not given)"
        for n in range(1, min(self.cfg.gate_cap, cap or self.cfg.gate_cap) + 1):
            r = agents.pi_gate(self.llm, f"{tag}:gate{n}", context, phen, stage, material(), reviews)
            if r["verdict"] == "sign_off" and not final:
                r["verdict"] = "pass"
            r["new_cited"] = progress() if progress is not None else 0
            r["repeated"] = bool(reviews) and inv.repeated_demands(r["demands"], reviews[-1]["demands"])
            if by_rank:  # progress means the ranking moved or a test split two readings, not that more tests ran
                now_rank, split = ranked(), (splits() if splits is not None else 0)
                moved = (now_rank != last or split > 0) and not r["repeated"]
                r["rank_changed"], r["split_tests"], last = now_rank != last, split, now_rank
            elif real is not None:  # progress means the stage established something, not that the PI asked for more
                now = real()
                moved = any(a > b for a, b in zip(now, best)) and not r["repeated"]
                best = tuple(max(a, b) for a, b in zip(now, best))
                r["established"] = list(now)
            else:
                moved = (r["new_tests"] > 0 or r["new_testable_predictions"] > 0 or r["new_cited"] > 0) and not r["repeated"]
            streak = 0 if moved else streak + 1
            r.update(review=n, no_progress=streak)
            reviews.append(r)
            closed = ("pass" if r["verdict"] in ("pass", "sign_off") else "no demands" if not r["demands"]
                      else "no progress" if streak >= self.cfg.no_progress_limit else None)
            self.event(stage=tag, action="pi_gate", review=n, verdict=r["verdict"], new_tests=r["new_tests"],
                       new_predictions=r["new_testable_predictions"], demands=len(r["demands"]), closed=closed)
            if closed:
                r["closed_by"] = closed
                break
            act(r["demands"], n)
        else:
            reviews[-1]["closed_by"] = "review cap" if cap and cap < self.cfg.gate_cap else "gate cap"
        return reviews

    def _restricted(self, tb: Toolbox, allowed: set[str], results: list[ToolResult], start: int):
        """A tool executor limited to the knowledge tools (dossier, experiments) and its catalog text."""
        allowed = allowed & set(tb.tools)
        catalog = "\n".join(line for line in tb.catalog_text(staged=True).splitlines()
                            if any(line.startswith(f"- {t}(") for t in allowed))

        lock = threading.Lock()  # parallel circuit attempts share one numbering

        def execute(tool, args):
            with lock:
                rid = f"R{start + len(results):04d}"
                if tool not in allowed:
                    r = ToolResult(id=rid, tool=tool, args=args, ok=False,
                                   summary=f"{tool} is not available in this stage; tools: {', '.join(sorted(allowed))}")
                else:
                    r = tb.run(ToolCall(tool=tool, args=args), rid)
                results.append(r)
            return r
        return execute, catalog

    @staticmethod
    def _lit_ok(results: list[ToolResult]) -> set[str]:
        return {r.id for r in results if r.ok and r.tool in DOSSIER_TOOLS | DRUG_TOOLS}

    def _s_dossier(self, ctx):
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            tb = self.toolbox(fs)
            results: list[ToolResult] = []
            execute, catalog = self._restricted(tb, DOSSIER_TOOLS, results, 5001)
            st: dict = {"dossier": {}, "steps": [], "dropped": 0, "dropped_items": [], "seen": set()}

            index = self.cfg.design == "index_patient"
            cands = self._candidates(ctx)

            def draft(previous: str, tag: str):
                system = agents.DOSSIER_SYSTEM.format(steps=self.cfg.dossier_steps) + (
                    agents.DOSSIER_INDEX.format(candidates=", ".join(cands)) if index else "")
                user = agents.DOSSIER_USER.format(context=context, phenotype=phen, catalog=catalog, previous=previous)
                ans, steps = agents.run_thread(self.llm, tag, system, user, execute, self.cfg.dossier_steps,
                                               self.cfg.thread_result_cap)
                st["steps"] += steps
                if ans is None:
                    return
                ok, out = self._lit_ok(results), {"data_observations": []}
                by_pmid: dict[str, list[str]] = {}
                for r in results:
                    for p in (r.data or {}).get("papers", []) if r.ok else []:
                        by_pmid.setdefault(str(p.get("pmid")), []).append(r.id)
                    for t in (r.data or {}).get("trials", []) if r.ok else []:
                        by_pmid.setdefault(str(t.get("nct", "")).upper(), []).append(r.id)
                known_f = {f.id for f in fs}

                def resolve(y):  # a search id, or a PMID a search here returned (models often cite those)
                    i = inv.normalize_id(str(y))
                    if i in ok:
                        return [i]
                    nct = re.search(r"NCT\d{8}", str(y).upper())
                    return by_pmid.get(nct.group(0) if nct else re.sub(r"\D", "", str(y)), [])
                for key in (*agents.DOSSIER_SECTIONS, "beyond_single_cell"):
                    items = [x for x in ans.get(key) or [] if isinstance(x, dict) and x.get("text")]
                    out[key] = []
                    for x in items:
                        ids = list(dict.fromkeys(i for y in x.get("ids") or [] for i in resolve(y)))
                        fids = [i for i in (inv.normalize_id(str(y)) for y in x.get("ids") or []) if i in known_f]
                        if ids:  # every literature item rests on a search run here
                            item = {"text": str(x["text"]), "ids": ids}
                            if index:  # which candidate disease it describes: a reference point, not the patient
                                a = str(x.get("about") or "").strip()
                                item["about"] = next((c for c in cands if c.lower() == a.lower()), None) or (
                                    a.lower() if a.lower() in ("shared", "general") else "general")
                            if key == "beyond_single_cell":
                                item.update(why=str(x.get("why") or ""), trace=str(x.get("trace") or ""))
                            out[key].append(item)
                        elif fids:  # a data observation, not literature: kept, labelled as such
                            out["data_observations"].append({"text": str(x["text"]), "ids": fids})
                        else:
                            st["dropped"] += 1
                            st["dropped_items"].append({"section": key, "text": x["text"], "ids": x.get("ids")})
                if index:  # the patient's own features, kept only when the submission says them
                    out["patient_features"] = [{"text": str(x.get("text") if isinstance(x, dict) else x).strip()}
                                               for x in ans.get("patient_features") or []
                                               if inv.said_in(str(x.get("text") if isinstance(x, dict) else x),
                                                              f"{phen} {self.cfg.guidance}")]
                known = {f.id for f in fs}
                out["novelty_leads"] = [{"text": str(x["text"]),
                                         "finding_ids": [i for i in x.get("finding_ids") or [] if i in known]}
                                        for x in ans.get("novelty_leads") or [] if isinstance(x, dict) and x.get("text")]
                st["dossier"] = out
            draft("", "dossier:r1")

            def material():
                return ("Dossier:\n" + agents.dossier_text(st["dossier"]) + f"\n\n(items dropped for lacking a search "
                        f"id: {st['dropped']})\n\nSearches run:\n"
                        + "\n".join(f"[{r.id}] {r.tool}({json.dumps(r.args)}){'' if r.ok else ' FAILED'}"
                                    for r in results))

            def act(demands, n):
                draft("Your previous dossier (JSON):\n" + json.dumps(st["dossier"])[:12000]
                      + "\n\nThe PI's demands (address each with searches, then give the full revised dossier):\n"
                      + "\n".join(f"- {d['text']}" for d in demands), f"dossier:r{n + 1}")
            def cited():  # search ids the dossier cites that it did not cite at the last review
                now = {i for k, v in st["dossier"].items() if k != "data_observations" for x in v
                       for i in x.get("ids") or []}
                new, st["seen"] = len(now - st["seen"]), st["seen"] | now
                return new
            reviews = self._gate(context, "1. Pathology dossier", material, act, "dossier", progress=cited)
            return {"dossier": st["dossier"], "results": results, "steps": st["steps"], "dropped": st["dropped"],
                    "dropped_items": st["dropped_items"][-40:], "reviews": reviews}
        return self.stage("dossier", ["findings"], fn)

    def _s_check(self, ctx):
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            _ds, _fs, context = self._findings(ctx, self.cfg.investigate_digest)
            dossier = ctx["dossier"].get("dossier") or {}
            seeds = agents.plan_check(self.llm, "check:plan", context, phen, dossier, self.cfg.check_threads)
            results = [ToolResult.model_validate(r) for r in ctx["dossier"]["results"]]
            qs, results, objs = self._thread_loop(ctx, [], results, 1, self.cfg.check_threads, "analyst", "check",
                                                  seeds, hyps=[])
            st = {"qs": qs, "results": results, "objs": objs,
                  "summary": agents.summarize_check(self.llm, "check:summary1", dossier, self._log_with_patterns(qs))}

            def material():
                return ("Summary:\n" + agents.check_text(st["summary"]) + "\n\nAnalysts' log:\n"
                        + self._log_with_patterns(st["qs"]))

            def act(demands, n):
                qs2, res2, more = self._thread_loop(ctx, st["qs"], st["results"], 1, self.cfg.check_threads, "critic",
                                                    f"check{n + 1}", demands, hyps=[])
                st.update(qs=qs2, results=res2, objs=st["objs"] + more,
                          summary=agents.summarize_check(self.llm, f"check:summary{n + 1}", dossier,
                                                         self._log_with_patterns(qs2)))
            reviews = self._gate(context, "2. Do we see the pathology?", material, act, "check")
            return {"summary": st["summary"], "questions": st["qs"], "results": st["results"],
                    "answer_objections": st["objs"], "reviews": reviews}
        return self.stage("check", ["dossier"], fn)

    def _s_candidates(self, ctx):
        _ds, _fs, context = self._findings(ctx)

        def fn():
            st = {"hyps": [Hypothesis.model_validate(h) for h in ctx["generate"]]}

            def material():
                return "Candidate mechanisms:\n" + "\n".join(
                    f"{h.id}: {h.title}\n  {h.summary}\n" + "\n".join(
                        f"  {s.id}: {s.source_cell} -[{s.mediator}]-> {s.target_cell or '·'} ({s.direction}; "
                        f"{', '.join(s.genes)}; findings {', '.join(s.finding_ids) or '-'})" for s in h.steps)
                    + "".join(f"\n  role: {role_text([r])}: {r.does} (refutes if: {r.refutes_if or '-'}; findings "
                              f"{', '.join(r.finding_ids) or '-'})" for r in h.roles)
                    + (f"\n  predictions: {'; '.join(h.predictions)}" if h.predictions else "") for h in st["hyps"])

            def act(demands, n):
                st["hyps"] = agents.revise_candidates(self.llm, f"candidates:r{n + 1}", context, self.cfg.disease,
                                                      st["hyps"], demands)
            reviews = self._gate(context, "3. Candidates", material, act, "candidates")
            return {"hypotheses": st["hyps"], "reviews": reviews}
        return self.stage("candidates", ["generate", "check"], fn)

    def _s_linkage(self, ctx):
        """Each link of the current model, placed across medicine: this disease, the diseases the dossier says it
        occurs with, related diseases, the same state in other tissues, genetics, therapy. One thread per link."""
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            model = ctx["chase"].get("model") or ctx["synthesize"].get("synthesis") or {}
            syn = Synthesis.model_validate(model) if model else None
            links = (syn.links if syn else [])[: self.cfg.linkage_links]
            tb = self.toolbox(fs)
            prior = [ToolResult.model_validate(r) for r in ctx["chase"]["results"]]
            base = max([int(r.id[1:]) for r in prior if r.id[1:].isdigit()] + [0]) + 1
            block = self.cfg.linkage_steps + 4
            out: dict[int, dict] = {}
            results: list[ToolResult] = []
            steps_log: list[dict] = []

            def run(round_no, demands):
                def one(item):
                    i, lk = item
                    own: list[ToolResult] = []
                    execute, catalog = self._restricted(tb, LIT_TOOLS, own, base + (round_no - 1) * 1000 + i * block)
                    desc = (f"{lk.source} -[{lk.mediator}]-> {lk.target} (depth {lk.depth or '?'}). {lk.note[:600]}")
                    prev = ""
                    if out.get(i):
                        prev = ("Your earlier findings for this link (JSON):\n" + json.dumps(out[i])[:6000])
                    if demands:
                        prev += "\n\nThe PI's demands (address those that concern this link):\n" + "\n".join(
                            f"- {d['text']}" for d in demands)
                    system = agents.LINKAGE_SYSTEM.format(steps=self.cfg.linkage_steps)
                    user = agents.LINKAGE_USER.format(context=context, phenotype=phen, title=syn.title, summary=syn.summary,
                                                      link=desc, catalog=catalog, previous=prev)
                    ans, steps = agents.run_thread(self.llm, f"linkage{round_no}:L{i + 1}", system, user, execute,
                                                   self.cfg.linkage_steps, self.cfg.thread_result_cap,
                                                   refusal_ends_thread=True)  # SPEC L2
                    return i, lk, ans, steps, own
                with ThreadPoolExecutor(max_workers=max(1, self.cfg.thread_workers)) as ex:
                    done = list(ex.map(one, enumerate(links)))
                for i, lk, ans, steps, own in done:
                    results.extend(own)
                    steps_log.extend(steps)
                    ok = self._lit_ok(results) | self._lit_ok(prior)
                    if ans is None:
                        continue
                    found = [{"aspect": str(f.get("aspect", "")), "text": str(f.get("text", "")),
                              "ids": [x for x in (inv.normalize_id(str(y)) for y in f.get("ids") or []) if x in ok]}
                             for f in ans.get("findings") or [] if isinstance(f, dict) and f.get("text")]
                    out[i] = {"link": f"{lk.source} -[{lk.mediator}]-> {lk.target}",
                              "findings": [f for f in found if f["ids"]], "suggests": str(ans.get("suggests", "")),
                              "rung": ans.get("rung")}
            run(1, [])
            seen: set[str] = set()

            def material():
                return "Disease linkage per link (JSON):\n" + json.dumps([out[k] for k in sorted(out)], indent=1)[:24000]

            def cited():
                now = {x for v in out.values() for f in v["findings"] for x in f["ids"]}
                new = len(now - seen)
                seen.update(now)
                return new
            rounds = [1]

            def act(demands, n):
                rounds.append(rounds[-1] + 1)
                run(rounds[-1], demands)
            reviews = self._gate(context, "6a. Disease linkage", material, act, "linkage", progress=cited)
            return {"links": [out[k] for k in sorted(out)], "results": results, "steps": steps_log, "reviews": reviews}
        return self.stage("linkage", ["chase"], fn)

    def _linkage_text(self, ctx) -> str:
        lk = (ctx.get("linkage") or {}).get("links") or []
        if not lk:
            return ""
        lines = ["", "Disease linkage per link (stage 6a; cite these R ids in each link's disease_linkage):"]
        for x in lk:
            lines.append(f"- {x['link']}: {x['suggests']}")
            lines += [f"    [{f['aspect']}] {f['text'][:300]} [{', '.join(f['ids'])}]" for f in x["findings"][:8]]
        return "\n".join(lines)

    @staticmethod
    def _circuit(c, i: int) -> Circuit | None:
        """One circuit from a model reply, tidied: rank, edges with a source, a known status tag, string ids."""
        if not isinstance(c, dict) or not c.get("title"):
            return None
        c = {**c, "rank": c.get("rank") or i,
             "edges": [e for e in c.get("edges") or [] if isinstance(e, dict) and e.get("source")],
             "phenotype": [p for p in c.get("phenotype") or [] if isinstance(p, dict)],
             "predictions": [p for p in c.get("predictions") or [] if isinstance(p, dict)],
             "loops": [str(x) for x in c.get("loops") or []], "unused": [str(x) for x in c.get("unused") or []],
             "support": str(c.get("support") or "")}
        for e in c["edges"]:
            if e.get("status") not in ("bench", "refuted", "observed", "likely", "analogy", "speculative"):
                e["status"] = "speculative"
            e["ids"] = [str(x) for x in e.get("ids") or []]
        c["roles"] = [{**r, "status": r.get("status") if r.get("status") in ("bench", "refuted", "observed", "likely",
                                                                            "analogy", "speculative") else "speculative",
                       "ids": [str(x) for x in r.get("ids") or []], "support": str(r.get("support") or "")}
                      for r in c.get("roles") or [] if isinstance(r, dict) and r.get("cell")]
        try:
            return Circuit.model_validate(c)
        except ValueError:
            return None

    def _s_circuits(self, ctx):
        """Stage 7: with the facts settled, the hypothesizer proposes complete circuits; the PI reviews plausibility."""
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            ledger = (ctx.get("revise") or {}).get("synthesis") or ctx["chase"].get("model") or {}
            tb = self.toolbox(fs)
            diffs = (tb.difference_account(baseline=self.cfg.difference_baseline) if tb.has_cells
                     else "DIFFERENCE ACCOUNT: (no single-cell object)")
            qs = [Question.model_validate(q) for q in ctx["chase"]["questions"]]
            qs += [Question.model_validate(q) for q in (ctx.get("revise") or {}).get("final_questions", [])]
            exhausted = "\n".join(f"- {st['id']} {st['label']}" + (f": would be settled by {st['decisive'][-1]}"
                                    if st["decisive"] else "") for st in inv.step_registry(qs) if st["exhausted"])
            items = "\n".join(f"{i} [{sec}] {t[:300]}" for i, sec, t in self._phenotype_items(ctx)) or "(none)"
            prior = [ToolResult.model_validate(r) for r in ctx["chase"]["results"]]
            prior += [ToolResult.model_validate(r) for r in (ctx.get("linkage") or {}).get("results", [])]
            prior += [ToolResult.model_validate(r) for r in (ctx.get("revise") or {}).get("final_results", [])]
            start = max([int(r.id[1:]) for r in prior if r.id[1:].isdigit()] + [0]) + 1
            results: list[ToolResult] = []  # shared by every attempt, so result ids stay unique
            execute, catalog = self._restricted(tb, CIRCUIT_TOOLS, results, start)
            led = json.dumps(ledger, indent=1)[:30000]
            # every ledger link, numbered, for the mandatory accounting (used / set aside / contradicted)
            link_rows = [lk for lk in (ledger.get("links") or []) if isinstance(lk, dict)]
            link_ids = [f"L{i}" for i in range(1, len(link_rows) + 1)]
            links = "\n".join(f"{i} {lk.get('source', '')} -> {lk.get('target', '')} via {lk.get('mediator', '')}"
                               for i, lk in zip(link_ids, link_rows)) or "(none)"
            k_all = max(1, self.cfg.circuit_attempts)
            if self.cfg.pool_runs and self.cfg.first_run_attempts and not self._pooled_attempts():
                k_all = max(k_all, self.cfg.first_run_attempts)  # nothing to pool yet: more attempts of its own

            def attempt(k: int) -> dict:
                """One independent set of circuits: a draft from the evidence, an optional targeted search on its
                open steps, then the PI's review until the circuits stop establishing anything new."""
                base = "circuits" if k_all == 1 else f"circuits:k{k}"
                st: dict = {"circuits": [], "ranking": "", "objections": [], "steps": [], "sweep": [], "accounting": [],
                            "sweep_text": ""}
                note = (f"\n(Independent attempt {k} of {k_all}: reason from the evidence yourself.)" if k_all > 1
                        else "")

                def targeted_search() -> None:
                    if not (self.cfg.literature and self.cfg.circuit_sweep > 0 and "literature_search" in tb.tools):
                        return
                    drafted = json.dumps([c.model_dump() for c in st["circuits"]], indent=1)[:20000]
                    plan = agents.sweep_plan(self.llm, f"{base}:sweep", phen, drafted, diffs, items,
                                             self.cfg.circuit_sweep)
                    parts = []
                    for q in plan:
                        r = execute("literature_search", {"query": q["query"], "n": 5})  # 5 as before (E13 a)
                        st["sweep"].append({**q, "result_id": r.id, "ok": r.ok})
                        parts.append(f"[{r.id}] ({q['kind']}) {q['query']}: {q['why']}\n{agents.clip(r.summary, 2500)}")
                    st["sweep_text"] = ("\nTARGETED LITERATURE (searched for your first draft's unproven steps; weigh "
                                        "it, it does not replace the data):\n" + ("\n\n".join(parts) or "(no queries)")
                                        + "\n")

                def draft(previous: str, tag: str):
                    user = agents.CIRCUIT_USER.format(context=context, phenotype=phen, ledger=led, differences=diffs,
                                                      exhausted=exhausted or "(none)", items=items, links=links,
                                                      sweep=st["sweep_text"], catalog=catalog,
                                                      previous=previous + note)
                    system = agents.CIRCUIT_SYSTEM.format(steps=self.cfg.circuit_steps)
                    if self.cfg.structured_edges and tb.has_cells:
                        system += agents.STRUCTURED_EDGES.format(
                            lineages=", ".join(sorted(str(x) for x in tb.cells.obs.lineage.unique())))
                    ans, steps = agents.run_thread(self.llm, tag, system, user,
                                                   execute, self.cfg.circuit_steps, self.cfg.thread_result_cap)
                    st["steps"] += steps
                    if ans is None:
                        return
                    cs = []
                    for i, c in enumerate(ans.get("circuits") or [], 1):
                        c = self._circuit(c, i)
                        if c is not None:
                            cs.append(c)
                    cs, art = inv.artefact_circuits(cs)
                    known = inv.known_ids({f.id for f in fs}, prior + results)
                    st["objections"] = art + inv.check_circuits(cs, known, self._lit_ok(prior) | self._lit_ok(results)) + inv.check_coherence(cs)
                    st["circuits"], st["ranking"] = sorted(cs, key=lambda c: c.rank), str(ans.get("ranking") or "")
                    st["accounting"] = [x for x in ans.get("accounting") or [] if isinstance(x, dict)]
                    papers = {r.id for r in prior + results if r.ok and r.tool in inv.LITERATURE_TOOLS}
                    st["objections"] += inv.check_accounting(st["accounting"], link_ids, known, papers,
                                                             self.cfg.lab_results,
                                                             {r.id: r for r in prior + results})

                draft("", f"{base}:r1")
                targeted_search()

                def material():
                    objs = "\n".join(f"- [{o.kind}] {o.text}" for o in st["objections"]) or "(none)"
                    return ("Proposed circuits (JSON):\n"
                            + json.dumps([c.model_dump() for c in st["circuits"]], indent=1)[:24000]
                            + f"\n\nWhat would change the ranking: {st['ranking'] or '(not said)'}"
                            + "\n\nAutomatic checks on the edge tags:\n" + objs + "\n\n" + diffs
                            + ("\n\nTargeted literature searched for the draft:\n"
                               + "\n".join(f"- [{q['result_id']}] ({q['kind']}) {q['query']}" for q in st["sweep"])
                               if st["sweep"] else ""))

                def act(demands, n):
                    draft("Your previous circuits (JSON):\n"
                          + json.dumps([c.model_dump() for c in st["circuits"]])[:14000]
                          + "\n\nThe PI's demands (address each, then give the full revised set of circuits):\n"
                          + "\n".join(f"- {d['text']}" for d in demands), f"{base}:r{n + 1}")

                def established() -> tuple:
                    """What the circuits have actually pinned down: observed edges, published analogies that ran,
                    and disease items the circuits produce."""
                    cs = st["circuits"]
                    return (sum(e.status == "observed" for c in cs for e in c.edges),
                            sum(e.status == "analogy" for c in cs for e in c.edges),
                            len({p.get("item", "") for c in cs for p in c.phenotype if isinstance(p, dict)}))
                reviews = self._gate(context, "7. Circuits", material, act, base, real=established,
                                     cap=self.cfg.circuit_review_cap,
                                     ranked=lambda: inv.circuits_ranking(st["circuits"]))
                return {"attempt": k, "circuits": [c.model_dump() for c in st["circuits"]], "ranking": st["ranking"],
                        "objections": [o.model_dump() if hasattr(o, "model_dump") else o for o in st["objections"]],
                        "steps": st["steps"], "reviews": reviews, "sweep": st["sweep"], "accounting": st["accounting"]}

            if self.cfg.parallel_attempts and k_all > 1:  # independent attempts side by side (wall time / k)
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=k_all) as ex:
                    attempts = list(ex.map(attempt, range(1, k_all + 1)))
            else:
                attempts = [attempt(k) for k in range(1, k_all + 1)]
            out = {"circuits": attempts[0]["circuits"], "ranking": attempts[0]["ranking"],
                   "objections": attempts[0]["objections"], "leads": [], "consensus": False}
            if self.cfg.merge == "vote":
                # structured attempts: code votes on exact links across attempts, the builder wires the voted links
                # several times, and code votes again (mechanist/vote.py)
                from mechanist import vote
                res = vote.run(self.llm, tb, phen, items, attempts, n=self.cfg.builder_votes,
                               log=lambda m: self.event(stage="circuits", action="vote", note=m))
                if res.get("circuits"):
                    cs = [c for c in (self._circuit(c, i) for i, c in enumerate(res["circuits"], 1)) if c]
                    extra = {c["rank"]: {k: c.get(k) for k in ("driver", "effector", "support", "votes")}
                             for c in res["circuits"]}
                    out = {"circuits": [c.model_dump() | extra.get(c.rank, {}) for c in sorted(cs, key=lambda c: c.rank)],
                           "ranking": "Lead: the builder run closest to the majority of builder runs.",
                           "objections": [], "leads": [], "consensus": True, "vote": res["vote"]}
            elif self.cfg.merge in ("arms", "synthesis"):
                # vote on arms, not on whole circuits, and build readings that keep every recurring arm and say how
                # they fit together (mechanist/arms.py); with pool_runs, earlier runs' attempts join the vote
                from mechanist import arms as arms_merge
                pooled = self._pooled_attempts() if self.cfg.pool_runs else []
                pool = [{"circuits": a["circuits"], "ranking": a.get("ranking", "")} for a in attempts] + pooled
                synth = None
                if self.cfg.merge == "synthesis":  # curator, builder, code checks (data, pairs, literature), PI
                    from mechanist import synthesis
                    synth = synthesis.run(self.llm, tb, phen, items, pool, builders=max(1, self.cfg.builders), curators=max(1, self.cfg.curators),
                                          log=lambda m: self.event(stage="circuits", action="synthesis", note=m))
                    plan = synthesis.to_plan(synth) if synth.get("readings") else None
                else:
                    plan = arms_merge.merge(self.llm, "circuits:arms", phen, items, pool)
                if plan:
                    if self.cfg.circuit_view == "attempt":  # 0.4.1: the vote picks; one author's circuit is shown
                        own = [{"circuits": a["circuits"]} for a in attempts]
                        built = synthesis.select_circuits(synth, own) or arms_merge.spine(plan, len(pool))
                    else:
                        built = (arms_merge.spine(plan, len(pool)) if self.cfg.circuit_view == "spine"
                                 else arms_merge.circuits(plan, len(pool)))
                    contested = (synth or {}).get("votes", {}).get("contested") or []
                    # circuits rebuilt from voted arms have no roles: give each the roles its attempts agreed on
                    built = [c if c.get("roles") else {**c, "roles": inv.voted_roles(c, attempts)} for c in built]
                    cs = [c for c in (self._circuit(c, i) for i, c in enumerate(built, 1)) if c]
                    known = inv.known_ids({f.id for f in fs}, prior + results)
                    objs = inv.check_circuits(cs, known, self._lit_ok(prior) | self._lit_ok(results))
                    extra = {c["rank"]: {**{k: c.get(k) for k in ("arms", "links", "distinguishing", "support", "driver",
                                                                 "effector", "parallel_arms", "inside", "chosen_from",
                                                                 "core_match", "also_supported", "reading_title")},
                                         "contested": contested if c["rank"] == 1 else []} for c in built}
                    out = {"circuits": [c.model_dump() | extra.get(c.rank, {}) for c in sorted(cs, key=lambda c: c.rank)],
                           "ranking": "Readings ranked by the evidence for the links that tell them apart, then by how "
                                      "much of the disease they produce, then by how many attempts wired the arms that way.",
                           "objections": objs, "leads": [], "consensus": True, "arms_plan": plan,
                           **({"synthesis": synth} if synth else {}),
                           "pooled_from": [a.get("source") for a in pooled]}
            elif k_all > 1:
                merged = agents.circuit_consensus(self.llm, "circuits:consensus", phen, items, attempts)
                if merged:
                    built = inv.assemble_consensus(merged, attempts)
                    cs = [c for c in (self._circuit(c, i) for i, c in enumerate(built, 1)) if c]
                    cs, art = inv.artefact_circuits(cs)
                    known = inv.known_ids({f.id for f in fs}, prior + results)
                    objs = art + inv.check_circuits(cs, known, self._lit_ok(prior) | self._lit_ok(results)) + inv.check_coherence(cs)
                    # which attempt circuits each merged one stands for (kept off Circuit, whose dump feeds prompts)
                    origin = {c.get("rank"): c.get("merged_from") or [] for c in built}
                    out = {"circuits": [c.model_dump() | {"merged_from": origin.get(c.rank, [])}
                                        for c in sorted(cs, key=lambda c: c.rank)],
                           "ranking": str(merged.get("ranking") or ""), "objections": objs,
                           "leads": [x for x in merged.get("leads") or [] if isinstance(x, dict)], "consensus": True}
            return {**out, "results": results, "attempts": attempts,
                    "steps": [s_ for a_ in attempts for s_ in a_["steps"]],
                    "reviews": [{**r, "attempt": a_["attempt"]} for a_ in attempts for r in a_["reviews"]],
                    "differences": diffs, "sweep": [q for a_ in attempts for q in a_["sweep"]],
                    "accounting": attempts[0]["accounting"] if k_all == 1 else
                    {a_["attempt"]: a_["accounting"] for a_ in attempts}}
        return self.stage("circuits", ["revise"], fn)

    def _pooled_attempts(self) -> list[dict]:
        """Circuit attempts of earlier runs of the same study and disease in this run root (same data, other
        investigations), each once: the arms merge reads them with this run's own attempts."""
        out, seen = [], set()
        root = Path(self.cfg.pool_root) if self.cfg.pool_root else self.dir.parent
        for d in sorted(root.iterdir()):
            f, cfg = d / "circuits.json", d / "config.yaml"
            if d == self.dir or not f.is_file() or not cfg.is_file():
                continue
            try:
                c = yaml.safe_load(cfg.read_text()) or {}
                if c.get("study") != self.cfg.study or str(c.get("disease")) != str(self.cfg.disease):
                    continue
                # attempts built toward another phenotype answer another question: never pooled
                if " ".join(str(c.get("disease_phenotype") or "").split()) != " ".join(self.cfg.disease_phenotype.split()):
                    continue
                data = json.loads(f.read_text())
                # a run's own attempts; a single-attempt run (no attempt list) counts as one attempt
                for a in data.get("attempts") or ([{"circuits": data.get("circuits"), "ranking": data.get("ranking", "")}]
                                                  if data.get("circuits") and not data.get("consensus") else []):
                    key = _sha(a.get("circuits"))
                    if key not in seen and a.get("circuits"):
                        seen.add(key)
                        out.append({"circuits": a["circuits"], "ranking": a.get("ranking", ""), "source": d.name})
            except (OSError, ValueError, yaml.YAMLError):
                continue
        # at most pool_max, taken round-robin across the earlier runs so no one run dominates the vote
        by: dict[str, list[dict]] = {}
        for a in out:
            by.setdefault(a["source"], []).append(a)
        picked: list[dict] = []
        while len(picked) < self.cfg.pool_max and any(by.values()):
            for src in list(by):
                if by[src] and len(picked) < self.cfg.pool_max:
                    picked.append(by[src].pop(0))
        return picked

    def _agenda(self, ctx) -> tuple[list[dict], list[dict]]:
        """The final circuits and their missing links (untested edges, exhausted steps, leads), the agenda of the
        experiment and therapy stages."""
        circs = [c for c in (ctx.get("circuits") or {}).get("circuits") or [] if isinstance(c, dict)]
        qs = [Question.model_validate(q) for q in (ctx.get("chase") or {}).get("questions") or []]
        exhausted = [st for st in inv.step_registry(qs) if st["exhausted"]]
        leads = [x for x in (ctx.get("circuits") or {}).get("leads") or [] if isinstance(x, dict)]
        return circs, inv.missing_links(circs, exhausted, leads)

    def _prior_results(self, ctx) -> list[ToolResult]:
        """Include every completed downstream search before allocating the next R id.

        The chase carries earlier thread results. Repeated copies are safe only if identical.
        """
        by_id: dict[str, ToolResult] = {}
        for name, key in (("dossier", "results"), ("check", "results"), ("chase", "results"), ("linkage", "results"),
                          ("revise", "final_results"), ("circuits", "results"), ("refine", "results"),
                          ("drylab", "results"), ("experiment", "results"), ("therapy", "results"),
                          ("novelty", "results"), ("ruled_out", "results")):
            for record in (ctx.get(name) or {}).get(key) or []:
                result = ToolResult.model_validate(record)
                if by_id.setdefault(result.id, result) != result:
                    raise ValueError(f"Conflicting records for {result.id} at {name}. Resolve before reusing this run.")
        return list(by_id.values())

    def _bench_text(self, ctx) -> str:
        """In a version (docs/VERSIONS.md): what came back from the bench and the scientists, and how it was read."""
        rf = ctx.get("refine")
        if not rf:
            return ""
        every = list(rf.get("earlier") or []) + rf["items"]
        done = sorted({x["experiment"] for x in every if x["kind"] == "result" and x.get("experiment")})
        return ("\n\nINPUT FROM THE SCIENTISTS AFTER THE RUN (X items, by version; results from the bench are the "
                "strongest evidence there is, a dry-lab analysis is data, mostly from samples outside this run, notes "
                "are not data):\n" + versions.items_text(every)
                + "\n\nHow the team read it:\n" + "\n".join(f"- {a.get('item')}: {a.get('verdict')} "
                f"({'; '.join(a.get('bears_on') or [])}): {a.get('reason', '')}" for a in rf.get("accounting") or [])
                + f"\nWhat changed: {rf.get('changes', '')}"
                + (f"\nAlready done at the bench: {', '.join(done)}. Do not propose them again; build on what they "
                   f"found." if done else ""))

    def _s_experiment(self, ctx):
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        context += self._bench_text(ctx) + self._drylab_text(ctx)
        settled = inv.settled_links(ctx.get("drylab") or {})
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            final = (ctx.get("revise") or {}).get("synthesis") if "revise" in ctx else None
            ledger = final or (ctx.get("chase") or {}).get("model") or (ctx.get("synthesize") or {}).get("synthesis") or {}
            circs, ms = self._agenda(ctx)
            model = ({"circuits": circs, "ranking": (ctx.get("circuits") or {}).get("ranking", ""),
                      "evidence_ledger": ledger} if circs else ledger)
            tb = self.toolbox(fs)
            prior = self._prior_results(ctx)
            start = max([int(r.id[1:]) for r in prior if r.id[1:].isdigit()] + [0]) + 1
            results: list[ToolResult] = []
            execute, catalog = self._restricted(tb, EXP_TOOLS, results, start)
            st: dict = {"experiments": [], "not_testable": [], "uncovered": [m["id"] for m in ms], "objections": [],
                        "steps": [], "seen": set(), "unconfirmed": [], "programmes": [], "answered": []}
            nsteps = self.cfg.experiment_steps + self.cfg.experiment_data_steps
            terms = {g for c in circs for e in c.get("edges") or [] if isinstance(e, dict)
                     for g in inv._target_genes(f"{e.get('via', '')} {e.get('source', '')} {e.get('target', '')}")}
            terms |= {w for c in circs for e in c.get("edges") or [] if isinstance(e, dict)
                      for w in re.findall(r"[a-z]{5,}", f"{e.get('source', '')} {e.get('target', '')}".lower())}
            shortlist = inv.papers_text(inv.retrieved_papers(prior, terms, self.cfg.experiment_papers))
            molecules = inv.crucial_molecules(circs, ms, exclude=self._sample_ids())
            mol_text = "\n".join(f"- {m['gene']} | circuits {', '.join(map(str, m['circuits']))} | {m['support']}"
                                 for m in molecules) or "(none)"

            def draft(previous: str, tag: str):
                system = agents.EXPERIMENT_SYSTEM.format(steps=nsteps)
                user = agents.EXPERIMENT_USER.format(context=context, phenotype=phen,
                                                     model=json.dumps(model, indent=1)[:24000] + self._linkage_text(ctx),
                                                     missing=inv.missing_links_text(ms), molecules=mol_text,
                                                     papers=shortlist, catalog=catalog, previous=previous)
                ans, steps = agents.run_thread(self.llm, tag, system, user, execute, nsteps,
                                               self.cfg.thread_result_cap)
                st["steps"] += steps
                if ans is None:
                    return
                papers = {p["pmid"]: p for p in inv.retrieved_papers(prior + results, set(), limit=100000)}
                exps, objs, uncovered = inv.check_experiments(ans.get("experiments") or [], circs, ms,
                                                              self._lit_ok(results) | self._lit_ok(prior), papers)
                exps, sobjs = inv.strip_settled(exps, settled)  # marks what the data answered; never removes lab work
                objs = objs + sobjs
                covered = {m for e in exps for m in e.get("tests") or []}
                uncovered = [m["id"] for m in ms if m["id"] not in covered and m["id"] not in settled]
                mids = {m["id"] for m in ms}
                nt = [{"id": str(x.get("id")), "why": str(x.get("why") or "")} for x in ans.get("not_testable") or []
                      if isinstance(x, dict) and str(x.get("id")) in mids]
                answered, aobjs = inv.check_answered(ans.get("answered_in_data") or [], {r.id for r in results},
                                                     {m["id"] for m in ms}, {int(c.get("rank") or 0) for c in circs})
                objs = objs + aobjs
                done_m = {m for a in answered for m in a["tests"]}
                uncovered = [m for m in uncovered if m not in done_m]
                ranked = inv.rank_experiments(exps, circs)
                progs, pobjs = inv.check_programmes(ans.get("programmes") or [], ranked, circs)
                objs = objs + pobjs
                st.update(experiments=ranked, not_testable=nt, objections=objs, programmes=progs, answered=answered,
                          uncovered=[m for m in uncovered if m not in {x["id"] for x in nt}],
                          unconfirmed=inv.uncovered_molecules(ranked, molecules))

            draft("", "experiment:r1")

            def material():
                return ("Each hypothesis's sequence of experiments (JSON, in the experimentalist's order):\n"
                        + json.dumps(st["programmes"], indent=1)[:9000]
                        + "\n\nThe experiments (JSON):\n" + json.dumps(st["experiments"], indent=1)[:20000]
                        + "\n\nAnswered with this dataset in the stage (JSON):\n" + json.dumps(st["answered"], indent=1)[:6000]
                        + "\n\nCode checks on the plan:\n" + ("\n".join(f"- {o.text}" for o in st["objections"]) or "none")
                        + "\n\nMissing links no experiment covers and none marked not testable: "
                        + (", ".join(st["uncovered"]) or "none")
                        + "\nMolecules the circuits rest on that no experiment checks: "
                        + (", ".join(st["unconfirmed"]) or "none") + "\nMissing links:\n" + inv.missing_links_text(ms))

            def act(demands, n):
                draft("Your previous plan (JSON):\n" + json.dumps({"experiments": st["experiments"],
                                                                  "programmes": st["programmes"],
                                                                  "not_testable": st["not_testable"],
                                                                  "answered_in_data": st["answered"]})[:18000]
                      + "\n\nThe PI's demands (address each, then give the full revised plan):\n"
                      + "\n".join(f"- {d['text']}" for d in demands), f"experiment:r{n + 1}")

            def progress():
                now = {i for e in st["experiments"] for p in e["precedent"] for i in p["ids"]}
                now |= {f"cover:{m}" for e in st["experiments"] for m in e["tests"]}
                new, st["seen"] = len(now - st["seen"]), st["seen"] | now
                return new
            reviews = self._gate(context, "8. Experiments", material, act, "experiment", progress=progress)
            rfx = ctx.get("refine") or {}
            done = [x for x in list(rfx.get("earlier") or []) + list(rfx.get("items") or []) if x["kind"] == "result"]
            return {"experiments": st["experiments"], "programmes": st["programmes"], "done": done,
                    "answered_in_data": st["answered"],
                    "not_testable": st["not_testable"], "uncovered": st["uncovered"],
                    "molecules": molecules, "unconfirmed": st["unconfirmed"], "missing_links": ms,
                    "objections": st["objections"], "results": results, "steps": st["steps"], "reviews": reviews}
        dep = ("circuits" if "circuits" in ctx else "revise" if "revise" in ctx else "linkage" if ctx.get("linkage")
               else "chase")
        return self.stage("experiment", [dep] + (["drylab"] if "drylab" in ctx else []), fn)

    def _drylab_text(self, ctx) -> str:
        """What the dry-lab stage settled in this dataset after the circuits, for the stages that plan, treat and judge."""
        dl = ctx.get("drylab") or {}
        if not dl.get("readout") and not dl.get("not_in_data"):
            return ""
        lines = [f"- {a['test']}" + (f" ({', '.join(a['tests'])})" if a["tests"] else "") + f": {a['question']} -> "
                 f"{a['verdict']}: {a['finding']} [{', '.join(a['ids'][:8])}]"
                 + "".join(f" | circuit {b['circuit']} {b['outcome']}: {b['why']}" for b in a["bears_on"])
                 for a in dl.get("readout") or []]
        cand = {c["id"]: c for c in dl.get("candidates") or []}
        nots = [f"- {x['id']} ({cand.get(x['id'], {}).get('text', '')[:160]}): {x['why']}" for x in dl.get("not_in_data") or []]
        return ("\n\nSETTLED IN THIS DATA (stage 7a, dry-lab completion: every analysis of this dataset the run had named "
                "but not done, run after the circuits; R ids are its results):\n" + ("\n".join(lines) or "(none)")
                + ("\nNot answerable in this dataset (what is missing):\n" + "\n".join(nots) if nots else ""))

    def _s_drylab(self, ctx):
        """Stage 7a, dry-lab completion. Code collects every analysis the run named but did not do (missing links,
        decisive observations the investigators said this data can make, 'untested'/'unrun' notes in the circuits and
        step cards, the PI's demands at every gate); the analyst triages each (run now, already answered, or not in
        this data, saying what is missing); every test runs as its own thread with the full toolset; a read-out says
        what each found and how it bears on each circuit; code checks it; the PI reviews and may demand more tests."""
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            circs, ms = self._agenda(ctx)
            ranks = {int(c.get("rank") or 0) for c in circs}
            prior_qs = [Question.model_validate(q) for q in (ctx.get("chase") or {}).get("questions") or []]
            check_qs = [Question.model_validate(q) for q in (ctx.get("check") or {}).get("questions") or []]
            gates = {"the pathology check": (ctx.get("check") or {}).get("reviews"),
                     "candidates": (ctx.get("candidates") or {}).get("reviews"),
                     "the chase": (ctx.get("chase") or {}).get("pi_reviews"),
                     "disease linkage": (ctx.get("linkage") or {}).get("reviews"),
                     "the integrated model": (ctx.get("revise") or {}).get("final_reviews"),
                     "the circuits": (ctx.get("circuits") or {}).get("reviews")}
            cards = (ctx.get("cards") or {}).get("circuits") or []
            cands = inv.unrun_candidates(circs, ms, prior_qs + check_qs, gates, cards, self.cfg.drylab_candidates)
            prior = self._prior_results(ctx)
            tb = self.toolbox(fs)
            catalog = tb.catalog_text()
            log = "\n".join(f"- {q.id} | {q.text[:180]} | {q.conclusion} | {', '.join(q.result_ids[:6])}"
                             for q in prior_qs + check_qs)[:24000] or "(none)"
            st: dict = {"qs": list(prior_qs), "results": [], "tests": [], "readout": [], "objections": [],
                        "circuits": None, "changes": [], "change_text": "", "regrade_objections": []}

            def regrade(tag: str):
                """The circuits as the tests leave them: each edge a test bears on, regraded by the analyst under
                code's rules (inv.check_regrade)."""
                if not st["readout"]:
                    return
                text = "\n\n".join(
                    f"Circuit {c.get('rank')}: {c.get('title', '')}\nSummary: {c.get('summary', '')}\n" + "\n".join(
                        f"  {i}. {e.get('source', '')} -> {e.get('target', '')} | {e.get('via', '')} | "
                        f"{e.get('status', '')} | {str(e.get('note') or '')[:300]}"
                        for i, e in enumerate((e for e in c.get("edges") or [] if isinstance(e, dict)), 1))
                    for c in circs)
                ans = agents.regrade_drylab(self.llm, tag, agents.DRYLAB_REGRADE_USER.format(
                    circuits=text[:30000], readout=json.dumps(st["readout"], indent=1)[:20000],
                    lab=agents.lab_text(self.cfg.lab_results)))
                new, changes, objs = inv.check_regrade(ans, circs, st["readout"])
                st.update(circuits=new, changes=changes, regrade_objections=objs,
                          change_text=str(ans.get("changes") or ""))

            def known() -> tuple[dict, set[str]]:
                every = {r.id: r for r in prior + st["results"]}
                return every, inv.known_ids({f.id for f in fs}, prior + st["results"])

            def run(tests: list[dict], tag: str):
                tests = tests[: self.cfg.drylab_tests]
                if not tests:
                    return
                seeds = [{"kind": t["kind"], "text": t["text"] + (f" Analysis: {t['how']}" if t["how"] else ""),
                          "cells": t["cells"], "new_approach": "dry-lab completion: the named test, run now",
                          "why": "dry-lab completion" + (f"; covers {', '.join(t['covers'])}" if t["covers"] else "")}
                         for t in tests]
                n0 = len(st["qs"])
                qs, res, objs = self._thread_loop(ctx, st["qs"], list(prior) + st["results"], 1, len(seeds),
                                                  "dry-lab analyst", tag, seeds, hyps=None)
                old = {r.id for r in prior} | {r.id for r in st["results"]}
                st["results"] += [r for r in res if r.id not in old]
                st["qs"] = qs
                st["objections"] += [o.text for o in objs]
                new = qs[n0:]
                for t in tests:  # each test to the thread that ran it (a deferred seed has none)
                    q = next((q for q in new if q.text.startswith(t["text"][:80])), None)
                    t["question_id"] = q.id if q is not None else ""
                    if q is None:
                        st["objections"].append(f"{t['id']} did not run (its step was marked exhausted).")
                st["tests"] += tests
                every, _ids = known()
                qmap = {q.id: q for q in qs}
                user = agents.DRYLAB_SUMMARY_USER.format(
                    circuits="\n".join(f"{c.get('rank')}: {c.get('title', '')}" for c in circs),
                    lab=agents.lab_text(self.cfg.lab_results),
                    answers="\n\n".join(
                        f"{t['id']}: {t['text']}\nQuestion {t['question_id']}: "
                        + (f"[{qmap[t['question_id']].status}; {qmap[t['question_id']].conclusion}] "
                           f"{qmap[t['question_id']].answer[:2500]} (results: "
                           f"{', '.join(qmap[t['question_id']].result_ids)})" if t["question_id"] in qmap else "did not run")
                        for t in tests))
                items = agents.summarize_drylab(self.llm, f"{tag}:readout", user)
                ro, robjs = inv.check_drylab_summary(items, tests, qmap, every, ranks, self.cfg.lab_results)
                st["readout"] += ro
                st["objections"] += robjs

            _every, ids = known()
            tri_user = agents.DRYLAB_TRIAGE_USER.format(
                context=context, phenotype=phen, circuits=json.dumps(circs, indent=1)[:20000],
                candidates=inv.candidates_text(cands), log=log, catalog=catalog, previous="")
            tri, tobjs = inv.check_triage(agents.triage_drylab(self.llm, "drylab:triage", tri_user), cands, ids,
                                          {m["id"] for m in ms}, ranks)
            st["objections"] += tobjs
            self.event(stage="drylab", action="triage", candidates=len(cands), tests=len(tri["tests"]),
                       answered=len(tri["answered"]), not_in_data=len(tri["not_in_data"]),
                       unaccounted=len(tri["unaccounted"]))
            run(tri["tests"], "drylab")
            regrade("drylab:regrade1")

            def material():
                cand = {c["id"]: c for c in cands}
                return ("Candidates (every analysis the run named but did not do):\n" + inv.candidates_text(cands)
                        + "\n\nTests run, with their read-out (JSON):\n" + json.dumps(st["readout"], indent=1)[:16000]
                        + "\n\nAlready answered by earlier results:\n" + "\n".join(
                            f"- {a['id']}: {a['finding']} [{', '.join(a['ids'])}]" for a in tri["answered"])
                        + "\n\nCalled not answerable in this dataset:\n" + "\n".join(
                            f"- {x['id']} ({cand[x['id']]['text'][:160]}): {x['why']}" for x in tri["not_in_data"])
                        + "\n\nCode objections:\n" + ("\n".join(f"- {o}" for o in st["objections"]) or "- none")
                        + "\n\nHow the tests regrade the circuits (status from -> to, with the tests cited):\n"
                        + ("\n".join(f"- circuit {c['circuit']} edge {c['edge']} {c['step']}: {c['from']} -> {c['to']} "
                                      f"({', '.join(c['tests'])}; {', '.join(c['outcome'])}) {c['note']}"
                                      for c in st["changes"] if c["edge"]) or "- none")
                        + (f"\nIn short: {st['change_text']}" if st["change_text"] else "")
                        + ("\nRegrade checks: " + " ".join(st["regrade_objections"]) if st["regrade_objections"] else "")
                        + "\n\nYour demands are run as new tests with the full data toolset; demand only analyses "
                          "of this dataset (anything that needs a lab belongs to the experiment stage).")

            def act(demands, n):
                k = len(st["tests"])
                run([{"id": f"T{k + i:02d}", "text": str(d.get("text") or ""), "kind": str(d.get("kind") or "relation"),
                      "cells": [], "how": "", "covers": [], "m_ids": [], "circuits": []}
                     for i, d in enumerate(demands, 1) if str(d.get("text") or "").strip()], f"drylab{n + 1}")
                regrade(f"drylab:regrade{n + 1}")

            def progress():  # tests newly settled since the last review
                now = {a["test"] for a in st["readout"] if a["verdict"] != "not settled"}
                new, st["seen"] = len(now - st.get("seen", set())), st.get("seen", set()) | now
                return new
            def splits():  # tests that split two circuits, new since the last review
                now = inv.splitting_tests(st["readout"])
                new, st["split_seen"] = len(now - st.get("split_seen", set())), st.get("split_seen", set()) | now
                return new
            reviews = self._gate(context, "7a. Dry-lab completion", material, act, "drylab", progress=progress,
                                 ranked=lambda: inv.circuits_ranking(st["circuits"]), splits=splits)
            return {"candidates": cands, "tests": st["tests"], "answered": tri["answered"],
                    "not_in_data": tri["not_in_data"], "unaccounted": tri["unaccounted"],
                    "readout": inv.renumber_readout(st["readout"], st["circuits"]),
                    "questions": st["qs"][len(prior_qs):], "results": st["results"], "objections": st["objections"],
                    "circuits": st["circuits"], "changes": st["changes"], "change_text": st["change_text"],
                    "regrade_objections": st["regrade_objections"], "reviews": reviews}
        return self.stage("drylab", [d for d in ("circuits", "cards") if d in ctx], fn)

    def _s_ruled_out(self, ctx):
        """Stage 7b, ruled out and why. Code collects every explanation the run argued against (inv.negatives); each
        rejection is stress-tested as its own thread with the full toolset (right cells, the comparator, power,
        over-control, the direct test if it was never run); the analyst writes one entry per item; code keeps only
        numbers the results carry and calls a rejection with no test behind it 'not shown'. The circuits are not
        changed here."""
        def fn():
            circs, _ms = self._agenda(ctx)
            items = inv.negatives(ctx, self.cfg.ruled_out_items)
            prior_qs = [Question.model_validate(q) for q in (ctx.get("chase") or {}).get("questions") or []]
            prior_qs += [Question.model_validate(q) for q in (ctx.get("drylab") or {}).get("questions") or []]
            prior = self._prior_results(ctx)
            if not items:
                # No rejection needs a thread. A supplied question still needs a verdict and its checks.
                if not self._question_text(ctx):
                    return {"items": [], "entries": [], "questions": [], "results": [], "objections": []}
                out = self.decide_and_answer(ctx, circs, [], {r.id: r for r in prior}, [], decide_on=len(circs) >= 2)
                return {"items": [], "questions": [], **out}
            seeds = [{"kind": "function" if it["kind"] == "role" else "relation",
                      "text": agents.RULED_OUT_ASK.format(claim=it["claim"], recorded=it["recorded"], source=it["source"],
                                                          reason=it["reason"] or "(none given)",
                                                          ids=", ".join(it["ids"]) or "(no ids recorded)"),
                      "cells": [it["cell"]] if it["cell"] else [],
                      "new_approach": "stress test of a rejection: the right cells, power, controls, the direct test",
                      "why": f"ruled out and why: {it['id']}"} for it in items]
            n0 = len(prior_qs)
            qs, res, objs = self._thread_loop(ctx, list(prior_qs), list(prior), 1, len(seeds), "ruled-out analyst",
                                              "ruled_out", seeds, hyps=None)
            new_qs = qs[n0:]
            old = {r.id for r in prior}
            new_res = [r for r in res if r.id not in old]
            for it in items:  # each item to the thread that stress-tested it (a deferred seed has none)
                q = next((q for q in new_qs if f"Claim: {it['claim'][:60]}" in q.text), None)
                it["question_id"] = q.id if q is not None else ""
            every = {r.id: r for r in prior + new_res}
            entries, robjs = self.readout_ruled_out(circs, items, new_qs, every)
            out = self.decide_and_answer(ctx, circs, entries, every, new_qs)
            return {"items": items, "entries": out["entries"], "decision": out["decision"], "answers": out["answers"],
                    "whats_new": out["whats_new"], "questions": new_qs, "results": new_res + out["results"],
                    "objections": [o.text for o in objs] + robjs + out["objections"]}
        inputs = ("circuits", "refine", "drylab", "experiment", "therapy", "novelty")
        return self.stage("ruled_out", [d for d in inputs if d in ctx], fn)

    def decide_and_answer(self, ctx, circs: list[dict], entries: list[dict], every: dict, ro_qs: list[Question],
                          decide_on: bool = True) -> dict:
        """The decision before the answer and the answer written from it, as the ruled-out stage and a replay of
        its read-out (scripts/ruled_out_readout.py) both run them. The entries carry the place of this decision and
        of no earlier one (A8), and no objection names a seat label (Q8). The decision's results are added to
        `every`. decide_on=False leaves the decision out (the control a replay compares against)."""
        decision, dres, dobjs = self._decide(ctx, circs, entries, every, ro_qs) if decide_on else ({}, [], [])
        entries = decide.place_entries(entries, decision)
        named = decide.names(decision)
        dobjs = [decide.in_words(o, named) for o in dobjs]
        every.update({r.id: r for r in dres})
        answers, new, aobjs, checked = self._answer_question(ctx, circs, entries, every, decision)
        return {"entries": entries, "decision": decision, "answers": answers, "whats_new": new,
                "results": dres + checked, "objections": dobjs + aobjs}

    def readout_ruled_out(self, circs: list[dict], items: list[dict], new_qs: list[Question], every: dict
                          ) -> tuple[list[dict], list[str]]:
        """The read-out of the stress tests: one entry per item from its thread's answer and results, checked by code.
        Needs no cell data, so a finished stage's threads can be read again (scripts/ruled_out_readout.py)."""
        qmap = {q.id: q for q in new_qs}
        user = agents.RULED_OUT_USER.format(
            circuits="\n".join(f"{c.get('rank')}: {c.get('title', '')}" for c in circs) or "(none)",
            lab=agents.lab_text(self.cfg.lab_results),
            items="\n\n".join(
                f"{it['id']} [{it['kind']}] {it['claim']}\nRecorded: {it['recorded']} ({it['source']}). "
                f"Reason: {it['reason'] or '-'} Rested on: {', '.join(it['ids']) or '-'}\n"
                + (f"Stress test {it['question_id']} [{qmap[it['question_id']].status}]: "
                   f"{qmap[it['question_id']].answer[:2500]}\nIts results:\n" + "\n".join(
                       f"[{i}] " + agents.clip(every[i].summary, 2000 if every[i].tool in inv.LITERATURE_TOOLS else 700)
                       for i in qmap[it['question_id']].result_ids if i in every)
                   if it["question_id"] in qmap else "Stress test: did not run.")
                for it in items)[:90000])
        entries, robjs = inv.check_ruled_out(agents.summarize_ruled_out(self.llm, "ruled_out:readout", user),
                                             items, qmap, every, self.cfg.lab_results)
        self.event(stage="ruled_out", action="readout", items=len(items),
                   verdicts={v: sum(e["verdict"] == v for e in entries) for v in inv.NEGATIVE_VERDICTS})
        return entries, robjs

    def _question_text(self, ctx) -> str:
        """The submitter's question: the study's own and the run's guidance."""
        return "\n".join(x for x in (str((ctx.get("load") or {}).get("question") or "").strip(),
                                     self.cfg.guidance.strip()) if x)

    def _decide(self, ctx, circs: list[dict], entries: list[dict], every: dict, ro_qs: list[Question]
                ) -> tuple[dict, list[ToolResult], list[str]]:
        """The decision before the answer (docs/SPEC.md, section A). Seat the contenders (circuits, then the
        read-out's standing mechanisms); one advocate thread per contender and one thread each for the comparator
        reader, the timeline keeper and the clinician; each thread written up and checked by code (decide.py); every
        pair put to the PI in both orders; the challenger's test aimed at the leader, and its pair asked again when
        the test counts; then the pair at the top asked again, to say whether every asking names the first or the top
        two are not separated (A7; nothing calls first place firm, E12). A contender whose advocate left no write-up that can be used (A3) was not heard: it
        is not ranked and is named as such (A7); with fewer than two heard the decision carries no order. Returns
        (the decision, the role threads' new results, objections). ({}, [], []) when it is switched off; no decision
        and an objection when fewer than two mechanisms sit (A2); a decision without an order when no pair was won
        (A7)."""
        if not self.cfg.decide:
            return {}, [], []
        lab, question = self.cfg.lab_results, self._question_text(ctx)
        standing, seating, sobjs = decide.eligible(entries), None, []
        has_note, said, called = bool((lab or "").strip()), [], False
        # A2: asked whenever a mechanism still stands, also with no circuit to compare it with; and (E11) whenever the
        # run has a bench note and two circuits sit, to say which mechanism each result of the note shows a step of
        if standing or (has_note and len(circs) >= 2):
            called = True
            user = agents.SEAT_USER.format(
                question=question or "(none given)",
                # C5, Q7: a summary or a reason too long for the prompt ends at a sentence, and the cut is said
                circuits="\n".join(f"{c.get('rank')}: {c.get('title', '')}. "
                                   + inv.fit_said(c.get("summary", ""), 800, "this summary")
                                   for c in circs) or "(none)",
                entries="\n".join(f"{e['id']}: {e['claim']} | " + inv.fit_said(e.get("because", ""), 400, "this reason")
                                  for e in standing) or "(none)",
                lab=agents.lab_text(lab))
            asked = max(1, self.cfg.decide_reads)
            for n in range(asked):  # a reply that cannot be read is asked for again, a fresh draw (L4) each time
                reply = agents.seat(self.llm, "decide:seat" + (f":draw{n + 1}" if n else ""), user, draw=n,
                                    seats=bool(standing))
                if reply is not None:
                    seating, said = reply["seats"], reply["bench"]
                    sobjs += decide.seating_repeats(reply.get("later") or [])  # A2: the first row for an entry is read
                    break
        # E11: the bench note tied to its mechanism once, here, before any role argues; code makes each tie
        ties, notes = decide.bench_ties(said, seating or {}, circs, entries, lab)
        if called:
            def named(ids):
                return "; ".join(f'{e["id"]} ("{decide.short(e.get("claim"))}")' for e in standing if e["id"] in ids)

            def taken(n):
                return (f'{"it is" if n == 1 else "each is"} taken as "other": not merged into a circuit, no standing '
                        "from the bench results or the question, not set aside as an artefact")
            gaps = decide.seating_gaps(entries, seating)
            if seating is None:  # a seat given without the seating call is never silent
                sobjs.append(f"The seating could not be read ({asked} draw{'' if asked == 1 else 's'})"
                             + (f", so the standing mechanisms were placed without it: {named(gaps)}; "
                                f"{taken(len(gaps))}." if standing else "."))
            else:
                if n:  # draws, not replies: each draw has the JSON helper's one retry
                    sobjs.append(f"The seating is draw {n + 1}: the {n} before it could not be read.")
                bare = [i for i in gaps if not ties.get(i)]
                held = [i for i in gaps if ties.get(i)]  # left out of the seats, and a result tied to it: it keeps it
                if bare:
                    sobjs.append(f"The seating reply left out {named(bare)}; {taken(len(bare))}.")
                if held:
                    sobjs.append(f"The seating reply left out {named(held)} of its seats and tied a result of the lab "
                                 f"results to {'it: it sits' if len(held) == 1 else 'each: each sits'} on that result, "
                                 "not merged into a circuit.")
                sobjs += [(f'The seating reply\'s "same as" for {eid} ("{wrote}") names no seated circuit, so it was '
                           "not merged into one and is placed as a mechanism of its own.")
                          for eid, wrote in decide.seating_unread(entries, seating, circs)]
            sobjs += notes
            if has_note and not ties:  # said, so that a rule that is not armed by the seating is never silent
                sobjs.append("No result of the lab results was tied to a mechanism at seating, so the bench rule holds "
                             "only for a mechanism that a reader reads the lab results for.")
        seated, unseated = decide.contenders(circs, entries, seating or {}, self.cfg.decide_contenders, lab, question,
                                             ties=ties)
        if len(seated) < 2:
            return {}, [], sobjs + [(f"No decision was made: fewer than two mechanisms were seated ({len(seated)}), so "
                                     f"there was nothing to compare.")]
        keys = [c["key"] for c in seated]
        by_key = {c["key"]: c for c in seated}
        table = "\n".join(f"{c['key']}: {c['title']}. {c['summary']}" for c in seated)

        def seed(text, how):
            return {"kind": "relation", "text": text, "cells": [], "new_approach": how, "why": "the decision before the answer"}
        seeds = [seed(agents.ADVOCATE_ASK.format(key=c["key"], title=c["title"], summary=c["summary"] or "(no summary)"),
                      "the strongest version of one mechanism: what is known per step, the bridge, a prediction")
                 for c in seated]
        seeds += [seed(agents.READER_ASKS[rd].format(table=table), f"one reading across every mechanism: {rd}")
                  for rd in decide.ASPECTS]
        prior_qs = [Question.model_validate(q) for q in (ctx.get("chase") or {}).get("questions") or []]
        prior_qs += [Question.model_validate(q) for q in (ctx.get("drylab") or {}).get("questions") or []]
        qs = prior_qs + list(ro_qs)
        n0 = len(qs)
        qs, res, tobjs = self._thread_loop(ctx, qs, list(every.values()), 1, len(seeds), "decision role", "decide",
                                           seeds, hyps=None)
        objs = sobjs + [o.text for o in tobjs]

        # the findings stage's contrasts are data of this run too (A3): a role may cite one by its F id
        fpool = {f["id"]: ToolResult(id=f["id"], tool=decide.FINDING, args={}, ok=True,
                                     summary=digest_line(Finding.model_validate(f)))
                 for f in (ctx.get("findings") or {}).get("findings") or []}

        def pool():
            return {**fpool, **every, **{r.id: r for r in res}}

        def had(q):
            """What a role had in front of it: its thread's results, and the earlier ones its answer cites."""
            got = pool()
            return list(dict.fromkeys(list(q.result_ids) + [i for i in q.answer_ids if i in got])) if q is not None else []

        def thread(mark):
            return next((q for q in qs[n0:] if q.text.startswith(mark)), None)

        def material(q, head):
            """A3: each result as far as the thread was shown it, so a figure the thread read is in front of its
            write-up; results there is no room for are counted in a line."""
            got = pool()
            return agents.ROLE_USER.format(head=head, status=q.status,
                                           answer=inv.fit_said(q.answer, 8000, "this answer"), lab=agents.lab_text(lab),
                                           results=agents.role_results(
                                               [(i, got[i].tool, got[i].summary) for i in had(q) if i in got],
                                               self.cfg.thread_result_cap))
        briefs, readings, quoted, unheard = {}, [], [], []
        for c in seated:
            q = thread(agents.ADVOCATE_MARK.format(key=c["key"]))
            n, brief = 0, decide.check_brief(None, c["key"], had(q), pool(), lab)
            if q is not None:  # A3: a write-up that cannot be used is asked for again, a fresh draw (L4) each time
                user = material(q, f"MECHANISM {c['key']}: {c['title']}\n{c['summary']}")
                for n in range(max(1, self.cfg.decide_reads)):
                    raw = agents.role_readout(self.llm, f"decide:brief:{c['key']}" + (f":draw{n + 1}" if n else ""),
                                              agents.BRIEF_SYSTEM, user, draw=n)
                    brief = decide.check_brief(raw, c["key"], had(q), pool(), lab)
                    if decide.heard(brief):  # judged on what is left once checked: unreadable and emptied are one case
                        break
            if not decide.heard(brief):  # A7: not heard, so not ranked; it never loses a pair for its advocate's silence
                unheard.append(c["key"])
                objs.append(decide.not_heard_words(c["key"], 0 if q is None else n + 1))
            elif n:
                objs.append(f"The advocate's brief for {c['key']} is write-up {n + 1}: the {n} before it could not be used.")
            briefs[c["key"]] = brief
            objs += [f"{c['key']}: {decide.short(s['step'])}: {s['note']}" for s in briefs[c["key"]]["steps"] if s["note"]]
            # A3: a result or finding it cited from outside its material counts as before, and is said
            if far := decide.heard(brief) and decide.outside_words(f"The advocate of {c['key']}",
                                                                   brief["steps"] + brief["data_for"], had(q)):
                objs.append(far)
        for rd, aspects in decide.ASPECTS.items():
            q = thread(agents.READER_MARKS[rd])
            raws = []
            if q is not None:  # A4: the same material written up decide_reads times, each a fresh draw (L4)
                system = agents.READING_SYSTEM.format(reader=agents.READER_MARKS[rd].rstrip(".").lower(),
                                                      aspects=", ".join(aspects), first=aspects[0])
                user = material(q, "THE MECHANISMS:\n" + table)

                def write_up(n, rd=rd, system=system, user=user):
                    return agents.role_readout(self.llm, f"decide:reading:{rd}" + (f":draw{n + 1}" if n else ""),
                                               system, user, key="readings", draw=n)
                with ThreadPoolExecutor(max_workers=max(1, self.cfg.thread_workers)) as ex:
                    raws = list(ex.map(write_up, range(max(1, self.cfg.decide_reads))))
            raw = None if all(x is None for x in raws) else True
            lost = sum(1 for x in raws if x is None)
            if raw is None:
                objs.append(f"The {rd}'s readings could not be read: " + (
                    f"none of its {len(raws)} write-ups could be." if raws else "it gave none."))
            elif lost:  # A4: said also when another write-up was read
                objs.append(f"{lost} of the {rd}'s {len(raws)} write-ups could not be read: its readings are from the "
                            f"other {len(raws) - lost}.")
            checked = [decide.check_readings(x, rd, keys, had(q), pool(), lab) for x in raws]
            got = decide.pool_readings(checked)
            quoted += decide.quotes(checked)  # Q9: what every write-up quoted, for the answer's writer
            # A4: every reading that does not count is said, also one that pooling replaced by a reading that counts
            objs += list(dict.fromkeys(f"{x['key']} {rd} {x['aspect']} ({x['reading']}) does not count: {x['note']}"
                                       for rows in checked for x in rows if x["note"]))
            # A4: so is a passage quoted beside a reading that does not rest on it, where code could not find it
            objs += list(dict.fromkeys(
                f"{x['key']} {rd} {x['aspect']} ({x['reading']}), the passage quoted beside it: {x['aside']['why']}"
                for rows in checked for x in rows if (x.get("aside") or {}).get("why")))
            # E12: so is a statement on what a bench result leaves open that the reader gave and code did not keep
            objs += list(dict.fromkeys(
                f"{x['key']} {rd} {x['aspect']} ({x['reading']}), what the bench result leaves open: its "
                f"{decide.SCOPE_WORDS[part]} was not kept: {why}."
                for rows in checked for x in rows for part, why in ((x.get("scope") or {}).get("dropped") or {}).items()))
            # A3: so is a result or finding a row cited from outside the reader's material (it counts as before)
            if far := decide.outside_words(f"The {rd}", [x for rows in checked for x in rows], had(q)):
                objs.append(far)
            # A4: so is a later row for a mechanism and aspect the same write-up had already read (the first is kept)
            objs += list(dict.fromkeys(decide.later_rows_words(x) for rows in checked for x in rows if x.get("unread")))
            # A4: so is a reading word the form does not have (the row is kept as silent)
            objs += list(dict.fromkeys(decide.off_form_words(x) for rows in checked for x in rows if x.get("wrote")))
            miss = decide.missing_readings(got, rd, keys)
            if raw is not None and miss:
                objs.append(f"The {rd} gave no reading for: {', '.join(miss)}.")
            readings += got
        phen = self.cfg.disease_phenotype or "(not given)"
        named = decide.names({"contenders": seated})

        def ask(pairs, tag, challenge=None, again=0):
            """Each pair put to the PI once. `again` n is the n-th confirming asking of a pair that was already asked
            (A7): the same prompt as a fresh draw (L4), tagged with the asking it repeats."""
            def one(pair):
                a, b = pair
                seen = decide.as_seen(named, a, b)  # A6: no seat label; the two are "mechanism 1" and "mechanism 2"
                user = agents.PAIR_USER.format(
                    question=question or "(none given)", phenotype=phen, lab=agents.lab_text(lab),
                    one=decide.in_words(decide.mechanism_text(by_key[a], briefs[a], readings), seen),
                    two=decide.in_words(decide.mechanism_text(by_key[b], briefs[b], readings), seen),
                    challenge=agents.PAIR_CHALLENGE.format(challenge=decide.challenge_as_seen(challenge, a, b, named))
                    if challenge else "")
                reply = agents.decide_pair(self.llm, f"{tag}:{a}:{b}" + (f":again{again}" if again else ""), user, draw=again)
                return decide.check_pair(reply, a, b, briefs, readings, challenge, src=user, known=pool(),
                                         tied=decide.tied(seated))
            with ThreadPoolExecutor(max_workers=max(1, self.cfg.thread_workers)) as ex:
                return list(ex.map(one, pairs))
        heard = [k for k in keys if k not in unheard]
        if len(heard) < 2:  # nothing to order: the readings and briefs are kept, the answer is written without an order
            objs.append("Fewer than two advocates were heard: no order was decided.")
            return ({"contenders": seated, "unseated": unseated, "briefs": briefs, "readings": readings, "quoted": quoted,
                     "decisions": [], "challenge": {}, "order": [], "wins": {}, "pairs": [], "unheard": unheard,
                     "questions": [q.model_dump() for q in qs[n0:]]}, [r for r in res if r.id not in set(every)], objs)
        decisions = ask(decide.pair_list(heard), "decide:pair")
        t = decide.tally(heard, decisions)

        def open_pairs(t):
            return [f"{p['a']} against {p['b']}: {p['result']} (no order from this pair)" for p in t["pairs"]
                    if p["result"] in ("split", "undecided")]

        def no_order(t, challenge):
            """A7. No pair was won: the pairs gave no order. No leader, no challenger (or, after its test, no first
            place to ask about); what was compared is kept, and the seating order is not given as a ranking."""
            n = len(t["pairs"])
            objs.extend(decide.ruled_objections(decisions))  # E11: what the rule decided is said, order or none
            objs.extend(open_pairs(t))
            objs.append("No pair was won" + (" once the challenger's test was put to the PI" if challenge else "")
                        + f" ({n} pair{'' if n == 1 else 's'} put to the PI, each undecided or split): no order was "
                        f"decided. The order the mechanisms were seated in is not a ranking.")
            self.event(stage="ruled_out", action="decision", order=[], wins=t["wins"], first={}, unheard=unheard,
                       seated=[c.get("entry") or f"circuit {c.get('rank')}" for c in seated],
                       challenge=challenge.get("result") or "not_run")
            return ({"contenders": seated, "unseated": unseated, "briefs": briefs, "readings": readings, "quoted": quoted,
                     "decisions": decisions, "challenge": challenge, **t, "order": [], "level": [], "unheard": unheard,
                     "confirm": [], "first": {}, "questions": [q.model_dump() for q in qs[n0:]]},
                    [r for r in res if r.id not in set(every)], objs)
        if not any(t["wins"].values()):
            return no_order(t, {})
        leader, rival = t["order"][0], t["order"][1]
        # A5, A7: when the top is level no mechanism leads; the challenger is aimed at the first-listed of those level
        lvl = next((g for g in t["level"] if leader in g), [])
        others = decide.and_words(k for k in lvl if k != leader)
        table = "\n".join(f"{c['key']}: {c['title']}. {c['summary']}" for c in seated if c["key"] in heard)  # its rivals
        n1 = len(qs)
        qs, res, tobjs = self._thread_loop(ctx, qs, res, 1, 1, "decision role", "decide", [seed(
            (agents.CHALLENGER_ASK_LEVEL if lvl else agents.CHALLENGER_ASK).format(
                leader=leader, ltitle=by_key[leader]["title"], rival=rival, rtitle=by_key[rival]["title"], table=table,
                level=others),
            "the one observation that would put a rival ahead of the leader, tested now")], hyps=None)
        objs += [o.text for o in tobjs]
        cq = qs[n1] if len(qs) > n1 else None
        head = (agents.CHALLENGE_HEAD_LEVEL.format(leader=leader, level=others, rival=rival, table=table) if lvl else
                f"THE LEADER: {leader}. ITS NEAREST RIVAL: {rival}.\nTHE MECHANISMS:\n{table}")
        raw = agents.role_readout(self.llm, "decide:challenge",
                                  agents.CHALLENGE_SYSTEM_LEVEL if lvl else agents.CHALLENGE_SYSTEM,
                                  material(cq, head)) if cq is not None else None
        # A5: its result is its own thread's; A3, E2: its positive control may be any test in its material
        challenge = decide.check_challenge(raw, leader, heard, cq.result_ids if cq is not None else [], pool(), lab,
                                           had=had(cq) if cq is not None else None, level=lvl)
        if cq is None:  # nothing was written up: the saved challenge says so, like the objection below
            challenge["note"] = "the challenger left no thread to write up"
        then = decide.level_then_words(challenge)  # A5: said with the test wherever it is reported
        if raw is None:  # L4: one write-up; unreadable is said as that, not as a challenge that named no rival
            objs.append(("The challenger left no thread to write up" if cq is None else
                         "The challenger's write-up could not be read") + f": the challenge to {leader} does not count."
                        + (f" {then}" if then else ""))
        elif challenge["note"]:
            objs.append(f"The challenge to {leader} does not count: {challenge['note']}"
                        + (f"{'' if challenge['note'].endswith('.') else '.'} {then}" if then else ""))
        if challenge["counts"]:  # the leader's pair with that rival is asked again, the test in front of the PI
            decisions += ask([(leader, challenge["rival"]), (challenge["rival"], leader)], "decide:pair2", challenge)
            t = decide.tally(heard, decisions)
            if not any(t["wins"].values()):  # A7: asked again, the pair that had been won is won no more
                return no_order(t, challenge)
        objs += open_pairs(t)
        # A7: first place asked again. The pair at the top, in both seats, as it last stood: with the challenger's
        # test in front of the PI when it counts and is about that pair. The replies are kept apart from the order.
        x, y = t["order"][0], t["order"][1]
        about = challenge["counts"] and {x, y} == {leader, challenge["rival"]}
        wide = next((g for g in t["level"] if x in g and len(g) > 2), [])  # A7: three or more level at the top
        if wide:  # one pair of them asked again settles no first place: nothing is asked, nothing is said about it
            objs.append(f"First place is level among {', '.join(wide)}: the pairs between them did not order them, so "
                        f"the pair at the top was not asked again and the decision makes no statement about first place.")
        confirm = [] if wide else [
            d for n in range(1, max(0, self.cfg.decide_confirm) + 1)
            for d in ask([(x, y), (y, x)], "decide:pair2" if about else "decide:pair", challenge if about else None, n)]
        # A7: of two level at the top, the one named in every asking of first place is listed first
        if (named := decide.named_first(t, decisions, confirm)) is not t:
            t, x, y = named, y, x
            n = len(decide.top_askings(t["order"], decisions, confirm)["rows"])
            objs.append(f"{x} is listed first: it and {y} were level (the pairs did not order them), {y} was listed "
                        f"first, and all {n} askings of first place named {x}.")
        first = {} if wide else decide.first_place(t["order"], decisions, confirm)
        top = decide.top_askings(t["order"], decisions, confirm)
        out = " and ".join(
            ([f"{top['unread']} gave no choice (unreadable, or naming neither of the two)"] if top["unread"] else [])
            + ([f"{top['repeats']} repeated an earlier reply word for word (the backend gave no fresh draw)"]
               if top["repeats"] else []))
        left = top["unread"] + top["repeats"]
        if confirm and not top["fresh"]:  # A7: nothing was confirmed
            objs.append(f"First place was not confirmed: none of the {top['asked']} confirming replies about {x} and "
                        f"{y} counts as an asking (of all the replies about that pair, {out})."
                        + ("" if first else " The decision says nothing about first place."))
        elif first and left:
            objs.append(f"{left} repl{'y' if left == 1 else 'ies'} about {x} and {y} {'was' if left == 1 else 'were'} "
                        f"left out of the count of first place: {out}.")
        objs += decide.ruled_objections(decisions, confirm, t["order"])  # E11: an asking the rule decided is not the PI's
        if first and not first["firm"]:
            was = "came first" if first.get("ruled") else "was named"
            objs.append(f"First place is not separated between {x} and {y}: of {first['askings']} askings of that pair "
                        f"{x} {was} in {first['won'][x]} of {first['askings']} and {y} in {first['won'][y]} of "
                        f"{first['askings']}." + (f" {first['story_alone']} of them rested on argument alone."
                                                  if first["story_alone"] else ""))
        if unheard:  # A7: a seated mechanism was compared with nothing
            objs.append(f"First place is open: {', '.join(unheard)} {'was' if len(unheard) == 1 else 'were'} not "
                        f"compared, so {decide.lead_words(first, t['order'])} only "
                        f"among the {len(heard)} of the {len(keys)} seated mechanisms that were compared.")
        old = set(every)
        new_res = [r for r in res if r.id not in old]
        self.event(stage="ruled_out", action="decision", order=t["order"], wins=t["wins"], first=first, unheard=unheard,
                   seated=[c.get("entry") or f"circuit {c.get('rank')}" for c in seated], challenge=challenge["result"])
        # A5: a decision whose top is level saves no leader. The top is level when the pairs did not order it and the
        # askings of first place did not all name the first-listed (A7).
        led = bool(first.get("firm")) or not any(t["order"][0] in g for g in t["level"])
        return ({"contenders": seated, "unseated": unseated, "briefs": briefs, "readings": readings, "quoted": quoted,
                 "decisions": decisions, "challenge": challenge, **t, **({"leader": t["order"][0]} if led else {}),
                 "unheard": unheard, "confirm": confirm, "first": first,
                 "questions": [q.model_dump() for q in qs[n0:]]}, new_res, objs)

    def _answer_question(self, ctx, circs: list[dict], entries: list[dict], every: dict, decision: dict | None = None
                         ) -> tuple[list[dict], list[dict], list[str], list[ToolResult]]:
        """The submitter's question answered with a committed call per part (docs/BETS.md): from the circuits, what
        each cell population is doing (the ledger's best guesses), the stress-tested rejections and, when the
        decision was made (SPEC A7), its order. None without a question or guidance."""
        question = self._question_text(ctx)
        if not question:
            return [], [], [], []
        syn = (ctx.get("revise") or {}).get("synthesis") or (ctx.get("synthesize") or {}).get("synthesis") or {}
        roles = "\n".join(f"- {b.get('step')}: " + "; ".join(f"{c.get('rank')}. {c.get('explanation')} [{c.get('confidence')}]"
                                                         for c in b.get("candidates") or [] if isinstance(c, dict))
                          for b in syn.get("best_guesses") or [] if isinstance(b, dict))
        circ = "\n\n".join(f"{c.get('rank')}. {c.get('title', '')} ({c.get('support', '')})\n{c.get('summary', '')}\n"
                            + "; ".join(f"{r.get('cell')} = {r.get('role')} ({r.get('status')})"
                                        for r in c.get("roles") or inv.voted_roles(c, (ctx.get("circuits") or {}).get("attempts") or []))
                            for c in circs)
        neg = "\n".join(f"- {e['id']} [{e['kind']}] {e['claim']} | {e['verdict']} | {e.get('standing') or '-'} | {e['because']} | "
                        + "; ".join(f"{t['what']}: {t['result']} ({', '.join(t['ids'])})" for t in e["tests"])
                        for e in entries)
        ds = Dataset.model_validate(ctx["load"])
        others = [g for g in ds.groups if g not in (self.cfg.disease, ds.reference_group)]
        comparators, reference = ", ".join(f'"{g}"' for g in others) or "(none)", ds.reference_group or "(none)"
        tissues = (ctx["load"].get("tissues") or {}) if self.tissues else {}
        if tissues:  # SPEC I4: each tissue's own comparators and reference
            comparators = "; ".join(", ".join(f'"{g}"' for g in d["groups"] if g not in (self.cfg.disease,
                                                                                         d["reference_group"]))
                                    + f" ({t})" for t, d in tissues.items())
            reference = "; ".join(f'"{d["reference_group"]}" ({t})' for t, d in tissues.items())
        nv = ctx.get("novelty") or {}
        novelty = "\n".join([f"- [{c.get('novelty')}] {c.get('claim')}" for c in nv.get("claims") or [] if isinstance(c, dict)]
                            + ([f"Publishability: {(nv.get('publishability') or {}).get('verdict')}: "
                                f"{(nv.get('publishability') or {}).get('why')}"] if nv.get("publishability") else []))
        # A7, Q7: the decision whole; when it is too long for its room, cut between lines and said (also below)
        dtext, dlost = decide.fit_lines(decide.decision_text(decision or {}), 25000)
        user = agents.ANSWER_USER.format(question=question, disease=self.cfg.disease,
                                         comparators=comparators, reference=reference, novelty=novelty[:12000] or "(not run)",
                                         phenotype=self.cfg.disease_phenotype or "(not given)",
                                         circuits=circ[:30000] or "(none)", roles=roles[:20000] or "(none)",
                                         ruled_out=neg[:40000] or "(none)", lab=agents.lab_text(self.cfg.lab_results),
                                         decision=agents.DECISION_BLOCK.format(decision=dtext) if dtext else "")
        if tissues:
            user += "\n\n" + agents.TISSUES_RULE.format(names=", ".join(tissues))
        cited = {i for e in entries for t in e["tests"] for i in t["ids"]}
        cited |= decide.cited_ids(decision or {})  # the results the decision's roles cite; their sentences are no source
        _ds, fs, _c = self._findings(ctx, self.cfg.investigate_digest)
        fby = {f.id: f for f in fs}
        # Supply the actual observations even if no rejection or role cited them. Keep retrieved papers
        # separate from observations and limit the space they take from the decision.
        linked = [i for c in circs for e in c.get("edges") or [] for i in e.get("ids") or []]
        linked += [i for c in nv.get("claims") or [] if isinstance(c, dict) for i in c.get("evidence_ids") or []]
        observations = []
        for i in dict.fromkeys(linked):
            if len(observations) == 12:
                break
            if i in fby:
                text = digest_line(fby[i])
            elif i in every and every[i].ok and every[i].tool not in inv.LITERATURE_TOOLS:
                text = every[i].summary
            else:
                continue
            observations.append(f"[{i}] {agents.clip(text, 500)}")
            cited.add(i)
        papers = []
        for c in nv.get("circuits") or []:
            for paper in c.get("closest_prior") or []:
                i = paper.get("id")
                if i in every and every[i].ok and paper.get("quote") and len(papers) < 4:
                    papers.append(f"Circuit {c.get('rank')} [{i}] PMID {paper.get('pmid')}: "
                                  + agents.clip(paper["quote"], 400))
                    cited.add(i)
        if observations:
            user += "\n\nLinked observations:\n" + "\n".join(observations)
        if papers:
            user += "\n\nRetrieved literature (prior work only):\n" + "\n".join(papers)
        # A7: the decision's own counts are a source; Q10: so are the numbers the researcher's bench note states, which
        # the answer restates (its numbers as whole numbers, not its text: "CD45" states no 45, and "24h" states 24)
        src = " ".join([circ, roles, neg, novelty, decide.own_counts(decision or {}), *sorted(decide.stated(self.cfg.lab_results))]
                       + [every[i].summary for i in cited if i in every] + [digest_line(fby[i]) for i in cited if i in fby])
        known = inv.known_ids({f.id for f in fs}, list(every.values()))
        sources = {i: every[i].summary for i in cited if i in every and every[i].ok}
        sources.update({i: digest_line(fby[i]) for i in cited if i in fby})
        if (self.cfg.lab_results or "").strip():
            known.add("LAB")
            sources["LAB"] = " ".join(sorted(decide.stated(self.cfg.lab_results)))
        first = agents.answer_question(self.llm, "ruled_out:answer", user)
        checked, cobjs = self._run_answer_checks(ctx, first, every)
        reply = first
        if checked:  # the checks and tests the answer named, run on this data: the PI revises with their results
            rtext = "\n\n".join(f"[{r.id}] {r.tool}({json.dumps(r.args, ensure_ascii=False)}): {r.summary[:2500]}"
                                 for r in checked)
            # A7: "the order stands" is said only when an order was decided; without one the block says so itself
            stands = agents.REVISE_DECISION if (decision or {}).get("order") else ""
            dblock = stands + agents.DECISION_BLOCK.format(decision=dtext) if dtext else ""
            revised = agents.answer_question(self.llm, "ruled_out:answer_revise", agents.ANSWER_REVISE_USER.format(
                first=json.dumps(first, ensure_ascii=False)[:40000], results=rtext[:60000], decision=dblock),
                system=agents.ANSWER_REVISE_SYSTEM)
            reply, robjs = inv.revised_reply(first, revised, [r.id for r in checked])  # A7: only what can be shown
            cobjs = cobjs + robjs
            src += " " + " ".join(r.summary for r in checked if r.ok)
            known |= {r.id for r in checked if r.ok}
            sources.update({r.id: r.summary for r in checked if r.ok})
        answers, new, objs = inv.check_question_answers(  # A7, Q9: words the decision asks for are no hedge there
            reply, src, known, first_open=decide.first_unsettled(decision), unreported=decide.unreported(decision),
            sources=sources)
        if dlost:
            cobjs = cobjs + [(f"The decision was too long for the answer's prompt: its last {dlost} line"
                              f"{' was' if dlost == 1 else 's were'} not shown to the answer's writer.")]
        return answers, new, cobjs + objs, checked

    MAX_CHECKS, MAX_TESTS = 12, 6

    def _run_answer_checks(self, ctx, first: dict, every: dict) -> tuple[list[ToolResult], list[str]]:
        """Run what the answer named before the page is written: every robustness check (a per-sample feature, the
        disease against each other group, without its top donors, leaving each out) through the robustness tool, and
        every other in-data test as its own thread with the full toolset. Without the cell data nothing runs, and the
        objection says so."""
        items = list(first.get("answers") or []) + list(first.get("whats_new") or [])
        feats = list(dict.fromkeys(str(f).strip() for it in items for f in it.get("checks") or [] if str(f).strip()))
        tests = list(dict.fromkeys(str(t).strip() for it in items for t in it.get("tests") or [] if str(t).strip()))
        if not feats and not tests:
            return [], []
        _ds, fs, _c = self._findings(ctx)
        tb = self.toolbox(fs)
        if not tb.has_cells:
            return [], [f"{len(feats) + len(tests)} named in-data checks not run: this run has no cell data loaded."]
        base = max([int(i[1:]) for i in every if i[1:].isdigit()] + [0]) + 1
        out = [tb.run(ToolCall(tool="robustness", args={"feature": f}), f"R{base + k:04d}")
               for k, f in enumerate(feats[: self.MAX_CHECKS])]
        objs = [f"robustness({r.args['feature']}) failed: {r.summary[:160]}" for r in out if not r.ok]
        if tests:
            prior_qs = [Question.model_validate(q) for q in (ctx.get("chase") or {}).get("questions") or []]
            seeds = [{"kind": "relation", "text": t, "cells": [], "new_approach": "a test the answer named, run now",
                      "why": "run before the answer is shown"} for t in tests[: self.MAX_TESTS]]
            prior = list(every.values()) + out
            seen = {r.id for r in prior}  # _thread_loop appends to the list it receives
            qs, res, tobjs = self._thread_loop(ctx, list(prior_qs), list(prior), 1, len(seeds), "answer analyst",
                                               "answer_checks", seeds, hyps=None)
            out += [r for r in res if r.id not in seen]
            nxt = max([int(r.id[1:]) for r in prior + out if r.id[1:].isdigit()] + [0]) + 1
            for k, q in enumerate(qs[len(prior_qs):]):  # each test's answer, as a result the revision can read and cite
                out.append(ToolResult(id=f"R{nxt + k:04d}", tool="test", args={"test": q.text[:300]},
                                      ok=q.status != "open", summary=f"{q.answer} (results: {', '.join(q.result_ids)})"))
            objs += [o.text for o in tobjs]
        return out, objs

    def _s_cards(self, ctx):
        """A mechanism card per circuit step: sender, signal, receptor, receiver, effect, how it links to its
        neighbours, and its evidence (seen here, published, still to show), checked against the cited results."""
        def fn():
            circs, _ms = self._agenda(ctx)
            res = {r.id: r for r in self._prior_results(ctx)}
            out, dropped = [], []
            for c in circs:
                edges = [e for e in c.get("edges") or [] if isinstance(e, dict)]
                ids = list(dict.fromkeys(i for e in edges for i in e.get("ids") or [] if i in res))
                evidence = "\n\n".join(f"[{i}] {res[i].tool}({json.dumps(res[i].args, ensure_ascii=False)})\n{res[i].summary}"
                                        for i in ids)[:60000]
                steps = "\n".join(f"{k}. {e.get('source', '')} -> {e.get('target', '')} | {e.get('via', '')} | "
                                  f"{e.get('status', '')} | {e.get('note', '')} | {', '.join(e.get('ids') or []) or '-'}"
                                  for k, e in enumerate(edges, 1))
                user = agents.CARDS_USER.format(title=c.get("title", ""), summary=c.get("summary", ""), steps=steps,
                                                evidence=evidence or "(no results cited)")
                got, bad = inv.check_cards(agents.cards(self.llm, f"cards:c{c.get('rank')}", user), edges, res)
                out.append({"rank": c.get("rank"), "cards": got})
                dropped += [{"rank": c.get("rank"), **b} for b in bad]
            return {"circuits": out, "dropped": dropped}
        return self.stage("cards", ["circuits"], fn)

    def _s_refine(self, ctx):
        """A version's first stage (docs/VERSIONS.md): the new input (ctx["inputs"], X items) read against the circuits
        and their experiment plan; steps regraded bench / refuted, circuits re-ranked; the PI reviews like any stage.
        Returns the refined circuits beside the accounting; the version's circuits.json is written from them."""
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        phen = self.cfg.disease_phenotype or "(not given)"
        ver = ctx["inputs"]

        def fn():
            parent = (ctx.get("circuits") or {}).get("circuits") or []
            plan = "\n".join(
                f"- {e.get('id')}: {e.get('title', '')}\n  shows: {str(e.get('shows', ''))[:500]}\n  refutes if: "
                f"{str(e.get('refutes_if', ''))[:400]}\n  predictions: "
                + "; ".join(f"circuit {x.get('circuit')} {x.get('outcome')}" for x in e.get("predictions") or [])
                for e in (ctx.get("experiment") or {}).get("experiments") or []) or "(no plan)"
            tb = self.toolbox(fs)
            prior = self._prior_results(ctx)
            start = max([int(r.id[1:]) for r in prior if r.id[1:].isdigit()] + [0]) + 1
            results: list[ToolResult] = []
            execute, catalog = self._restricted(tb, CIRCUIT_TOOLS, results, start)
            old = list(ver.get("earlier") or [])  # earlier versions' items: still citable, their grades stand
            xids = {x["id"] for x in old + ver["items"]}
            st: dict = {"circuits": [], "ranking": "", "accounting": [], "changes": "", "objections": [], "steps": [],
                        "dropped": []}

            def draft(previous: str, tag: str):
                user = agents.REFINE_USER.format(context=context, phenotype=phen, version=ver.get("parent_version", 1),
                                                 circuits=json.dumps(parent, indent=1), plan=plan,
                                                 items=versions.items_text(ver["items"]) + (
                                                     "\n\nEARLIER INPUT (read in earlier versions; the grades it "
                                                     "set stand unless the new input changes them):\n"
                                                     + versions.items_text(old) if old else ""), catalog=catalog,
                                                 previous=previous)
                ans, steps = agents.run_thread(self.llm, tag, agents.REFINE_SYSTEM.format(steps=self.cfg.circuit_steps),
                                               user, execute, self.cfg.circuit_steps, self.cfg.thread_result_cap)
                st["steps"] += steps
                if ans is None:
                    return
                cs = [c for c in (self._circuit(c, i) for i, c in enumerate(ans.get("circuits") or [], 1)) if c]
                dropped = [x for x in ans.get("dropped") or [] if isinstance(x, dict) and x.get("title")]
                gone = {str(x["title"]).strip().lower() for x in dropped} | {c.title.strip().lower() for c in cs}
                for pc in parent:  # a circuit neither returned nor dropped is kept as it was, at the end
                    if str(pc.get("title", "")).strip().lower() not in gone:
                        kept = self._circuit({**pc, "rank": len(cs) + 1}, len(cs) + 1)
                        if kept is not None:
                            cs.append(kept)
                st["dropped"] = dropped
                known = inv.known_ids({f.id for f in fs}, prior + results) | xids
                objs = inv.check_circuits([c for c in cs], known, self._lit_ok(prior) | self._lit_ok(results))
                objs += inv.check_bench(cs, old + ver["items"], parent)
                st["accounting"] = [x for x in ans.get("accounting") or [] if isinstance(x, dict)]
                objs += inv.check_items(st["accounting"], ver["items"])
                st.update(circuits=sorted(cs, key=lambda c: c.rank), ranking=str(ans.get("ranking") or ""),
                          changes=str(ans.get("changes") or ""), objections=objs)

            draft("", "refine:r1")

            def material():
                return ("New input:\n" + versions.items_text(ver["items"]) + "\n\nHow each item was read:\n"
                        + json.dumps(st["accounting"], indent=1)[:8000] + f"\n\nWhat changed: {st['changes']}"
                        + "\n\nRefined circuits (JSON):\n" + json.dumps([c.model_dump() for c in st["circuits"]],
                                                                         indent=1)[:20000]
                        + "\n\nAutomatic checks:\n" + ("\n".join(f"- [{o.kind}] {o.text}" for o in st["objections"])
                                                         or "(none)"))

            def act(demands, n):
                draft("Your previous answer (JSON):\n" + json.dumps({"accounting": st["accounting"],
                      "changes": st["changes"], "circuits": [c.model_dump() for c in st["circuits"]]})[:16000]
                      + "\n\nThe PI's demands (address each, then give the full revised answer):\n"
                      + "\n".join(f"- {d['text']}" for d in demands), f"refine:r{n + 1}")
            reviews = self._gate(context, "R. Refining after new input", material, act, "refine",
                                 cap=self.cfg.circuit_review_cap, ranked=lambda: inv.circuits_ranking(st["circuits"]))
            return {"circuits": [c.model_dump() for c in st["circuits"]], "ranking": st["ranking"],
                    "accounting": st["accounting"], "changes": st["changes"], "items": ver["items"], "earlier": old,
                    "dropped": st["dropped"],
                    "objections": st["objections"], "steps": st["steps"], "reviews": reviews, "results": results}
        return self.stage("refine", ["circuits"], fn)

    def _s_therapy(self, ctx):
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        context += self._bench_text(ctx) + self._drylab_text(ctx)
        phen = self.cfg.disease_phenotype or "(not given)"

        def fn():
            circs, ms = self._agenda(ctx)
            targets = inv.therapy_targets(circs, ms, self.cfg.therapy_targets, self._sample_ids())
            tb = self.toolbox(fs)
            prior = self._prior_results(ctx)
            start = max([int(r.id[1:]) for r in prior if r.id[1:].isdigit()] + [0]) + 1
            results: list[ToolResult] = []
            execute, catalog = self._restricted(tb, DRUG_TOOLS, results, start)
            symbols = set(tb.cells.gene_names) if tb.has_cells else set()
            if tb.kb is not None:
                lr = tb.kb._table("lr_consensus.csv")
                symbols |= {u.upper() for col in ("ligand", "receptor") for x in lr[col] for u in str(x).split("_")}
            receptors_of = (lambda g: tb.kb.pairs(g)[1]["receptors"]) if tb.kb is not None else (lambda g: [])
            for t in targets:  # every target's drugs are looked up by code, before any model call: the gene, a
                # family's members, and each ligand's receptors (many drugs block the receptor, not the ligand)
                t["lookups"] = inv.expand_target(t["gene"], symbols, receptors_of)
                for lk in t["lookups"]:
                    execute("gene_drugs", {"gene": lk["gene"]})
            cell_tg: list[dict] = []
            if tb.has_cells:  # cell-type targets: the data's own markers of each lineage the circuits use
                names = tb.cells.gene_names
                markers = {lin: [names[j] for j in idx][:6] for lin, idx in tb._lineage_markers().items()}
                cell_tg = inv.cell_targets(circs, markers, cellfig.cells_in)
                for ct in cell_tg:
                    for g in ct["genes"]:
                        execute("gene_drugs", {"gene": g})
            items = self._phenotype_items(ctx)
            therapy_texts = " ".join(t for _i, sec, t in items if "therap" in sec)
            reported = {i: sec.split(":")[0] for i, sec, _t in items if "therap" in sec and ":" in sec}

            def lookups() -> dict[str, dict]:
                return {str(r.data.get("gene", "")).upper(): r.data for r in results if r.tool == "gene_drugs" and r.ok}

            def targets_text() -> str:
                lk = lookups()
                lines = []
                for t in targets:
                    parts, empty = [], []
                    for x in t.get("lookups") or [{"gene": t["gene"], "via": "named"}]:
                        d = lk.get(x["gene"]) or {}
                        ds = d.get("drugs") or []
                        alias = str(d.get("symbol") or x["gene"]).upper()
                        if not ds:
                            empty.append(x["gene"] + (f" [matched as {alias}]" if alias != x["gene"] else ""))
                            continue
                        drugs = "; ".join(f"{e['drug']} ({e.get('stage') or '?'}; "
                                          + ", ".join(sorted({a['action'] for a in e.get('actions') or [] if a.get('action')}))
                                          + f"; {', '.join((e.get('indications') or [])[:3])})" for e in ds[:6])
                        tag = x["gene"] + ("" if x["via"] == "named" else f" ({x['via']})") + (
                            f" [Open Targets matched it as {alias}]" if alias != x["gene"] else "")
                        parts.append(f"{tag}: {drugs}")
                    if empty:
                        parts.append("no drugs: " + ", ".join(empty))
                    lines.append(f"- {t['gene']} | circuits {', '.join(map(str, t['circuits']))} | {t['support']} | "
                                 f"{', '.join(t['untested']) or '-'} | " + " || ".join(parts))
                return "\n".join(lines) or "(none)"

            def cells_text() -> str:
                lk = lookups()
                lines = []
                for ct in cell_tg:
                    drugs = "; ".join(f"{g}: " + (", ".join(f"{d['drug']} ({d.get('stage') or '?'})"
                                                            for d in (lk.get(g.upper()) or {}).get("drugs", [])[:4]) or "none")
                                      for g in ct["genes"])
                    lines.append(f"- {ct['lineage']} | circuits {', '.join(map(str, ct['circuits']))} | {drugs}")
                return "\n".join(lines) or "(no cell data)"
            st: dict = {"hypotheses": [], "pathways": [], "objections": [], "steps": [], "seen": set(), "passed": []}

            def draft(previous: str, tag: str):
                system = agents.THERAPY_SYSTEM.format(steps=self.cfg.therapy_steps)
                user = agents.THERAPY_USER.format(
                    context=context, phenotype=phen, circuits=json.dumps(circs, indent=1)[:20000],
                    missing=inv.missing_links_text(ms),
                    items="\n".join(f"{i} [{sec}] {t[:300]}" for i, sec, t in items), targets=targets_text(),
                    cells=cells_text(), catalog=catalog, previous=previous)
                ans, steps = agents.run_thread(self.llm, tag, system, user, execute, self.cfg.therapy_steps,
                                               self.cfg.thread_result_cap)
                st["steps"] += steps
                if ans is None:
                    return
                hyps, objs = inv.check_therapies(ans.get("hypotheses") or [], lookups(), circs, ms,
                                                 {i for i, _s, _t in items}, therapy_texts, self.cfg.disease, cell_tg,
                                                 design=self.cfg.design,
                                                 reported={i: (sec, t) for i, sec, t in items if i in reported},
                                                 sections={i: sec for i, sec, _t in items})
                via = {x["gene"]: x["via"] for t in targets for x in t.get("lookups") or [] if x["via"] != "named"}
                for h in hyps:
                    h["via"] = via.get(h["target"], "")
                st.update(hypotheses=hyps, objections=objs, passed=[x for x in ans.get("passed_over") or []
                                                                   if isinstance(x, dict) and x.get("drug")],
                          pathways=inv.pathway_weights(ans.get("pathways") or [], targets, hyps, circs))

            draft("", "therapy:r1")

            def material():
                return ("Therapeutic hypotheses (JSON; stage, action and evidence level set by code from the lookups):\n"
                        + json.dumps(st["hypotheses"], indent=1)[:16000] + "\n\nPathways:\n"
                        + json.dumps(st["pathways"], indent=1)[:4000] + "\n\nCode objections:\n"
                        + "\n".join(f"- {o.text}" for o in st["objections"]))

            def act(demands, n):
                draft("Your previous answer (JSON):\n" + json.dumps({"hypotheses": st["hypotheses"],
                                                                    "pathways": st["pathways"]})[:12000]
                      + "\n\nThe PI's demands (address each, then give the full revised answer):\n"
                      + "\n".join(f"- {d['text']}" for d in demands), f"therapy:r{n + 1}")

            def progress():
                now = {(h["drug"], h["target"]) for h in st["hypotheses"]}
                new, st["seen"] = len(now - st["seen"]), st["seen"] | now
                return new
            reviews = self._gate(context, "9. Therapeutic hypotheses", material, act, "therapy", progress=progress)
            considered = inv.considered_drugs(targets, lookups(), st["hypotheses"], st["objections"], st["passed"])
            return {"hypotheses": st["hypotheses"], "pathways": st["pathways"], "targets": targets, "cell_targets": cell_tg,
                    "considered": considered, "passed_over": st["passed"],
                    "missing_links": ms, "objections": st["objections"], "results": results, "steps": st["steps"],
                    "reviews": reviews}
        return self.stage("therapy", ["experiment" if "experiment" in ctx else "circuits"], fn)

    def _s_novelty(self, ctx):
        """Stage 10: what is new and publishable. Code splits the circuits into pieces (whole circuits, links, genes)
        and searches each with and without the disease before any model call; the senior author reads that sweep,
        searches further (recent work with since=YEAR), grades every piece and circuit, and writes ranked claims and a
        publishability verdict; code checks every citation and verdict; the PI reviews."""
        _ds, fs, context = self._findings(ctx, self.cfg.investigate_digest)
        context += self._bench_text(ctx) + self._drylab_text(ctx)
        phen = self.cfg.disease_phenotype or "(not given)"
        terms = [t for t in self.cfg.disease_terms if str(t).strip()] or [self.cfg.disease]
        since = self.cfg.novelty_since or dt.date.today().year - 2

        def fn():
            circs, _ms = self._agenda(ctx)
            final = (ctx.get("revise") or {}).get("synthesis") if "revise" in ctx else None
            ledger = final or (ctx.get("chase") or {}).get("model") or (ctx.get("synthesize") or {}).get("synthesis") or {}
            exps = [e for e in (ctx.get("experiment") or {}).get("experiments") or [] if isinstance(e, dict)]
            tb = self.toolbox(fs)
            prior = self._prior_results(ctx)
            start = max([int(r.id[1:]) for r in prior if r.id[1:].isdigit()] + [0]) + 1
            results: list[ToolResult] = []
            execute, catalog = self._restricted(tb, NOVELTY_TOOLS, results, start)
            pieces = inv.novelty_pieces(circs, terms[0], self.cfg.novelty_pieces, self._sample_ids())
            for p in pieces:  # the sweep runs before any model call, so every piece has a logged search behind it
                r = execute("literature_search", {"query": p["query"], "n": 5})
                p["rid"] = r.id
                p["sweep"] = inv.sweep_status(p, r, terms)
            self.event(stage="novelty", action="sweep", pieces=len(pieces),
                       found={s: sum((p["sweep"]["code_status"] == s) for p in pieces)
                              for s in ("reported", "co-mentioned", "none", "search failed")})
            genes = {g for p in pieces for g in p["genes"]} | {t.lower() for t in terms}
            papers = inv.papers_text(inv.retrieved_papers(results, genes, 80))
            exp_text = "\n".join(f"- {e.get('id')}: {e.get('title', '')} [{e.get('tier', '')}] tests "
                                 f"{', '.join(map(str, e.get('tests') or [])) or '-'}; adds: {e.get('adds', '')}"
                                 for e in exps) or "(no experiments stage)"
            exp_ids = {str(e.get("id")) for e in exps if e.get("id")}
            st: dict = {"answer": {}, "objections": [], "dropped": [], "steps": [], "seen": set()}

            qids = {str(q.get("id")) for k in ("check", "chase", "drylab") for q in (ctx.get(k) or {}).get("questions") or []
                    if isinstance(q, dict)}

            def known() -> tuple[dict, set[str]]:
                every = {r.id: r for r in prior + results}
                return every, set(every) | {f.id for f in fs} | qids

            def draft(previous: str, tag: str):
                system = agents.NOVELTY_SYSTEM.format(steps=self.cfg.novelty_steps)
                user = agents.NOVELTY_USER.format(
                    context=context, phenotype=phen, disease_terms=", ".join(terms), since=since,
                    circuits=json.dumps(circs, indent=1)[:20000],
                    ledger=json.dumps(ledger, indent=1, default=str)[:10000], experiments=exp_text,
                    matrix=inv.novelty_matrix_text(pieces), papers=papers, catalog=catalog, previous=previous)
                ans, steps = agents.run_thread(self.llm, tag, system, user, execute, self.cfg.novelty_steps,
                                               self.cfg.thread_result_cap)
                st["steps"] += steps
                if ans is None:
                    return
                every, ids = known()
                out, objs, dropped = inv.check_novelty(ans, pieces, every, exp_ids, ids,
                                                       {int(c.get("rank") or 0) for c in circs}, terms, since)
                st.update(answer=out, objections=objs, dropped=st["dropped"] + dropped)

            draft("", "novelty:r1")

            def material():
                a = st["answer"]
                return ("Novelty and publishability (JSON; citations checked by code, verdicts the code could not back "
                        "are changed and flagged):\n" + json.dumps({k: a.get(k) for k in ("circuits", "claims", "recent",
                                                                                         "publishability")},
                                                                  indent=1)[:16000]
                        + "\n\nPieces (status | flag):\n" + "\n".join(
                            f"- {p['id']} {p['kind']} {' + '.join(p['genes'])}: {p['status']} ({p['by']})"
                            + (f" | {p['flag']}" if p["flag"] else "") for p in a.get("pieces") or [])
                        + "\n\nCode objections:\n" + ("\n".join(f"- {o}" for o in st["objections"]) or "- none")
                        + f"\n\nCitations dropped by code: {len(st['dropped'])}"
                        + "\n\nHow citations are recorded: R ids are searches, and one search returns several papers, "
                          "so papers from the same search share its R id; that is correct, not an error. The tools "
                          "read abstracts only; a full text cannot be retrieved, so do not demand one.")

            def act(demands, n):
                draft("Your previous answer (JSON):\n" + json.dumps(st["answer"], default=str)[:14000]
                      + "\n\nThe PI's demands (address each, then give the full revised answer):\n"
                      + "\n".join(f"- {d['text']}" for d in demands), f"novelty:r{n + 1}")

            def progress():
                a = st["answer"]
                now = {c["pmid"] for p in a.get("pieces") or [] for c in p["prior"]} | {
                    c["pmid"] for c in a.get("recent") or []}
                new, st["seen"] = len(now - st["seen"]), st["seen"] | now
                return new
            reviews = self._gate(context, "10. Novelty and publishability", material, act, "novelty", progress=progress)
            return {**st["answer"], "disease_terms": terms, "since": since, "objections": st["objections"],
                    "dropped": st["dropped"], "results": results, "steps": st["steps"], "reviews": reviews}
        deps = [d for d in ("circuits", "experiment", "therapy") if d in ctx]
        return self.stage("novelty", deps, fn)

    def _s_report(self, ctx):
        def fn():
            md, metrics = report.build(self.cfg, ctx, self.dir)
            (self.dir / "report.md").write_text(md)
            return metrics
        deps = [s for s in ctx["stages"] if s in ctx and s != "report"]
        return self.stage("report", deps, fn)
