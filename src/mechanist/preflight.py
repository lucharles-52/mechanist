"""Before a run starts: check that what it needs is there, and record what it will run with (runs/<run>/preflight.json).

A missing resource fails the run here, before any model call, instead of a stage quietly running without it (on
2026-10-31 four benchmark reruns ran for two hours with no knowledge base: no curated pairs, regulators or pathways).
The record holds the resolved configuration, the stages, the code, the knowledge tables (path, size, sha256), the
model settings and package versions; the load stage adds the study's files (path, sha256) once it has read them.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import sys
from importlib import metadata
from pathlib import Path

# each table and the columns the code reads from it (knowledge.KnowledgeBase)
KB_TABLES = {"lr_consensus.csv": ("ligand", "receptor"), "collectri.csv": ("source", "target", "weight"),
             "progeny.csv": ("source", "target", "weight"),
             "omnipath_signaling.csv": ("source", "target", "stimulation", "inhibition", "n_refs"),
             "membrane_receptors.csv": ("gene",)}
PACKAGES = ("mechanist", "numpy", "pandas", "anndata", "scanpy", "statsmodels", "scikit-learn", "decoupler", "liana",
            "pydeseq2", "pydantic")


class PreflightError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


TREE = ("src", "scripts", "configs", "benchmarks", "kb", "pyproject.toml", "uv.lock")


def tree_identity(root: Path) -> dict:
    """What a frozen copy of the code is, beyond its commit (which cannot name uncommitted edits): one sha256 over the
    relative path and content of every file under TREE (the knowledge tables included, not the literature cache), plus
    the sha256 of each knowledge table on its own."""
    h, n = hashlib.sha256(), 0
    files = sorted(f for t in TREE for f in ([root / t] if (root / t).is_file() else (root / t).rglob("*"))
                   if f.is_file() and "lit_cache" not in f.parts and "__pycache__" not in f.parts)
    for f in files:
        h.update(str(f.relative_to(root)).encode() + b"\0" + _sha256(f).encode() + b"\n")
        n += 1
    return {"tree_sha256": h.hexdigest(), "files": n,
            "kb": {f.name: _sha256(f) for f in sorted((root / "kb").glob("*.csv"))}}


def check(cfg, kb_dir: Path, stages: list[str]) -> dict:
    """What the run needs and what it will run with. Returns the record; record["problems"] lists what is missing (the
    run must not start), record["warnings"] what is allowed but probably not intended."""
    problems, warnings = [], []
    kb = {}
    if cfg.knowledge:
        for name, columns in KB_TABLES.items():
            p = kb_dir / name
            if not p.is_file() or p.stat().st_size == 0:
                problems.append(f"knowledge base table {name} missing or empty in {kb_dir}: run scripts/build_kb.py, "
                                f"or set kb_dir to a folder that has it (a worktree has no kb/*.csv: they are untracked)")
                continue
            real = p.resolve()
            try:
                with real.open(newline="") as fh:
                    head = next(csv.reader(fh), [])
                    rows = sum(1 for _ in zip(range(2), fh))
            except (OSError, UnicodeDecodeError, csv.Error) as e:
                problems.append(f"knowledge base table {name} cannot be read: {e}")
                continue
            lacking = [c for c in columns if c not in head]
            if lacking or not rows:
                problems.append(f"knowledge base table {name} " + (f"lacks the columns {', '.join(lacking)}" if lacking
                                else "has no rows") + ": rebuild it with scripts/build_kb.py")
                continue
            kb[name] = {"path": str(real), "bytes": real.stat().st_size, "sha256": _sha256(real), "columns": head,
                        "modified": dt.datetime.fromtimestamp(real.stat().st_mtime).isoformat(timespec="seconds")}
    if cfg.literature:  # an empty cache is normal on a first run: it is created, and only an unwritable one fails
        cache = kb_dir / "lit_cache"
        try:
            cache.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            problems.append(f"literature cache {cache} cannot be created: {e}")
        else:
            if not os.access(cache, os.W_OK):
                problems.append(f"literature cache {cache} is not writable")
    if not Path(cfg.projects_root).is_dir():
        problems.append(f"projects_root {cfg.projects_root} does not exist")
    if cfg.mode == "multi" and cfg.workflow != "staged":
        warnings.append("workflow is not 'staged': no dossier, PI gates, circuits, dry lab or ruled out "
                        "(the published studies all run staged; see configs/request_base_claude.yaml)")
    if cfg.workflow == "staged" and cfg.merge == "circuits":
        warnings.append("merge is 'circuits', the vote on whole circuits from before 0.4 (published studies use "
                        "'synthesis')")
    llm = cfg.llm.model_dump()
    from mechanist import code_stamp
    return {"ok": not problems, "problems": problems, "warnings": warnings,
            "time": dt.datetime.now().isoformat(timespec="seconds"),
            "code": code_stamp(), "stages": stages,
            "study": {k: getattr(cfg, k) for k in ("adapter", "projects_root", "study", "disease", "design")},
            "kb_dir": str(kb_dir.resolve()), "knowledge": kb,
            "model": {k: llm.get(k) for k in ("backend", "model", "thread_model", "temperature", "max_tokens", "effort")
                      if k in llm},
            "python": sys.version.split()[0], "packages": {p: _version(p) for p in PACKAGES},
            "config": cfg.model_dump(), "dataset": None}


def write(run_dir: Path, record: dict) -> None:
    (run_dir / "preflight.json").write_text(json.dumps(record, indent=1, default=str))


def add_dataset(run_dir: Path, load: dict | None) -> None:
    """The study's files as the load stage read them (path, sha256, rows), added to the run's record."""
    p = run_dir / "preflight.json"
    if not p.exists() or not isinstance(load, dict):
        return
    rec = json.loads(p.read_text())
    rec["dataset"] = {"study": load.get("study"), "review_status": load.get("review_status"),
                      "files": load.get("files") or []}
    p.write_text(json.dumps(rec, indent=1, default=str))
