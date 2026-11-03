"""Mechanist. __version__ names the method; docs/RELEASES.md lists what each version changed."""

__version__ = "0.4.1"


def code_stamp() -> dict:
    """The version and the exact code a run used: the commit recorded when the run's frozen copy was taken (.commit,
    written by the launcher), or the checkout's own commit, with whether it had uncommitted edits."""
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    from mechanist import build  # SPEC S7: the tree names the code exactly, uncommitted edits included
    stamp = {"version": __version__, "commit": "", "dirty": None, "frozen": (root / ".frozen").exists(), "tree": build.tree()}
    f = root / ".commit"
    if f.exists():
        parts = f.read_text().split()
        stamp.update(commit=parts[0] if parts else "", dirty=len(parts) > 1 and parts[1] == "dirty")
        snap = root / ".code_identity.json"  # a frozen copy's own identity: its content hash names uncommitted edits too
        if snap.exists():
            import json
            try:
                stamp["snapshot"] = json.loads(snap.read_text()).get("tree_sha256", "")
            except ValueError:
                pass
        return stamp
    try:
        stamp["commit"] = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True,
                                         text=True, timeout=10).stdout.strip()
        stamp["dirty"] = bool(subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", "src", "scripts"],
                                             capture_output=True, text=True, timeout=10).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return stamp
