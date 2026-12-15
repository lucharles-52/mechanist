"""Build the standalone Mechanist site for a run from its outputs alone: one HTML file with four views (overview with
every circuit as an interactive ring figure, experiments, treatments, and the full reasoning record).

    python scripts/build_site.py RUN [--out FILE] [--portal]

RUN is the newest run folder; earlier stages are followed through the folders it was rerun from. --portal writes a
full HTML document with a link back to the study's Results page; without it the file is an artifact fragment."""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mechanist import agents, cellfig, live, mark, signalling, versions  # noqa: E402
from mechanist import investigate as inv
from mechanist.present import holds_in, load_run, panel_data, tissue_of  # noqa: E402
from mechanist.report import page_groups  # noqa: E402

TEMPLATE = ROOT / "src" / "mechanist" / "site_template.html"


def lst(x):
    if isinstance(x, list):
        return x
    try:
        return ast.literal_eval(x) if str(x).startswith("[") else []
    except (ValueError, SyntaxError):
        return []


def short_title(t: str) -> str:
    return re.split(r"[:(]", t)[0].strip()


def run_dirs(run: Path) -> list[Path]:
    """The run and each folder it was rerun from, newest first."""
    out, cur = [], run
    while cur is not None and cur not in out:
        out.append(cur)
        nxt = None
        ev = cur / "events.jsonl"
        if ev.exists():
            for line in ev.read_text().splitlines():
                r = json.loads(line)
                if r.get("action") == "inputs" and r.get("source"):
                    src = Path(r["source"])
                    nxt = src if src.is_absolute() else cur.parent.parent / src
        cur = nxt
    return out


SIMPLE = False  # --simple: draw the main path only (cellfig.main_path); every step stays in the list


def page_genes(circs: list[dict], th: dict, ex: dict) -> list[str]:
    """Gene symbols the page marks for the gene card on hover: those on the circuits' steps, the drug targets and the
    genes the experiments check. Only these are marked, so a word that looks like a symbol is never mistaken for one."""
    out: set[str] = set()
    for c in circs:
        for e in c.get("edges") or []:
            if isinstance(e, dict):
                out |= set(cellfig.genes_in(f"{e.get('source', '')} {e.get('target', '')} {e.get('via', '')}", 60))
    for t in th.get("targets") or []:
        out.add(str(t.get("gene") or ""))
        out |= {str(lk.get("gene") or "") for lk in t.get("lookups") or []}
    for h in th.get("hypotheses") or []:
        out.add(str(h.get("target") or ""))
    for x in ex.get("experiments") or []:
        out |= {str(g) for g in x.get("confirms") or []}
    sym = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)?")
    return sorted(g for g in out if sym.fullmatch(g) and len(g) >= 3 and g not in cellfig.NOT_GENE
                  and g not in {"GEO", "SRA", "TCGA", "PMID", "NCBI"})  # resource names, not genes


def mark_changes(run: Path, ctx: dict, circs: list[dict]) -> None:
    """In a version after the first, mark each step the version changed, so the figure can show it: "bench" or "refuted"
    (a submitted result shows it or argues against it), "new" (no step of the parent continues it), "regraded"."""
    v = versions.info(run)
    if v["version"] < 2 or not v.get("parent"):
        return
    try:
        parent_ctx, _ = load_run(run.parent / v["parent"])
    except Exception:  # noqa: BLE001 - no parent to compare with: nothing marked
        return
    by = {c.get("rank"): c for c in circs}
    for g in versions.diff(parent_ctx, ctx)["grades"]:
        edges = [e for e in (by.get(g["rank"]) or {}).get("edges") or [] if isinstance(e, dict)]
        if 0 < g["step"] <= len(edges):
            e = edges[g["step"] - 1]
            e["change"] = (g["to"] if g["to"] in ("bench", "refuted") else "new" if g["from"] == "new step" else "regraded")


def circuit_block(c: dict, groups: dict, orders: dict, samples, pdata) -> dict:
    """orders: tissue -> its groups in reading order ({None: ...} for a one-tissue run); a strip compares inside the
    tissue whose samples it measured (SPEC I4)."""
    fid = f"c{c['rank']}"
    edges = signalling.annotate([e for e in c.get("edges") or [] if isinstance(e, dict)])
    graph = cellfig.build_graph(edges, cellfig.main_path(c, edges) if SIMPLE else None)
    if not graph["ring"]:
        return {"svg": "", "steps": [], "cells": {}, "ends": {}}
    svg = cellfig.figure(graph, fid, short_title(c["title"]))
    arrows = graph["arrows"]
    k = iter(range(len(arrows)))
    svg = re.sub(r'<path d="([^"]+)"( fill="none" stroke="[^"]+"[^>]*marker-end="url\(#' + fid + r'-[a-z]+\)")>(<title>.*?</title>)</path>',
                 lambda m: (lambda i: f'<g class="arw" data-a="{i}"><path class="vis" d="{m.group(1)}"{m.group(2)}>{m.group(3)}</path>'
                            f'<path class="hit" d="{m.group(1)}"/></g>')(next(k)), svg, flags=re.S)
    icon_of = {n["icon"]: n["id"] for n in graph["ring"] if n["icon"]}
    pos = {}
    for m in re.finditer(r'<use href="#bio-([a-z_]+)" x="([\d.]+)" y="([\d.]+)" width="(\d+)"', svg):
        if m.group(1) in icon_of:
            pos[icon_of[m.group(1)]] = (float(m.group(2)) + int(m.group(4)) / 2, float(m.group(3)) + int(m.group(4)) / 2 + 12)
    for n in graph["ring"]:
        if n["id"].startswith("trigger:"):
            m = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="36"[^>]*/>\s*<text[^>]*>'
                          + re.escape(cellfig.esc(n["label"])[:18]), svg)
            if m:
                pos[n["id"]] = (float(m.group(1)) + float(m.group(3)) / 2, float(m.group(2)) + 18)
    label = {n["id"]: n["label"] for n in graph["ring"]}
    hits = "".join(f'<circle class="chit" data-c="{cid}" tabindex="0" role="button" aria-label="{cellfig.esc(label[cid])}" '
                   f'cx="{x:.1f}" cy="{y:.1f}" r="{40 if cid.startswith("trigger:") else 70}"/>'
                   f'<circle class="ring" data-c="{cid}" cx="{x:.1f}" cy="{y:.1f}" r="{44 if cid.startswith("trigger:") else 74}"/>'
                   for cid, (x, y) in pos.items())
    svg = svg.replace("</svg>", hits + "</svg>")
    steps = []
    for i, raw in enumerate(edges, 1):
        note = f"{raw['source']} → {raw['target']}"
        on_arrows = [j for j, a in enumerate(arrows) if any(n.startswith(note) for n in a["notes"])]
        on_cells = [] if on_arrows else [x for x in cellfig.cells_in(raw["source"]) if x in pos]
        ids = lst(raw.get("ids"))
        text = f"{raw['source']} {raw['target']} {raw.get('via', '')}"
        up = text.upper()
        want = {cellfig.norm(g) for g in cellfig.genes_in(text, 12)} | ({"TNFSF14"} if "LIGHT" in up else set()) | \
               ({"TNFRSF14"} if "HVEM" in up else set())
        cells_txt = [w for w in " ".join(cellfig.cells_in(raw["source"]) + cellfig.cells_in(raw["target"]))
                     .replace("_", " ").split() if len(w) > 2]
        strips, seen = [], set()
        for (rid, g, lin), vals in pdata.items():
            if rid not in ids or cellfig.norm(g) not in want or (g, lin) in seen:
                continue
            if cells_txt and not any(w in lin.lower() for w in cells_txt):
                continue
            seen.add((g, lin))
            tissue, gorder = tissue_of(vals, orders)
            own = {x for _, s in gorder for x in s}
            vals = {s: v for s, v in vals.items() if s in own}
            if not any(v is not None for v in vals.values()):  # nothing measured in this tissue's samples
                continue
            dz = gorder[0][0] + (f" ({tissue})" if tissue else "")
            h = holds_in(vals, gorder)
            n_case = len([x for x in gorder[0][1] if vals.get(x) is not None])
            other = [v for s, v in vals.items() if s not in gorder[0][1] and v is not None]
            up_ = bool(h) and other and all(vals[x] > max(other) for x in h)
            verdict = ((f"every {dz} sample above every comparator" if up_
                        else f"every {dz} sample below every comparator")
                       if h and len(h) == n_case else f"{len(h)} of {n_case} {dz} samples beyond the comparators"
                       if h else "overlaps the comparators")
            strips.append({"rid": rid, "gene": g, "lin": lin, "vals": vals, "verdict": verdict, "tissue": tissue})
        strips.sort(key=lambda s: (s["verdict"] == "overlaps the comparators", -max(v or 0 for v in s["vals"].values())))
        genes = [g for g in cellfig.genes_in(text, 8) if re.fullmatch(r"[A-Z0-9]{3,}[A-Z0-9-]*", g) and g not in samples]
        steps.append({"i": i, "source": raw["source"], "target": raw["target"], "via": raw.get("via", ""),
                      "status": raw.get("status", "speculative"), "note": raw.get("note", ""), "ids": ids,
                      "genes": genes, "arrows": on_arrows, "cells": on_cells, "strips": strips[:4],
                      "signalling": raw.get("signalling")})
    return {"svg": svg, "steps": steps, "ends": {i: [a["from"], a["to"]] for i, a in enumerate(arrows)},
            "cells": {n["id"]: {"label": n["label"], "sub": n["sub"]} for n in graph["ring"]}}


def full_record(dirs: list[Path], res: dict) -> list[list]:
    """The whole run in time order, nothing cut: every agent turn with the model's full reply (from the call cache), every
    tool call with its full arguments and result, and the harness's notes. Rows: [time, stage, who, kind, text, full,
    result id]. The transcript itself clips long lines, so the cache and the stage results are the sources of record."""
    def reply(key: str) -> str:
        for d in dirs:
            f = d / "llm_cache" / f"{key}.json"
            if f.exists():
                try:
                    return str(json.loads(f.read_text()).get("response") or "")
                except ValueError:
                    return ""
        return ""
    rows, seen = [], set()
    for d in reversed(dirs):  # the oldest folder first: a rerun folder repeats nothing it carried over
        tp = d / "transcript.jsonl"
        if not tp.exists():
            continue
        for line in tp.read_text().splitlines():
            t = json.loads(line)
            tag, kind = str(t.get("tag") or ""), t.get("kind", "")
            sig = (t.get("time"), t.get("role"), tag, t.get("text", "")[:80])
            if sig in seen:
                continue
            seen.add(sig)
            src = str(t.get("for") or tag) if kind == "result" else tag
            stage = re.sub(r"\d+$", "", src.split(":")[0]) if ":" in src else ("harness" if kind == "note" else "")
            if kind == "result":
                r = res.get(tag) or {}
                args = json.dumps(r.get("args"), ensure_ascii=False) if r else ""
                full = f"{r.get('tool', '')}({args})\n{r.get('summary') or ''}".strip() if r else t.get("text", "")
                rows.append([t["time"], stage, "tool", kind, t.get("text", ""), full, tag])
            else:
                full = reply(t["key"]) if t.get("key") else ""
                rows.append([t["time"], stage, t.get("role", ""), kind, t.get("text", ""),
                             full if full and full.strip() != t.get("text", "").strip() else "", ""])
    rows.sort(key=lambda r: r[0])
    return rows


def changes(run: Path, ctx: dict) -> dict | None:
    """In a version after the first: what changed from its parent (versions.diff), the refiner's account, the items."""
    v = versions.info(run)
    if v["version"] < 2:
        return None
    parent_ctx, _ = load_run(run.parent / v["parent"])
    rf = ctx.get("refine") or {}
    return {"diff": versions.diff(parent_ctx, ctx), "text": rf.get("changes", ""), "items": v["items"],
            "accounting": rf.get("accounting") or [], "parent_version": versions.number(run.parent / v["parent"])}


def novelty_data(nv: dict) -> dict | None:
    """Stage 10 for the page: the verdict and pitch, claims, each circuit as a whole, every piece with its search, and
    recent work. Papers carry PMID, year, title and the verbatim sentence the code checked; nothing else is added."""
    if not nv.get("pieces"):
        return None
    paper = lambda c: {k: c.get(k, "") for k in ("pmid", "year", "title", "quote", "context", "id")}  # noqa: E731
    return {"publishability": nv.get("publishability") or {}, "claims": nv.get("claims") or [],
            "circuits": [{**c, "closest_prior": [paper(x) for x in c.get("closest_prior") or []]}
                         for c in nv.get("circuits") or []],
            "pieces": [{"id": p["id"], "kind": p["kind"], "genes": p["genes"], "circuits": p["circuits"],
                        "query": p.get("query", ""), "hits": (p.get("sweep") or {}).get("hits"),
                        "sweep": (p.get("sweep") or {}).get("code_status", ""), "status": p["status"], "by": p.get("by", ""),
                        "note": p.get("note", ""), "flag": p.get("flag", ""), "searches": p.get("searches") or [],
                        "prior": [paper(x) for x in p.get("prior") or []]} for p in nv["pieces"]],
            "recent": [paper(x) for x in nv.get("recent") or []], "objections": nv.get("objections") or [],
            "dropped": len(nv.get("dropped") or []), "since": nv.get("since"), "terms": nv.get("disease_terms") or []}


def reviews(v) -> list[dict]:
    out = []
    for r in v or []:
        if not isinstance(r, dict):
            continue
        text = r.get("assessment") or ""
        if not text and r.get("depth"):
            text = " ".join(f"{d.get('link')}: {d.get('missing')}" for d in r["depth"] if isinstance(d, dict))
        raw = r.get("demands") if isinstance(r.get("demands"), list) else r.get("objections")
        dem = [d.get("text") if isinstance(d, dict) else str(d) for d in (raw if isinstance(raw, list) else [])]
        out.append({"verdict": r.get("verdict", ""), "attempt": r.get("attempt"), "text": text, "demands": dem})
    return out


def questions(qs) -> list[dict]:
    return [{k: q.get(k) for k in ("id", "kind", "text", "answer", "conclusion", "status")} | {"ids": lst(q.get("answer_ids")),
            "hyp": lst(q.get("hypothesis_ids")), "by": q.get("asked_by") or ""}
            for q in qs or []]


_HLABEL = re.compile(r"^H\d+[^:]{0,30}:\s*")
_STOPW = {"with", "from", "that", "this", "into", "than", "their", "which", "when", "only", "were", "been", "have", "does",
          "lesion", "lesions", "cells", "cell", "skin", "disease", "plausibly", "rather"}


def _words(t: str) -> set:
    return {w.rstrip("s") for w in re.findall(r"[a-z][a-z0-9]{2,}", str(t or "").lower())} - _STOPW


def probe_data(ctx: dict) -> dict:
    """How each candidate hypothesis was probed: the chase questions that name it, where it ended in the chase
    model's ranking (matched by shared words, left unmatched when no reading clearly wins), the PI's objections to the
    model, and the steps the dry-lab tests moved. Everything is read from the run; nothing is scored here."""
    cand = (ctx.get("candidates") or {}).get("hypotheses") or []
    ch = ctx.get("chase") or {}
    model = ch.get("model") or {}
    final = ([{"rank": 1, "title": model.get("title") or "", "confidence": model.get("confidence") or ""}] if model.get("title") else []) + [
        {"rank": a.get("rank"), "title": a.get("title") or "", "confidence": a.get("confidence") or ""}
        for a in model.get("alternatives") or []]
    fw = {f["rank"]: _words(f["title"]) for f in final}
    hyps = []
    for h in cand:
        hw = _words(_HLABEL.sub("", h.get("title") or "") + " " + str(h.get("summary") or "")[:300])
        sc = sorted(((len(w & hw) / max(1, len(w)), r) for r, w in fw.items()), reverse=True)
        fate = sc[0][1] if sc and sc[0][0] >= 0.15 and (len(sc) == 1 or sc[0][0] > sc[1][0]) else None
        hyps.append({"id": h.get("id"), "title": _HLABEL.sub("", h.get("title") or ""), "summary": h.get("summary") or "",
                     "nonmech": bool(h.get("non_mechanistic")), "withdrawn": bool(h.get("withdrawn")),
                     "preds": len(h.get("predictions") or []), "fate": fate,
                     "qs": [q["id"] for q in ch.get("questions") or [] if h.get("id") in (q.get("hypothesis_ids") or [])]})
    dl = ctx.get("drylab") or {}
    return {"hyps": hyps, "final": final,
            "objections": [{k: o.get(k) for k in ("id", "kind", "target", "text")} for o in ch.get("pi_objections") or []
                           if o.get("valid", True)],
            "moves": [{k: c.get(k) for k in ("circuit", "edge", "from", "to", "step", "rank_now")} for c in dl.get("changes") or []
                      if c.get("edge")],
            "rank_now": {str(c["circuit"]): c.get("rank_now") for c in dl.get("changes") or [] if c.get("rank_now")}}


def build(run: Path, portal: bool, human: bool = True, cache: Path | None = None) -> str:
    """The page's HTML. The prose caches and the build stamp (site/build.json, read by scripts/backupdate.py) go to
    RUN/site, or to `cache` for a preview, which then writes nothing into the run."""
    cache = cache or run / "site"
    from mechanist import build as one_build
    why = one_build.problem(run)  # SPEC S7: a page never shows stages made by two code trees
    if "more than one code tree" in why:
        raise SystemExit(f"{run.name} is not one clean build: {why}")
    ctx, res = load_run(run)
    dirs = run_dirs(run)
    groups = ctx["load"]["groups"]
    from mechanist.runner import RunConfig
    rcfg = RunConfig.from_yaml(run / "config.yaml")
    design = rcfg.design
    flat, tissue_groups = page_groups(ctx["load"], rcfg.disease)  # SPEC I4: tagged per tissue
    gorder = list(flat.items())
    case = gorder[0][0]
    orders = {t: list(d.items()) for t, d in tissue_groups.items()} or {None: gorder}
    samples = {x for _, v in gorder for x in v}
    circs = ctx["circuits"]["circuits"]
    pdata = panel_data(res)
    mark_changes(run, ctx, circs)
    blocks = [circuit_block(c, groups, orders, samples, pdata) for c in circs]
    keys = {n["icon"] for c in circs for n in cellfig.build_graph([e for e in c["edges"] if isinstance(e, dict)])["ring"]
            if n["icon"]}
    circuits = []
    attempts = (ctx.get("circuits") or {}).get("attempts") or []
    for c, b in zip(circs, blocks):
        cnt = {}
        for e in c.get("edges") or []:
            cnt[e.get("status")] = cnt.get(e.get("status"), 0) + 1
        ends = {k: c.get(k) or {} for k in ("driver", "effector")}
        circuits.append({"rank": c["rank"], "title": c["title"], "short": short_title(c["title"]), "support": c["support"],
                         "driver": str(ends["driver"].get("what") or ""),
                         "effector": " ".join(x for x in (str(ends["effector"].get("what") or ""),
                                                          f"({ends['effector']['feature']})" if ends["effector"].get("feature") else "") if x),
                         "contested": c.get("contested") or [],
                         "parallel": [{"title": a.get("title", ""), "support": a.get("support", "")} for a in c.get("parallel_arms") or []],
                         "summary": c.get("summary", ""), "status": cnt, "merged_from": c.get("merged_from") or [],
                         "steps": b["steps"], "cells": b["cells"], "ends": b["ends"], "has_fig": bool(b["svg"]),
                         # what the circuit's cells are doing; a circuit saved before the merge kept roles takes the
                         # roles its attempts agreed on (inv.voted_roles), as the circuits stage now does
                         "roles": [{k: r.get(k) for k in ("cell", "state", "role", "does", "status", "support", "ids")}
                                   for r in (c.get("roles") or inv.voted_roles(c, attempts))]})
    figs = "".join(f'<template id="fig-{c["rank"]}">{b["svg"]}</template>' for c, b in zip(circs, blocks) if b["svg"])
    cards = {(str(cc.get("rank")), str(k["step"])): k for cc in (ctx.get("cards") or {}).get("circuits") or [] for k in cc["cards"]}
    # stages after the circuits (cards, experiments) number steps as the circuits they were made from: a stage made
    # after these circuits by their own step numbers; one made before them (the circuits were redrawn later,
    # scripts/redraw.py) by the step each one continues ("card_step"; a step the redraw added has none)
    cdir = next((d for d in dirs if (d / "circuits.json").exists()), None)

    def older(stage: str) -> bool:
        sdir = next((d for d in dirs if (d / f"{stage}.json").exists()), None)
        return cdir is not None and sdir is not None and dirs.index(sdir) > dirs.index(cdir)
    cards_older = older("cards")
    for c, raw in zip(circuits, circs):
        edges = [e for e in raw.get("edges") or [] if isinstance(e, dict)]
        for st_ in c["steps"]:
            e = edges[st_["i"] - 1] if st_["i"] <= len(edges) else {}
            st_["card"] = cards.get((str(c["rank"]), str(e.get("card_step") if cards_older else st_["i"])))

    ex, th = ctx.get("experiment") or {}, ctx.get("therapy") or {}
    nv = ctx.get("novelty") or {}
    dl = ctx.get("drylab") or {}
    ms = {m["id"]: m for m in ex.get("missing_links") or th.get("missing_links") or []}
    if older("experiment" if ex.get("missing_links") else "therapy"):  # an open question names a step by its old number
        now = {int(c.get("rank") or 0): {e["card_step"]: i for i, e in enumerate(c.get("edges") or [], 1)
                                         if isinstance(e, dict) and e.get("card_step")} for c in circs}
        ms = {k: {**m, "edges": {str(r): now.get(int(r), {}).get(m.get("edge")) for r in m.get("circuits") or []}}
              for k, m in ms.items()}
    dossier = [{"id": i, "section": sec, "text": t}
               for i, sec, t in agents.run_items(ctx, design)]
    attempts = [{"attempt": a["attempt"], "circuits": [{"rank": c["rank"], "title": c["title"]} for c in a.get("circuits") or []]}
                for a in (ctx.get("circuits") or {}).get("attempts") or []]
    chase_q, check_q = questions((ctx.get("chase") or {}).get("questions")), questions((ctx.get("check") or {}).get("questions"))
    st = lambda k: ctx.get(k) or {}  # noqa: E731
    stages = [
        {"key": "dossier", "n": 1, "name": "Pathology dossier", "count": f"{len(dossier)} items", "reviews": reviews(st("dossier").get("reviews")),
         "asks": "What does the literature say this disease is, and how does it differ from each comparator?"},
        {"key": "check", "n": 2, "name": "Do we see the pathology?", "count": f"{len(check_q)} questions", "reviews": reviews(st("check").get("reviews")),
         "asks": "Is each dossier item present in this data, per sample and against the comparators? What is unexpected?"},
        {"key": "candidates", "n": 3, "name": "Candidate mechanisms", "count": f"{len(st('candidates').get('hypotheses') or [])} candidates",
         "reviews": reviews(st("candidates").get("reviews")),
         "asks": "Which mechanisms could produce the pathology, what does each explain, what would refute it?"},
        {"key": "chase", "n": 4, "name": "Chase", "count": f"{len(chase_q)} questions", "reviews": reviews(st("chase").get("pi_reviews")),
         "asks": "For each candidate: why here, what is it doing, what is upstream, how does it link to the disease?"},
        {"key": "linkage", "n": 5, "name": "Disease linkage", "count": f"{len(st('linkage').get('links') or [])} links",
         "reviews": reviews(st("linkage").get("reviews")), "asks": "What published work links each step to this disease or a related one?"},
        {"key": "circuits", "n": 6, "name": "Circuits", "count": f"{sum(len(a['circuits']) for a in attempts)} proposed, {len(circs)} after merging",
         "reviews": reviews(st("circuits").get("reviews")),
         "asks": "With the facts settled: which complete circuits could produce the disease as seen? Three attempts work blind, then merge."},
        *([{"key": "drylab", "n": "6a", "name": "Dry-lab completion",
            "count": f"{len(dl.get('readout') or [])} tests run",
            "reviews": reviews(dl.get("reviews")),
            "asks": "Which analyses of this dataset did the run name but not do? Run every one of them now."}]
          if dl.get("candidates") else []),
        *([{"key": "refine", "n": "R", "name": "Refining after new input",
             "count": f"{len((ctx.get('refine') or {}).get('items') or [])} items",
             "reviews": reviews(st("refine").get("reviews")),
             "asks": "How does what came back from the bench and the scientists change the circuits?"}]
          if ctx.get("refine") else []),
        {"key": "experiment", "n": 7, "name": "Experiments", "count": f"{len(ex.get('experiments') or [])} experiments",
         "reviews": reviews(ex.get("reviews")), "asks": "What would show whether each circuit is true?"},
        {"key": "therapy", "n": 8, "name": "Treatments", "count": f"{len(th.get('hypotheses') or [])} drugs", "reviews": reviews(th.get("reviews")),
         "asks": "Which drugs act on the circuits, how sure is each to break them, what does each depend on?"},
        *([{"key": "novelty", "n": 9, "name": "What is new", "count": f"{len(nv.get('claims') or [])} claims",
            "reviews": reviews(nv.get("reviews")),
            "asks": "Which pieces of the circuits are already published, is each circuit new as a whole, and what could be published?"}]
          if nv.get("pieces") else []),
    ]
    record = {"drylab": [{k: a.get(k) for k in ("test", "question", "verdict", "finding", "tests", "bears_on", "ids", "strength",
                                                       "weak_because")}
                         for a in dl.get("readout") or []],
              "drylab_not": [{"id": x["id"], "why": x["why"], "text": next((c["text"] for c in dl.get("candidates") or []
                                                                         if c["id"] == x["id"]), "")}
                             for x in dl.get("not_in_data") or []],
              "dossier": dossier, "check": {"summary": st("check").get("summary"), "questions": check_q},
              "candidates": [{k: h.get(k) for k in ("id", "title", "summary")} for h in st("candidates").get("hypotheses") or []],
              "chase": chase_q, "linkage": [{"link": x.get("link"), "suggests": x.get("suggests")} for x in st("linkage").get("links") or []],
              "attempts": attempts, "ranking": st("circuits").get("ranking", ""), "probe": probe_data(ctx)}
    results = {rid: {"tool": r.get("tool"), "args": json.dumps(r.get("args"), ensure_ascii=False),
                     "summary": r.get("summary") or ""} for rid, r in res.items()}

    # correspondence of the experiment and treatment stages, from the newest run that made each
    chat, have = [], set()
    for d in dirs:
        tp = d / "transcript.jsonl"
        if not tp.exists():
            continue
        rows = []
        for line in tp.read_text().splitlines():
            t = json.loads(line)
            tag = str(t.get("tag", ""))
            stg = ("therapy" if tag.startswith("therapy") else "experiment" if tag.startswith("experiment")
                   else "novelty" if tag.startswith("novelty") else "")
            if t["role"] == "tool" or not stg or stg in have:
                continue
            rows.append({"stage": stg, "role": t["role"], "time": t["time"][11:16], "text": t["text"]})
        have |= {r["stage"] for r in rows}
        chat += rows
    gates = 0
    for d in dirs:
        ev = d / "events.jsonl"
        if ev.exists():
            gates += sum(1 for line in ev.read_text().splitlines() if '"action": "pi_gate"' in line)

    page = {}
    for d in dirs:
        p = d / "interpretation" / "interpretation.json"
        if p.exists():
            page = json.loads(p.read_text())
            break
    data = {"page": {k: page.get(k) for k in ("question", "answer", "points")}, "groups": dict(gorder), "tissue_groups": tissue_groups, "case": case,
            "circuits": circuits, "experiments": ex.get("experiments") or [], "programmes": ex.get("programmes") or [],
            "not_testable": ex.get("not_testable") or [],
            # what the dry-lab stage settled shows beside what the experimentalist answered in the data
            "answered": (dl.get("readout") or []) + (ex.get("answered_in_data") or []),
            "therapy": th.get("hypotheses") or [], "missing": ms, "novelty": novelty_data(nv),
            "ruled_out": {k: (ctx.get("ruled_out") or {}).get(k) or [] for k in ("items", "entries", "answers", "whats_new")},
            "considered": th.get("considered") or [], "trace": full_record(dirs, res), "design": design,
            "version": versions.info(run), "family": versions.family(run), "done": ex.get("done") or [], "chat": live.thread(run),
            "changes": changes(run, ctx), "portal": versions.portal_names(rcfg),
            "stages": stages, "record": record, "results": results, "chat": chat,
            "builders": (((ctx.get("circuits") or {}).get("synthesis") or {}).get("votes") or {}).get("builders", 1),
            "code": code_of(dirs),
            "genes": page_genes(circs, th, ex),
            "counts": {"tools": len(res), "lit": sum(1 for r in res.values() if r.get("tool") == "literature_search"),
                       "gates": gates, "attempts": len(attempts) or 1},
            "runline": " · ".join(d.name for d in dirs)}
    if human:
        plain = plain_circuits(circs, rcfg, run, cache)
        for c in circuits:
            if plain.get(c["rank"]):
                c["plain"] = plain[c["rank"]]
        rep = humanize(data, run, cache)
        print(f"prose: rewrote {rep['rewritten']} of {rep['passages']} passages; everwrite checker strong findings "
              f"{rep['strong_before']} -> {rep['strong_after']}, weak {rep['weak_before']} -> {rep['weak_after']}")
        hz = rep["humanizer"]
        print(f"prose: charles-humanizer check {'passes' if hz['passes'] else 'FAILS'}: "
              f"{hz['failing_passages']} of {hz['passages']} passages still fail (were {hz['failing_before']})"
              + (f"; {hz['strong']}" if hz["strong"] else ""))
        data["prose"] = {k: rep[k] for k in ("passages", "rewritten", "strong_before", "strong_after", "weak_before", "weak_after")}
        data["prose"]["humanizer_passes"] = hz["passes"]
    an = run / "site" / "analyses.json"  # the per-sample values behind each comparison row, drawn as a figure (10 Dec 2026)
    if an.exists():
        from mechanist import figlayer
        fl = figlayer.attach(data, json.loads(an.read_text()))
        print(f"page: {fl['figures']} of {fl['rows']} comparison rows drawn from per-sample values")
    from mechanist import charles_check  # the humanizer's mechanical pass on every string Mechanist wrote (9 Dec 2026)
    data = charles_check.hygiene_data(data)
    verdict = charles_check.page_verdict(data)
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "humanizer_verdict.json").write_text(json.dumps(verdict, indent=1, ensure_ascii=False))
    print(f"page: charles-humanizer verdict {'passes' if verdict['passes'] else 'FAILS'}: {verdict['failing']} of "
          f"{verdict['strings']} authored strings with a strong finding {verdict['by_category'] or ''} "
          "(quotes, paper titles and the raw run record are kept verbatim and not judged)")
    study = ctx["load"].get("study", "")
    head = (f"{esc(study)} · {esc(', '.join(g for g, _ in gorder))}" + ("" if portal else " · mockup"))
    from mechanist import code_stamp, stage_versions
    cache.mkdir(parents=True, exist_ok=True)  # which page builder made this page (scripts/backupdate.py)
    (cache / "build.json").write_text(json.dumps({"site_version": stage_versions.SITE_VERSION,
                                                  "code": code_stamp()}, indent=1))
    tpl = TEMPLATE.read_text()
    out = (tpl.replace("<!--SPRITE-->", cellfig.icon_defs(keys)).replace("<!--FIGS-->", figs)
           .replace("<!--RUNNINGHEAD-->", head).replace("<!--MARK-->", mark.svg())
           .replace("<!--FAVICON-->", mark.favicon_link()).replace("<!--STUDY-->", esc(study))
           .replace("<!--BACK-->", ('<a class="back" href="../index.html">Study results</a>' if portal else "")
                    + (' <a class="back" href="analyses.html">Analyses</a>' if (run / "site" / "analyses.html").exists() else ""))
           .replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    if portal:
        out = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
               + out.replace("<!--BODY-->", "</head><body>", 1) + "</body></html>")
    else:
        out = out.replace("<!--BODY-->", "", 1)
    return charles_check.hygiene_html(out)  # figure labels and template text; script, style, quotes untouched


# reader-facing prose: rewritten to read as a scientist wrote it (agents.HUMANIZE_SYSTEM), kept only when every number,
# name and id survives (present.plain_check). The reasoning record and the correspondence stay as the agents wrote them.
PROSE = {"page": ("answer", "question"), "points": ("text",), "circuit": ("summary",), "step": ("note",),
         "experiment": ("title", "shows", "adds", "refutes_if", "caveat", "feasibility", "rna_vs_protein"),
         "prediction": ("why",), "programme": ("claim",), "seqstep": ("why_now", "if_yes", "if_no", "adapt"),
         "drug": ("breaks", "rationale"), "not_testable": ("why",),
         "card": ("effect", "follows", "leads_to", "must_hold")}


def _prose_slots(data: dict):
    """(dict, key) for every reader-facing prose field of the site's data."""
    yield from ((data["page"], k) for k in PROSE["page"])
    yield from ((x, k) for x in data["page"].get("points") or [] for k in PROSE["points"])
    for c in data["circuits"]:
        yield from ((c, k) for k in PROSE["circuit"])
        yield from ((st, k) for st in c["steps"] for k in PROSE["step"])
        for st in c["steps"]:
            if st.get("card"):
                yield from ((st["card"], k) for k in PROSE["card"])
                yield from ((x, "claim") for x in st["card"]["literature"])
                if st["card"]["seen_here"]["text"]:
                    yield st["card"]["seen_here"], "text"
    for e in data["experiments"]:
        yield from ((e, k) for k in PROSE["experiment"])
        yield from ((p, k) for p in e.get("predictions") or [] for k in PROSE["prediction"])
    for pr in data["programmes"]:
        yield from ((pr, k) for k in PROSE["programme"])
        yield from ((st, k) for st in pr.get("sequence") or [] for k in PROSE["seqstep"])
    yield from ((d, k) for d in data["therapy"] for k in PROSE["drug"])
    yield from ((x, k) for x in data["not_testable"] for k in PROSE["not_testable"])


def _strong(text: str) -> list[dict]:
    """Strong findings for one passage from both checkers (mechanist.charles_check.strong_all)."""
    from mechanist import charles_check
    return charles_check.strong_all(text)


def _record_slots(data: dict):
    """(container, key) for the reasoning record and the correspondence: every passage a reader sees there."""
    for st in data["stages"]:
        for r in st["reviews"]:
            yield r, "text"
            yield from ((r["demands"], i) for i in range(len(r["demands"])))
    rec = data["record"]
    yield from ((x, "text") for x in rec["dossier"])
    for k in ("expected_present", "expected_absent", "unexpected"):
        yield from ((x, f) for x in (rec["check"].get("summary") or {}).get(k) or [] for f in ("text", "why", "checks"))
    yield from ((q, f) for q in rec["check"]["questions"] + rec["chase"] for f in ("text", "answer"))
    yield from ((x, f) for x in rec["candidates"] for f in ("title", "summary"))
    yield from ((x, "suggests") for x in rec["linkage"])
    yield rec, "ranking"
    for m in data["chat"]:  # a letter's prose only: not its verdict word, plan line or tool call
        t = m["text"]
        if t.startswith(("ANSWER", "PLAN")):
            continue
        v = re.match(r"VERDICT \w+:\s*", t)
        if v:
            m["head"], m["text"] = t[:v.end()], t[v.end():]
        elif " → " in t:
            m["text"], m["call"] = t.split(" → ", 1)
        yield m, "text"


def rewrite(texts: list[str], run: Path, cache_dir: Path, known=()) -> tuple[dict[str, str], dict]:
    """Rewrite passages so they read as a scientist wrote them, in two passes: the humanize prompt (humanizer +
    everwrite rules), then the everwrite checker (tells.py) on every passage, with a targeted fix for any passage that
    still has a strong finding. A rewrite is kept only when present.plain_check passes against the original.
    Returns {original: rewrite} and a report."""
    import hashlib
    from concurrent.futures import ThreadPoolExecutor

    from mechanist import present, tells
    from mechanist.llm import LLMConfig, LoggedLLM, make_backend, parse_json
    from mechanist.runner import RunConfig
    orig = sorted({t.strip() for t in texts if isinstance(t, str) and len(t.strip()) >= 40})
    cache_dir.mkdir(parents=True, exist_ok=True)
    cfg = RunConfig.from_yaml(run / "config.yaml")  # the run's own backend and accounts (subscription seats)
    lc = LLMConfig.model_validate({**cfg.llm.model_dump(), "model": "sonnet", "thread_model": "", "effort": "medium"})
    (cache_dir / "humanize_calls").mkdir(parents=True, exist_ok=True)
    llm = LoggedLLM(make_backend(lc), cache_dir / "humanize_calls")
    # pass 1: the humanize prompt
    new = present.plain_pass(cache_dir, orig, llm=llm, system=agents.HUMANIZE_SYSTEM,
                             cache="humanized_v3.json", tag="humanize", batch_chars=6000)
    cur = {t: new.get(t, t) for t in orig}
    # refused rewrites: re-check with the study's own names allowed, then one retry that names what went wrong
    known = frozenset(known)
    p1 = json.loads((cache_dir / "humanized_v3.json").read_text())
    hk = lambda t: hashlib.sha256(t.encode()).hexdigest()[:20]  # noqa: E731
    retry = []
    for o in orig:
        r = p1.get(hk(o)) or {}
        if cur[o] == o and r.get("text"):
            why = present.plain_check(o, r["text"], known)
            if not why:
                cur[o] = r["text"]
            elif re.match(r"(numbers|names|ids) changed", why):
                retry.append((o, why))
    rpath = cache_dir / "humanized_retry.json"
    rdone = json.loads(rpath.read_text()) if rpath.exists() else {}
    todo = [(o, w) for o, w in retry if hk(o) not in rdone]
    if todo:
        def again(batch):
            body = "\n\n".join(f"### n={i}\nYour last rewrite was refused ({w}); keep those exactly.\n{o}"
                                 for i, (o, w) in enumerate(batch))
            try:
                items = {int(x.get("n", -1)): str(x.get("text", "")).strip() for x in
                         (parse_json(llm.complete("humanize_retry", agents.HUMANIZE_SYSTEM, body)) or {}).get("items") or []
                         if isinstance(x, dict)}
            except Exception as exc:  # noqa: BLE001
                return [(o, {"ok": False, "why": str(exc)[:200]}) for o, _w in batch]
            return [(o, {"ok": bool(items.get(i)), "text": items.get(i, "")}) for i, (o, _w) in enumerate(batch)]
        with ThreadPoolExecutor(4) as ex:
            for res in ex.map(again, [todo[i:i + 8] for i in range(0, len(todo), 8)]):
                for o, r in res:
                    rdone[hk(o)] = r
        rpath.write_text(json.dumps(rdone, indent=1, ensure_ascii=False))
    for o, _w in retry:
        r = rdone.get(hk(o)) or {}
        if r.get("ok") and not present.plain_check(o, r["text"], known):
            cur[o] = r["text"]
    # pass 2: everything the checker still flags, with its findings, fixed and checked against the original
    path = cache_dir / "humanized_fix.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    todo = [(t, _strong(t)) for t in cur.values() if _strong(t) and hk(t) not in done]
    batches = [todo[i:i + 12] for i in range(0, len(todo), 12)]

    def one(batch):
        body = "\n\n".join(f"### n={i}\nFindings: " + "; ".join(f"{h['category']}: {h['match']}: {h['hint']}" for h in hits)
                           + f"\n{t}" for i, (t, hits) in enumerate(batch))
        try:
            items = {int(x.get("n", -1)): str(x.get("text", "")).strip() for x in
                     (parse_json(llm.complete("humanize_fix", agents.HUMANIZE_FIX_SYSTEM, body)) or {}).get("items") or []
                     if isinstance(x, dict)}
        except Exception as exc:  # noqa: BLE001 - a failed batch keeps the pass-1 text
            return [(t, {"ok": False, "why": str(exc)[:200]}) for t, _h in batch]
        return [(t, {"ok": bool(items.get(i)), "text": items.get(i, "")}) for i, (t, _h) in enumerate(batch)]
    if batches:
        with ThreadPoolExecutor(4) as ex:
            for res in ex.map(one, batches):
                for t, r in res:
                    done[hk(t)] = r
        path.write_text(json.dumps(done, indent=1, ensure_ascii=False))
    def apply(done):
        for o, t in list(cur.items()):
            r = done.get(hk(t))
            if r and r.get("ok") and not present.plain_check(o, r["text"], known) and len(_strong(r["text"])) < len(_strong(t)):
                cur[o] = r["text"]
    apply(done)
    # one more round for what still fails (a fix can clear one finding and leave another)
    path2 = cache_dir / "humanized_fix2.json"
    done2 = json.loads(path2.read_text()) if path2.exists() else {}
    todo = [(t, _strong(t)) for t in cur.values() if _strong(t) and hk(t) not in done2]
    if todo:
        with ThreadPoolExecutor(4) as ex:
            for res in ex.map(one, [todo[i:i + 12] for i in range(0, len(todo), 12)]):
                for t, r in res:
                    done2[hk(t)] = r
        path2.write_text(json.dumps(done2, indent=1, ensure_ascii=False))
    apply(done2)
    # the skill's last pass is mechanical hygiene: an en dash inside a range or a compound survives the model fixes,
    # because those keep numbers and names exactly. Between numbers it becomes " to ", between words a hyphen.
    from mechanist import charles_check
    for o, t in list(cur.items()):
        cur[o] = charles_check.hygiene(t)  # characters swapped only: no name or number is added or lost
    count = lambda ts, sev: sum(1 for t in ts for h in tells.check_text(t)[0] if h["severity"] == sev)  # noqa: E731
    report = {"passages": len(orig), "rewritten": sum(1 for o in orig if cur[o] != o),
              "strong_before": count(orig, "strong"), "strong_after": count(cur.values(), "strong"),
              "weak_before": count(orig, "weak"), "weak_after": count(cur.values(), "weak")}
    from mechanist import charles_check  # the charles-humanizer verdict on the prose as shown (9 Dec 2026)
    final = [cur[o] for o in orig]
    report["humanizer"] = charles_check.check_document(final)
    report["humanizer"]["failing_before"] = sum(1 for o in orig if charles_check.strong(o))
    return cur, report


def humanize(data: dict, run: Path, cache_dir: Path) -> dict:
    """Every passage a reader sees, on every page, rewritten in place (see rewrite)."""
    slots = [(c, k) for c, k in list(_prose_slots(data)) + list(_record_slots(data))
             if isinstance(c[k] if isinstance(c, list) else c.get(k), str)]
    known = set(data["groups"]) | {w for g in data["groups"] for w in re.split(r"[_\W]+", g) if w}
    m, report = rewrite([c[k] for c, k in slots], run, cache_dir, known)
    for c, k in slots:
        t = c[k].strip()
        if m.get(t):
            c[k] = m[t]
    (cache_dir / "prose_report.json").write_text(json.dumps(report, indent=1))
    return report


# each circuit told in plain words (agents.CIRCUIT_PLAIN_SYSTEM): a one-line gist and a short numbered story. Kept only
# when every gene-like name it uses is in the circuit itself, so the retelling cannot add a molecule.
_NAME = re.compile(r"\b[A-Z][A-Z0-9]*[0-9A-Z]{2,}(?:-[A-Z0-9]+)?\b")
_COMMON = {"DNA", "RNA", "PI", "JSON"}


def plain_circuits(circs: list[dict], rcfg, run: Path, cache_dir: Path) -> dict[int, dict]:
    """{rank: {"gist", "story"}} for every circuit; cached by the circuit's content."""
    import hashlib
    from concurrent.futures import ThreadPoolExecutor

    from mechanist.llm import LLMConfig, LoggedLLM, make_backend, parse_json
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "plain_circuits_v2.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    lc = LLMConfig.model_validate({**rcfg.llm.model_dump(), "model": "sonnet", "thread_model": "", "effort": "medium"})
    (cache_dir / "plain_calls").mkdir(parents=True, exist_ok=True)
    llm = LoggedLLM(make_backend(lc), cache_dir / "plain_calls")

    def material(c: dict) -> str:
        steps = "\n".join(f"{i}. {e.get('source')} -> {e.get('target')} via {e.get('via', '')} [{e.get('status', '')}]"
                          + (f" ({e['note']})" if e.get("note") else "")
                          for i, e in enumerate((e for e in c.get("edges") or [] if isinstance(e, dict)), 1))
        ph = c.get("phenotype") if isinstance(c.get("phenotype"), list) else []
        prod = "; ".join(str(x.get("how") or "") if isinstance(x, dict) else str(x) for x in ph)[:2500]
        return (f"DISEASE FEATURES TO REACH: {rcfg.disease_phenotype or '(not given)'}\n\nTITLE: {c.get('title', '')}\n\n"
                f"SUMMARY: {c.get('summary', '')}\n\nWHAT STARTS IT: {c.get('root', '')}\n\n"
                + (f"HOW IT PRODUCES THE DISEASE: {prod}\n\n" if prod else "") + f"STEPS:\n{steps}")

    def one(c: dict):
        body = material(c)
        key = hashlib.sha256(body.encode()).hexdigest()[:16]
        if key in cache:
            return c["rank"], cache[key]
        allowed = {m.upper() for m in _NAME.findall(body)} | _COMMON
        for attempt in range(2):
            r = parse_json(llm.complete(f"plain_circuit{c['rank']}" + ("_retry" if attempt else ""),
                                        agents.CIRCUIT_PLAIN_SYSTEM, body)) or {}
            gist, story = str(r.get("gist") or "").strip(), [str(x).strip() for x in r.get("story") or [] if str(x).strip()]
            driver, effector = str(r.get("driver") or "").strip(), str(r.get("effector") or "").strip()
            text = " ".join([gist, driver, effector, *story])
            extra = {m for m in _NAME.findall(text) if m.upper() not in allowed}
            if (gist and driver and effector and 2 <= len(story) <= 7 and not extra
                    and not any(ch in text for ch in "—–%")):
                out = {"gist": gist, "driver": driver, "effector": effector, "story": story}
                cache[key] = out
                return c["rank"], out
            print(f"plain: circuit {c['rank']} rejected ({'names ' + ', '.join(sorted(extra)) if extra else 'shape'})")
        return c["rank"], None

    with ThreadPoolExecutor(4) as ex:
        res = dict(ex.map(one, circs))
    path.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
    return {k: v for k, v in res.items() if v}


def code_of(dirs: list[Path]) -> dict:
    """The version stamp of the run and of every partial rerun it was built from (newest first)."""
    out = []
    for d in dirs:
        f = d / "code.json"
        out.append({"run": d.name, **(json.loads(f.read_text()) if f.exists() else {"version": "before 0.4"})})
    from mechanist import __version__, code_stamp
    site = code_stamp()
    from mechanist import build as one_build  # SPEC S7: "" for one clean build, else why not (a run from before S7)
    why = one_build.problem(dirs[0]) if dirs else ""
    return {"runs": out, "version": out[0].get("version") if out else "?", "site": site, "build": why}


def esc(x) -> str:
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--out")
    ap.add_argument("--portal", action="store_true")
    ap.add_argument("--no-humanize", action="store_true", help="skip the prose pass (no model calls)")
    ap.add_argument("--simple", action="store_true", help="draw each circuit's main path only (experimental)")
    ap.add_argument("--cache", help="a preview: prose caches and the build stamp go here (copy RUN/site's caches in to "
                    "reuse them); nothing is written into the run")
    a = ap.parse_args()
    SIMPLE = a.simple
    run = Path(a.run)
    html = build(run, a.portal, not a.no_humanize, Path(a.cache) if a.cache else None)
    out = Path(a.out) if a.out else run / ("site" if a.portal else "site_artifact") / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print("wrote", out, len(html) // 1024, "KB")
