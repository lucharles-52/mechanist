"""One build, one code tree (docs/SPEC.md S7).

Every stage output in a run, and in every run it was built from (a partial rerun, a version, a conference's ledger),
must come from the same code tree: the sha256 over the code's files (preflight.tree_identity), which, unlike the
commit, also names uncommitted edits. The stage fingerprint includes the tree, so changed code reruns every stage;
a run that starts from another run's outputs is refused when that run names another tree or none; the benchmark
scorer fails a run whose chain names more than one tree, none, or uncommitted edits.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_TREE: str | None = None


class MixedBuild(RuntimeError):
    pass


def tree() -> str:
    """The running code's tree: a frozen copy's recorded identity, else computed once from the checkout."""
    global _TREE
    if _TREE is None:
        snap = ROOT / ".code_identity.json"
        if (ROOT / ".frozen").exists() and snap.exists():
            _TREE = json.loads(snap.read_text()).get("tree_sha256", "")
        else:
            from mechanist.preflight import tree_identity
            _TREE = tree_identity(ROOT)["tree_sha256"]
    return _TREE


def sources(run: Path) -> list[Path]:
    """The run folder, then the folders it was built from (events.jsonl "inputs" source), in order."""
    out, cur = [], run
    while cur is not None and cur not in out:
        out.append(cur)
        nxt = None
        ev = cur / "events.jsonl"
        if ev.exists():
            for line in ev.read_text().splitlines():
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("action") == "inputs" and d.get("source"):
                    p = Path(d["source"])
                    nxt = p if p.is_absolute() else cur.parent.parent / p
        cur = nxt
    return out


def _read(p: Path) -> dict:
    try:
        return json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        return {}


def trees(run: Path) -> dict[str, list[str]]:
    """Each tree named by the run's chain (its code.json and every stage in state.json), with the runs naming it.
    A run that records no tree at all is listed under "", and so is one with a finished stage that names none: an
    old run resumed on new code keeps the old code's later stages beside the re-stamped ones."""
    out: dict[str, list[str]] = {}
    for d in sources(run):
        stages = [v for v in _read(d / "state.json").values() if isinstance(v, dict)]
        named = {str(v["tree"]) for v in stages if v.get("tree")}
        if any(not v.get("tree") for v in stages if v.get("status") == "complete"):
            named.add("")
        t = _read(d / "code.json").get("tree")
        if t:
            named.add(str(t))
        for t in sorted(named) or [""]:
            out.setdefault(t, [])
            if d.name not in out[t]:
                out[t].append(d.name)
    return out


def problem(run: Path) -> str:
    """Why the run is not one clean build ("" when it is)."""
    ts = trees(run)
    if set(ts) == {""}:
        return f"no code tree recorded for {', '.join(ts[''])} (made before SPEC S7): it may mix code versions"
    if len(ts) > 1:  # a finished stage with no tree recorded beside stamped ones is a tree of its own
        return "more than one code tree: " + "; ".join(
            f"{t[:12] or 'no tree recorded'} in {', '.join(r)}" for t, r in ts.items())
    dirty = [d.name for d in sources(run) if _read(d / "code.json").get("dirty")]
    if dirty:
        return f"uncommitted edits in the code of {', '.join(dirty)}"
    return ""


def require_same(src: Path) -> None:
    """Refuse to build on a run whose chain names another tree than this code's, or none."""
    ts = trees(src)
    if set(ts) != {tree()}:
        raise MixedBuild(
            f"{src.name} was not built by this code tree ({tree()[:12]}): "
            + "; ".join(f"{(t[:12] or 'none recorded')} in {', '.join(r)}" for t, r in ts.items())
            + ". SPEC S7: one build, one code tree. Run from load on this code instead.")
