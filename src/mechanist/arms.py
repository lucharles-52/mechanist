"""Arms-based merge of circuit attempts (experimental, 2026-10-20).

The circuit attempts agree on the pieces (arms: chains of steps the evidence shows) far more than on how to bundle
them, and the old merge voted on whole circuits and showed one attempt's bundle as written. Here the merge votes on
arms, then builds readings: complete accounts of the disease that keep every recurring arm (all the key players) and
say how they fit together. Readings differ only where the data cannot decide: the root, the links between arms, and
which arms run in parallel. An arm is never demoted to a lower-ranked hypothesis of its own.
"""

from __future__ import annotations

import json
import re

from mechanist.agents import WORKFLOW, parse_json

ARMS_SYSTEM = f"""You integrate several independent attempts at the disease's circuits, built from the same evidence.
{WORKFLOW}
The attempts agree on most of the pieces and disagree on how to bundle them, because the arrows between the observed
facts cannot all be tested in this data. Your job is to keep every piece the evidence supports and show how they fit
together, never to pick one attempt's bundle by taste.

STEP 1, ARMS. Break every attempt's circuits into arms. An arm is one chain of steps about one process: a sender, the
route it acts through, the receiver and its direct output (for example, cell X makes ligand Y, which acts on receptor Z
on cell W, which then makes product V). Two arms from different attempts are the same arm when they describe the same
cells acting through the same route, however worded or bundled. For each arm give its steps (take the best-grounded
wording; one step per arrow; keep each step's evidence tag and ids as the attempts gave them) and which attempts contain
it.

STEP 2, READINGS. A reading is one complete account of the disease built from the arms.
- Every arm found in at least two attempts belongs in every reading: these are the key players. An arm found in only
  one attempt may be included where it fits, or listed in "other_arms".
- Readings differ only where the data cannot decide: which arm is the root (what starts it), which arm drives which
  (the linking step, with its evidence tag and ids; usually likely or speculative), and which arms are parallel (both
  present in the disease, no link known: say so plainly). A link must be a step: a cell, a signal or a product of one
  arm acting on the cells of another.
- An arm that cannot be linked stays in the reading as a parallel arm. Never turn an arm into a reading of its own,
  and never drop a key arm to make a reading tidier.
- Write each reading's title as its integrated claim, and its summary as how it all fits together, in 3 to 6 plain
  sentences: root, the chain of arms, the parallel arms, and how the whole produces the disease.
- Usually one to three readings. Make a second reading only when the attempts genuinely disagree on the root or on a
  link; say what would tell the readings apart (a test on these data or a bench experiment).
- Rank readings by the evidence for the links that distinguish them, then by how much of the disease they produce,
  then by how many attempts wired the arms that way.

Return JSON only:
{{{{"answer": {{{{"arms": [{{{{"id": "A1", "title": str, "attempts": [int], "steps": [{{{{"source": str,
"target": str, "via": str, "status": "observed"|"likely"|"analogy"|"speculative", "ids": [ids], "note": str}}}}]}}}}],
"readings": [{{{{"rank": int, "title": str, "summary": str, "root": str (arm id or a named trigger),
"arms": [arm ids, in the order of the account], "parallel": [arm ids that run alongside with no known link],
"links": [{{{{"from": arm id, "to": arm id, "relation": "drives"|"upstream_of", "step": {{{{"source": str,
"target": str, "via": str, "status": "likely"|"analogy"|"speculative"|"observed", "ids": [ids], "note": str}}}}}}}}],
"distinguishing": str (what would tell this reading apart from the others), "attempts": [int] (attempts whose wiring
this reading follows)}}}}], "other_arms": [arm ids used by no reading, with a reason in the arm's title]}}}}}}}}"""

ARMS_USER = """Disease phenotype: {phenotype}

ITEMS TO ACCOUNT FOR (D ids: from the dossier):
{items}

{attempts}

Integrate these {k} attempts."""


def merge(llm, tag: str, phenotype: str, items: str, attempts: list[dict]) -> dict | None:
    body = "\n\n".join(f"ATTEMPT {i} (ranking: {str(a.get('ranking', ''))[:600]}):\n"
                       + json.dumps([{k: c.get(k) for k in ("rank", "title", "summary", "root", "edges", "loops")}
                                     for c in a.get("circuits") or []], ensure_ascii=False)[:30000]
                       for i, a in enumerate(attempts, 1))
    user = ARMS_USER.format(phenotype=phenotype, items=items, attempts=body, k=len(attempts))
    for t in (tag, tag + "#retry"):
        try:
            raw = parse_json(llm.complete(t, ARMS_SYSTEM, user)) or {}
        except Exception:  # noqa: BLE001
            continue
        ans = raw.get("answer") if isinstance(raw, dict) else None
        if isinstance(ans, dict) and ans.get("arms") and ans.get("readings"):
            return tidy(ans)
    return None


def tidy(plan: dict) -> dict:
    """A reading's 'arms' are the ones it wires (its root and the ends of its links); every other arm it lists is
    parallel, and no arm is in both."""
    for r in plan.get("readings") or []:
        if not isinstance(r, dict):
            continue
        wired = {str(r.get("root") or "")} | {str(x) for ln in r.get("links") or [] if isinstance(ln, dict)
                                              for x in (ln.get("from"), ln.get("to"))}
        listed = list(dict.fromkeys([str(a) for a in (r.get("arms") or []) + (r.get("parallel") or [])]))
        r["arms"] = [a for a in listed if a in wired] + [a for a in dict.fromkeys(wired) if a and a not in listed]
        r["parallel"] = [a for a in listed if a not in wired]
    return plan


def circuits(plan: dict, k: int) -> list[dict]:
    """Each reading as a circuit the rest of the pipeline can read: its arms' steps in order, then the linking steps;
    'arms' and 'links' kept so a page can draw arms as clusters."""
    arms = {a["id"]: a for a in plan.get("arms") or [] if isinstance(a, dict) and a.get("id")}
    out = []
    for r in sorted(plan.get("readings") or [], key=lambda x: x.get("rank") or 99):
        edges, layout = [], []
        for aid in list(dict.fromkeys(list(r.get("arms") or []) + list(r.get("parallel") or []))):
            a = arms.get(aid)
            if not a:
                continue
            first = len(edges) + 1
            for s in a.get("steps") or []:
                edges.append({**s, "arm": aid})
            layout.append({"id": aid, "title": a.get("title", ""), "support": f"{len(set(a.get('attempts') or []))} of {k}",
                           "steps": list(range(first, len(edges) + 1)), "parallel": aid in (r.get("parallel") or [])})
        for ln in r.get("links") or []:
            s = dict(ln.get("step") or {})
            s.update(arm="link", note=(s.get("note") or "") + f" [links {ln.get('from')} -> {ln.get('to')}, {ln.get('relation')}]")
            edges.append(s)
        out.append({"rank": len(out) + 1, "title": r.get("title", ""), "summary": r.get("summary", ""),
                    "root": r.get("root", ""), "edges": edges, "arms": layout, "links": r.get("links") or [],
                    "distinguishing": r.get("distinguishing", ""), "driver": r.get("driver") or {},
                    "effector": r.get("effector") or {}, "support": f"{len(set(r.get('attempts') or []))} of {k}",
                    "loops": [], "phenotype": [p for p in r.get("produces") or [] if isinstance(p, dict)], "predictions": [], "unused": [], "confidence": ""})
    return out


CELLS = ("keratinocyte", "fibroblast", "neutrophil", "macrophage", "monocyte", "myeloid", "endothelial", "endotheli",
         "pericyte", "b cell", "b-cell", "plasma", "t cell", "t/nk", "nk cell", "smooth muscle", "epithelial", "mast",
         "dendritic", "sweat gland", "lymphatic", "lymphoid", "mural", "melanocyte", "neural", "platelet")


def _cell(x) -> str:
    """A step end as a bare cell type: 'Converted fibroblast (MMP3)' -> 'fibroblast'."""
    t = re.sub(r"\(.*?\)", "", str(x or "")).strip().lower()
    for w in CELLS:
        if w in t:
            return w
    return t[:40]


def _fold_within(edges: list[dict]) -> list[dict]:
    """Steps inside one cell type (sender = receiver) become one step for that cell, its parts kept in the note."""
    out, inside = [], {}
    for e in edges:
        c = _cell(e.get("source"))
        if c and c == _cell(e.get("target")) and e.get("arm") != "effector":
            if c in inside:
                f = inside[c]
                f["via"] += f"; {e.get('via', '')}"
                f["parts"].append(e)
                order = ["speculative", "analogy", "likely", "observed"]
                f["status"] = min(f["status"], e.get("status", "speculative"),
                                  key=lambda x: order.index(x) if x in order else 0)
                f["signalling_step"] = f.get("signalling_step") or e.get("signalling_step")  # drawn if a part names it
                continue
            f = {**e, "parts": [e], "within": True}
            inside[c] = f
            out.append(f)
        else:
            out.append(e)
    return out


def _order(edges: list[dict], r: dict, arms: dict | None = None) -> list[dict]:
    """Steps in the order a reader follows them: from the driver's cell outward, the effector step last."""
    eff = [e for e in edges if e.get("arm") == "effector"]
    rest = [e for e in edges if e.get("arm") != "effector"]
    start = _cell((r.get("effector") or {}).get("cell"))  # fallback
    drv = str((r.get("driver") or {}).get("what") or r.get("root") or "").lower()
    srcs = [_cell(e.get("source")) for e in rest]
    darm = (arms or {}).get(str((r.get("driver") or {}).get("arm") or ""))
    named = [c for c in dict.fromkeys(srcs) if c and c in drv]
    first = (_cell(((darm or {}).get("steps") or [{}])[0].get("source")) if darm else "") or \
        (min(named, key=drv.find) if named else (srcs[0] if srcs else start))
    if first not in srcs:  # the driver arm's cell sends no link: start from the named cell that does
        first = min(named, key=drv.find) if named else (srcs[0] if srcs else start)
    done, seen, frontier = [], set(), [first]
    while rest:
        nxt = [e for e in rest if _cell(e.get("source")) in frontier]
        if not nxt:
            nxt = [rest[0]]
        for e in nxt:
            rest.remove(e)
            done.append(e)
            seen.add(_cell(e.get("source")))
        frontier = [_cell(e.get("target")) for e in nxt if _cell(e.get("target")) not in seen] or \
                   [_cell(e.get("target")) for e in nxt]
    return done + eff


def _cell_level(edges: list[dict]) -> tuple[list[dict], dict[str, list[dict]]]:
    """The steps a cell-level drawing shows: every cell-to-cell link as its own step (the drawing merges the arrows of
    one cell pair and keeps each step's signal), a link within one cell type kept (drawn on that cell), a step naming
    the signalling inside its receiving cell kept (drawn on that cell), and the effector step last. An arm's step that
    is not between two cell types, or stays inside one cell without being a link, is a note on its cell ('inside')."""
    out, inside = [], {}
    eff = [e for e in edges if e.get("arm") == "effector"]
    for e in edges:
        if e.get("arm") == "effector":
            continue
        a, b = _cell(e.get("source")), _cell(e.get("target"))
        link = e.get("arm") == "link"
        if (a in CELLS and b in CELLS and (a != b or link)) or (b in CELLS and e.get("signalling_step")):
            out.append(e)
        else:
            inside.setdefault(a if a in CELLS else (b if b in CELLS else "other"), []).append(e)
    return out + eff, inside


def _signalling_steps(edges: list[dict], arms: dict, wired: list[str]) -> list[dict]:
    """The steps of the arms the drawing wires in that name the signalling inside the receiving cell: a kinase or STAT
    by name (JAK1-3, TYK2, STAT1-6; "JAK-STAT" alone is a mention, not a step), after the route's first arrow when the
    step joins two cell types (before it, the name belongs to the sender). Majority links name the ligand and receptor
    and the arm says what the receptor turns on: p061's "IL15 → IL2RB" link was drawn without its arm's
    "IL2RB/IL2RG-STAT5", so the JAK-STAT step a JAK inhibitor acts on was never drawn (docs/REBUILD.md, 8a).
    Such a step adds detail to the drawing, never a cell or a pair of cells: it is drawn only between two cells a drawn
    step already joins (or inside a cell already drawn), and only when no drawn step between them names JAK-STAT
    signalling (one is enough to show it; a near copy of a link inside one cell would fold into it and lose its card)."""
    from mechanist.signalling import named
    said = {}  # (sender cell, receiver cell) -> what the drawn steps between them name
    for e in edges:
        said.setdefault((_cell(e.get("source")), _cell(e.get("target"))), set()).update(named(str(e.get("via") or "")))
    drawn = {c for pair in said for c in pair}
    out = []
    for aid in wired:
        a = arms.get(aid) or {}
        for s in a.get("steps") or []:
            via = str(s.get("via") or "")
            pair = (_cell(s.get("source")), _cell(s.get("target")))
            route = re.split(r"\s*(?:→|->)\s*", via, maxsplit=1)
            names = set(named(via if pair[0] == pair[1] else route[1] if len(route) > 1 else "")) - {"JAK-STAT"}
            known = pair in said if pair[0] != pair[1] else pair[0] in drawn
            if not names or pair[1] not in CELLS or not known or said.get(pair):
                continue
            said.setdefault(pair, set()).update(names)
            out.append({**s, "arm": aid, "signalling_step": True,
                        "note": f"A step of arm {aid} ({a.get('title', '')}), which this circuit wires in; drawn because "
                                f"it names the signalling inside the receiving cell. {s.get('note') or ''}".strip()})
    return out


def spine(plan: dict, k: int) -> list[dict]:
    """Each reading as a circuit drawn as its spine: the cell-to-cell links from the driver, then one closing step
    from the final effector to the observed feature (when the reading names one). The steps inside each wired arm
    are kept as detail under that arm ('arm_steps'), except a step naming the signalling inside its receiving cell,
    which is drawn (_signalling_steps); parallel arms are a separate list ('parallel_arms'), not drawn. An arm is wired
    in when a drawn link ends at it or it is the driver or effector arm. A reading with no links falls back to its root
    arm's steps."""
    arms = {a["id"]: a for a in plan.get("arms") or [] if isinstance(a, dict) and a.get("id")}
    sup = lambda aid: f"{len(set((arms.get(aid) or {}).get('attempts') or []))} of {k}"  # noqa: E731
    out = []
    for r in sorted(plan.get("readings") or [], key=lambda x: x.get("rank") or 99):
        edges = []
        minority = []
        for ln in r.get("links") or []:
            st = dict(ln.get("step") or {})
            if not st:
                continue
            st.update(arm="link", link=[ln.get("from"), ln.get("to")])
            nb, v = ln.get("builders") or 1, ln.get("votes")
            if nb > 1 and v and v <= nb / 2:  # chosen by a minority of the builders: listed, not drawn
                minority.append(st)
                continue
            edges.append(st)
        # the chain starts with the driver arm's own steps and ends with the effector arm's (links join arms, so the
        # steps inside the first and last arm are part of the story, not detail)
        darm = str((r.get("driver") or {}).get("arm") or r.get("root") or "")
        earm = str((r.get("effector") or {}).get("arm") or "")
        if not edges:  # a reading with no voted links falls back to its driver and effector arms' own steps
            edges = [{**x, "arm": darm} for x in (arms.get(darm) or {}).get("steps") or []] + \
                    ([{**x, "arm": earm} for x in (arms.get(earm) or {}).get("steps") or []] if earm != darm else [])
        else:
            drawn = [x for st in edges for x in st.get("link") or []] + [darm, earm]
            edges += _signalling_steps(edges, arms, [a for a in dict.fromkeys(drawn) if a in arms])
        e = r.get("effector") or {}
        if e.get("cell") and e.get("what"):
            edges.append({"source": e.get("cell"), "target": str(e.get("feature") or "the observed lesion")[:80],
                          "via": "/".join(e.get("genes") or []), "status": "likely", "ids": [], "arm": "effector",
                          "note": str(e.get("what"))})
        wired = [a for a in r.get("arms") or [] if a in arms]
        par = [a for a in r.get("parallel") or [] if a in arms and a not in wired]
        edges, inside = _cell_level(_order(_fold_within(edges), r, arms))
        out.append({"rank": len(out) + 1, "title": r.get("title", ""), "summary": r.get("summary", ""),
                    "root": r.get("root", ""), "edges": edges, "links": r.get("links") or [],
                    "arms": [{"id": a, "title": arms[a].get("title", ""), "support": sup(a), "parallel": False} for a in wired],
                    "arm_steps": {a: arms[a].get("steps") or [] for a in wired}, "inside": inside,
                    "minority": [{"source": x.get("source"), "target": x.get("target"), "via": x.get("via"),
                                  "note": x.get("note", "")} for x in minority],
                    "parallel_arms": [{"id": a, "title": arms[a].get("title", ""), "support": sup(a),
                                       "steps": arms[a].get("steps") or []} for a in par],
                    "distinguishing": r.get("distinguishing", ""), "driver": r.get("driver") or {},
                    "effector": e, "support": f"{len(set(r.get('attempts') or []))} of {k}",
                    "loops": [], "phenotype": [p for p in r.get("produces") or [] if isinstance(p, dict)],
                    "predictions": [], "unused": [], "confidence": ""})
    return out


def text(plan: dict, k: int) -> str:
    """A readable account: arms with their support, then each reading."""
    arms = {a["id"]: a for a in plan.get("arms") or [] if isinstance(a, dict)}
    lines = ["ARMS"]
    for a in arms.values():
        lines.append(f"  {a['id']} [{len(set(a.get('attempts') or []))} of {k}] {a.get('title')}")
        for s in a.get("steps") or []:
            lines.append(f"      {s.get('source')} -> {s.get('target')} via {s.get('via')} [{s.get('status')}]")
    for r in sorted(plan.get("readings") or [], key=lambda x: x.get("rank") or 99):
        lines += ["", f"READING {r.get('rank')} [{len(set(r.get('attempts') or []))} of {k}]: {r.get('title')}",
                  f"  root: {r.get('root')} | arms: {', '.join(r.get('arms') or [])} | parallel: {', '.join(r.get('parallel') or []) or '-'}",
                  f"  {r.get('summary')}"]
        for ln in r.get("links") or []:
            s = ln.get("step") or {}
            lines.append(f"  link {ln.get('from')} -> {ln.get('to')} ({ln.get('relation')}): {s.get('source')} -> {s.get('target')} via {s.get('via')} [{s.get('status')}]")
        lines.append(f"  tells it apart: {r.get('distinguishing')}")
    if plan.get("other_arms"):
        lines += ["", "OTHER ARMS: " + ", ".join(map(str, plan["other_arms"]))]
    return "\n".join(lines)
