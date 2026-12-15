"""Versions of a finished run: new input (bench results, dry-lab analyses, facts, questions, steers) makes a new run folder that points
to its parent and reruns only the stages after the circuits (docs/VERSIONS.md). The parent is never written.

    runs/<run>/        v1, the original
    runs/<run>.v2/     version.json, inputs.yaml, files/, refine.json, circuits.json (refined), cards, experiment, ...
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

import yaml

OUTCOMES = ("positive", "negative", "mixed", "inconclusive")
NOTE_KINDS = ("fact", "question", "steer")
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


class InputError(ValueError):
    pass


def root_of(run: Path) -> Path:
    """The original run folder of any version (runs/x.v3 -> runs/x)."""
    return run.with_name(re.sub(r"\.v\d+$", "", run.name))


def number(run: Path) -> int:
    m = re.search(r"\.v(\d+)$", run.name)
    return int(m.group(1)) if m else 1


def info(run: Path) -> dict:
    """The version's record; for the original run, a record made up on the spot."""
    p = run / "version.json"
    if p.exists():
        return json.loads(p.read_text())
    st = run / "state.json"
    when = ""
    if st.exists():
        fins = [v.get("finished", "") for v in json.loads(st.read_text()).values() if isinstance(v, dict)]
        when = max(fins or [""])[:10]
    return {"version": 1, "parent": None, "label": "original run", "date": when, "items": [], "blinded": None}


def family(run: Path, pending: bool = False) -> list[dict]:
    """Every version of the run that exists on disk, oldest first: {version, folder, label, date}. A code-update
    candidate still waiting for review (version.json "pending") is left out unless pending=True."""
    root = root_of(run)
    out = [{"version": 1, "folder": root.name, "label": "original run", "date": info(root)["date"]}] if root.exists() else []
    for p in sorted(root.parent.glob(root.name + ".v*"), key=number):
        if (p / "version.json").exists() and re.search(r"\.v\d+$", p.name):
            v = info(p)
            if v.get("pending") and not pending:
                continue
            out.append({"version": v["version"], "folder": p.name, "label": v.get("label", ""), "date": v.get("date", "")})
    return out


def _pmid(pmid: str, fetch: Callable[[str], dict] | None) -> dict | None:
    """Europe PMC's record of one PMID: title and abstract, or None when it does not resolve."""
    url = EPMC + "?" + urllib.parse.urlencode({"query": f"EXT_ID:{pmid} AND SRC:MED", "format": "json",
                                               "resultType": "core", "pageSize": "1"})
    try:
        body = fetch(url) if fetch else json.load(urllib.request.urlopen(url, timeout=30))
    except OSError:
        return None
    hits = (body.get("resultList") or {}).get("result") or []
    if not hits:
        return None
    r = hits[0]
    return {"pmid": str(r.get("pmid") or pmid), "title": re.sub(r"<[^>]+>", "", r.get("title", "")),
            "year": r.get("pubYear"), "abstract": re.sub(r"<[^>]+>", "", r.get("abstractText", ""))[:3000]}


def earlier(parent: Path) -> list[dict]:
    """Every item submitted in the versions up to and including `parent`, each tagged with its version: they stay
    citable (a bench grade keeps its X id) and new items are numbered after them."""
    v = info(parent)
    return list(v.get("earlier") or []) + [{**x, "version": v["version"]} for x in v.get("items") or []]


def load_inputs(path: Path, plan_ids: set[str], fetch: Callable[[str], dict] | None = None, first: int = 1) -> dict:
    """The version's input file, checked: X ids in order (results, then notes), outcomes from the list, experiment ids
    that the parent's plan has, files that exist, and each fact's PMID looked up (kept but marked unsourced when it
    does not resolve). Ids start at X<first>, after the items of earlier versions. Raises InputError listing every
    problem when the file cannot be used."""
    raw = yaml.safe_load(path.read_text()) or {}
    problems, items = [], []
    for r in raw.get("results") or []:
        x = {"id": f"X{len(items) + first}", "kind": "result", "experiment": str(r.get("experiment") or "").strip(),
             "title": str(r.get("title") or "").strip(), "outcome": str(r.get("outcome") or "").strip().lower(),
             "what": str(r.get("what") or "").strip(), "found": str(r.get("found") or "").strip(),
             "n": str(r.get("n") or "").strip(), "files": [str(f) for f in r.get("files") or []]}
        if x["outcome"] not in OUTCOMES:
            problems.append(f"{x['id']}: outcome must be one of {', '.join(OUTCOMES)}")
        if x["experiment"] and x["experiment"] not in plan_ids:
            problems.append(f"{x['id']}: experiment {x['experiment']} is not in the plan ({', '.join(sorted(plan_ids))})")
        if not x["experiment"] and not x["title"]:
            problems.append(f"{x['id']}: an experiment outside the plan needs a title")
        if not x["found"]:
            problems.append(f"{x['id']}: say what was found")
        for f in x["files"]:
            if Path(f).is_absolute() or ".." in Path(f).parts:
                problems.append(f"{x['id']}: file {f} must be a path inside the input's folder")
            elif not (path.parent / f).exists():
                problems.append(f"{x['id']}: file {f} not found next to {path.name}")
        items.append(x)
    for a in raw.get("analyses") or []:  # dry-lab analyses the team ran outside the run: data, never bench
        x = {"id": f"X{len(items) + first}", "kind": "analysis", "title": str(a.get("title") or "").strip(),
             "question": str(a.get("question") or "").strip(), "data": str(a.get("data") or "").strip(),
             "method": str(a.get("method") or "").strip(), "found": str(a.get("found") or "").strip(),
             "caveats": str(a.get("caveats") or "").strip(), "files": [str(f) for f in a.get("files") or []]}
        for k in ("title", "data", "method", "found"):
            if not x[k]:
                problems.append(f"{x['id']}: an analysis needs '{k}'")
        if not any(f.endswith((".py", ".R")) for f in x["files"]):
            problems.append(f"{x['id']}: an analysis needs the code that ran it among its files")
        for f in x["files"]:
            if Path(f).is_absolute() or ".." in Path(f).parts:
                problems.append(f"{x['id']}: file {f} must be a path inside the input's folder")
            elif not (path.parent / f).exists():
                problems.append(f"{x['id']}: file {f} not found next to {path.name}")
        items.append(x)
    for n in raw.get("notes") or []:
        x = {"id": f"X{len(items) + first}", "kind": str(n.get("kind") or "").strip().lower(),
             "text": str(n.get("text") or "").strip(), "source": str(n.get("source") or "").strip()}
        if x["kind"] not in NOTE_KINDS:
            problems.append(f"{x['id']}: kind must be one of {', '.join(NOTE_KINDS)}")
        if not x["text"]:
            problems.append(f"{x['id']}: empty note")
        if x["kind"] == "fact":
            m = re.search(r"\d{5,9}", x["source"])
            x["paper"] = _pmid(m.group(0), fetch) if m else None
            x["sourced"] = x["paper"] is not None
        items.append(x)
    if not items:
        problems.append("no results, analyses or notes")
    if problems:
        raise InputError("; ".join(problems))
    return {"by": str(raw.get("by") or ""), "date": str(raw.get("date") or dt.date.today().isoformat()), "items": items}


def make(parent: Path, inputs_path: Path, inputs: dict, label: str = "") -> Path:
    """A new version folder after `parent`: the inputs and their files copied in, version.json written, and the
    parent named as its source so every loader reads the version as parent plus changes."""
    from mechanist import build
    build.require_same(parent)  # SPEC S7: a version is built by the code that built its parent
    root = root_of(parent)
    n = max([v["version"] for v in family(root, pending=True)] + [1]) + 1
    child = root.with_name(f"{root.name}.v{n}")
    child.mkdir()
    from mechanist import code_stamp  # the code that builds this version (SPEC S7: the same tree as its parent)
    (child / "code.json").write_text(json.dumps(code_stamp(), indent=1))
    shutil.copy2(inputs_path, child / "inputs.yaml")
    if (parent / "files").is_dir():  # earlier versions' attachments, so their links keep working
        shutil.copytree(parent / "files", child / "files")
    files = [f for x in inputs["items"] for f in x.get("files") or []]
    if files:
        (child / "files").mkdir(exist_ok=True)
        for f in files:  # kept at their relative paths (an analysis's code/ and tables/)
            (child / "files" / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(inputs_path.parent / f, child / "files" / f)
    kinds = {x["kind"] for x in inputs["items"]}
    has = {"results": "result" in kinds, "analyses": "analysis" in kinds, "notes": bool(kinds - {"result", "analysis"})}
    words = {"results": "bench results", "analyses": "dry-lab analyses", "notes": "notes"}
    on = [k for k, v in has.items() if v]
    rec = {"version": n, "parent": parent.name, "date": inputs["date"], "by": inputs["by"],
           "label": label or "after " + " and ".join(words[k] for k in on),
           "kind": on,
           "items": inputs["items"], "earlier": earlier(parent), "blinded": False if has["notes"] or has["analyses"] else info(parent).get("blinded")}
    (child / "version.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    with (child / "events.jsonl").open("a") as fh:  # the chain every loader follows (present.load_run, run_stage)
        fh.write(json.dumps({"stage": "refine", "action": "inputs", "source": str(parent.resolve()),
                             "time": dt.datetime.now().isoformat(timespec="seconds")}) + "\n")
    return child


def items_text(items: list[dict]) -> str:
    """The X items as the refine stage reads them. Items carried from an earlier version say so."""
    out = []
    for x in items:
        if x.get("version"):
            x = {**x, "id": f"{x['id']} (from version {x['version']}, already read there)"}
        if x["kind"] == "result":
            head = f"{x['id']} RESULT ({x['outcome']})" + (f" of plan experiment {x['experiment']}" if x["experiment"]
                                                             else f": {x['title']} (not in the plan)")
            out.append(f"{head}\n  what was done: {x['what'] or '(not said)'}\n  found: {x['found']}"
                       + (f"\n  n: {x['n']}" if x["n"] else "") + (f"\n  files: {', '.join(x['files'])}" if x["files"] else ""))
        elif x["kind"] == "analysis":
            out.append(f"{x['id']} DRY-LAB ANALYSIS: {x['title']} (run by the team outside this run, mostly on samples this run "
                       f"did not load; data, not bench)" + (f"\n  question: {x['question']}" if x["question"] else "")
                       + f"\n  data: {x['data']}\n  method: {x['method']}\n  found: {x['found']}"
                       + (f"\n  caveats: {x['caveats']}" if x["caveats"] else "")
                       + (f"\n  files: {', '.join(x['files'])}" if x["files"] else ""))
        elif x["kind"] == "fact":
            p = x.get("paper")
            out.append(f"{x['id']} FACT (literature, not data): {x['text']}"
                       + (f"\n  source PMID {p['pmid']} ({p['year']}) {p['title']}\n  abstract: {p['abstract'][:1500]}"
                          if p else f"\n  UNSOURCED: '{x['source'] or 'no source'}' did not resolve; weigh it as a claim"))
        else:
            out.append(f"{x['id']} {x['kind'].upper()}: {x['text']}")
    return "\n\n".join(out)


def portal_names(cfg) -> dict:
    """The Results page's names for the comparison a Mechanist figure shows: the run's compartment, and the portal
    labels of its case and reference groups (the config maps portal labels to the run's own names)."""
    opts = cfg.adapter_options or {}
    if getattr(cfg, "tissues", None):  # SPEC I4: the portal's Results page shows the first tissue
        opts = next(iter(cfg.tissues.values())).get("adapter_options") or {}
    back = {v: k for k, v in (opts.get("groups") or {}).items()}
    ref = opts.get("reference")
    return {"compartment": opts.get("compartment", ""), "group": back.get(cfg.disease, cfg.disease),
            "reference": back.get(ref, ref or "")}


def diff(old: dict, new: dict) -> dict:
    """What changed from the parent version to this one, by code: circuits, step grades, experiments, drugs."""
    def circs(ctx):
        return {c.get("title", ""): c for c in (ctx.get("circuits") or {}).get("circuits") or []}
    oc, nc = circs(old), circs(new)
    out: dict = {"added": [c["rank"] for t, c in nc.items() if t not in oc],
                 "dropped": [{"rank": c["rank"], "title": t} for t, c in oc.items() if t not in nc],
                 "moved": [{"title": t, "from": oc[t]["rank"], "to": c["rank"]} for t, c in nc.items()
                           if t in oc and oc[t]["rank"] != c["rank"]], "grades": []}
    def words(e):
        return set(re.findall(r"[a-z0-9]{3,}", f"{e.get('source', '')} {e.get('target', '')} {e.get('via', '')}".lower()))

    def match(e, olds):
        """The parent's step this one continues: the same ends, else the one sharing most of its words (at least
        half), since the refiner may reword a step it regrades."""
        for o in olds:
            if (o.get("source"), o.get("target")) == (e.get("source"), e.get("target")):
                return o
        w = words(e)
        best = max(olds, key=lambda o: len(w & words(o)) / max(1, len(w | words(o))), default=None)
        return best if best is not None and len(w & words(best)) / max(1, len(w | words(best))) >= 0.5 else None
    for t, c in nc.items():
        olds = [o for o in (oc.get(t) or {}).get("edges") or [] if isinstance(o, dict)]
        for i, e in enumerate(c.get("edges") or [], 1):
            o = match(e, olds)
            was = o.get("status") if o else None
            if was != e.get("status"):
                out["grades"].append({"rank": c["rank"], "step": i, "edge": f"{e.get('source')} → {e.get('target')}",
                                      "from": was or "new step", "to": e.get("status"),
                                      "ids": [x for x in e.get("ids") or [] if str(x).startswith("X")]})
    oe = {e.get("title"): e for e in (old.get("experiment") or {}).get("experiments") or []}
    ne = (new.get("experiment") or {}).get("experiments") or []
    out["new_experiments"] = [e.get("id") for e in ne if e.get("title") not in oe]
    od = {h["drug"]: h.get("rank") for h in (old.get("therapy") or {}).get("hypotheses") or []}
    nd = {h["drug"]: h.get("rank") for h in (new.get("therapy") or {}).get("hypotheses") or []}
    out["drugs"] = {"added": [d for d in nd if d not in od], "dropped": [d for d in od if d not in nd],
                    "moved": [{"drug": d, "from": od[d], "to": r} for d, r in nd.items() if d in od and od[d] != r]}
    return out


def make_update(parent: Path, label: str, update: dict) -> Path:
    """A new version after `parent` made by a code update, not new input (docs/BACKUPDATE.md): no items; version.json
    says which stages were rerun with which code. The parent stays as it was, so the update can be rolled back."""
    from mechanist import build
    build.require_same(parent)  # SPEC S7: a version is built by the code that built its parent
    root = root_of(parent)
    n = max([v["version"] for v in family(root, pending=True)] + [1]) + 1
    child = root.with_name(f"{root.name}.v{n}")
    child.mkdir()
    from mechanist import code_stamp  # the code that builds this version (SPEC S7: the same tree as its parent)
    (child / "code.json").write_text(json.dumps(code_stamp(), indent=1))
    if (parent / "files").is_dir():  # earlier versions' attachments, so their links keep working
        shutil.copytree(parent / "files", child / "files")
    rec = {"version": n, "pending": bool(update.get("lane") == "review"), "parent": parent.name, "date": dt.date.today().isoformat(), "by": "Mechanist update",
           "label": label, "kind": ["code update"], "items": [], "earlier": info(parent).get("earlier", [])
           + info(parent).get("items", []), "update": update}
    (child / "version.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    return child
