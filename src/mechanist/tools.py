"""Deterministic data-query tools the investigator calls to chase a question. No LLM.

Every call returns a ToolResult with an ID (R0001…), a compact per-sample summary the LLM reads, the structured
values, the source files and caveats. Values are always shown per sample and grouped (primary disease first, the
reference group last), because with two disease samples the question is "do both disease samples agree, and against
which comparators", not a p-value.

Cell-level tools read the reviewed single-cell object (loaded once, on first use). Table tools read the pipeline tables
(and the lab's pg_mechanism tables when lab_tables is on).
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from mechanist import investigate as _inv
from mechanist.adapters.base import CellSpec, LoadedStudy, group_order
from mechanist.findings import digest_line
from mechanist.investigate import ligand_differs, receptor_ok
from mechanist.knowledge import KnowledgeBase, KnowledgeError, Literature
from mechanist.records import Finding, ToolCall, ToolResult
from mechanist.verify import cell_family

MIN_CELLS = 20  # per sample and lineage/state, below which a percentage is not reported
MIN_PCT = 5.0  # % of cells for a TF, receptor or ligand to count as expressed
MAX_GENES = 6  # per gene_profile / gene_by_state call: ask about candidates you have a reason for, not sweeps
EXCLUDE_GENE = re.compile(r"^(MT-|RPL|RPS|MRPL|MRPS)")
# Structural / housekeeping ligands that dominate LIANA rankings but say little about what induces a program.
MATRIX_LIGAND = re.compile(r"^(COL\d|LAM[ABC]|FN1|LUM|DCN|BGN|LGALS|HSPG2|ADAM\d|APOE|APP|VIM|SPARC|THBS|TNC|MDK|PTN|"
                           r"HMGB1|CD99|MIF|NID|VCAN|FBN|ELN|CALR|HSP|PSAP|SEMA|EFN|NAMPT|RPS|RPL)")
# Cell-contact, adhesion and antigen-presentation ligands: real interactions, but not soluble inducers of a program.
CONTACT_LIGAND = re.compile(r"^(HLA-|CD22$|CD24$|CD47$|CD58$|CD80$|CD86$|ICAM|VCAM|CDH\d|JAM\d|NECTIN|PVR|CEACAM|"
                            r"SELP|SELE|SELL|CLEC|SIGLEC|TLN1|VCL|CALM|YBX1|PDAP1)")



def _did_you_mean(name: str, options) -> str:
    """' (did you mean X?)' for a misspelt or near-miss name; never a silent substitution."""
    import difflib
    opts = [str(o) for o in options]
    low = {o.lower(): o for o in opts}
    hits = difflib.get_close_matches(str(name).lower(), list(low), n=3, cutoff=0.5)
    hits += [o.lower() for o in opts if str(name).lower() in o.lower() and o.lower() not in hits]
    return f" (did you mean {', '.join(low[h] for h in hits[:3])}?)" if hits else ""

class ToolError(ValueError):
    pass


def _norm(name: str) -> str:
    """Case-, dash- and spacing-insensitive key (models often write U+2011 hyphens or drop punctuation)."""
    return re.sub(r"[^a-z0-9+]", "", str(name).lower())


@dataclass
class Tool:
    name: str
    args: str
    description: str
    fn: Callable[..., tuple[str, dict, list[str]]]
    needs_cells: bool = False
    staged: bool = False  # offered only where a stage asks for it (catalog_text(staged=True)), not in the general catalog


def _is_counts(X) -> bool:
    data = X.data[:200_000] if hasattr(X, "data") and not isinstance(X, np.ndarray) else np.asarray(X).ravel()[:200_000]
    return bool(len(data) == 0 or np.allclose(data, np.round(data)))


def _source_tech(path: str) -> dict:
    """What a sample's own data folder says about how it was made: sample.yaml technology fields, Cell Ranger's
    chemistry, and the share of reads mapping to introns (high in single-nucleus libraries)."""
    import yaml
    out: dict = {}
    d = Path(str(path))
    if not str(path) or not d.exists():
        return out
    y = d / "sample.yaml"
    if y.exists():
        try:
            tech = (yaml.safe_load(y.read_text()) or {}).get("technology") or {}
            out.update({f"tech_{k}": str(v) for k, v in tech.items() if v not in (None, "", [])})
        except (OSError, yaml.YAMLError):
            pass
    ws = d / "outs" / "web_summary.html"
    if ws.exists():
        try:
            with ws.open(errors="ignore") as fh:
                m = re.search(r'\["Chemistry","([^"]+)"\]', fh.read(400_000))
            if m:
                out["chemistry"] = m.group(1)
        except OSError:
            pass
    ms = d / "outs" / "metrics_summary.csv"
    if ms.exists():
        try:
            row = pd.read_csv(ms).iloc[0]
            for k in row.index:
                if "intronic" in k.lower():
                    out["intronic_read_pct"] = float(str(row[k]).rstrip("%").replace(",", ""))
        except (OSError, ValueError, IndexError, pd.errors.ParserError):
            pass
    return out


def collect_sample_metadata(obs: pd.DataFrame, sample: pd.Series) -> pd.DataFrame:
    """Every cell-table column that is constant within each sample (condition, sex, batch, dataset, source path, ...),
    plus what each sample's data folder records about its technology. Indexed by sample."""
    df = obs.copy()
    df["_sample"] = sample.astype(str).to_numpy()
    keep = []
    for c in df.columns:
        t = df[c].dtype
        if c == "_sample" or not (pd.api.types.is_string_dtype(t) or pd.api.types.is_object_dtype(t)
                                  or isinstance(t, pd.CategoricalDtype) or pd.api.types.is_bool_dtype(t)):
            continue
        per = df.groupby("_sample", observed=True)[c].nunique(dropna=False)
        if (per <= 1).all() and df[c].nunique(dropna=True) >= 1:
            keep.append(c)
    meta = df.groupby("_sample", observed=True)[keep].first() if keep else pd.DataFrame(index=sorted(set(df["_sample"])))
    meta = meta.astype(object).where(meta.notna(), None)
    src = next((c for c in meta.columns if c.lower() in ("source_path", "path", "data_path")), None)
    if src is not None:
        tech = pd.DataFrame({s: _source_tech(p) for s, p in meta[src].items() if p}).T
        if len(tech):
            meta = meta.join(tech, how="left")
    meta.index.name = "sample"
    return meta


class CellData:
    """Reviewed single-cell object restricted to the study groups, CSC for gene access.

    X holds the spec's counts layer (raw counts in every current study; .X of p033's object is raw counts too).
    Detection (% of cells > 0) is the same for raw and normalised values; level comparisons use `normalised`, which
    is log1p CP10k when X holds counts and X itself otherwise (`is_counts`)."""

    def __init__(self, spec: CellSpec):
        import anndata as ad  # optional dependency (extra "cells")

        a = ad.read_h5ad(spec.path)
        grp = a.obs[spec.group_col].astype(str).map(spec.group_map)
        keep = grp.notna().to_numpy()
        state = a.obs[spec.state_col].astype(str)
        lineage = (a.obs[spec.lineage_col].astype(str) if spec.lineage_col
                   else state.map(spec.state_to_lineage).fillna("Unmapped"))
        if spec.counts_layer and spec.counts_layer not in a.layers:
            raise ValueError(f"{spec.path}: no layer {spec.counts_layer!r} (layers: {', '.join(a.layers) or 'none'})")
        X = (a.layers[spec.counts_layer] if spec.counts_layer else a.X)[keep]
        obs = pd.DataFrame({
            "sample": a.obs[spec.sample_col].astype(str).to_numpy()[keep],
            "group": grp.to_numpy()[keep],
            "state": state.to_numpy()[keep],
            "lineage": lineage.to_numpy()[keep],
        })
        if spec.doublet_col and spec.doublet_col in a.obs:
            obs["doublet_score"] = pd.to_numeric(a.obs[spec.doublet_col], errors="coerce").to_numpy()[keep]
        self.sample_meta = collect_sample_metadata(a.obs[keep], a.obs[spec.sample_col][keep])
        obs.index = a.obs_names.astype(str)[keep]
        self._init(obs, X, list(a.var_names.astype(str)), str(spec.path))
        for p in spec.annotations:
            self.annotate(Path(p))

    @classmethod
    def from_frame(cls, obs: pd.DataFrame, X, genes: list[str], path: str = "synthetic") -> CellData:
        self = cls.__new__(cls)
        self.sample_meta = None
        self._init(obs.reset_index(drop=True), X, genes, path)
        return self

    def annotate(self, source, name: str = "") -> list[str]:
        """Join a per-cell table (a file, or a DataFrame) by cell id: first column (or 'cell') the id, the rest any
        labels or scores. A column that would hide a core column is prefixed 'ann_'. Cells the table lacks get no
        value. Returns the columns added."""
        df = source if isinstance(source, pd.DataFrame) else pd.read_csv(source, sep=None, engine="python")
        idc = "cell" if "cell" in df.columns else df.columns[0]
        df = df.drop_duplicates(idc).set_index(df[idc].astype(str)).drop(columns=[idc])
        added = []
        for col in df.columns:
            out = f"ann_{col}" if col in ("sample", "group", "state", "lineage", "doublet_score", "umi") else str(col)
            v = df[col].reindex(self.obs.index.astype(str))
            self.obs[out] = v.to_numpy() if pd.api.types.is_numeric_dtype(df[col]) else v.astype(object).to_numpy()
            self.annotations[out] = {"source": name or str(source if not isinstance(source, pd.DataFrame) else "table"),
                                     "cells": int(v.notna().sum())}
            added.append(out)
        if not int(self.obs[added].notna().any(axis=1).sum()) and added:
            raise ValueError(f"{name or source}: no cell id matches this object's cells (ids like "
                             f"{', '.join(map(str, self.obs.index[:2]))})")
        return added

    def _init(self, obs: pd.DataFrame, X, genes: list[str], path: str):
        self.annotations: dict[str, dict] = getattr(self, "annotations", {})
        self.obs = obs
        self.X = X.tocsc() if hasattr(X, "tocsc") else np.asarray(X)
        self.genes = {g: i for i, g in enumerate(genes)}
        self.gene_names = np.array(genes)
        # Neutral order here; the toolbox orders groups for display (primary disease first, reference last).
        self.samples = self.obs[["group", "sample"]].drop_duplicates().sort_values(["group", "sample"])
        self.path = path
        if getattr(self, "sample_meta", None) is None:  # a synthetic object: whatever per-sample columns obs carries
            extra = [c for c in self.obs.columns if c not in ("sample", "group", "state", "lineage", "doublet_score")]
            self.sample_meta = collect_sample_metadata(self.obs[extra], self.obs["sample"])
        self.is_counts = _is_counts(self.X)
        self.libsize = np.asarray(self.X.sum(1)).ravel().astype(float) if self.is_counts else None

    def normalised(self, rows: np.ndarray):
        """Rows of X on a comparable scale: log1p CP10k from counts, X as stored otherwise."""
        Xr = self.X[rows]
        if not self.is_counts:
            return Xr
        from scipy import sparse

        lib = np.where(self.libsize[rows] > 0, self.libsize[rows], 1.0)
        Xn = sparse.diags(1e4 / lib) @ sparse.csr_matrix(Xr)
        Xn.data = np.log1p(Xn.data)
        return Xn

    def gene(self, g: str) -> np.ndarray:
        if g not in self.genes:
            alt = [x for x in self.genes if x.upper() == g.upper()]
            if not alt:
                raise ToolError(f"gene {g!r} is not in the single-cell object")
            g = alt[0]
        col = self.X[:, self.genes[g]]
        return np.asarray(col.toarray()).ravel() if hasattr(col, "toarray") else np.asarray(col).ravel()

    def lineage_mask(self, lineage: str) -> np.ndarray:
        lins = self.obs.lineage.unique()
        hit = [x for x in lins if x.lower() == lineage.lower()] or \
              [x for x in lins if cell_family(x) == cell_family(lineage)]
        if not hit:
            raise ToolError(f"unknown lineage {lineage!r}{_did_you_mean(lineage, lins)}; lineages: "
                            f"{', '.join(sorted(lins))}")
        return self.obs.lineage.isin(hit).to_numpy()

    def state_mask(self, state: str) -> np.ndarray:
        states = self.obs.state.unique()
        key = _norm(state)
        hit = [x for x in states if _norm(x) == key] or [x for x in states if key and key in _norm(x)]
        if not hit:
            raise ToolError(f"unknown state {state!r}; use one of: {', '.join(sorted(states))}")
        return self.obs.state.isin(hit[:1]).to_numpy()


def _fmt(values: dict[str, float | None], samples: pd.DataFrame, order: list[str], unit: str = "",
         nd: int = 1) -> str:
    """'Disease: D1 42.5, D2 25.7 | Other: … | Control: …' in `order` (— where a sample has too few cells)."""
    parts = []
    for g in order:
        ss = samples[samples.group == g]["sample"].tolist()
        if not ss:
            continue
        vals = []
        for s in ss:
            v = values.get(s)
            vals.append(f"{s} {'—' if v is None or (isinstance(v, float) and np.isnan(v)) else f'{v:.{nd}f}{unit}'}")
        parts.append(f"{g}: " + ", ".join(vals))
    return " | ".join(parts)


RANK_MIN = 5  # samples per group before a group-level rank test is reported beside the per-sample overlap
# donor-aware differences, for studies with RANK_MIN+ samples per group, where "every disease sample beyond every
# comparator sample" almost never holds (p043, 22 sarcoidosis patients: the difference account was empty in every
# run, 2026-10-31). The groups differ as a whole when, against EVERY comparator, the false-discovery rate across
# genes is below DONOR_FDR, the chance a disease sample sits above a comparator sample (AUC) is at least DONOR_AUC,
# and the group medians are DONOR_GAP points of % expressing apart (DONOR_SHARE_GAP for cell shares). A gene beyond
# every comparator sample in SUBSET_MIN+ disease samples (and SUBSET_SHARE of them) is a subset-of-patients change.
DONOR_FDR, DONOR_AUC, DONOR_GAP, DONOR_SHARE_GAP = 0.05, 0.75, 5.0, 1.0
SUBSET_MIN, SUBSET_SHARE = 3, 0.2


def _bh(p) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values."""
    p = np.asarray(p, dtype=float)
    n = len(p)
    if not n:
        return p
    order = np.argsort(p)
    adj = np.minimum.accumulate((p[order] * n / np.arange(1, n + 1))[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(adj, 1.0)
    return out


def group_contrast(case: np.ndarray, other: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per column, across samples (rows): the chance a case sample sits above an other-group sample (the AUC, ties
    counted half) and the two-sided Mann-Whitney p-value."""
    from scipy.stats import mannwhitneyu
    with np.errstate(all="ignore"):
        u, pv = mannwhitneyu(case, other, axis=0, alternative="two-sided", method="asymptotic")
    auc = np.asarray(u, dtype=float) / (case.shape[0] * other.shape[0])
    return np.nan_to_num(auc, nan=0.5), np.nan_to_num(np.asarray(pv, dtype=float), nan=1.0)


def donor_differences(case: np.ndarray, others: dict[str, np.ndarray], gap: float = DONOR_GAP) -> dict:
    """Columns (genes or shares) that differ between the case samples and every other group as a whole, and columns
    beyond every other-group sample in a subset of the case samples. case: samples x columns; others: group -> samples
    x columns. FDR is taken across the columns given, per comparator."""
    up = np.ones(case.shape[1], bool)
    dn = up.copy()
    stats = {}
    for g, m in others.items():
        auc, pv = group_contrast(case, m)
        q, med = _bh(pv), np.median(m, 0)
        d = np.median(case, 0) - med
        stats[g] = {"auc": auc, "q": q, "median": med}
        up &= (auc >= DONOR_AUC) & (q < DONOR_FDR) & (d >= gap)
        dn &= (auc <= 1 - DONOR_AUC) & (q < DONOR_FDR) & (d <= -gap)
    ceiling = np.max([m.max(0) for m in others.values()], axis=0)
    beyond = (case > ceiling).sum(0)
    subset = (beyond >= max(SUBSET_MIN, int(np.ceil(SUBSET_SHARE * case.shape[0])))) & ~up
    return {"up": up, "down": dn, "subset": subset, "beyond": beyond, "ceiling": ceiling, "stats": stats,
            "median": np.median(case, 0)}


def _rank_test(cv: list[float], rv: list[float]) -> str:
    """Two-sided Mann-Whitney of the case samples against one other group, with both medians: overlapping samples can
    still differ as groups once each group has enough samples."""
    if len(cv) < RANK_MIN or len(rv) < RANK_MIN:
        return ""
    from scipy import stats
    p = stats.mannwhitneyu(cv, rv, alternative="two-sided").pvalue
    return f" (rank test: median {np.median(cv):.3g} vs {np.median(rv):.3g}, p={p:.2g}, n={len(cv)} vs {len(rv)})"


def _agreement(values: dict[str, float | None], samples: pd.DataFrame, order: list[str]) -> str:
    """Do all case samples lie above / below every sample of each other group? With >= RANK_MIN samples in both
    groups, also the group-level rank test."""
    def vals(g):
        return [values[s] for s in samples[samples.group == g]["sample"] if values.get(s) is not None
                and not np.isnan(values[s])]
    case = order[0]
    cv = vals(case)
    if len(cv) < _inv.MIN_N:
        return ""
    out = []
    for g in order:
        if g == case:
            continue
        rv = vals(g)
        if len(rv) < _inv.MIN_N:
            continue
        if min(cv) > max(rv):
            out.append(f"all {case} > all {g}" + _rank_test(cv, rv))
        elif max(cv) < min(rv):
            out.append(f"all {case} < all {g}" + _rank_test(cv, rv))
        else:
            out.append(f"{case} overlaps {g}" + _rank_test(cv, rv))
    return "; ".join(out)


def sample_wide(up: dict[str, list[str]]) -> tuple[set[str], dict[str, int], int]:
    """Genes raised in at least 60% (and at least 3) of the lineages that have changes: a sample-wide signal. Needs 3+
    lineages. Returns (genes, lineage count per gene, the threshold)."""
    rose: dict[str, int] = {}
    for genes in up.values():
        for g in set(genes):
            rose[g] = rose.get(g, 0) + 1
    k = max(3, int(np.ceil(0.6 * len(up))))
    return ({g for g, n in rose.items() if n >= k} if len(up) >= 3 else set()), rose, k


# tools asked for under another name, and parameters given under another name: run, not refused
TOOL_ALIASES = {"state_share": "state_composition", "state_shares": "state_composition", "progeny": "pathway_footprint",
                "pathway_score": "program_score", "gene_set_score": "program_score", "correlate": "covary",
                "correlation": "covary", "partial_correlation": "covary", "markers": "state_markers",
                "de": "lineage_changes", "differential_expression": "lineage_changes", "regulators": "known_regulators",
                "pairs": "known_pairs", "ligand_receptor": "known_pairs", "metadata": "sample_metadata",
                "python": "compute", "code": "compute", "pubmed": "literature_search", "search": "literature_search"}
ARG_ALIASES = {"gene": ("genes", "gene1", "gene_a", "symbol", "ligand", "receptor", "target", "name"),
               "lineage": ("cell_type", "celltype", "cell", "lin", "compartment", "lineages"),
               "state": ("cell_state", "subset", "cluster"), "query": ("q", "terms", "text"),
               "a": ("x", "feature_a", "feature1"), "b": ("y", "feature_b", "feature2", "features"),
               "control": ("controls", "covariate", "covariates", "given"), "sets": ("set", "pathways", "regulons"),
               "condition": ("disease",), "column": ("field", "by")}


class Toolbox:
    def __init__(self, study: LoadedStudy, findings: list[Finding], cells: CellData | None = None,
                 kb: KnowledgeBase | None = None, literature: Literature | None = None, lab_tables: bool = True,
                 primary: str | None = None, expression_loader: Callable | None = None, opentargets=None, trials=None):
        self.study = study
        self.ot = opentargets
        ds = study.dataset
        if primary is None:  # the study's standard contrast, else the first non-reference group
            primary = study.standard_contrast[0] if study.standard_contrast else None
        self.order = group_order(ds.groups, ds.reference_group, primary)
        if not self.order:
            raise ValueError(f"{ds.study}: no groups")
        self.case, self.ref = self.order[0], ds.reference_group
        self.contrast = (f"{study.standard_contrast[0]} vs {study.standard_contrast[1]}" if study.standard_contrast
                         else f"{self.case} vs {self.ref}")
        self.findings = findings
        self._cells = cells
        self.kb = kb
        self.lit = literature
        self.trials = trials
        self._idx = None
        self._lock = threading.RLock()
        self._expression_loader = expression_loader
        self._sandbox = None
        self.on_result = None
        self._done: dict[str, ToolResult] = {}  # call (tool + args) -> its first successful result  # called with every result (the run's transcript)
        self._expression = None
        self._scores = None
        self.tools: dict[str, Tool] = {t.name: t for t in self._catalog()
                                       if (t.name not in ("known_regulators", "known_pairs", "receptor_paths")
                                           or kb is not None)
                                       and (t.name not in ("receptor_paths", "upstream_screen")
                                            or (kb is not None and kb.has_signalling))
                                       and (t.name != "pathway_footprint" or kb is not None)
                                       and (t.name != "literature_search" or literature is not None)
                                       and (t.name != "trial_search" or trials is not None)
                                       and (t.name not in ("gene_diseases", "gene_drugs") or opentargets is not None)
                                       and (t.name != "fibroblast_programs" or lab_tables)}

    # ---- plumbing -------------------------------------------------------------------------------------------
    @property
    def cells(self) -> CellData:
        if self._cells is None:
            if self.study.cells is None:
                raise ToolError("no single-cell object for this study")
            self._cells = CellData(self.study.cells)
        return self._cells

    @property
    def has_cells(self) -> bool:
        return self._cells is not None or self.study.cells is not None

    def catalog_text(self, staged: bool = False) -> str:
        return "\n".join(f"- {t.name}({t.args}): {t.description}" for t in self.tools.values()
                         if (self.has_cells or not t.needs_cells) and (staged or not t.staged))

    def run(self, call: ToolCall, rid: str) -> ToolResult:
        if call.tool == "compute":  # runs in its own process for up to minutes: never hold the other threads up
            with self._lock:
                _ = self.cells
            r = self._run(call, rid)
        else:
            with self._lock:  # threads share the toolbox; tools are fast and their lazy caches are not thread-safe
                r = self._run(call, rid)
        if self.on_result is not None:
            try:
                self.on_result(r)
            except Exception:  # noqa: BLE001, S110 - the transcript must never break a run
                pass
        return r

    def _run(self, call: ToolCall, rid: str) -> ToolResult:
        import inspect
        alias = TOOL_ALIASES.get(call.tool) if call.tool not in self.tools else None
        tool = self.tools.get(alias or call.tool)
        if alias and tool is not None:  # a tool asked for under another name runs under its own
            call = ToolCall(tool=alias, args=call.args)
        if tool is None:
            return ToolResult(id=rid, tool=call.tool, args=call.args, ok=False,
                              summary=f"unknown tool {call.tool!r}; tools: {', '.join(self.tools)}")
        # an argument the tool does not take (often the step's "purpose" put inside args) is dropped, and said so
        params = inspect.signature(tool.fn).parameters
        given = dict(call.args)
        for p, syns in ARG_ALIASES.items():  # a parameter given under another name (gene1, cell_type, ...)
            if p in params and p not in given:
                hit = next((k for k in syns if k in given and k not in params), None)
                if hit is not None:
                    given[p] = given.pop(hit)
        call = ToolCall(tool=call.tool, args=given)
        takes_any = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())
        extra = [] if takes_any else [k for k in call.args if k not in params]
        args = {k: v for k, v in call.args.items() if k not in extra}
        note = [f"ignored argument(s) this tool does not take: {', '.join(extra)}"] if extra else []
        key = json.dumps([call.tool, {k: v for k, v in args.items() if k != "purpose"}], sort_keys=True, default=str)
        prev = self._done.get(key)
        if prev is not None:  # the same call again: the same result, under its new id, pointing to the first
            return ToolResult(id=rid, tool=call.tool, args=call.args, ok=True,
                              summary=f"(same call as {prev.id}; same result) " + prev.summary, data=prev.data,
                              sources=prev.sources, caveats=prev.caveats + note)
        try:
            summary, data, caveats = tool.fn(**args)
            src = [self.cells.path] if tool.needs_cells else []
            r = ToolResult(id=rid, tool=call.tool, args=call.args, ok=True, summary=summary, data=data,
                           sources=src, caveats=list(caveats) + note)
            self._done.setdefault(key, r)
            return r
        except Exception as exc:  # noqa: BLE001 - a tool failure is a result the model sees, never a crash
            return ToolResult(id=rid, tool=call.tool, args=call.args, ok=False,
                              summary=f"error: {type(exc).__name__}: {exc}"[:600])

    def _catalog(self) -> list[Tool]:
        return [
            Tool("upstream_screen", "gene, cell", "FIRST step for any 'why does this cell make this gene' question. "
                 "Walks the curated chain (activating TFs of the gene -> receptors with a signalling route to them -> "
                 "their ligands) and keeps only what THIS study's data supports: TFs and receptors expressed on the "
                 "cell in every disease sample, and ligands whose expression separates disease from another group, "
                 "with the lineage that sends each. Returns ranked candidate inducers and what the data ruled out. "
                 "A screen, not an answer: judge and test the candidates next.", self.upstream_screen, True),
            Tool("cell_annotations", "", "per-cell labels made outside the pipeline, e.g. copy-number tumour calls "
                 "(tumour / non-tumour cells by allele-aware copy number): each column and how many cells of each "
                 "lineage carry each value. Answers: which cells are tumour cells?", self.cell_annotations, True),
            Tool("annotation_contrast", "column, a, b=None, lineage=None, gene=None, n=25", "WITHIN each sample: "
                 "cells with an annotation value (e.g. cnv_call=tumour) against another value or the rest, optionally "
                 "in one lineage: % expressing for given genes (with a Fisher test per sample), or genome-wide the "
                 "genes higher or lower in every sample. Answers: what separates tumour cells from normal cells of the "
                 "same lineage in the same tumour?", self.annotation_contrast, True),
            Tool("sample_metadata", "column=None", "per-sample columns: condition, sex, batch, dataset, and the "
                 "technology each sample's data folder records (platform, kit, chemistry, % intronic reads: high in "
                 "single-nucleus libraries). Answers: could a difference be technical? Then compare within one value "
                 "with gene_profile(stratify=...).", self.sample_metadata, True),
            Tool("gene_profile", f"gene (one gene or a list of up to {MAX_GENES}), lineage=None, stratify=None",
                 "% of cells expressing a gene per sample in each lineage (or one lineage), plus pipeline DE rows; "
                 "stratify=<per-sample column> repeats the group comparison inside each value (e.g. one platform). "
                 f"Answers: who makes this gene, and is it changed in {self.case}? Omit lineage to see every lineage (do this "
                 "for candidate inducers, which are usually made by other cells).", self.gene_profile, True),
            Tool("lineage_share", "lineage", "the lineage's share of all cells per sample. Answers: is this "
                 "cell type expanded?", self.lineage_share, True),
            Tool("state_composition", "lineage", "cell states within a lineage, % per sample. Answers: what kind "
                 "of cells are these — which state is expanded?", self.state_composition, True),
            Tool("gene_by_state", f"gene (one gene or a list of up to {MAX_GENES}), lineage", "% expressing a gene in each state of a lineage, per sample. "
                 "Answers: which state makes this gene?", self.gene_by_state, True),
            Tool("lineage_changes", "lineage, n=20", "genome-wide screen of ONE lineage: every gene that separates the "
                 f"{self.case} samples from each other group (above or below every sample), ranked by the gap, with genes "
                 "flagged when another lineage makes them far more (possible ambient RNA). Answers: what has changed in "
                 "these cells, including what they now make or have lost? No gene list is needed: judge the hits.",
                 self.lineage_changes, True),
            Tool("state_markers", "state, n=20", "genes that distinguish a state from the rest of its lineage. "
                 "Answers: what are these cells doing (programs, effector genes)?", self.state_markers, True),
            Tool("coexpression", "lineage, genes_a, genes_b", "within ONE lineage's cells, per sample: % expressing "
                 "any of genes_a, any of genes_b, both, and the % expected if independent. Answers: one program in "
                 "the same cells, or separate? (For two different cell types use covary.)", self.coexpression, True),
            Tool("program_score", "lineage, genes", "mean % of the given genes expressed per cell, per sample. "
                 "Answers: is a whole program (gene set) up, not just one gene?", self.program_score, True),
            Tool("covary", "a, b, control=None", "Spearman correlation across samples between two per-sample features, written "
                 "'gene@lineage' (% expressing), 'score:<TF or PROGENy pathway>@lineage' (target-gene score), "
                 "'state:<state>' (% of all cells) or 'lineage:<lineage>' (% of all cells); b may be a list of up to "
                 "4. Also within each group of ≥4 samples, and a NULL: how many genes that are simply up in the "
                 "disease in b's lineage correlate with a as strongly. control: one feature or a list, held "
                 "constant (partial Spearman: a and b ranked, each with the control features' ranks regressed out), "
                 "e.g. does a track b once c is accounted for, and does it track c once b is? Answers: do two "
                 "observations rise and fall together more than any two disease-up features would?", self.covary, True),
            Tool("robustness", "feature, drop=None", "is a difference carried by a few donors? A per-sample feature "
                 "(as in covary, plus 'geneA&geneB@lineage' for cells expressing both) in every group: the disease "
                 "against each other group, again without the disease's two highest samples (or the samples in drop), "
                 "the p range leaving each disease sample out, and how many disease samples exceed every sample of each "
                 "other group. Answers: does the enrichment hold without its top donors, or is it a subset of patients?",
                 self.robustness, True),
            Tool("compute", "code, purpose=''", "LAST RESORT, when no other tool can answer: run a short Python "
                 "snippet on this study's cells, e.g. a lineage's share x its per-cell rate (which cells contribute "
                 "most of a gene), gating cells, a custom gene set, a per-state statistic, a small regression. Inside: "
                 "obs (DataFrame per cell: sample, group, state, lineage, umi, doublet_score), samples (DataFrame per "
                 "sample: every per-sample column and the technology fields, see sample_metadata), X (scipy CSC "
                 "sparse counts, cells x genes: X[:, genes[g]] for one gene; never densify all of X), genes (gene -> "
                 "column), np, pd, sp (scipy.sparse), stats (scipy.stats), col(gene), expr(gene) (log1p per 10k), "
                 "mask(**column=value), pct(gene, mask), kb(name) (curated tables). Importable: scanpy, anndata, "
                 "sklearn, statsmodels, pingouin, decoupler, gseapy, pydeseq2, liana, networkx, umap, harmonypy. "
                 "Aggregate per sample before modelling across samples. Assign the answer to `result` and print a "
                 "short summary. Isolated: no network, no files, 15 minutes, 64 GB. Its output is a result with an id "
                 "like any other; numbers worked out by hand are not results.", self.compute, True),
            Tool("subset_contrast", "lineage, gene, sets=None, state=None", "WITHIN each sample: target-gene scores "
                 "(TF regulons, PROGENy pathways) in the lineage's cells that express a gene vs those that do not "
                 "(optionally within one state). Answers: what regulation is active in the very cells that make this "
                 "gene? Comparisons inside a sample cannot be explained by batch, lab or between-sample composition.",
                 self.subset_contrast, True),
            Tool("contamination_check", "gene, lineage", "is a gene's signal in a lineage real, or ambient RNA / "
                 "doublets from another cell type? Among the lineage's cells that express the gene vs those that "
                 "do not: how often they also express marker genes of each other lineage, and their doublet score. "
                 "Run it before building on an unexpected gene in an unexpected cell type.",
                 self.contamination_check, True),
            Tool("pathway_footprint", "lineage, sets=None", "target-gene scores per sample in ONE lineage for TF "
                 "regulons (CollecTRI, e.g. 'STAT3') or PROGENy pathways (e.g. 'JAK-STAT', 'NFkB', 'TGFb', 'TNFa'): "
                 "is the downstream response of a receptor's pathway present in the RECEIVING cell? Without sets, "
                 "lists the sets that best separate the disease. Discriminates candidate inducers that use different "
                 "pathways. Inferred from target transcripts, not measured activity.", self.pathway_footprint, True),
            Tool("incoming_signals", "lineage, top=12, include_matrix=False", "ligand→receptor signals received by a "
                 f"lineage, ranked by {self.contrast} change (LIANA, per-sample means; collagen/integrin-type matrix "
                 "ligands hidden unless include_matrix). Answers: what could be inducing this cell's program?",
                 self.incoming_signals),
            Tool("ligand_targets", "ligand, receptors=None", "receptors and target cells for a ligand (LIANA) and "
                 "which cells express the receptors. Pass receptors=[...] to check receptors the LIANA resource "
                 "lacks. Answers: who can respond to this mediator?", self.ligand_targets),
            Tool("fibroblast_programs", "", "lab table: per-sample fibroblast CXCL13+/CXCR2-ligand+ co-expression "
                 "and receptor-conditional CXCL13 (LTBR, IL1R1, OSMR) plus pathway signature scores.",
                 self.fibroblast_programs),
            Tool("find_findings", "query", "search all findings (not only those shown); every word must match a gene, "
                 "cell type, feature or group, e.g. '<gene> <cell type> <group>'.", self.find_findings),
            Tool("known_regulators", "gene", "curated DATABASE knowledge (CollecTRI, PROGENy), not this study: which "
                 "transcription factors and signalling pathways are known to induce or repress a gene. Answers: what "
                 "could make this cell express it? Then test the TFs, receptors and ligands in the data.",
                 self.known_regulators),
            Tool("receptor_paths", "tf, cell=None, max_steps=3", "curated DATABASE signalling routes (OmniPath) from "
                 "cell-surface receptors to a transcription factor, with each receptor's ligands; with cell=, each "
                 "receptor is marked expressed or not on that cell (expressed first). Answers: which signal, through "
                 "which receptor, could switch on this TF? upstream_screen does this for every TF of a gene at once.",
                 self.receptor_paths),
            Tool("known_pairs", "gene", "curated DATABASE ligand-receptor pairs (LIANA consensus, more complete than "
                 "the study's LIANA run): receptors of a ligand or ligands of a receptor.", self.known_pairs),
            Tool("literature_search", "query, n=8, since=None", "search PubMed abstracts (Europe PMC) with a few plain "
                 "words — gene symbols, cell types, pathways and disease names, never sample names (up to 12 papers; "
                 "OR between alternatives is allowed; since=YEAR keeps only papers from that year on). Returns the "
                 "number of matching abstracts, PMIDs and verbatim sentences about OTHER studies: use them to propose "
                 "mechanisms, then test them in this data. Search related diseases and other tissues too, not only "
                 "this disease.", self.literature_search),
            Tool("trial_search", "condition, n=10", "ClinicalTrials.gov: registered trials for a disease (plain "
                 "words), newest first, with phase, status, whether results are posted, and the drugs tested. "
                 "Answers: what is being tried in this disease now, and so which mechanisms the field is betting "
                 "on.", self.trial_search),
            Tool("gene_diseases", "gene", "Open Targets: the diseases a gene is associated with across all of "
                 "medicine, with the evidence type behind each (genetic association, literature, expression, animal "
                 "model, known drug), and the drugs acting on it with their clinical stage. Answers: where else is "
                 "this mediator implicated, and is it already a drug target?", self.gene_diseases),
            Tool("gene_drugs", "gene", "Open Targets: the drugs and clinical candidates acting on one gene, each with its "
                 "highest clinical stage, its action (inhibitor, antagonist, agonist, modulator) and mechanism, and its "
                 "indications. Answers: what drug would block (or activate) this step, and how far has it got?",
                 self.gene_drugs, staged=True),
        ]

    # ---- cell-level tools -----------------------------------------------------------------------------------
    def _per_sample(self, mask: np.ndarray, values: np.ndarray, stat: str = "pct") -> dict[str, float | None]:
        c = self.cells
        out: dict[str, float | None] = {}
        for s in c.samples["sample"]:
            m = mask & (c.obs["sample"].to_numpy() == s)
            n = int(m.sum())
            if n < MIN_CELLS:
                out[s] = None
            elif stat == "pct":
                out[s] = float((values[m] > 0).mean() * 100)
            else:
                out[s] = float(values[m].mean())
        return out

    def _each_gene(self, fn, gene, **kw):
        """Run a single-gene tool for each gene of a list; a gene missing from the object is reported, not fatal.
        With several genes, each gene is shown compactly (its top lineages) so no gene is pushed out of view.
        Lists are capped: a long list is a sweep, not a question."""
        if len(gene) > MAX_GENES:
            raise ToolError(f"{len(gene)} genes asked; at most {MAX_GENES} per call. Pick the candidates you have a "
                            f"reason to expect and say why. To find candidate inducers of a gene in a cell, use "
                            f"upstream_screen(gene, cell), which filters curated routes by this data.")
        texts, data, cav = [], {}, []
        if len(gene) > 1 and fn == self.gene_profile and not kw.get("lineage"):
            kw = {**kw, "top": 3}
        for g in gene:
            try:
                t, d, c = fn(str(g), **kw)
                texts.append(t)
                data[str(g)] = d
                cav += c
            except ToolError as exc:
                texts.append(f"{g}: {exc}")
        if not data:
            raise ToolError("; ".join(texts))
        return "\n\n".join(texts), data, list(dict.fromkeys(cav))

    def gene_profile(self, gene, lineage=None, top: int | None = None, stratify=None):
        if isinstance(lineage, (list, tuple)):
            parts = [self.gene_profile(gene, str(lin), top, stratify) for lin in lineage[:4]]
            return "\n\n".join(p[0] for p in parts), {str(lin): p[1] for lin, p in zip(lineage, parts)}, parts[0][2]
        if isinstance(gene, (list, tuple)):
            return self._each_gene(self.gene_profile, gene, lineage=lineage, stratify=stratify)
        c = self.cells
        strata = self._strata(stratify) if stratify else None
        x = c.gene(gene)
        lins = [lineage] if lineage else sorted(c.obs.lineage.unique())
        rows, data = [], {}
        case = c.samples[c.samples.group == self.case]["sample"].tolist()
        for lin in lins:
            vals = self._per_sample(c.lineage_mask(lin), x)
            if not lineage and max([v for v in vals.values() if v is not None] or [0]) < 5:
                continue
            data[lin] = vals
            cv = [vals[s] for s in case if vals.get(s) is not None]
            rank = sum(cv) / len(cv) if cv else -1.0
            line = f"{lin}: {_fmt(vals, c.samples, self.order, '%')}" + (f" [{a}]" if (a := _agreement(vals, c.samples, self.order)) else "")
            if strata:  # the same comparison inside each value of a per-sample column (e.g. platform)
                for val, ss in strata.items():
                    sub = c.samples[c.samples["sample"].isin(ss)]
                    a2 = _agreement({k: v for k, v in vals.items() if k in ss}, sub, self.order)
                    line += f"\n    within {stratify}={val} ({len(ss)} samples): {a2 or 'too few samples per group'}"
            rows.append((rank, line))
        shown = rows
        hidden = 0
        if top and len(rows) > top:  # compact view: lineages with the highest disease-sample level first
            shown = sorted(rows, key=lambda r: -r[0])[:top]
            hidden = len(rows) - top
        text = (f"% of cells expressing {gene}" + (f" (top {top} lineages by {self.case} level; {hidden} more "
                                                     f"lineages ≥5% not shown)" if hidden else "") + ":\n"
                + ("\n".join(r[1] for r in shown) or "expressed in <5% of cells of every lineage"))
        de = self.study.tables.get("de")
        if de is not None:
            d = de.df[de.df.gene.str.upper() == gene.upper()].dropna(subset=["padj"])
            if len(d):
                text += f"\nPipeline DE ({self.contrast}): " + "; ".join(
                    f"{r.broad_group} log2FC {r.log2FoldChange:.1f} padj {r.padj:.1g}" for r in d.itertuples())
        return text, data, [f"cells with < {MIN_CELLS} in a sample shown as —"]

    def _strata(self, column: str) -> dict[str, list[str]]:
        meta = getattr(self.cells, "sample_meta", None)
        if meta is None or column not in meta.columns:
            cols = ", ".join(meta.columns) if meta is not None else "none"
            raise ToolError(f"no per-sample column {column!r}; columns: {cols}")
        return {str(v): list(g.index) for v, g in meta.groupby(meta[column].astype(str))}

    def _ann_mask(self, column: str, value) -> np.ndarray:
        c = self.cells
        if column not in getattr(c, "annotations", {}):
            have = ", ".join(c.annotations) or "none (scripts/cnv_numbat.py makes copy-number calls)"
            raise ToolError(f"no per-cell annotation {column!r}; annotations: {have}")
        col = c.obs[column]
        if value is None:
            return col.notna().to_numpy()
        vals = [str(v) for v in (value if isinstance(value, (list, tuple)) else [value])]
        return col.astype(str).isin(vals).to_numpy() & col.notna().to_numpy()

    def cell_annotations(self):
        """Per-cell labels joined from outside the pipeline (e.g. copy-number tumour calls): each column, its values,
        and how many cells of each lineage carry each value, per group."""
        c = self.cells
        ann = getattr(c, "annotations", {})
        if not ann:
            raise ToolError("no per-cell annotations for this study (scripts/cnv_numbat.py makes copy-number calls)")
        lines = []
        for col, info in ann.items():
            v = c.obs[col]
            lines.append(f"- {col} ({info['cells']} cells annotated; from {Path(str(info['source'])).name}):")
            if pd.api.types.is_numeric_dtype(v) and v.nunique() > 12:
                lines.append(f"  numeric, median {np.nanmedian(v.to_numpy(float)):.3g}")
                continue
            tab = pd.crosstab([c.obs.loc[v.notna(), "group"], c.obs.loc[v.notna(), "lineage"]], v[v.notna()].astype(str))
            for (g, lin), row in tab.iterrows():
                lines.append(f"  {g} | {lin}: " + ", ".join(f"{k} {n}" for k, n in row.items() if n))
        return ("Per-cell annotations (compare with annotation_contrast; gate with state_markers('column=value@lineage'); "
                "in compute they are columns of obs):\n" + "\n".join(lines)), {"columns": list(ann)}, []

    def annotation_contrast(self, column, a, b=None, lineage=None, gene=None, n: int = 25, min_cells: int = 20):
        """Within each sample, cells with column=a against cells with column=b (default: every other annotated
        cell), optionally in one lineage: % of cells expressing each gene. With genes, per sample with a Fisher test;
        without, genome-wide: genes higher or lower in a in every sample that has both."""
        from scipy import stats
        c = self.cells
        ma = self._ann_mask(column, a)
        mb = self._ann_mask(column, b) if b is not None else (self._ann_mask(column, None) & ~ma)
        if lineage:
            lm = c.lineage_mask(str(lineage))
            ma, mb = ma & lm, mb & lm
        smp = c.obs["sample"].to_numpy()
        ok = [s_ for s_ in c.samples["sample"] if (ma & (smp == s_)).sum() >= min_cells and (mb & (smp == s_)).sum() >= min_cells]
        if not ok:
            raise ToolError(f"no sample has {min_cells}+ cells on both sides ({column}={a} vs "
                            f"{b if b is not None else 'the rest'}{' in ' + str(lineage) if lineage else ''})")
        bname = b if b is not None else "rest"
        head = (f"Within each sample: {column}={a} vs {column}={bname}" + (f" in {lineage}" if lineage else "")
                + f"; samples with {min_cells}+ cells on both sides: "
                + ", ".join(f"{s_} ({int((ma & (smp == s_)).sum())} vs {int((mb & (smp == s_)).sum())})" for s_ in ok))
        if gene:
            genes = gene if isinstance(gene, (list, tuple)) else [gene]
            lines, data = [head], {}
            for g in genes[:MAX_GENES]:
                x = c.gene(str(g)) > 0
                parts, d = [], {}
                for s_ in ok:
                    ia, ib = ma & (smp == s_), mb & (smp == s_)
                    ka, kb = int(x[ia].sum()), int(x[ib].sum())
                    pa, pb = 100 * ka / ia.sum(), 100 * kb / ib.sum()
                    p = stats.fisher_exact([[ka, int(ia.sum()) - ka], [kb, int(ib.sum()) - kb]]).pvalue
                    parts.append(f"{s_} {pa:.1f}% vs {pb:.1f}% (p={p:.2g})")
                    d[s_] = {"a": pa, "b": pb, "p": p}
                ups = sum(v["a"] > v["b"] for v in d.values())
                lines.append(f"- {g}: " + "; ".join(parts) + f" [higher in {a} in {ups} of {len(d)} samples]")
                data[str(g)] = d
            return "\n".join(lines), data, ["within-sample comparison: batch and donor cancel; transcript only"]
        from scipy import sparse
        diffs = []
        for s_ in ok:
            ia, ib = np.where(ma & (smp == s_))[0], np.where(mb & (smp == s_))[0]
            Xa = sparse.csr_matrix(c.X[ia]) if not isinstance(c.X, np.ndarray) else c.X[ia]
            Xb = sparse.csr_matrix(c.X[ib]) if not isinstance(c.X, np.ndarray) else c.X[ib]
            pa = np.asarray((Xa > 0).mean(0)).ravel() * 100
            pb = np.asarray((Xb > 0).mean(0)).ravel() * 100
            diffs.append((pa, pb))
        D = np.vstack([pa - pb for pa, pb in diffs])
        PA, PB = np.vstack([pa for pa, _ in diffs]), np.vstack([pb for _, pb in diffs])
        keep = np.maximum(PA.max(0), PB.max(0)) >= 5
        same_up, same_dn = (D > 0).all(0) & keep, (D < 0).all(0) & keep
        mean = D.mean(0)
        names = c.gene_names
        fmt = lambda i: f"{names[i]} ({'; '.join(f'{s_} {PA[k, i]:.0f}% vs {PB[k, i]:.0f}%' for k, s_ in enumerate(ok))})"
        up = [i for i in np.argsort(-mean) if same_up[i]][:n]
        dn = [i for i in np.argsort(mean) if same_dn[i]][:n]
        text = (head + f"\nHigher in {a} in every sample ({int(same_up.sum())}; top {len(up)} by mean difference): "
                + ", ".join(fmt(i) for i in up) + f"\nLower in {a} in every sample ({int(same_dn.sum())}; top {len(dn)}): "
                + ", ".join(fmt(i) for i in dn))
        return text, {"up": [str(names[i]) for i in up], "down": [str(names[i]) for i in dn], "samples": ok}, [
            "within-sample comparison: batch and donor cancel; % expressing is depth-sensitive if the two sides differ in depth"]

    def sample_metadata(self, column=None):
        """Per-sample columns (constant within each sample) and what each sample's data folder says about its
        technology: per group, how many samples take each value; with a column, every sample's value."""
        c = self.cells
        meta = getattr(c, "sample_meta", None)
        if meta is None or meta.empty:
            raise ToolError("no per-sample metadata for this study")
        grp = c.samples.set_index("sample")["group"]
        if column:
            if column not in meta.columns:
                raise ToolError(f"no per-sample column {column!r}; columns: {', '.join(meta.columns)}")
            lines = [f"{g}: " + ", ".join(f"{s} {meta.at[s, column]}" for s in grp[grp == g].index if s in meta.index)
                     for g in self.order]
            return f"{column} per sample:\n" + "\n".join(lines), {"values": meta[column].to_dict()}, []
        lines = []
        for col in meta.columns:
            vals = meta[col].astype(str)
            if vals.nunique() > 12:
                lines.append(f"- {col}: {vals.nunique()} distinct values (one per sample or nearly)")
                continue
            tab = pd.crosstab(grp.reindex(meta.index), vals)
            lines.append(f"- {col}: " + " | ".join(f"{g}: " + ", ".join(f"{v} {n}" for v, n in tab.loc[g].items() if n)
                                                    for g in self.order if g in tab.index))
        return ("Per-sample columns (use one in gene_profile(stratify=...), or `samples` in compute):\n"
                + "\n".join(lines)), {"columns": list(meta.columns)}, []

    def compute(self, code, purpose=""):
        from mechanist.compute import MAX_CODE, MAX_OUT, ComputeSandbox
        if not isinstance(code, str) or not code.strip():
            raise ToolError("give the Python snippet as code")
        if len(code) > MAX_CODE:
            raise ToolError(f"keep the snippet under {MAX_CODE} characters")
        with self._lock:
            if self._sandbox is None:
                self._sandbox = ComputeSandbox(self.cells, str(self.kb.dir) if self.kb is not None else None)
            sandbox = self._sandbox
        out = sandbox.run(code)
        if not out.get("ok"):
            raise ToolError(f"the snippet failed: {out.get('error', '')[-700:]}")
        text = (out.get("stdout") or "").strip()[:MAX_OUT]
        res = json.dumps(out.get("result"))[:3000] if out.get("result") is not None else ""
        head = "compute" + (f" ({str(purpose)[:120]})" if purpose else "")
        summary = f"{head}:\n{text}" + (f"\nresult: {res}" if res else "")
        caveat = "computed by a model-written snippet; its code is in this call's args: check the code before relying on it"
        return summary, {"code": code, "stdout": text, "result": out.get("result")}, [caveat]

    def lineage_share(self, lineage):
        if isinstance(lineage, (list, tuple)):
            parts = [self.lineage_share(str(x)) for x in lineage[:MAX_GENES]]
            return "\n".join(p[0] for p in parts), {str(x): p[1] for x, p in zip(lineage, parts)}, parts[0][2]
        c = self.cells
        m = c.lineage_mask(lineage)
        vals = {}
        for s in c.samples["sample"]:
            sm = c.obs["sample"].to_numpy() == s
            vals[s] = float(m[sm].mean() * 100)
        return (f"{lineage} as % of all cells: {_fmt(vals, c.samples, self.order, '%')} [{_agreement(vals, c.samples, self.order)}]",
                {"pct": vals}, ["composition depends on dissociation and sampling; share is relative to other cells"])

    def state_composition(self, lineage: str):
        c = self.cells
        m = c.lineage_mask(lineage)
        sub = c.obs[m]
        tab = pd.crosstab(sub.state, sub["sample"])
        pct = tab / tab.sum() * 100
        rows, data = [], {}
        for st in pct.index:
            vals = {s: float(pct.loc[st, s]) if s in pct.columns and tab[s].sum() >= MIN_CELLS else None
                    for s in c.samples["sample"]}
            if max([v for v in vals.values() if v is not None] or [0]) < 2:
                continue
            data[st] = vals
            rows.append(f"{st}: {_fmt(vals, c.samples, self.order, '%')}" + (f" [{a}]" if (a := _agreement(vals, c.samples, self.order)) else ""))
        n = {s: int(tab[s].sum()) if s in tab.columns else 0 for s in c.samples["sample"]}
        return (f"States as % of {lineage} cells (cells per sample: {n}):\n" + "\n".join(rows), {"pct": data, "n": n},
                [])

    def gene_by_state(self, gene, lineage: str):
        if isinstance(gene, (list, tuple)):
            return self._each_gene(self.gene_by_state, gene, lineage=lineage)
        c = self.cells
        x = c.gene(gene)
        m = c.lineage_mask(lineage)
        rows, data = [], {}
        for st in sorted(c.obs.state[m].unique()):
            vals = self._per_sample(m & (c.obs.state.to_numpy() == st), x)
            if max([v for v in vals.values() if v is not None] or [0]) < 5:
                continue
            data[st] = vals
            rows.append(f"{st}: {_fmt(vals, c.samples, self.order, '%')}")
        return (f"% of cells expressing {gene} by {lineage} state:\n" + ("\n".join(rows) or "<5% in every state"),
                data, [])

    def state_markers(self, state: str, n: int = 20):
        c = self.cells
        annot = re.fullmatch(r"\s*([^=@]+?)\s*=\s*([^@]+?)\s*(?:@\s*(.*))?", str(state))
        gated = re.fullmatch(r"\s*([A-Za-z0-9.\-]+)\+\s*(?:@|in\s+|cells?\s+in\s+)?\s*(.*)", str(state))
        if annot and annot.group(1) in getattr(c, "annotations", {}):  # column=value@lineage: an annotated group
            col, val, lin_ = annot.group(1), annot.group(2), (annot.group(3) or "").strip()
            lm = c.lineage_mask(lin_) if lin_ else np.ones(len(c.obs), bool)
            sm = lm & self._ann_mask(col, val)
            if sm.sum() < MIN_CELLS:
                raise ToolError(f"only {int(sm.sum())} cells with {col}={val}{' in ' + lin_ if lin_ else ''}")
            st, lin = f"{col}={val}", (c.obs.lineage[sm].iloc[0] if lin_ else "all")
            rest = lm & ~sm & c.obs[col].notna().to_numpy()
        elif gated and gated.group(1) in c.genes:  # a gene-defined group: GENE+ cells of a lineage vs its GENE- cells
            g, lin_ = gated.group(1), gated.group(2).strip()
            lm = c.lineage_mask(lin_) if lin_ else np.ones(len(c.obs), bool)
            sm = lm & (c.gene(g) > 0)
            if sm.sum() < MIN_CELLS:
                raise ToolError(f"only {int(sm.sum())} {g}+ cells{' in ' + lin_ if lin_ else ''}")
            st, lin = f"{g}+", (c.obs.lineage[sm].iloc[0] if lin_ else "all")
            rest = lm & ~sm
        else:
            sm = c.state_mask(state)
            st = c.obs.state[sm].iloc[0]
            lin = c.obs.lineage[sm].iloc[0]
            rest = (c.obs.lineage.to_numpy() == lin) & ~sm
        if rest.sum() < MIN_CELLS:
            rest = ~sm
        Xi, Xr = c.normalised(np.where(sm)[0]), c.normalised(np.where(rest)[0])  # rank on log1p CP10k, not counts
        mi, mr = np.asarray(Xi.mean(0)).ravel(), np.asarray(Xr.mean(0)).ravel()
        pi = np.asarray((Xi > 0).mean(0)).ravel()
        pr = np.asarray((Xr > 0).mean(0)).ravel()
        ok = (pi >= 0.25) & ~np.array([bool(EXCLUDE_GENE.match(g)) for g in c.gene_names])
        score = np.where(ok, mi - mr, -np.inf)
        top = np.argsort(-score)[: int(n)]
        genes = [f"{c.gene_names[i]} ({pi[i]:.0%} vs {pr[i]:.0%})" for i in top if np.isfinite(score[i])]
        by_sample = c.obs[sm].groupby("sample").size().to_dict()
        return ((f"{st} ({lin}) vs other {lin} cells — top genes (% expressing in state vs rest): {', '.join(genes)}.\n"
                f"Cells in this state per sample: {by_sample}"),
                {"genes": [c.gene_names[i] for i in top], "cells_per_sample": by_sample},
                ["pooled over samples: a state dominated by one sample reflects that sample"]
                if by_sample and max(by_sample.values()) > 0.6 * sum(by_sample.values()) else [])

    def _any(self, genes) -> np.ndarray:
        genes = [genes] if isinstance(genes, str) else list(genes)
        out = None
        for g in genes:
            x = self.cells.gene(g) > 0
            out = x if out is None else (out | x)
        return out

    def coexpression(self, lineage: str, genes_a, genes_b):
        c = self.cells
        m = c.lineage_mask(lineage)
        a, b = self._any(genes_a), self._any(genes_b)
        rows, data = [], {}
        for s in c.samples["sample"]:
            sm = m & (c.obs["sample"].to_numpy() == s)
            n = int(sm.sum())
            if n < MIN_CELLS:
                continue
            pa, pb, pab = a[sm].mean(), b[sm].mean(), (a & b)[sm].mean()
            exp = pa * pb
            ratio = pab / exp if exp > 0 else float("nan")
            g = c.samples.set_index("sample").loc[s, "group"]
            data[s] = {"group": g, "n": n, "pct_a": pa * 100, "pct_b": pb * 100, "pct_both": pab * 100,
                       "expected_both": exp * 100, "ratio": ratio}
            word = ("ENRICHED: the same cells tend to express both" if ratio >= 1.5 else
                    "DEPLETED: they tend to be in different cells" if ratio <= 0.67 else
                    "about chance: no evidence that the same cells express both")
            rows.append(f"{g} {s} (n={n}): A {pa:.1%}, B {pb:.1%}, both {pab:.1%} vs {exp:.1%} expected "
                        f"(x{ratio:.1f}; {word})")
        case = [d["ratio"] for s_, d in data.items() if d["group"] == self.case and d["ratio"] == d["ratio"]]
        verdict = ""
        if case:
            verdict = (f"\nIn the {self.case} samples the ratio is {', '.join(f'x{r:.1f}' for r in case)}: "
                       + ("co-expression above chance in every sample." if min(case) >= 1.5 else
                          "no more co-expression than chance in at least one sample; a ratio near 1 does NOT "
                          "support a link between A and B." if max(case) < 1.5 else
                          "the samples disagree."))
        return (f"Co-expression in {lineage}: A = any of {genes_a}, B = any of {genes_b}\n" + "\n".join(rows)
                + verdict, data,
                [("ratio = observed double-positive / expected if independent; with few double-positive cells it is "
                 "noisy")])

    def program_around(self, lineage: str, anchor: str, pool: int = 40, min_enrichment: float = 2.0,
                       min_both: float = 5.0, min_cover: float = 20.0, min_members: int = 3, cap: int = 6) -> dict:
        """The genes switched on with an anchor in the same cells (docs/REDESIGN.md, PZ6), chosen selectively. A
        partner is a gene beyond every sample of every other group in this lineage (the top `pool` by gap and by
        fold) that, in every disease sample, is at least `min_enrichment` x as common in anchor-positive as in
        anchor-negative cells, is in at least `min_cover`% of the anchor's cells, and is double-positive in at least
        `min_both`% of all cells. Enrichment, not observed/expected: that ratio is capped at 1/(share of anchor cells),
        so an abundant anchor (p033 CXCL13, 42.5% of PG4L fibroblasts) could never reach 2x. `min_members` partners or
        more make a program (`members`, at most `cap`); fewer stay `partners`, context beside the puzzle."""
        ch = self._changes(lineage)
        rows = ch["rows"]["up_all"]
        by_gap = [g for _gap, g, _ in rows[:pool]]
        by_fold = [g for _f, g in sorted(((f, g) for g, f in ch["fold"].get("up_all", {}).items()), reverse=True)[:pool]]
        cand = [g for g in dict.fromkeys(by_gap + by_fold)
                if g != anchor and not self._made_elsewhere(g, lineage, ch["case"])]
        case = set(self.cells.samples[self.cells.samples.group == self.case]["sample"])
        kept = {}
        for g in cand:
            _text, data, _cav = self.coexpression(lineage, anchor, g)
            d = {s: v for s, v in data.items() if s in case}
            if len(d) < len(case) or not d:
                continue
            enr = {}
            for s, v in d.items():
                pa, pb, pab = v["pct_a"] / 100, v["pct_b"] / 100, v["pct_both"] / 100
                if pa <= 0 or pa >= 1 or 100 * pab / pa < min_cover or 100 * pab < min_both:
                    break
                enr[s] = round(float((pab / pa) / max((pb - pab) / (1 - pa), 1e-3)), 2)
            if len(enr) == len(d) and min(enr.values()) >= min_enrichment:
                kept[g] = enr
        top = sorted(kept, key=lambda g: (-min(kept[g].values()), g))[:cap]
        prog = len(top) >= min_members
        return {"anchor": anchor, "lineage": lineage, "members": top if prog else [], "partners": [] if prog else top,
                "enrichment": {g: kept[g] for g in top}}

    def program_score(self, lineage: str, genes):
        c = self.cells
        genes = [genes] if isinstance(genes, str) else list(genes)
        present = [g for g in genes if g in c.genes or any(x.upper() == g.upper() for x in c.genes)]
        if not present:
            raise ToolError("none of the genes are in the object")
        m = c.lineage_mask(lineage)
        frac = np.mean([c.gene(g) > 0 for g in present], axis=0)
        vals = self._per_sample(m, frac, stat="mean")
        vals = {k: (v * 100 if v is not None else None) for k, v in vals.items()}
        return ((f"Mean % of program genes ({', '.join(present)}) expressed per {lineage} cell: "
                f"{_fmt(vals, c.samples, self.order, '%')} [{_agreement(vals, c.samples, self.order)}]"), {"pct": vals, "genes": present},
                [f"missing genes: {sorted(set(genes) - set(present))}"] if len(present) < len(genes) else [])

    def _feature(self, spec: str) -> dict[str, float | None]:
        c = self.cells
        spec = spec.strip()
        if spec.startswith("state:"):
            sm = c.state_mask(spec[6:].strip())
            return {s: float(sm[c.obs["sample"].to_numpy() == s].mean() * 100) for s in c.samples["sample"]}
        if spec.startswith("lineage:"):
            lm = c.lineage_mask(spec[8:].strip())
            return {s: float(lm[c.obs["sample"].to_numpy() == s].mean() * 100) for s in c.samples["sample"]}
        if spec.startswith("score:") and "@" in spec:
            name, lin = spec[6:].split("@", 1)
            return self._score_feature(name.strip(), lin.strip())
        if "@" in spec:
            gene, lin = spec.split("@", 1)
            if "&" in gene:  # "CXCL13&CCL19@Fibroblast": % of the lineage's cells expressing every gene named
                both = np.ones(len(c.obs), bool)
                for g in gene.split("&"):
                    both &= c.gene(g.strip()) > 0
                return self._per_sample(c.lineage_mask(lin.strip()), both.astype(float))
            return self._per_sample(c.lineage_mask(lin.strip()), c.gene(gene.strip()))
        raise ToolError(f"feature {spec!r} must be gene@lineage, geneA&geneB@lineage, score:<TF or pathway>@lineage, "
                        f"state:<name> or lineage:<name>")

    def robustness(self, feature: str, drop: list | None = None):
        """Is a disease-vs-comparator difference carried by a few donors? The feature per sample in every group; the
        disease against each other group (Mann-Whitney, two-sided); again without the disease's two highest samples
        (or the samples named in drop); the range of p when each disease sample is left out in turn; and how many
        disease samples exceed the highest sample of each other group."""
        from scipy.stats import mannwhitneyu
        vals = self._feature(str(feature))
        c = self.cells
        groups = {g: [s for s in c.samples[c.samples.group == g]["sample"] if vals.get(s) is not None] for g in self.order}
        case = {s: vals[s] for s in groups[self.case]}
        others = [g for g in self.order if g != self.case and len(groups[g]) >= 3]
        if len(case) < 4 or not others:
            raise ToolError(f"too few samples with {feature}: {self.case} {len(case)}, others "
                            f"{', '.join(f'{g} {len(groups[g])}' for g in self.order if g != self.case)}")

        def med(v):
            return float(np.median(v)) if len(v) else float("nan")

        def test(cv):
            return "; ".join(f"{g} median {med([vals[s] for s in groups[g]]):.2f} (n={len(groups[g])}, "
                             f"p={mannwhitneyu(cv, [vals[s] for s in groups[g]]).pvalue:.2g})" for g in others)
        top = [s for s, _ in sorted(case.items(), key=lambda kv: -kv[1])[:2]]
        gone = [str(x) for x in drop] if drop else top
        kept = [v for s, v in case.items() if s not in gone]
        lines = [f"{feature} per sample: {self.case} median {med(list(case.values())):.2f} (n={len(case)}) vs {test(list(case.values()))}.",
                 f"Without {', '.join(gone)}: {self.case} median {med(kept):.2f} (n={len(kept)}) vs {test(kept)}."]
        data = {"feature": feature, "dropped": gone, "loo": {}, "above_max": {}}
        for g in others:
            ov = [vals[s] for s in groups[g]]
            ps = {s: mannwhitneyu([v for t, v in case.items() if t != s], ov).pvalue for s in case}
            worst = max(ps, key=ps.get)
            above = sum(v > max(ov) for v in case.values())
            data["loo"][g] = {"min": min(ps.values()), "max": ps[worst], "worst_without": worst}
            data["above_max"][g] = above
            lines.append(f"Leaving out one {self.case} sample at a time vs {g}: p from {min(ps.values()):.2g} to "
                         f"{ps[worst]:.2g} (highest without {worst}). {above} of {len(case)} {self.case} samples are above "
                         f"the highest {g} sample ({max(ov):.2f}).")
        lines.append(f"{self.case} samples, highest first: " + ", ".join(f"{s} {v:.2f}" for s, v in
                                                                       sorted(case.items(), key=lambda kv: -kv[1])))
        return "\n".join(lines), data, ["per-sample values; samples with too few cells of the lineage are left out"]

    def _target_genes(self, name: str) -> list[str]:
        """The target genes of a TF regulon or PROGENy pathway (empty when it is not known)."""
        from mechanist import findings as fnd
        if self.kb is None:
            return []
        sets = fnd.gene_sets(self.kb)
        n = self._resolve_set(name, list(sets))
        return list(sets[n][0]) if n else []

    def _score_feature(self, name: str, lineage: str) -> dict[str, float | None]:
        from mechanist import findings as fnd
        if self.kb is None:
            raise ToolError("target-gene scores need the curated knowledge base")
        if self._scores is None:
            self._scores = fnd.target_scores(self._expr(), fnd.gene_sets(self.kb))
        e, ts = self._expr(), self._scores
        n = self._resolve_set(name, ts.names)
        if n is None:
            raise ToolError(f"no regulon or pathway {name!r} (TF symbol or PROGENy name)")
        li, ti = self._lineage_index(e, lineage), ts.names.index(n)
        return {e.samples[i]: (None if np.isnan(v := ts.scores[li, i, ti]) else float(v)) for i in range(len(e.samples))}

    def covary(self, a: str, b, control=None):
        if isinstance(a, (list, tuple)):
            parts = [self.covary(str(x), b, control) for x in a[:4]]
            return "\n\n".join(p[0] for p in parts), {str(x): p[1] for x, p in zip(a, parts)}, parts[0][2]
        if isinstance(b, (list, tuple)):
            parts = [self.covary(a, str(x), control) for x in b[:4]]
            return "\n\n".join(p[0] for p in parts), {str(x): p[1] for x, p in zip(b, parts)}, parts[0][2]
        if control:
            return self._partial(a, str(b), [str(x) for x in (control if isinstance(control, (list, tuple))
                                                              else [control])][:3])
        c = self.cells
        fa, fb = self._feature(a), self._feature(b)
        df = pd.DataFrame({"a": fa, "b": fb}).dropna()
        df["group"] = c.samples.set_index("sample").loc[df.index, "group"]
        rho_all = df.a.rank().corr(df.b.rank()) if len(df) >= 4 else float("nan")
        within = {g: (len(sub), sub.a.rank().corr(sub.b.rank())) for g in self.order
                  if len(sub := df[df.group == g]) >= 4}
        wtext = "; ".join(f"within {g} only (n={n}): {r:.2f}" for g, (n, r) in within.items()) or \
            "no group has ≥4 samples for a within-group value"
        null = self._covary_null(fa, b, rho_all)
        ntext, head = "", ""
        if null:
            ntext = (f"\nNULL: of {null['n']} genes up in {self.case} in {null['lineage']} (every {self.case} sample above "
                     f"every {self.ref} sample), {null['frac']:.0%} correlate with A at least this strongly.")
            pos_within = [r for r in (v for _, v in within.values()) if not np.isnan(r) and r > 0]
            head = ("VERDICT: NOT DISCRIMINATING — most genes that are simply up in the disease correlate with A this "
                    "well, so this correlation is no evidence for a specific link. Do not cite it as support.\n"
                    if null["frac"] >= 0.25 else
                    "VERDICT: the correlation is stronger than for most disease-up genes"
                    + (" and holds within a group." if pos_within else
                       ", but it is driven by the group contrast (no positive within-group value).") + "\n")
        return ((f"{head}Spearman across {len(df)} samples: {rho_all:.2f}; {wtext}.{ntext}\n"
                f"A={a}: {_fmt(fa, c.samples, self.order)}\nB={b}: {_fmt(fb, c.samples, self.order)}"),
                {"rho_all": rho_all, "rho_within": {g: r for g, (_, r) in within.items()}, "a": fa, "b": fb,
                 "null": null},
                [("across-sample correlation is driven by group differences; within-group values are the less "
                 "confounded ones, and n is tiny")])

    def _partial(self, a: str, b: str, ctrl: list[str]):
        """Partial Spearman of a and b holding the control features constant: ranks of a and b, each with the
        controls' ranks regressed out, correlated; across all samples and within each group of >= 5 samples."""
        from scipy import stats
        c = self.cells
        cols = {"a": self._feature(a), "b": self._feature(b), **{f"c{i}": self._feature(x) for i, x in enumerate(ctrl)}}
        df = pd.DataFrame(cols).dropna()
        df["group"] = c.samples.set_index("sample").loc[df.index, "group"]
        cc = [k for k in df.columns if k.startswith("c")]

        def pr(sub):
            if len(sub) < len(cc) + 4:
                return None
            r = sub[["a", "b", *cc]].rank()
            z = np.column_stack([np.ones(len(r)), r[cc].to_numpy()])
            res = lambda v: v - z @ np.linalg.lstsq(z, v, rcond=None)[0]
            t = stats.pearsonr(res(r["a"].to_numpy()), res(r["b"].to_numpy()))
            return len(sub), float(t.statistic), float(t.pvalue)
        allr = pr(df)
        within = {g: v for g in self.order if (v := pr(df[df.group == g])) is not None}
        fmt = lambda v: f"partial rho {v[1]:+.2f} (p={v[2]:.2g}, n={v[0]})"
        text = (f"Partial Spearman of A and B holding {', '.join(ctrl)} constant: "
                + (fmt(allr) if allr else "too few samples") + " across samples; "
                + ("; ".join(f"within {g} only: {fmt(v)}" for g, v in within.items()) or "no group has enough samples")
                + f".\nA={a}: {_fmt(cols['a'], c.samples, self.order)}\nB={b}: {_fmt(cols['b'], c.samples, self.order)}"
                + "".join(f"\nC={x}: {_fmt(cols[f'c{i}'], c.samples, self.order)}" for i, x in enumerate(ctrl)))
        return (text, {"partial_all": allr, "partial_within": within, "control": ctrl, "a": cols["a"], "b": cols["b"]},
                [("partial correlation across samples, n is small; it holds the named features constant, not every "
                  "confounder")])

    # ---- discriminating tests -------------------------------------------------------------------------------
    def _expr(self):
        if self._expression is None:
            from mechanist import findings as fnd
            self._expression = (self._expression_loader() if self._expression_loader else
                                fnd.load_expression(self.study, fnd.FindingsConfig(), cells=self.cells))
            if self._expression is None:
                raise ToolError("no per-sample expression for this study (raw counts or pipeline pseudobulk)")
        return self._expression

    def _lineage_index(self, e, lineage: str) -> int:
        hit = [i for i, x in enumerate(e.lineages) if x.lower() == lineage.lower()] or \
              [i for i, x in enumerate(e.lineages) if cell_family(x) == cell_family(lineage)]
        if not hit:
            raise ToolError(f"unknown lineage {lineage!r}{_did_you_mean(lineage, e.lineages)}; lineages: "
                            f"{', '.join(e.lineages)}")
        return hit[0]

    def _covary_null(self, fa: dict, b: str, rho: float, n_max: int = 400, against: str = "up",
                     sign: int = 1) -> dict | None:
        """Spearman of A against genes that separate case from reference in B's lineage: is rho special? against
        "down" uses genes lowered in the case instead (for a loss); sign -1 asks how many correlate at least as
        negatively (a repressor)."""
        if "@" not in b or not np.isfinite(rho):
            return None
        try:
            e = self._expr()
            li = self._lineage_index(e, b.split("@", 1)[1].strip())
        except ToolError:
            return None
        groups = {g: [e.samples.index(s) for s in ss if s in e.samples] for g, ss in self.study.dataset.groups.items()}
        ci, ri = groups.get(self.case, []), groups.get(self.ref, [])
        m = e.pct[li] if e.pct is not None else e.cpm[li]  # (sample, gene)
        if len(ci) < _inv.MIN_N or len(ri) < _inv.MIN_N:
            return None
        up = np.where((np.nanmin(m[ci], axis=0) > np.nanmax(m[ri], axis=0)) if against == "up" else
                      (np.nanmax(m[ci], axis=0) < np.nanmin(m[ri], axis=0)))[0]
        if len(up) < 20:
            return None
        rng = np.random.default_rng(0)
        up = rng.choice(up, size=min(n_max, len(up)), replace=False)
        keep = [i for i, smp in enumerate(e.samples) if fa.get(smp) is not None and not np.isnan(m[i, up]).any()]
        if len(keep) < 4:
            return None
        av = pd.Series([fa[e.samples[i]] for i in keep]).rank().to_numpy()
        bm = pd.DataFrame(m[keep][:, up]).rank().to_numpy()
        av, bm = av - av.mean(), bm - bm.mean(axis=0)
        r = (av @ bm) / np.sqrt((av ** 2).sum() * (bm ** 2).sum(axis=0))
        return {"n": len(up), "frac": float(np.mean(r * sign >= rho * sign - 1e-9)), "lineage": e.lineages[li]}

    def _state_shift(self, lineage: str, min_points: float = 25.0) -> str:
        """Warn when one state's share of the lineage differs strongly between the disease and the other groups:
        pseudobulk scores then compare different mixtures of cells, not the same cells responding."""
        c = self.cells
        sub = c.obs[c.lineage_mask(lineage)]
        if sub.state.nunique() < 2:
            return ""
        tab = pd.crosstab(sub.state, sub["sample"])
        pct = tab / tab.sum() * 100
        case = [x for x in c.samples[c.samples.group == self.case]["sample"] if x in pct.columns]
        rest = [x for x in pct.columns if x not in case]
        if not case or not rest:
            return ""
        diff = pct[case].mean(axis=1) - pct[rest].mean(axis=1)
        st = diff.abs().idxmax()
        if abs(diff[st]) < min_points:
            return ""
        return (f"\nCOMPOSITION WARNING: '{st}' is {pct.loc[st, case].mean():.0f}% of {lineage} cells in {self.case} vs "
                f"{pct.loc[st, rest].mean():.0f}% in the other samples. These scores compare different mixtures of "
                f"cells: a state shift alone moves them. Before reading a score as signalling, check the program within "
                f"one state (gene_by_state, state_markers) or ask what made that state expand.")

    def _lineage_markers(self, k: int = 8) -> dict[str, list[int]]:
        """Per lineage, k genes detected in many of its cells and few cells of any other lineage (gene indices)."""
        if getattr(self, "_markers", None) is None:
            from scipy import sparse
            c = self.cells
            lins = sorted(c.obs.lineage.unique())
            code = pd.Categorical(c.obs.lineage, categories=lins).codes
            M = sparse.csr_matrix((np.ones(len(code)), (code, np.arange(len(code)))), shape=(len(lins), len(code)))
            B = c.X.copy()
            B.data = (B.data > 0).astype(float)
            frac = np.asarray((M @ B).todense()) / np.bincount(code, minlength=len(lins))[:, None]
            from mechanist.findings import SEX_GENES  # sex-linked genes mark the donors, not the cell type
            ok = ~np.array([bool(EXCLUDE_GENE.match(g)) or g.upper() in SEX_GENES for g in c.gene_names])
            out = {}
            for i, lin in enumerate(lins):
                other = np.delete(frac, i, axis=0).max(axis=0)
                score = np.where(ok & (frac[i] >= 0.3), frac[i] - other, -np.inf)
                top = [j for j in np.argsort(-score)[:k] if np.isfinite(score[j]) and score[j] > 0.2]
                out[lin] = top
            self._markers = out
        return self._markers

    def subset_contrast(self, lineage: str, gene: str, sets=None, state: str | None = None, min_cells: int = 10):
        if isinstance(gene, (list, tuple)):
            parts = [self.subset_contrast(lineage, str(g), sets, state, min_cells) for g in gene[:4]]
            return "\n\n".join(p[0] for p in parts), {str(g): p[1] for g, p in zip(gene, parts)}, parts[0][2]
        """Per sample: pseudobulk of gene+ and gene- cells (same lineage, optionally same state), difference of
        log2 CPM, scored on each gene set (signed weights, the gene itself removed), in units of the SD of that
        sample's per-gene differences. Ranked within the sample so a score can be read against all other sets."""
        from mechanist import findings as fnd
        c = self.cells
        if not c.is_counts:
            raise ToolError("subset_contrast needs raw counts in the single-cell object")
        if self.kb is None:
            raise ToolError("subset_contrast needs the curated knowledge base")
        x = c.gene(gene) > 0
        m = c.lineage_mask(lineage)
        if state:
            m = m & c.state_mask(state)
        gsets = fnd.gene_sets(self.kb)
        gidx = c.genes
        g_up = gene.upper()
        prepared = {}
        for name, (targets, w, _src) in gsets.items():
            pairs = [(gidx[t], wt) for t, wt in zip(targets, w) if t in gidx and t.upper() != g_up]
            if len(pairs) >= 10:
                prepared[name] = (np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs], dtype=float))
        smp = c.obs["sample"].to_numpy()
        per, lines = {}, []
        for s_ in c.samples["sample"]:
            pos, neg = m & (smp == s_) & x, m & (smp == s_) & ~x
            if pos.sum() < min_cells or neg.sum() < min_cells:
                continue
            cp = np.asarray(c.X[np.where(pos)[0]].sum(0)).ravel() / c.libsize[pos].sum() * 1e6
            cn = np.asarray(c.X[np.where(neg)[0]].sum(0)).ravel() / c.libsize[neg].sum() * 1e6
            expressed = (cp + cn) / 2 >= 1.0
            d = np.log2(cp + 1) - np.log2(cn + 1)
            sd = float(d[expressed].std()) or 1.0
            sc = {}
            for name, (idx, w) in prepared.items():
                keep = expressed[idx]
                if keep.sum() < 10:
                    continue
                ww = w[keep]
                sc[name] = float((d[idx[keep]] * ww).sum() / np.sqrt((ww ** 2).sum()) / sd)
            order = sorted(sc, key=lambda k: -sc[k])
            per[s_] = {"n_pos": int(pos.sum()), "n_neg": int(neg.sum()), "scores": sc,
                       "rank": {k: i + 1 for i, k in enumerate(order)}, "n_sets": len(order)}
        if not per:
            raise ToolError(f"no sample has {min_cells} {gene}+ and {min_cells} {gene}- {lineage} cells")
        groups = c.samples.set_index("sample")["group"]
        case = [s_ for s_ in per if groups[s_] == self.case]
        others = [s_ for s_ in per if groups[s_] != self.case]

        def row(name):
            def cell(s_):
                d = per[s_]
                v = d["scores"].get(name)
                return "—" if v is None else f"{v:+.2f} (rank {d['rank'][name]}/{d['n_sets']})"
            return (f"- {name}: " + "; ".join(f"{s_} {cell(s_)}" for s_ in case)
                    + (" | other groups: " + "; ".join(f"{s_} {cell(s_)}" for s_ in others[:5]) if others else ""))
        if sets:
            asked = [sets] if isinstance(sets, str) else list(sets)
            names = [n for a in asked[:8] if (n := self._resolve_set(str(a), list(prepared)))]
            missing = [a for a in asked[:8] if not self._resolve_set(str(a), list(prepared))]
        else:
            ref = case or list(per)
            mean = {n: np.mean([per[s_]["scores"].get(n, 0.0) for s_ in ref]) for n in prepared}
            names = sorted(mean, key=lambda n: -mean[n])[:8] + sorted(mean, key=lambda n: mean[n])[:3]
            missing = []
        lines = [row(n) for n in names] + [f"- {a}: no such regulon or pathway" for a in missing]
        where = f"{lineage}" + (f" state '{state}'" if state else "")
        head = (f"Within-sample contrast in {where}: {gene}+ vs {gene}- cells, target-gene scores in SD units of that "
                f"sample's gene-wise differences (positive = higher in {gene}+ cells; {gene} removed from every set). "
                f"Cells per sample (+/-): " + ", ".join(f"{s_} {per[s_]['n_pos']}/{per[s_]['n_neg']}" for s_ in per)
                + (". No set asked: the 8 highest and 3 lowest in the disease samples." if not sets else "."))
        return (head + "\n" + "\n".join(lines), {"lineage": lineage, "gene": gene, "state": state, "samples": per},
                ["within one sample, so batch, lab and between-sample composition cannot explain a difference",
                 "states within the lineage can: pass state= to hold the state fixed",
                 "inferred from target transcripts, not measured activity; small subsets are noisy"])

    def contamination_check(self, gene: str, lineage: str):
        """Can another cell type's RNA (doublets, co-captured RNA) EXPLAIN a gene's signal in a lineage? Foreign RNA
        explains the signal only if the gene is still much rarer once cells carrying another lineage's markers are set
        aside, and the foreign lineage itself expresses the gene. Markers alone do not make a signal artefactual."""
        c = self.cells
        x = c.gene(gene) > 0
        lm = c.lineage_mask(lineage)
        own = {str(v) for v in c.obs.lineage[lm].unique()}
        markers = {k: v for k, v in self._lineage_markers().items() if k not in own and v}
        smp = c.obs["sample"].to_numpy()
        lin_all = c.obs.lineage.to_numpy()
        has_db = "doublet_score" in c.obs
        hits = {lin: np.asarray((c.X[:, idx] > 0).sum(1)).ravel() >= 2 for lin, idx in markers.items()}
        foreign = np.zeros(len(x), dtype=bool)
        for h in hits.values():
            foreign |= h
        lines, data, present, explains, minors = [], {}, [], [], []
        case_samples = set(c.samples[c.samples.group == self.case]["sample"])
        for s_ in c.samples["sample"]:
            ls = lm & (smp == s_)
            pos, neg = ls & x, ls & ~x
            if pos.sum() < 10 or neg.sum() < 10:
                continue
            g_all = float(x[ls].mean())
            clean = ls & ~foreign
            g_clean = float(x[clean].mean()) if clean.sum() >= 10 else float("nan")
            rates = {lin: (float(h[pos].mean()), float(h[neg].mean())) for lin, h in hits.items()}
            top = sorted(rates.items(), key=lambda kv: -(kv[1][0] - kv[1][1]))[:3]
            db = (float(np.nanmean(c.obs.doublet_score.to_numpy()[pos])),
                  float(np.nanmean(c.obs.doublet_score.to_numpy()[neg]))) if has_db else None
            g = c.samples.set_index("sample").loc[s_, "group"]
            src = {}
            for lin, (a, b) in top:
                if a >= 0.10 and a >= 2 * max(b, 0.01):
                    ym = (lin_all == lin) & (smp == s_)
                    src[lin] = float(x[ym].mean()) if ym.sum() >= 10 else float("nan")
            drop = (g_all - g_clean) / g_all if g_all > 0 and not np.isnan(g_clean) else 0.0
            makes = any(not np.isnan(v) and v >= 0.5 * g_all for v in src.values())
            can = bool(src) and drop >= 0.3 and makes
            minor = bool(src) and 0.1 <= drop < 0.3 and makes
            data[s_] = {"group": g, "pct_all": g_all * 100, "pct_clean": g_clean * 100, "markers": rates,
                        "foreign_sources": src, "doublet": db, "explains": can, "minor": minor, "drop": drop}
            if src:
                note = (f"{s_}: {gene}+ {lineage} cells carry " + ", ".join(f"{lin} markers {rates[lin][0]:.0%} vs "
                        f"{rates[lin][1]:.0%} (and {lin} cells express {gene} in {v:.0%})" for lin, v in src.items()))
                note += f" ({gene} {drop:.0%} rarer without those cells)"
                (explains if can else minors if minor else present).append(note)
            lines.append(f"{g} {s_}: {gene} in {g_all:.0%} of all {lineage} cells and {g_clean:.0%} of those without "
                         f"another lineage's markers; markers in {gene}+/- cells: "
                         + ", ".join(f"{lin} {a:.0%}/{b:.0%}" for lin, (a, b) in top)
                         + (f"; doublet score {db[0]:.2f}/{db[1]:.2f}" if db else ""))
        if not lines:
            raise ToolError(f"too few {gene}+ or {gene}- {lineage} cells per sample (need 10 each)")
        case_explains = [e for e in explains if e.split(":")[0] in case_samples]
        case_present = [e for e in present if e.split(":")[0] in case_samples]
        case_minor = [e for e in minors if e.split(":")[0] in case_samples]
        n_case = sum(1 for s_ in data if s_ in case_samples)
        hit = {e.split(":")[0] for e in case_explains}
        if case_explains:
            verdict = (f"VERDICT: CONTAMINATION CAN EXPLAIN PART OF THE SIGNAL in {len(hit)} of {n_case} {self.case} "
                       f"samples: {'; '.join(case_explains[:3])}. Without those cells {gene} is much rarer in {lineage}, "
                       f"and the foreign cell type expresses {gene} itself. Treat {gene} in {lineage} as partly another "
                       f"cell type's RNA there.")
        elif case_minor:
            verdict = (f"VERDICT: A MINOR PART of the {gene} signal may be another cell type's RNA: {'; '.join(case_minor[:3])}. "
                       f"Most of it remains in {lineage} cells without foreign markers, so {gene} is mainly {lineage} "
                       f"expression; quantities are slightly inflated.")
        elif case_present:
            verdict = (f"VERDICT: foreign markers present but they CANNOT EXPLAIN the {gene} signal: {gene} stays about "
                       f"as common in {lineage} cells without another lineage's markers, or the foreign cell type does "
                       f"not express {gene}. ({'; '.join(case_present[:2])}.) The signal is {lineage} expression.")
        else:
            verdict = f"VERDICT: no sign that another cell type's RNA explains {gene} in {lineage} in {self.case}."
        case_lines = [ln for ln in lines if ln.startswith(self.case + " ")]
        return (f"Contamination check: {gene} in {lineage}.\n{verdict}\n" + "\n".join(case_lines)
                + f"\n(other samples: {len(lines) - len(case_lines)} checked)\nMarkers used: "
                + "; ".join(f"{lin}: {', '.join(str(c.gene_names[j]) for j in idx[:4])}" for lin, idx in markers.items()),
                {"samples": data, "flags": explains + minors + present, "case_flags": case_explains, "case_minor": case_minor,
                 "case_markers_only": case_present},
                [("ambient RNA spread evenly over all cells is not detected by this comparison; it detects co-captured "
                  "RNA and doublets"), "doublet scores come from the pipeline"])

    def _resolve_set(self, name: str, names: list[str]) -> str | None:
        name = name.translate(str.maketrans({"α": "a", "β": "b", "κ": "k", "‑": "-"}))  # TGF-β, NF-κB, TNF-α
        m = re.match(r"^(PROGENY|TF)[\s_:-]+", name.strip(), flags=re.IGNORECASE)
        source = m.group(1).upper() if m else None
        name = name.strip()[m.end():] if m else name.strip()
        name = name.replace("_", "-")
        name = re.sub(r"[\s_-]+targets$", "", name, flags=re.IGNORECASE)
        name = {"TGF-B": "TGFb", "NF-KB": "NFkB", "TNF-A": "TNFa"}.get(name.upper().replace(" ", ""), name)
        key = _norm(name)
        order = ((f"PROGENy {name} targets", name, f"TF {name} targets") if source == "PROGENY" else
                 (f"TF {name} targets", name, f"PROGENy {name} targets"))
        for cand in order:
            hit = [n for n in names if _norm(n) == _norm(cand)]
            if hit:
                return hit[0]
        hit = [n for n in names if key and key == _norm(n.replace("TF ", "").replace("PROGENy ", "")
                                                          .replace(" targets", ""))]
        return hit[0] if hit else None

    def pathway_footprint(self, lineage: str, sets=None):
        from mechanist import findings as fnd
        if self._scores is None:
            self._scores = fnd.target_scores(self._expr(), fnd.gene_sets(self.kb))
        e, ts = self._expr(), self._scores
        li = self._lineage_index(e, lineage)
        samples = self.cells.samples if self.has_cells else pd.DataFrame(
            [{"group": g, "sample": x} for g, ss in self.study.dataset.groups.items() for x in ss])
        groups = {g: [e.samples.index(x) for x in ss if x in e.samples] for g, ss in self.study.dataset.groups.items()}
        ci = groups.get(self.case, [])

        def vals(ti):
            return {e.samples[i]: (None if np.isnan(v := ts.scores[li, i, ti]) else float(v)) for i in range(len(e.samples))}

        def separates(ti):
            cv = ts.scores[li, ci, ti]
            if len(cv) < _inv.MIN_N or np.isnan(cv).any():
                return [], 0
            up = [g for g, ix in groups.items() if g != self.case and len(ix) >= _inv.MIN_N
                  and not np.isnan(rv := ts.scores[li, ix, ti]).all() and cv.min() > np.nanmax(rv)]
            dn = [g for g, ix in groups.items() if g != self.case and len(ix) >= _inv.MIN_N
                  and not np.isnan(rv := ts.scores[li, ix, ti]).all() and cv.max() < np.nanmin(rv)]
            return (up, 1) if up else (dn, -1) if dn else ([], 0)

        def drivers(ti, k=4):
            d = ts.drivers.get((li, ti))
            if d is None or li not in ts.z:
                return ""
            idx, w = d
            contrib = np.nanmean(ts.z[li][ci][:, idx], axis=0) * w
            top = np.argsort(-contrib)[:k]
            return ", ".join(str(e.genes[idx[j]]) for j in top if contrib[j] > 0)
        lines, data = [], {}
        if sets:
            asked = [sets] if isinstance(sets, str) else list(sets)
            asked = [p.strip() for x in asked for p in re.split(r"[/,;]| and ", str(x)) if p.strip()]
            progeny = sorted({n[8:-8] for n in ts.names if n.startswith("PROGENy ")})
            for name in asked[:8]:
                n = self._resolve_set(str(name), ts.names)
                if n is None:
                    lines.append(f"- {name}: no such regulon or pathway. Use a TF symbol (its CollecTRI regulon) or "
                                 f"a PROGENy pathway: {', '.join(progeny)}")
                    continue
                ti = ts.names.index(n)
                v = vals(ti)
                if all(x is None for x in v.values()):
                    lines.append(f"- {n}: fewer than the minimum targets expressed in {e.lineages[li]}")
                    continue
                sep, sign = separates(ti)
                data[n] = {"scores": v, "separates_from": sep, "direction": sign}
                lines.append(f"- {n} ({ts.n_targets[li, ti]} targets): {_fmt(v, samples, self.order, nd=2)}"
                             + (f" [{self.case} {'above' if sign > 0 else 'below'} every {', '.join(sep)} sample]"
                                if sep else " [no separation]")
                             + (f"; drivers in {self.case}: {drivers(ti)}" if sign > 0 else ""))
        sep_all = [(ti, *separates(ti)) for ti in range(len(ts.names)) if not np.isnan(ts.scores[li, :, ti]).all()]
        n_up = sum(1 for _, g, s_ in sep_all if s_ > 0)
        n_dn = sum(1 for _, g, s_ in sep_all if s_ < 0)
        if not sets:
            best = sorted([x for x in sep_all if x[2] > 0], key=lambda x: (-len(x[1]),
                          -float(np.nanmean(ts.scores[li, ci, x[0]]))))[:10]
            for ti, sep, _ in best:
                v = vals(ti)
                data[ts.names[ti]] = {"scores": v, "separates_from": sep, "direction": 1}
                lines.append(f"- {ts.names[ti]}: {_fmt(v, samples, self.order, nd=2)} [{self.case} above every "
                             f"{', '.join(sep)} sample]; drivers: {drivers(ti)}")
        shift = self._state_shift(e.lineages[li]) if self.has_cells else ""
        head = (f"Target-gene scores in {e.lineages[li]} (z-scored across samples; CollecTRI regulons, PROGENy "
                f"pathways; inferred from target transcripts, not activity). Context: {n_up} of {len(sep_all)} sets are "
                f"higher and {n_dn} lower in every {self.case} sample than in every sample of some other group, so a "
                f"single separating set is common; compare the sets of competing candidates.")
        return head + "\n" + ("\n".join(lines) or "none") + shift, {"lineage": e.lineages[li], "sets": data,
                                                               "n_up": n_up, "n_down": n_dn}, [
            "scores are relative to the other samples of this lineage; a shift in cell states also moves them",
            "overlapping regulons share targets: check the drivers"]

    # ---- table tools ----------------------------------------------------------------------------------------
    def _comm(self) -> pd.DataFrame:
        """Communication summary rows of the primary contrast (all rows when the primary group has none)."""
        t = self.study.tables.get("communication")
        if t is None:
            raise ToolError("no communication table for this study")
        df = t.df
        if "condition" in df and (df.condition == self.case).any():
            df = df[df.condition == self.case]
            if "reference" in df and (df.reference == self.ref).any():
                df = df[df.reference == self.ref]
        return df

    def _comm_groups(self, d: pd.DataFrame) -> tuple[str, str]:
        case = str(d.condition.iloc[0]) if "condition" in d and len(d) else self.case
        ref = str(d.reference.iloc[0]) if "reference" in d and len(d) else self.ref
        return case, ref

    def incoming_signals(self, lineage: str, top: int = 12, include_matrix: bool = False):
        df = self._comm()
        fam = cell_family(lineage)
        d = df[df.target.map(cell_family) == fam].copy()
        if not include_matrix:
            d = d[~d.ligand.astype(str).str.match(MATRIX_LIGAND)]
        if d.empty:
            raise ToolError(f"no signals to {lineage}; targets: {', '.join(sorted(df.target.unique()))}")
        d = d.sort_values("delta_mean", ascending=False).head(int(top))
        case, ref = self._comm_groups(d)
        rows = [f"{r.source}→{r.target} {r.ligand}->{r.receptor}: {case} {r.mean_magnitude:.2f} "
                f"(in {r.detection_fraction:.0%} of {case} samples) vs {ref} {r.ref_mean_magnitude:.2f}"
                for r in d.itertuples()]
        return (f"Signals received by {lineage}, largest {case}-vs-{ref} increase (LIANA magnitude, per-sample mean):\n"
                + "\n".join(rows), {"rows": d[["source", "target", "ligand", "receptor", "delta_mean"]].to_dict("records")},
                ["LIANA infers signals from ligand and receptor transcripts; no change reached significance",
                 "the ranking omits pairs missing from the LIANA resource; test known inducers directly",
                 f"communication tables compare {case} vs {ref}; other groups are not in this ranking"])

    def ligand_targets(self, ligand, receptors=None):
        if isinstance(ligand, (list, tuple)):
            parts = [self.ligand_targets(str(x), receptors) for x in ligand]
            return "\n\n".join(p[0] for p in parts), {str(x): p[1] for x, p in zip(ligand, parts)}, parts[0][2]
        df = self._comm()
        d = df[df.ligand.str.upper() == ligand.upper()].sort_values("delta_mean", ascending=False).head(15)
        case, ref = self._comm_groups(d)
        rows = [f"{r.source}→{r.target} via {r.receptor}: {case} {r.mean_magnitude:.2f} vs {ref} "
                f"{r.ref_mean_magnitude:.2f}" for r in d.itertuples()]
        liana = sorted({g for r in d.receptor for g in str(r).split("_")})
        curated: list[str] = []
        if self.kb is not None:
            try:
                curated = sorted({g for r in self.kb.pairs(ligand)[1]["receptors"] for g in str(r).split("_")})
            except KnowledgeError:
                curated = []
        asked = [receptors] if isinstance(receptors, str) else list(receptors or [])
        if d.empty and not asked and not curated:
            raise ToolError(f"{ligand} has no ligand-receptor pairs in the communication table; pass receptors=[...]")
        text = ""
        if self.has_cells:
            try:
                src, _, _ = self.gene_profile(ligand, top=4)
                text = "WHO EXPRESSES THE LIGAND — " + src.split("\nPipeline")[0] + "\n\n"
            except ToolError:
                text = f"{ligand} is not in the single-cell object.\n\n"
        if curated:
            text += f"Known receptors of {ligand} (curated consensus resource): {', '.join(curated)}.\n\n"
        text += (f"{ligand} signalling in this study's LIANA run (a narrower resource):\n"
                 + ("\n".join(rows) or "no pairs scored"))
        if not curated:
            text += ("\nThe LIANA list is NOT exhaustive: a receptor missing here may still be expressed. Check known "
                     "receptors directly (receptors=[...] or gene_profile).")
        missing = [r for r in asked if r.upper() not in {x.upper() for x in liana + curated}]
        if missing:
            text += f"\nNot paired with {ligand} in the LIANA resource: {', '.join(missing)}"
        data = {"rows": d[["source", "target", "receptor", "delta_mean"]].to_dict("records") if len(d) else []}
        if self.has_cells:
            order = asked + [r for r in curated if r not in asked] + [r for r in liana if r not in asked + curated]
            for rec in order[:6]:
                try:
                    s, _, _ = self.gene_profile(rec, top=4)
                    text += f"\n\nRECEPTOR {rec} — " + s.split("\nPipeline")[0]
                except ToolError:
                    text += f"\n\nRECEPTOR {rec} — not in the single-cell object"
        return text, data, ["LIANA pairs are transcript-based predictions"]

    def fibroblast_programs(self):
        t = self.study.tables.get("fib_programs")
        if t is None:
            raise ToolError("no fibroblast_programs table")
        df = t.df
        cols = ["CXCL13+_%", "CXCR2-ligand+_%", "of_those_also_CXCR2-ligand+_%", "expected_if_independent_%",
                "LTBR+_%", "IL1R1+_%", "OSMR+_%", "CXCL13+_%_in_LTBR+", "CXCL13+_%_in_LTBR-", "CXCL13+_%_in_IL1R1+",
                "CXCL13+_%_in_IL1R1-", "CXCL13+_%_in_OSMR+", "CXCL13+_%_in_OSMR-"]
        cols = [c for c in cols if c in df.columns]
        lines = [f"{r['group']} {r['sample']}: " + ", ".join(f"{c} {r[c]:.1f}" for c in cols if pd.notna(r[c]))
                 for _, r in df.iterrows()]
        sig = self.study.tables.get("signatures")
        if sig is not None:
            s = sig.df[sig.df.state == "all fibroblasts"]
            sc = [c for c in s.columns if c not in {"group", "sample", "state", "cells"}]
            lines.append("Signature scores (all fibroblasts): " + "; ".join(
                f"{r['sample']} " + ", ".join(f"{c} {r[c]:.1f}" for c in sc) for _, r in s.iterrows()))
        return ("Fibroblast programs (lab table):\n" + "\n".join(lines), {"rows": df.to_dict("records")},
                ["hand-made table from the earlier PG investigation (circular with its hypotheses)",
                 "CXCR2 ligands as defined by the lab table"])

    # ---- outside knowledge -----------------------------------------------------------------------------------
    def known_regulators(self, gene):
        if isinstance(gene, (list, tuple)):
            parts = [self.known_regulators(str(g)) for g in gene[:MAX_GENES]]
            return "\n\n".join(p[0] for p in parts), {str(g): p[1] for g, p in zip(gene, parts)}, parts[0][2]
        try:
            text, data = self.kb.regulators(gene)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        return text, data, ["curated database knowledge from other systems, not evidence from this study"]

    def receptor_paths(self, tf: str, cell: str | None = None, max_steps: int = 3):
        try:
            text, data = self.kb.receptor_paths(tf, max_steps, limit=30 if cell else 12)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        cav = ["curated signalling knowledge from other systems, not evidence from this study"]
        if not cell or not self.has_cells:
            return text, data, cav
        c, groups = self.cells, self._groups()
        cm = c.lineage_mask(cell)
        on, off, lines = [], [], []
        for route in data["routes"]:
            vals = self._safe_per_sample(cm, route["receptor"])
            ok = vals is not None and receptor_ok(vals, groups, self.case, self.ref, MIN_PCT)
            route["on_cell"] = ok
            (on if ok else off).append(route)
        for route in on[:10]:
            vals = self._safe_per_sample(cm, route["receptor"])
            lines.append(f"- {' → '.join(route['path'])} ({route['sign']}) — {route['receptor']} on {cell}: "
                         f"{self._group_means(vals, groups)}; ligands: {', '.join(route['ligands'][:8]) or '—'}")
        data["routes"] = on + off
        text = (f"Signalling routes from receptors to {tf} (OmniPath, curated; not this study), restricted to "
                f"receptors expressed on {cell} (every {self.case} sample ≥{MIN_PCT:.0f}%, {self.case} mean "
                f"above {self.ref}):\n" + ("\n".join(lines) or "none")
                + f"\nNot expressed on {cell} (ruled out): "
                + (", ".join(dict.fromkeys(r["receptor"] for r in off)) or "none"))
        return text, data, cav

    # ---- the upstream screen ---------------------------------------------------------------------------------
    def _groups(self) -> dict[str, list[str]]:
        c = self.cells
        return {g: c.samples[c.samples.group == g]["sample"].tolist() for g in self.order
                if (c.samples.group == g).any()}

    def _safe_per_sample(self, mask, gene):
        try:
            return self._per_sample(mask, self.cells.gene(gene))
        except ToolError:
            return None

    def _group_means(self, vals, groups) -> str:
        parts = []
        for g, ss in groups.items():
            xs = [vals[s] for s in ss if vals.get(s) is not None]
            if xs:
                parts.append(f"{g} " + (", ".join(f"{x:.0f}" for x in xs) + "%" if g == self.case
                                        else f"mean {sum(xs) / len(xs):.0f}%"))
        return " | ".join(parts)

    def _pct_table(self, x: np.ndarray) -> dict[str, dict[str, float | None]]:
        """% of cells expressing, per lineage and sample, for one gene vector (one pass over the cells)."""
        c = self.cells
        if self._idx is None:
            key = c.obs.lineage.astype(str) + "\t" + c.obs["sample"].astype(str)
            codes, uniq = pd.factorize(key)
            self._idx = (codes, [u.split("\t") for u in uniq], np.bincount(codes))
        codes, keys, n = self._idx
        pos = np.bincount(codes, weights=(x > 0).astype(float), minlength=len(keys))
        out: dict[str, dict[str, float | None]] = {}
        for (lin, smp), k, p in zip(keys, n, pos):
            out.setdefault(lin, {})[smp] = float(p / k * 100) if k >= MIN_CELLS else None
        return out

    def _detected(self, vals, groups) -> bool:
        """Detected (≥1%) in every disease sample: too low to count as expressed, too high to call absent."""
        cv = [vals[s] for s in groups[self.case] if vals.get(s) is not None]
        return len(cv) >= _inv.MIN_N and min(cv) >= 1.0

    def _share(self, lineage: str) -> dict[str, float]:
        c = self.cells
        m = c.obs.lineage.to_numpy() == lineage
        return {s: float(m[c.obs["sample"].to_numpy() == s].mean() * 100) for s in c.samples["sample"]}

    def raised_signals(self, disease: str) -> str:
        """Every signalling ligand the disease raises beyond EVERY comparator in some cell type (findings labelled
        role: ligand, pattern disease-specific), with each cell type that raises it; matrix, adhesion and contact
        ligands left out. An inducer thread sees this list whatever tools it calls, so a signal found in another
        thread (on p033, neutrophil LIGHT) is never outside its view (2026-10-31)."""
        by = self.raised_ligands(disease)
        if not by:
            return ""
        rows = sorted(by.items(), key=lambda kv: kv[0])
        return ("SIGNALS THIS DISEASE RAISES beyond every comparator (signalling ligands from the findings, with the "
                "cell types that raise them). For a question about what causes something, weigh each that could reach "
                "the cells in question, including from cells present early in the disease, before choosing what to "
                "test: " + "; ".join(f"{lig} ({', '.join(cells)})" for lig, cells in rows) + ".")

    def raised_ligands(self, disease: str) -> dict[str, list[str]]:
        """raised_signals as data: ligand -> the cell types that raise it beyond every comparator."""
        by: dict[str, list[str]] = {}
        for f in self.findings:
            labels = list(getattr(f, "labels", None) or [])
            if f.direction != "up" or f.case != disease or not any(lb.startswith("role: ligand") for lb in labels):
                continue
            if not any(lb.startswith("pattern:") and ("specific" in lb or "also beyond" in lb) for lb in labels):
                continue
            if MATRIX_LIGAND.match(f.feature) or CONTACT_LIGAND.match(f.feature):
                continue
            cells = by.setdefault(f.feature, [])
            if f.cell_type not in cells:
                cells.append(f.cell_type)
        return by

    def upstream_screen(self, gene: str, cell: str, top: int = 8):
        """gene -> activating TFs expressed on the cell -> receptors with an activating route to them that are on the
        cell -> ligands that differ in the disease, with the sending lineage. Deterministic; the agent judges."""
        c, groups = self.cells, self._groups()
        case, ref = self.case, self.ref
        cm = c.lineage_mask(cell)
        own = self._safe_per_sample(cm, gene)
        if own is None:
            raise ToolError(f"{gene} is not in the single-cell object")
        cv = [own[x] for x in groups.get(case, []) if own.get(x) is not None]
        if len(cv) < _inv.MIN_N or min(cv) < MIN_PCT or not ligand_differs(own, groups, case):
            # premise check: do not explain an induction the data does not show
            return ((f"PREMISE FAILS: {gene} is not elevated in {cell} in this data, so there is no induction to "
                     f"explain. % of {cell} cells expressing {gene}: {_fmt(own, c.samples, self.order, '%')}. Every "
                     f"{case} sample must be ≥{MIN_PCT:.0f}% and above every sample of another group. Answer the "
                     f"question with this, then ask which cell DOES make {gene} (gene_profile without a lineage)."),
                    {"gene": gene, "cell": cell, "premise": False, "pct": own}, [])
        try:
            _, reg = self.kb.regulators(gene)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        tfs = reg["activating_tfs"]
        if not tfs:
            raise ToolError(f"no curated activating TFs for {gene}; reason from the gene's biology instead")
        tf_vals = {t: self._safe_per_sample(cm, t) for t in tfs}
        tf_on = [t for t in tfs if tf_vals[t] is not None and receptor_ok(tf_vals[t], groups, case, None, MIN_PCT)]
        tf_low = [t for t in tfs if t not in tf_on and tf_vals[t] is not None and self._detected(tf_vals[t], groups)]
        tf_off = [t for t in tfs if t not in tf_on and t not in tf_low]
        receptors: dict[str, dict] = {}
        for tf in tf_on:
            try:
                _, rd = self.kb.receptor_paths(tf, 3, limit=40)
            except KnowledgeError:
                continue
            for route in rd["routes"]:
                if route["sign"] != "activating":
                    continue
                r = receptors.setdefault(route["receptor"], {"path": route["path"], "ligands": set(), "tfs": set()})
                r["ligands"] |= {p.upper() for lig in route["ligands"] for p in str(lig).split("_")}
                r["tfs"].add(tf)
        rec_on, rec_low, rec_off, rec_vals = [], [], [], {}
        for rec in receptors:
            v = self._safe_per_sample(cm, rec)
            if v is not None and receptor_ok(v, groups, case, ref, MIN_PCT):
                rec_on.append(rec)
                rec_vals[rec] = v
            elif v is not None and self._detected(v, groups):
                rec_low.append(rec)
                rec_vals[rec] = v
            else:
                rec_off.append(rec)
        lig_recs: dict[str, list[str]] = {}
        for rec in rec_on + rec_low:  # low receptors carry candidates too (low-RNA cells), ranked below
            for lig in receptors[rec]["ligands"]:
                lig_recs.setdefault(lig, []).append(rec)
        cands, flat, missing_genes = [], [], []
        for lig, recs in sorted(lig_recs.items()):
            try:
                x = c.gene(lig)
            except ToolError:
                missing_genes.append(lig)
                continue
            best, also = None, []
            for lin, vals in self._pct_table(x).items():
                cv = [vals[s] for s in groups[case] if vals.get(s) is not None]
                if len(cv) < _inv.MIN_N or sum(cv) / len(cv) < MIN_PCT or not ligand_differs(vals, groups, case):
                    continue
                sep = [g for g, ss in groups.items() if g != case
                       and len(rv := [vals[s] for s in ss if vals.get(s) is not None]) >= _inv.MIN_N and min(cv) > max(rv)]
                others = [vals[s] for g, ss in groups.items() if g != case for s in ss if vals.get(s) is not None]
                score = (len(sep), sum(cv) / len(cv) - (sum(others) / len(others) if others else 0))
                if sep:
                    also.append(lin)  # every lineage that separates: one ligand can come from several senders
                if best is None or score > best[0]:
                    best = (score, lin, vals, sep)
            if best is None:
                flat.append(lig)
                continue
            score, lin, vals, sep = best
            kind = ("matrix" if MATRIX_LIGAND.match(lig) or CONTACT_LIGAND.match(lig) else
                    "autocrine" if cell_family(lin) == cell_family(cell) else "paracrine")
            cands.append({"ligand": lig, "sender": lin, "also_from": [x_ for x_ in also if x_ != lin],
                          "kind": kind, "pct": vals, "separates_from": sep,
                          "receptors": [r for r in recs if r in rec_on] + [f"{r} (low)" for r in recs if r in rec_low],
                          "receptor_on_cell": any(r in rec_on for r in recs), "score": score[1],
                          "sender_share": self._share(lin)})
        cands.sort(key=lambda d: (not d["receptor_on_cell"], -len(d["separates_from"]), -d["score"]))
        para = [d for d in cands if d["kind"] == "paracrine"]
        auto = [d for d in cands if d["kind"] == "autocrine"]
        matrix = [d for d in cands if d["kind"] == "matrix"]
        shown = para[:8] + auto[:3]
        carrying = list(dict.fromkeys(r.split(" ")[0] for d in shown for r in d["receptors"]))
        n_groups = len(groups) - 1

        def compact(vals):  # each case sample, then each other group's highest sample: short enough to list many
            cs = ", ".join(f"{s_} {vals[s_]:.1f}%" for s_ in groups[case] if vals.get(s_) is not None)
            oth = "; ".join(f"{g} max {max(v):.1f}%" for g, ss in groups.items()
                            if g != case and (v := [vals[s_] for s_ in ss if vals.get(s_) is not None]))
            return f"{case} {cs} | {oth}"

        def cand_line(d):
            both = "" if len(d["separates_from"]) == n_groups else f" (overlaps {', '.join(g for g in groups if g not in d['separates_from'] and g != case)})"
            also = f" (also separates from {', '.join(d['also_from'])})" if d["also_from"] else ""
            return (f"- {d['ligand']} from {d['sender']}{also} → {'/'.join(d['receptors'])}: {compact(d['pct'])} "
                    f"[every {case} sample > every {', '.join(d['separates_from'])} sample]{both}; {d['sender']} "
                    f"{self._group_means(d['sender_share'], groups)} of all cells")
        contamination: list[str] = []
        try:
            contamination = self.contamination_check(gene, cell)[1].get("case_flags", [])
        except ToolError:
            pass
        hit = sorted({f.split(":")[0] for f in contamination})
        n_case = int((c.samples.group == case).sum())
        lines = [(f"PREMISE QUESTIONABLE: another cell type's RNA can explain part of {gene} in {cell} in {len(hit)} "
                  f"of {n_case} {case} samples ({'; '.join(contamination[:3])}). "
                  + ("Part of what this screen explains may not be " + cell + " expression at all: resolve that first "
                     "(contamination_check, state markers)." if len(hit) == n_case else
                     "Check whether the signal holds in the clean sample(s) before building on it."))] \
            if contamination else []
        # the candidates come first: a thread sees only the first few thousand characters of a result, and on p033
        # the receptor lists pushed LIGHT (fifth of 34 senders) past that cut (2026-10-31)
        lines += [(f"UPSTREAM SCREEN: why do {cell} cells make {gene}? Curated routes (CollecTRI TFs, OmniPath "
                  f"signalling, LIANA-consensus ligands) filtered by this study's data. A screen of what is possible, "
                  f"not evidence that any signal acts."),
                 (f"Candidate senders, ranked (receptor on {cell} first, then how many groups the ligand separates "
                  f"{case} from; other senders that also separate in brackets): "
                  + (", ".join(f"{d['ligand']}@{d['sender']}" + (f" (+{'/'.join(d['also_from'])})" if d["also_from"] else "")
                               for d in para[:30])
                                       + (f" (+{len(para) - 30})" if len(para) > 30 else "") or "none")
                  + f". Made by {cell} itself: " + (", ".join(d["ligand"] for d in auto[:12]) or "none") + "."),
                 f"A. Signals from OTHER cell types ({len(para)}), the top {min(len(para), 8)} in detail:"]
        lines += [cand_line(d) for d in para[:8]] or ["- none"]
        lines.append(f"B. Made by {cell} itself ({len(auto)}; autocrine — may be part of the same program rather than "
                     f"upstream of it):")
        lines += [cand_line(d) for d in auto[:3]] or ["- none"]
        lines += [(f"Routes. TFs that activate {gene}: expressed in {cell} in every {case} sample (≥{MIN_PCT:.0f}%): "
                   f"{', '.join(tf_on) or 'none'}; low (detected but <{MIN_PCT:.0f}% in some {case} sample — may be "
                   f"detection, not absence): {', '.join(tf_low) or 'none'}; not detected: {', '.join(tf_off) or 'none'}."),
                  (f"Receptors with an activating route to those TFs: {len(receptors)}. On {cell} (every {case} sample "
                   f"≥{MIN_PCT:.0f}%, {case} mean above {ref}): {len(rec_on)}. Those carrying the candidates above: "
                   + ("; ".join(f"{r}{' (low)' if r in rec_low else ''} [{self._group_means(rec_vals[r], groups)}] "
                                f"via {' → '.join(receptors[r]['path'])}" for r in carrying) or "none")
                   + f". Other receptors on {cell}: {', '.join(r for r in rec_on if r not in carrying) or 'none'}."
                   + f" Low on {cell} (may be detection, not absence): {', '.join(rec_low[:25]) or 'none'}"
                   + (f" (+{len(rec_low) - 25})" if len(rec_low) > 25 else "")
                   + f". Not detected on {cell}: {len(rec_off)} receptors.")]
        lines.append(f"C. Matrix, adhesion and antigen-presentation ligands that also differ ({len(matrix)}; usually a "
                     f"readout of remodelling or contact, rarely the inducer of a program): {', '.join(d['ligand'] + '@' + d['sender'] for d in matrix[:10])}"
                     + (" …" if len(matrix) > 10 else ""))
        sig_flat = [x for x in flat if not MATRIX_LIGAND.match(x)]
        lines.append(f"No disease difference in any lineage ({len(flat)}), signalling ligands among them: "
                     f"{', '.join(sig_flat[:40])}" + (f" (+{len(sig_flat) - 40})" if len(sig_flat) > 40 else "") + ".")
        lines.append(f"Next: judge these as a scientist; the order reflects expression differences only, not "
                     f"biology. Which are plausible inducers of {gene} in {cell}, and why (known to induce it? the "
                     f"literature can check; is the sender abundant in the lesion? does it separate {case} from BOTH "
                     f"groups? does it explain other observations)? Which are unlikely? Could {gene} have a "
                     f"non-ligand cause? Test the 2-4 that best discriminate between explanations beyond this screen (coexpression in {cell} of the receptor "
                     f"and {gene}; gene_by_state of the ligand in the sender; covary ligand@sender with "
                     f"{gene}@{cell}) and record a verdict for each.")
        data = {"gene": gene, "cell": cell, "premise": True, "contamination": contamination, "tfs": tfs, "tfs_expressed": tf_on, "tfs_low": tf_low,
                "routes": [{"receptor": r, "path": receptors[r]["path"], "ligands": sorted(receptors[r]["ligands"]),
                            "tfs": sorted(receptors[r]["tfs"]), "on_cell": r in rec_on} for r in receptors],
                "receptors_on_cell": rec_on, "receptors_low": rec_low, "receptors_off_cell": rec_off,
                "candidates": [{k: v for k, v in d.items() if k != "sender_share"} for d in cands],
                "ligands_without_difference": flat}
        return "\n".join(lines), data, ["curated routes are from other systems; expression is transcript level",
                                          "a ligand that separates the groups is a candidate, not a cause",
                                          "low-RNA cells (e.g. neutrophils) detect fewer receptors and TFs"]

    def _changes(self, lineage: str) -> dict:
        """Every gene of one lineage, % of cells expressing per sample, against each other group: which genes are above
        (or below) every sample of every other group, and which of only some groups. No gene list: the data decide."""
        c = self.cells
        lin_mask = c.lineage_mask(str(lineage))
        rows = np.where(lin_mask)[0]
        from scipy import sparse
        Xl = sparse.csr_matrix(c.X[rows]) if not isinstance(c.X, np.ndarray) else c.X[rows]
        smp = c.obs["sample"].to_numpy()[rows]
        pct: dict[str, np.ndarray] = {}
        for s_ in c.samples["sample"]:
            m = smp == s_
            if int(m.sum()) >= MIN_CELLS:
                pct[s_] = np.asarray((Xl[m] > 0).sum(0)).ravel() / int(m.sum()) * 100
        everyone = {g: c.samples[c.samples.group == g]["sample"].tolist() for g in self.order}
        groups = {g: [x for x in everyone[g] if x in pct] for g in self.order}
        case = groups.get(self.case, [])
        if len(case) < min(3, len(everyone[self.case])):  # below three disease samples there is nothing to separate
            raise ToolError(f"only {len(case)} of {len(everyone[self.case])} {self.case} samples have {MIN_CELLS}+ "
                            f"{lineage} cells: too few to compare")
        # a comparison group counts only with enough samples that have this lineage (two, or all it has)
        others = [g for g in self.order if g != self.case and groups.get(g)
                  and len(groups[g]) >= min(2, len(everyone[g]))]
        if not others:
            raise ToolError(f"no other group has {MIN_CELLS}+ {lineage} cells in enough samples to compare")
        col = {x: i for i, x in enumerate(pct)}
        P = np.vstack([pct[x] for x in pct])
        ci = [col[x] for x in case]
        cmin, cmax = P[ci].min(0), P[ci].max(0)
        gap_up = {g: cmin - P[[col[x] for x in groups[g]]].max(0) for g in others}
        gap_dn = {g: P[[col[x] for x in groups[g]]].min(0) - cmax for g in others}
        keep = P.max(0) >= 5
        # fold, scale-free: a gene in few cells (a cytokine, a growth factor) can separate as cleanly as an abundant
        # one with a far smaller gap in points; +1 keeps genes absent from a group finite
        omax = np.max([P[[col[x] for x in groups[g]]].max(0) for g in others], axis=0)
        omin = np.min([P[[col[x] for x in groups[g]]].min(0) for g in others], axis=0)
        fold_up, fold_dn = (cmin + 1) / (omax + 1), (omin + 1) / (cmax + 1)
        rows_out = {"up_all": [], "down_all": [], "up_some": [], "down_some": []}
        names = c.gene_names
        for i in np.where(keep)[0]:
            ups = [o for o in others if gap_up[o][i] > 0]
            dns = [o for o in others if gap_dn[o][i] > 0]
            if ups:
                rows_out["up_all" if len(ups) == len(others) else "up_some"].append(
                    (float(min(gap_up[o][i] for o in ups)), str(names[i]), ups))
            elif dns:
                rows_out["down_all" if len(dns) == len(others) else "down_some"].append(
                    (float(min(gap_dn[o][i] for o in dns)), str(names[i]), dns))
        for v in rows_out.values():
            v.sort(reverse=True)
        donor = None
        rank_others = [g for g in others if len(groups[g]) >= RANK_MIN]
        if len(case) >= RANK_MIN and rank_others:
            cols = np.where(keep)[0]
            dd = donor_differences(P[ci][:, cols], {g: P[[col[x] for x in groups[g]]][:, cols] for g in rank_others})

            def drows(mask, up):
                out = []
                for j in np.where(mask)[0]:
                    aucs = {g: float(dd["stats"][g]["auc"][j]) for g in rank_others}
                    out.append((min(aucs.values()) if up else min(1 - a for a in aucs.values()), str(names[cols[j]]),
                                {"auc": aucs, "case": float(dd["median"][j]),
                                 "median": {g: float(dd["stats"][g]["median"][j]) for g in rank_others}}))
                return sorted(out, reverse=True)
            donor = {"others": rank_others, "n": {self.case: len(case), **{g: len(groups[g]) for g in rank_others}},
                     "up": drows(dd["up"], True), "down": drows(dd["down"], False),
                     # each subset gene with the patients who carry it (beyond every comparator sample)
                     "subset": sorted(((int(dd["beyond"][j]), str(names[cols[j]]),
                                        [x for x, v in zip(case, P[ci][:, cols[j]]) if v > dd["ceiling"][j]])
                                       for j in np.where(dd["subset"])[0]), key=lambda t: (-t[0], t[1]))}
        depth = {}
        if c.libsize is not None:
            lib = c.libsize[rows]
            depth = {g: float(np.median(lib[np.isin(smp, groups[g])])) for g in [self.case] + others}
        idx = {str(g): i for i, g in enumerate(names)}
        fold = {k: {g: float((fold_up if k == "up_all" else fold_dn)[idx[g]]) for _, g, _ in v}
                for k, v in rows_out.items() if k in ("up_all", "down_all")}
        return {"left_out": {g: [x for x in everyone[g] if x not in pct] for g in self.order},
                "pct": pct, "groups": groups, "case": case, "others": others, "rows": rows_out, "depth": depth,
                "index": idx, "fold": fold, "donor": donor}

    def _depth_note(self, ch: dict) -> str:
        """Fewer reads per cell lower detection of every gene: name it when the disease cells are much shallower."""
        d = ch.get("depth") or {}
        if not d or self.case not in d:
            return ""
        lo = min(v for g, v in d.items() if g != self.case) if len(d) > 1 else None
        ratio = d[self.case] / lo if lo else 1.0
        txt = ", ".join(f"{g} {v:,.0f}" for g, v in d.items())
        return (f" (median reads per cell: {txt}" + ("; the disease cells are shallower, so many losses may be depth"
                                                     if ratio < 0.6 else "") + ")")

    def _made_elsewhere(self, gene: str, lineage: str, case: list[str], floor: float = 50) -> str:
        """Another lineage that makes this gene far more (in at least `floor`% of its cells and twice as often as
        here): its RNA here may be ambient or doublets. The subset-of-patients tier uses floor 10: many T-cell and
        macrophage genes (CXCR3, granzymes, CHIT1) are made by well under half of their own cells, and on p043 they
        still showed up "in" fibroblasts and endothelium of the patients richest in those cells."""
        c = self.cells
        x = c.gene(gene) > 0
        cm = c.obs["sample"].isin(case).to_numpy()
        lv = {}
        for ln in c.obs.lineage.unique():
            m = cm & c.lineage_mask(ln)
            if m.sum() >= MIN_CELLS:
                lv[ln] = float(x[m].mean() * 100)
        own = lv.get(str(lineage), 0.0)
        best = max(((v, ln) for ln, v in lv.items() if ln != str(lineage)), default=(0.0, ""))
        return (f" [made mostly by {best[1]} ({best[0]:.0f}% vs {own:.0f}% here): check ambient RNA]"
                if best[0] >= floor and best[0] >= 2 * own else "")

    def lineage_changes(self, lineage, n: int = 20):
        """Genome-wide: the genes of one lineage that separate the disease samples from each other group."""
        if isinstance(lineage, (list, tuple)):
            lineage = lineage[0]
        ch = self._changes(str(lineage))
        pct, groups, case, others, idx = ch["pct"], ch["groups"], ch["case"], ch["others"], ch["index"]

        def rng(g, smps):
            v = [pct[x][idx[g]] for x in smps]
            return f"{min(v):.0f}-{max(v):.0f}%" if len(v) > 1 else f"{v[0]:.0f}%"
        heads = {"up_all": f"UP in every {self.case} sample, above every sample of every other group",
                 "down_all": f"DOWN in every {self.case} sample, below every sample of every other group",
                 "up_some": "UP beyond some groups only (involved, but shared with the others)",
                 "down_some": "DOWN below some groups only"}
        out = [(f"{lineage}: every gene reaching 5% of cells in some sample, % expressing per sample, ranked by the "
                f"gap between the {self.case} samples and each other group (compared with {', '.join(others)})"
                f"{self._depth_note(ch)}.")]
        for k in ("up_all", "down_all", "up_some", "down_some"):
            v = ch["rows"][k]
            out.append(f"\n{heads[k]} ({len(v)}):")
            for gap, g, grps in v[:n]:
                out.append(f"- {g}: {self.case} {rng(g, case)}; " + "; ".join(f"{o} {rng(g, groups[o])}" for o in others)
                           + f" [{'above' if k.startswith('up') else 'below'} every {', '.join(grps)} sample by "
                             f"{gap:.0f} points]" + (self._made_elsewhere(g, str(lineage), case) if k == "up_all"
                                                     else ""))
            if len(v) > n:
                out.append(f"- … {len(v) - n} more: {', '.join(g for _, g, _ in v[n:n + 60])}")
            if k in ch["fold"] and len(v) > n:
                shown = {g for _, g, _ in v[:n]}
                byf = sorted(((f, g) for g, f in ch["fold"][k].items() if g not in shown), reverse=True)[:n]
                if byf:
                    out.append("  ranked by fold instead (few-cell genes the point gap hides): "
                               + ", ".join(f"{g} (x{f:.1f})" for f, g in byf))
        dn = ch.get("donor")
        if dn:
            out.append(f"\nDIFFERENT AS A WHOLE ({self.case} {dn['n'][self.case]} samples against "
                       + ", ".join(f"{g} {dn['n'][g]}" for g in dn["others"])
                       + f"; Mann-Whitney across samples, FDR < {DONOR_FDR} and AUC >= {DONOR_AUC} against every "
                         f"comparator, medians >= {DONOR_GAP:.0f} points apart):")
            for key, word in (("up", "UP"), ("down", "DOWN")):
                v = dn[key]
                out.append(f"{word} ({len(v)}): " + (", ".join(
                    f"{g} (AUC {s_:.2f}; median {d['case']:.0f}% vs " + ", ".join(f"{o} {m:.0f}%" for o, m in d["median"].items())
                    + ")" for s_, g, d in v[:n]) or "none") + (f"; … {len(v) - n} more" if len(v) > n else ""))
            out.append(f"IN A SUBSET OF {self.case} SAMPLES, beyond every comparator sample: "
                       + (", ".join(f"{g} ({k}/{dn['n'][self.case]}){self._made_elsewhere(g, str(lineage), cs, floor=10)}"
                                    for k, g, cs in dn["subset"][:n]) or "none"))
        data = {k: [{"gene": g, "beyond": grps, "gap": round(gap, 1)} for gap, g, grps in v] for k, v in ch["rows"].items()}
        if dn:
            data["donor"] = {"up": [{"gene": g, "auc": round(s_, 3), **d} for s_, g, d in dn["up"]],
                             "down": [{"gene": g, "auc": round(s_, 3), **d} for s_, g, d in dn["down"]],
                             "subset": [{"gene": g, "patients": k, "carriers": cs} for k, g, cs in dn["subset"]]}
        gone = {g: v for g, v in (ch.get("left_out") or {}).items() if v}
        if gone:  # run on the samples that have the cells, and say which were left out
            out.insert(0, f"Compared on the samples with {MIN_CELLS}+ {lineage} cells: "
                          + "; ".join(f"{g} {len(groups.get(g, []))} (left out: {', '.join(v)})" for g, v in gone.items())
                          + ".")
        return "\n".join(out), data, ["transcripts: a gene's mRNA, not its protein, secretion or activity",
                                       f"samples with < {MIN_CELLS} {lineage} cells are left out"]

    def striking(self, per_lineage: int = 3, limit: int = 24, by_fold: int = 0) -> list[dict]:
        """The clearest differences of the disease, computed (no list): per lineage, the genes above (or below) every
        sample of every other group with the largest gaps, sample-wide and likely-ambient genes left out. The coverage
        check (docs/ARMS.md) makes sure the investigation examines each of them. With by_fold, each lineage also gives
        its top genes by fold (scale-free), kept beside the gap list and not cut by it: a gene switched on only in the
        disease can separate as cleanly with a small gap (p033 fibroblast CXCL13 ranked 16th by gap)."""
        c = self.cells
        groups = {g: c.samples[c.samples.group == g]["sample"].tolist() for g in self.order}
        case = groups[self.case]
        changes = {}
        for ln in sorted(c.obs.lineage.unique()):
            try:
                changes[ln] = self._changes(ln)
            except ToolError:
                continue
        wide, _rose, _k = sample_wide({ln: [g for _gap, g, _ in ch["rows"]["up_all"]] for ln, ch in changes.items()})
        out = []
        for ln, ch in changes.items():
            for k, word in (("up_all", "up"), ("down_all", "down")):
                kept = 0
                rows = ch["rows"][k]
                if not rows and ch.get("donor"):  # many patients: the groups differ as a whole, scored by AUC (x100)
                    rows = [(100 * s_, g, d) for s_, g, d in ch["donor"]["up" if k == "up_all" else "down"]]
                for gap, g, _ in rows:
                    if kept >= per_lineage:
                        break
                    if g in wide or (k == "up_all" and self._made_elsewhere(g, ln, ch["case"])):
                        continue
                    out.append({"lineage": str(ln), "gene": str(g), "direction": word, "gap": float(gap), "by": "gap"})
                    kept += 1
        out.sort(key=lambda x: -x["gap"])
        out = out[:limit]
        if by_fold:
            have = {(x["lineage"], x["gene"]) for x in out}
            extra = []
            for ln, ch in changes.items():
                for k, word in (("up_all", "up"), ("down_all", "down")):
                    gaps = {g: gap for gap, g, _ in ch["rows"][k]}
                    kept = 0
                    for f, g in sorted(((f, g) for g, f in ch["fold"].get(k, {}).items()), reverse=True):
                        if kept >= by_fold:
                            break
                        if (str(ln), g) in have or g in wide or (k == "up_all" and self._made_elsewhere(g, ln, ch["case"])):
                            continue
                        extra.append({"lineage": str(ln), "gene": str(g), "direction": word,
                                      "gap": float(gaps.get(g, 0.0)), "fold": float(f), "by": "fold"})
                        kept += 1
            out += sorted(extra, key=lambda x: -x["fold"])
        return out

    def _donor_account(self, groups: dict, others: list[str], changes: dict, n: int) -> list[str]:
        """The difference account for studies with many patients (RANK_MIN+ samples in the disease and a comparator):
        lineage and state shares and genes that differ between the groups as a whole, and genes beyond every
        comparator sample in a subset of the patients. Samples count once each; no donor pairing is assumed."""
        c = self.cells
        case = groups[self.case]
        rank = [g for g in others if len(groups[g]) >= RANK_MIN]
        if len(case) < RANK_MIN or not rank:
            return []
        feats: list[tuple[str, dict]] = []
        tot = c.obs.groupby("sample").size()
        for ln in sorted(c.obs.lineage.unique()):
            share = (c.obs[c.obs.lineage == ln].groupby("sample").size() / tot * 100).reindex(tot.index).fillna(0)
            feats.append((f"{ln} share of all cells", share.to_dict()))
            sub = c.obs[c.obs.lineage == ln]
            n_ln = sub.groupby("sample").size()
            for st, part in sub.groupby("state"):
                sh = (part.groupby("sample").size() / n_ln * 100).reindex(n_ln.index).fillna(0)
                feats.append((f"{st} ({ln}) share of {ln}", sh[n_ln >= MIN_CELLS].to_dict()))
        stats = []  # per feature: per comparator (auc, p, median), case median, and whether all groups had samples
        for name, vals in feats:
            cv = np.array([vals[x] for x in case if x in vals])
            per = {}
            for g in rank:
                rv = np.array([vals[x] for x in groups[g] if x in vals])
                if len(cv) < RANK_MIN or len(rv) < RANK_MIN:
                    per = None
                    break
                auc, pv = group_contrast(cv[:, None], rv[:, None])
                per[g] = (float(auc[0]), float(pv[0]), float(np.median(rv)))
            stats.append((name, per, float(np.median(cv)) if len(cv) else 0.0))
        tested = [i for i, (_, per, _) in enumerate(stats) if per]
        qs = {g: dict(zip(tested, _bh([stats[i][1][g][1] for i in tested]))) for g in rank}
        comp = []
        for i in tested:
            name, per, med = stats[i]
            ok_up = all(per[g][0] >= DONOR_AUC and qs[g][i] < DONOR_FDR and med - per[g][2] >= DONOR_SHARE_GAP for g in rank)
            ok_dn = all(per[g][0] <= 1 - DONOR_AUC and qs[g][i] < DONOR_FDR and per[g][2] - med >= DONOR_SHARE_GAP for g in rank)
            if ok_up or ok_dn:
                auc = min(per[g][0] if ok_up else 1 - per[g][0] for g in rank)
                comp.append((auc, f"- {name} {'up' if ok_up else 'down'} (AUC {auc:.2f}): median {med:.1f}% vs "
                                   + ", ".join(f"{g} {per[g][2]:.1f}%" for g in rank)))
        comp.sort(reverse=True)

        def gene(row):
            score, g, d = row
            return (f"{g} (AUC {score:.2f}; median {d['case']:.0f}% vs "
                    + ", ".join(f"{o} {m:.0f}%" for o, m in d["median"].items()) + ")")
        donors = {ln: ch["donor"] for ln, ch in changes.items() if ch.get("donor")}
        # a gene another cell type makes far more (in the patients who carry the change) is likely carried over
        # (ambient RNA, doublets): on p043, T-cell genes showed up "in" fibroblasts, endothelium and epithelium of
        # the T-cell-rich patients. Left out of the lists and counted, never silently dropped.
        carried: dict[str, list[str]] = {}
        clean = {}
        for ln, d in donors.items():
            up = [r for r in d["up"] if not self._made_elsewhere(r[1], ln, case)]
            sub = [t for t in d["subset"] if not self._made_elsewhere(t[1], ln, t[2], floor=10)]
            gone = [r[1] for r in d["up"] if r not in up] + [t[1] for t in d["subset"] if t not in sub]
            if gone:
                carried[ln] = gone
            clean[ln] = {**d, "up": up, "subset": sub}
        donors = clean
        wide, _rose, k_wide = sample_wide({ln: [g for _s, g, _d in d["up"]] for ln, d in donors.items()})
        out = [(f"\nDONOR-AWARE DIFFERENCES ({self.case} {len(case)} samples against "
                f"{', '.join(f'{g} {len(groups[g])}' for g in rank)}). With this many patients every-sample separation "
                f"rarely holds, so: groups that differ as a whole (Mann-Whitney across samples, false-discovery rate "
                f"below {DONOR_FDR} against every comparator, AUC at least {DONOR_AUC} - the chance a {self.case} sample "
                f"sits above a comparator sample - and medians at least {DONOR_GAP:.0f} points of % expressing apart for "
                f"genes, {DONOR_SHARE_GAP:.0f} point for cell shares). Each sample counts once; no donor pairing is "
                f"recorded, so samples are treated as independent."),
               "Composition and states:"] + ([x for _a, x in comp] or ["- (none differ as a whole)"])
        if wide:
            out.append(f"Sample-wide (raised as a whole in at least {k_wide} of {len(donors)} lineages; ambient RNA or a "
                       f"systemic state): {', '.join(sorted(wide)[:40])}")
        out.append("Genes per lineage (top by AUC, sample-wide genes left out):")
        for ln, d in donors.items():
            for key, word in (("up", "UP"), ("down", "DOWN")):
                v = [r for r in d[key] if not (key == "up" and r[1] in wide)]
                if v:
                    more = f"; also {', '.join(g for _s, g, _d in v[n:n + 25])}" if len(v) > n else ""
                    out.append(f"- {ln} {word} ({len(v)} genes): {', '.join(gene(r) for r in v[:n])}{more}")
        subs = [(ln, d) for ln, d in donors.items() if d["subset"]]
        out.append(f"IN A SUBSET OF PATIENTS (genes beyond every comparator sample in at least {SUBSET_MIN} and "
                   f"{SUBSET_SHARE:.0%} of the {self.case} samples, not different as a whole; leads for patient-specific "
                   f"mechanisms, each worth a look at which patients carry it):")
        out += [f"- {ln}: " + ", ".join(f"{g} ({k}/{d['n'][self.case]})" for k, g, _c in d["subset"][:n])
                + (f"; also {', '.join(g for _k, g, _c in d['subset'][n:n + 20])}" if len(d["subset"]) > n else "")
                for ln, d in subs] or ["- (none)"]
        if carried:
            out.append("Left out as likely carried over from other cells (made mostly by another cell type in the "
                       "patients concerned: ambient RNA or doublets): "
                       + "; ".join(f"{ln} {len(v)} ({', '.join(v[:6])}{', …' if len(v) > 6 else ''})"
                                   for ln, v in carried.items()))
        return out

    def difference_account(self, n: int = 15, baseline: bool = True) -> str:
        """Everything the data show differs between the disease and its comparators, for the hypothesizer: lineage
        shares, state shares within each lineage, and each lineage's clearest gene changes. Computed, not chosen."""
        c = self.cells
        groups = {g: c.samples[c.samples.group == g]["sample"].tolist() for g in self.order}
        case, others = groups[self.case], [g for g in self.order if g != self.case]
        tot = c.obs.groupby("sample").size()

        def sep(vals: dict[str, float]) -> str | None:
            cv = [vals[x] for x in case if x in vals]
            if not cv:
                return None
            up = all(min(cv) > max([vals[x] for x in groups[o] if x in vals] or [np.inf]) for o in others)
            dn = all(max(cv) < min([vals[x] for x in groups[o] if x in vals] or [-np.inf]) for o in others)
            return "up" if up else "down" if dn else None

        def show(vals, unit="%"):
            return "; ".join(f"{g} " + "-".join(f"{v:.0f}" for v in sorted({min(x), max(x)}))
                             + unit for g in self.order if (x := [vals[s_] for s_ in groups[g] if s_ in vals]))
        # the healthy baseline, when the study has one and another (disease) comparator besides it
        ref = self.ref if baseline and self.ref in others and len(others) > 1 else None

        def sep_ref(vals: dict[str, float]) -> str | None:
            """Beyond every healthy sample but not beyond every comparator: perturbed, not specific."""
            cv = [vals[x] for x in case if x in vals]
            rv = [vals[x] for x in groups[ref] if x in vals]
            if not cv or not rv or sep(vals):
                return None
            return "up" if min(cv) > max(rv) else "down" if max(cv) < min(rv) else None
        out = [(f"DIFFERENCE ACCOUNT ({self.case} against {', '.join(others)}; every {self.case} sample beyond every "
                f"sample of every other group; computed from the cells, not chosen).")]
        base: list[str] = []
        comp = []
        for ln in sorted(c.obs.lineage.unique()):
            share = (c.obs[c.obs.lineage == ln].groupby("sample").size() / tot * 100).reindex(tot.index).fillna(0)
            d = sep(share.to_dict())
            if d:
                comp.append(f"- {ln} share of all cells {d}: {show(share.to_dict())}")
            elif ref and (b := sep_ref(share.to_dict())):
                base.append(f"- {ln} share of all cells {b} vs {ref}: {show(share.to_dict())}")
        out += ["\nComposition:"] + (comp or ["- (no lineage share separates the groups)"])
        states = []
        for ln in sorted(c.obs.lineage.unique()):
            sub = c.obs[c.obs.lineage == ln]
            n_ln = sub.groupby("sample").size()
            for st, part in sub.groupby("state"):
                share = (part.groupby("sample").size() / n_ln * 100).reindex(n_ln.index).fillna(0)
                share = share[n_ln >= MIN_CELLS]
                d = sep(share.to_dict())
                if d:
                    states.append(f"- {st} ({ln}) share of {ln} {d}: {show(share.to_dict())}")
                elif ref and (b := sep_ref(share.to_dict())):
                    base.append(f"- {st} ({ln}) share of {ln} {b} vs {ref}: {show(share.to_dict())}")
        out += ["\nStates within lineages:"] + (states or ["- (none)"])
        changes = {}
        for ln in sorted(c.obs.lineage.unique()):
            try:
                changes[ln] = self._changes(ln)
            except ToolError:
                continue
        # a gene raised in most lineages of the disease samples is a sample-wide signal (ambient RNA from damaged
        # cells, or a systemic state), not a change of any one cell type: name it once, and rank each lineage's own
        # changes without it, so cell-type-specific changes are not pushed off the list
        wide, rose, k_wide = sample_wide({ln: [g for _gap, g, _ in ch["rows"]["up_all"]] for ln, ch in changes.items()})
        if wide:
            order = sorted(wide, key=lambda g: -rose[g])
            out.append(f"\nSample-wide (raised in at least {k_wide} of {len(changes)} lineages; ambient RNA or a "
                       f"systemic state, not a change of one cell type; {len(wide)} genes): {', '.join(order[:40])}")
        out.append("\nGene changes per lineage (top by gap, sample-wide genes left out; the rest named):")
        for ln, ch in changes.items():
            vs = "" if len(ch["others"]) == len(others) else f" [compared with {', '.join(ch['others'])} only]"
            for k, word in (("up_all", "UP"), ("down_all", "DOWN")):
                v = [r for r in ch["rows"][k] if not (k == "up_all" and r[1] in wide)]
                if not v:
                    continue
                top = []
                for gap, g, _ in v[:n]:
                    flag = self._made_elsewhere(g, ln, ch["case"]) if k == "up_all" else ""
                    top.append(f"{g} ({'+' if k == 'up_all' else '-'}{gap:.0f}){' [likely ambient]' if flag else ''}")
                more = f"; also {', '.join(g for _, g, _ in v[n:n + 25])}" if len(v) > n else ""
                shown = {g for _, g, _ in v[:n + 25]}
                byf = sorted(((f, g) for g, f in ch["fold"][k].items() if g not in shown and g not in wide), reverse=True)[:10]
                more += ("; by fold: " + ", ".join(f"{g} (x{f:.1f})" for f, g in byf)) if byf else ""
                note = self._depth_note(ch) if k == "down_all" else ""
                out.append(f"- {ln} {word} ({len(v)} genes){vs}{note}: {', '.join(top)}{more}")
            if ref and ref in ch["others"]:
                pct, idx = ch["pct"], ch["index"]
                for k, word in (("up_some", "UP"), ("down_some", "DOWN")):
                    v = [(gap, g) for gap, g, grps in ch["rows"][k] if ref in grps]
                    if not v:
                        continue
                    top = []
                    for _gap, g in v[:n]:
                        cv = [pct[x][idx[g]] for x in ch["case"]]
                        rv = [pct[x][idx[g]] for x in ch["groups"][ref]]
                        gap = min(cv) - max(rv) if k == "up_some" else min(rv) - max(cv)
                        top.append(f"{g} ({'+' if k == 'up_some' else '-'}{gap:.0f})")
                    more = f"; also {', '.join(g for _, g in v[n:n + 25])}" if len(v) > n else ""
                    base.append(f"- {ln} {word} vs {ref} ({len(v)} genes): {', '.join(top)}{more}")
        out += self._donor_account(groups, others, changes, n)
        if ref:
            out.append(f"\nPERTURBED FROM {ref.upper()} BUT NOT SPECIFIC (every {self.case} sample beyond every {ref} "
                       f"sample, not beyond every sample of the other comparators; still suspect: such a factor can act "
                       f"through an interaction with a specific one):")
            out += base or ["- (none)"]
        return "\n".join(out)

    def known_pairs(self, gene):
        if isinstance(gene, (list, tuple)):
            parts = [self.known_pairs(str(g)) for g in gene[:MAX_GENES]]
            return "\n\n".join(p[0] for p in parts), {str(g): p[1] for g, p in zip(gene, parts)}, parts[0][2]
        try:
            text, data = self.kb.pairs(gene)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        return text, data, ["curated database knowledge, not evidence from this study"]

    def literature_search(self, query: str, n: int = 8, since: int | None = None):  # 8: as its description says (E13)
        try:
            text, data = self.lit.search(query, n, since=since)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        except OSError as exc:
            raise ToolError(f"literature service unreachable: {exc}") from None
        return text, data, ["published findings from other studies; not evidence about these samples",
                            "abstract sentences only; the full paper was not read"]

    def trial_search(self, condition: str, n: int = 10):
        try:
            text, data = self.trials.search(condition, n)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        except OSError as exc:
            raise ToolError(f"ClinicalTrials.gov unreachable: {exc}") from None
        return text, data, ["registered trials, not their outcomes; a trial is a bet on a mechanism, not evidence "
                            "for it", "not evidence about these samples"]

    def gene_diseases(self, gene: str):
        try:
            text, data = self.ot.gene(gene)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        except OSError as exc:
            raise ToolError(f"Open Targets unreachable: {exc}") from None
        return text, data, [("association scores aggregate published evidence across studies; not evidence about "
                            "these samples"), "a drug acting on the gene is not evidence that it helps this disease"]

    def gene_drugs(self, gene: str):
        try:
            text, data = self.ot.drugs(gene)
        except KnowledgeError as exc:
            raise ToolError(str(exc)) from None
        except OSError as exc:
            raise ToolError(f"Open Targets unreachable: {exc}") from None
        return text, data, ["drugs from other indications; not evidence that any helps this disease",
                            "clinical stage and action as Open Targets records them"]

    def find_findings(self, query: str):
        words = [w for w in re.split(r"[\s,;]+", query.upper()) if w and w not in {"VS", "AND", "IN", "THE"}]

        def fields(f):
            return [f.feature.upper(), f.cell_type.upper(), (f.target_cell_type or "").upper(), f.case.upper(),
                    f.reference.upper(), *[g.upper() for g in f.genes]]
        hits = [f for f in self.findings if words and all(any(w in x for x in fields(f)) for w in words)]
        hits.sort(key=lambda f: -f.priority)
        return (f"{len(hits)} findings match {query!r}" + (" (top 15)" if len(hits) > 15 else "") + ":\n"
                + "\n".join(digest_line(f) for f in hits[:15]), {"ids": [f.id for f in hits[:15]]}, [])


# Tools that read only the knowledge base or the literature: the same answer in every tissue, so they run once.
KNOWLEDGE_TOOLS = {"literature_search", "trial_search", "gene_diseases", "gene_drugs", "known_regulators",
                   "known_pairs", "receptor_paths"}


class TissueToolbox:
    """SPEC I4: one Toolbox per tissue behind the Toolbox interface. A data tool call that names no tissue runs in
    every tissue, each against that tissue's own groups and reference, and the answers come back tagged "[tissue]";
    `tissue=` picks one. Members that are single-tissue by nature (cells, case, ref, order, per-sample helpers) read
    the first tissue."""

    def __init__(self, boxes: dict[str, Toolbox]):
        if not boxes:
            raise ValueError("no tissues")
        self.boxes = dict(boxes)
        self.names = list(self.boxes)
        self.primary = self.boxes[self.names[0]]
        for b in self.boxes.values():
            b.on_result = None  # the dispatcher reports each (merged) result once
        self.on_result = None

    def __getattr__(self, name):  # only called for names not set on the dispatcher itself
        return getattr(self.__dict__["primary"], name)

    @property
    def tools(self) -> dict[str, Tool]:
        return self.primary.tools

    @property
    def has_cells(self) -> bool:
        return any(b.has_cells for b in self.boxes.values())

    @property
    def cells(self) -> CellData:
        """The first tissue that has a cell object (has_cells is true when any tissue has one)."""
        return next((b for b in self.boxes.values() if b.has_cells), self.primary).cells

    def catalog_text(self, staged: bool = False) -> str:
        groups = "; ".join(f"{t}: {', '.join(b.order)} (reference {b.ref})" for t, b in self.boxes.items())
        return (self.primary.catalog_text(staged) +
                f"\nTISSUES: this run has {len(self.names)} tissues ({groups}). Every data tool takes an optional "
                f"argument tissue (one of {', '.join(self.names)}). Without it the call runs in every tissue and "
                "returns one answer per tissue, each tagged [tissue] and compared only with that tissue's own groups.")

    def _tagged(self, t: str, r: ToolResult) -> ToolResult:
        return r.model_copy(update={"summary": f"[{t}] {r.summary}", "caveats": [f"[{t}] {c}" for c in r.caveats]})

    def run(self, call: ToolCall, rid: str) -> ToolResult:
        args = dict(call.args)
        t = args.pop("tissue", None)
        t = str(t).strip().lower() if t not in (None, "") else None
        base = ToolCall(tool=call.tool, args=args)
        if t is not None and t not in self.boxes:
            r = ToolResult(id=rid, tool=call.tool, args=call.args, ok=False,
                           summary=f"unknown tissue {t!r}; tissues: {', '.join(self.names)}")
        elif t is not None:
            r = self._tagged(t, self.boxes[t].run(base, rid)).model_copy(update={"args": call.args})
        elif TOOL_ALIASES.get(call.tool, call.tool) in KNOWLEDGE_TOOLS:
            r = self.primary.run(base, rid)
        else:
            parts = {name: b.run(base, rid) for name, b in self.boxes.items()}
            r = ToolResult(id=rid, tool=call.tool, args=call.args, ok=any(p.ok for p in parts.values()),
                           summary="\n\n".join(f"[{name}] {p.summary}" for name, p in parts.items()),
                           data={"by_tissue": {name: p.data for name, p in parts.items()}},
                           sources=sorted({s for p in parts.values() for s in p.sources}),
                           caveats=[f"[{name}] {c}" for name, p in parts.items() for c in p.caveats])
        if self.on_result is not None:
            try:
                self.on_result(r)
            except Exception:  # noqa: BLE001, S110 - the transcript must never break a run
                pass
        return r

    def raised_signals(self, disease: str) -> str:
        return "\n".join(f"[{t}] {s}" for t, b in self.boxes.items() if (s := b.raised_signals(disease)))

    def striking(self, *a, **kw) -> list[dict]:
        return [{**x, "tissue": t} for t, b in self.boxes.items() if b.has_cells for x in b.striking(*a, **kw)]

    def difference_account(self, *a, **kw) -> str:
        return "\n\n".join(f"Tissue {t}:\n{b.difference_account(*a, **kw)}" for t, b in self.boxes.items()
                           if b.has_cells)
