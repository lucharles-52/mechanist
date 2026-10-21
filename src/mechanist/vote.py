"""Circuits by voting on structured attempts (experimental, 2026-10-21).

The attempts give every edge in a structured form (kind, sender, signal, receiver, receptor, response; config
structured_edges), so no curator has to match free text:

1. code: each attempt's signal edges become exact keys (sender cell type, receiver cell type, ligand gene); a key found
   in two or more attempts is a recurring link, the same bar as a key player everywhere else; recurring state and
   within-cell edges are kept too;
2. builder (model, n times independently): wires the recurring links into readings with a driver and a final effector
   (mechanist.synthesis.build);
3. code: votes on the builders' lead links; the lead is the builder run closest to the majority, so it is one
   coherent reading, and each of its links carries how many builder runs and attempts chose it.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from mechanist import synthesis

ORDER = ["speculative", "analogy", "likely", "observed", "bench"]


def _lin(tb, name) -> str:
    return synthesis._lineage(tb, name) or str(name or "").strip()


def attempt_keys(tb, attempt: dict) -> tuple[dict, dict]:
    """{key: edge} for one attempt's signal edges and {(cell, kind, genes): edge} for its state and within edges."""
    sig, other = {}, {}
    for c in attempt.get("circuits") or []:
        for e in c.get("edges") or []:
            kind = str(e.get("kind") or "")
            s, r = _lin(tb, e.get("sender")), _lin(tb, e.get("receiver"))
            if kind == "signal" and s and r:
                for g in [str(x).upper() for x in e.get("signal") or []][:3]:
                    sig.setdefault((s, r, g), e)
            elif kind in ("state", "within") and s:
                genes = tuple(sorted(str(x).upper() for x in (e.get("response") or e.get("signal") or [])[:4]))
                if genes:
                    other.setdefault((s, kind, genes), e)
    return sig, other


def recurring(tb, attempts: list[dict]) -> tuple[list[dict], dict, dict]:
    """The arms the builder gets: every link (and state) found in two or more attempts."""
    per = [attempt_keys(tb, a) for a in attempts]
    sig_n, oth_n = Counter(), Counter()
    sig_at: dict = {}
    oth_at: dict = {}
    for k, (sig, oth) in enumerate(per, 1):
        for key in sig:
            sig_n[key] += 1
            sig_at.setdefault(key, []).append(k)
        for key in oth:
            oth_n[key] += 1
            oth_at.setdefault(key, []).append(k)
    arms, i = [], 0
    # one arm per (sender, receiver, ligand); its step is the most-tagged wording among the attempts that gave it
    for key, n in sorted(sig_n.items(), key=lambda kv: (-kv[1], kv[0])):
        if n < 2:
            continue
        s, r, g = key
        eds = [p[0][key] for p in per if key in p[0]]
        e = max(eds, key=lambda x: ORDER.index(x.get("status")) if x.get("status") in ORDER else 0)
        i += 1
        arms.append({"id": f"V{i}", "title": f"{s} {g} -> {r} {'/'.join(e.get('receptor') or [])}".strip(),
                     "cells": [s, r], "attempts": sig_at[key],
                     "steps": [{"source": s, "target": r, "status": e.get("status", "speculative"),
                                "via": " → ".join(x for x in ("/".join(e.get("signal") or []), "/".join(e.get("receptor") or []),
                                                              "/".join(e.get("response") or [])) if x),
                                "ids": e.get("ids") or [], "note": str(e.get("note") or "")[:300]}]})
    for key, n in sorted(oth_n.items(), key=lambda kv: (-kv[1], kv[0])):
        if n < 2:
            continue
        cell, kind, genes = key
        e = [p[1][key] for p in per if key in p[1]][0]
        i += 1
        arms.append({"id": f"V{i}", "title": f"{cell}: {kind} {'/'.join(genes)}", "cells": [cell], "attempts": oth_at[key],
                     "steps": [{"source": cell, "target": cell, "status": e.get("status", "speculative"),
                                "via": f"{kind}: {'/'.join(genes)}", "ids": e.get("ids") or [],
                                "note": str(e.get("source") or "") + " " + str(e.get("note") or "")[:250]}]})
    stats = {"attempts": len(attempts), "signal_keys": len(sig_n), "recurring_signal": sum(v >= 2 for v in sig_n.values()),
             "single_attempt_signal": sum(v == 1 for v in sig_n.values()), "state_keys": len(oth_n),
             "recurring_state": sum(v >= 2 for v in oth_n.values())}
    return arms, stats, {f"{a}|{b}|{c}": n for (a, b, c), n in sig_n.items()}


def lead_keys(tb, readings: list[dict]) -> set:
    if not readings:
        return set()
    return {(_lin(tb, ln.get("sender")), _lin(tb, ln.get("receiver")), str(g).upper())
            for ln in readings[0].get("links") or [] for g in (ln.get("signal") or [])[:3]}


def run(llm, tb, phenotype: str, items: str, attempts: list[dict], n: int = 5, log=print) -> dict:
    arms, stats, attempt_votes = recurring(tb, attempts)
    log(f"attempts: {stats}")
    if not arms:
        return {"circuits": [], "vote": {"stats": stats}}
    lineages = sorted(str(x) for x in tb.cells.obs.lineage.unique())
    k = len(attempts)
    with ThreadPoolExecutor(max_workers=n) as ex:
        runs = list(ex.map(lambda j: synthesis.build(llm, f"vote:build{j}", phenotype, items, lineages, arms, k),
                           range(1, n + 1)))
    ks = [lead_keys(tb, r) for r in runs]
    cnt = Counter(x for s in ks for x in s)
    major = {x for x, v in cnt.items() if v > n / 2}
    jac = lambda a, b: len(a & b) / max(1, len(a | b))  # noqa: E731
    best = max(range(n), key=lambda j: (jac(ks[j], major), len(ks[j])))
    log(f"builders: lead links {[len(s) for s in ks]}; majority {len(major)}; lead taken from builder {best + 1}")
    chosen = runs[best]
    checks = {(r.get("rank"), i): synthesis.check_link(tb, ln) for r in chosen for i, ln in enumerate(r.get("links") or [], 1)}
    pairs = {(r.get("rank"), i): synthesis.kb_pair(tb, ln) for r in chosen for i, ln in enumerate(r.get("links") or [], 1)}
    circuits = []
    for r in chosen:
        edges = []
        for i, ln in enumerate(r.get("links") or [], 1):
            c, pr = checks[(r.get("rank"), i)], pairs[(r.get("rank"), i)]
            key_votes = [cnt.get((_lin(tb, ln.get("sender")), _lin(tb, ln.get("receiver")), str(g).upper()), 0)
                         for g in (ln.get("signal") or [])[:3]] or [0]
            att = max([attempt_votes.get(f"{_lin(tb, ln.get('sender'))}|{_lin(tb, ln.get('receiver'))}|{str(g).upper()}", 0)
                       for g in (ln.get("signal") or [])[:3]] or [0])
            edges.append({"source": ln.get("sender"), "target": ln.get("receiver"),
                          "via": " → ".join(x for x in ("/".join(ln.get("signal") or []), "/".join(ln.get("receptor") or []),
                                                        "/".join(ln.get("response") or [])) if x),
                          "status": "likely" if c.get("legs") == 3 else "speculative", "ids": [],
                          "note": f"{ln.get('why', '')} Chosen by {max(key_votes)} of {n} builder runs; in {att} of {k} "
                                  f"attempts. Data {c.get('verdict')}; {pr}."})
        e = r.get("effector") or {}
        if e.get("cell") and e.get("what"):
            edges.append({"source": e.get("cell"), "target": str(e.get("feature") or "the observed lesion")[:80],
                          "via": "/".join(e.get("genes") or []), "status": "likely", "ids": [], "note": str(e.get("what"))})
        circuits.append({"rank": r.get("rank") or len(circuits) + 1, "title": r.get("title", ""), "summary": r.get("summary", ""),
                         "root": str((r.get("driver") or {}).get("what") or r.get("root") or ""), "edges": edges,
                         "phenotype": [p for p in r.get("produces") or [] if isinstance(p, dict)],
                         "driver": r.get("driver") or {}, "effector": e,
                         "support": f"lead in builder {best + 1}; {len(major)} majority links",
                         "votes": {f"{a}|{b}|{g}": v for (a, b, g), v in cnt.items()}})
    return {"circuits": circuits,
            "vote": {"stats": stats, "attempt_votes": attempt_votes, "arms": arms, "builder_runs": runs,
                     "builder_votes": {f"{a}|{b}|{g}": v for (a, b, g), v in cnt.items()}, "majority": sorted(map(list, major)),
                     "lead_from": best + 1,
                     "builder_agreement": [round(jac(ks[i], ks[j]), 2) for i in range(n) for j in range(i + 1, n)]}}
