"""Circuits chosen from an evidence graph (experimental, 2026-10-21).

Free-text circuit writing varies from run to run, and free text cannot be voted on exactly. Here:

1. graph (code): every candidate cell-to-cell link the data support, with a fixed id: a ligand made by the sender
   and raised there in the disease, a curated receptor present on the receiver, and a response (targets of the
   transcription factors downstream of that receptor) raised in the receiver. The same data give the same graph.
2. effector candidates (code): each lineage's clearest disease differences, with fixed ids.
3. select (model, several times independently): choose a driver, the link ids that connect it to a final effector
   that directly causes the observed phenotype, and write nothing else.
4. vote (code): keep the links most selections chose; alternatives are groups of selections with another driver or
   effector.
5. PI (model): judge the chosen links' science with their data and literature checks; may drop a link or add one
   from the graph, by id.
6. story (model): the plain account of the final links.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from mechanist.agents import WORKFLOW, parse_json
from mechanist.synthesis import PHENO_RULE, RANK_RULE, lit_check, _key

PRESENT = 5.0
HOUSE = re.compile(r"^(RP[LS]\d|RPLP|MT-|MRP[LS]|B2M$|TMSB|HLA-|CD74$|EEF|EIF|ACT[BG]\d?$|TPT1|FT[LH]1?$|MALAT|PTMA|UB[BC]$|"
                   r"HSP|GAPDH|TUBA|TUBB|H[123]-|H2A|H2B|NEAT1|COL\d|JUN|FOS|DUSP1$|IER\d|EGR1$|ZFP36)")
MATRIX = re.compile(r"^(COL\d|LAM[ABC]|FN1|LUM|DCN|BGN|LGALS|HSPG2|ADAM\d|APOE|APP|VIM|SPARC|THBS|TNC|MDK|PTN|"
                    r"HLA-|B2M|CALM|NAMPT|PSAP|CD99|MIF|GNAS|TIMP|SERPIN|ANXA|C3$|RPS|RPL)")


# ---- 1. the graph (code) -----------------------------------------------------------------------------------------
class Pct:
    """% of cells expressing every gene, per lineage and sample, and the comparisons the graph needs."""

    def __init__(self, tb):
        from scipy import sparse
        c = tb.cells
        self.tb, self.genes = tb, {g: i for i, g in enumerate(c.gene_names)}
        groups = {g: c.samples[c.samples.group == g]["sample"].tolist() for g in tb.order}
        self.case = groups[tb.case]
        self.ref = groups.get(tb.ref, []) if tb.ref else []
        self.others = [s for g in tb.order if g != tb.case for s in groups[g]]
        self.lineages = sorted(str(x) for x in c.obs.lineage.unique())
        smp_all = c.obs["sample"].to_numpy()
        self.P: dict[str, dict[str, np.ndarray]] = {}
        for ln in self.lineages:
            rows = np.where(c.obs.lineage.to_numpy() == ln)[0]
            Xl = sparse.csr_matrix(c.X[rows]) if not isinstance(c.X, np.ndarray) else c.X[rows]
            smp = smp_all[rows]
            d = {}
            for s in c.samples["sample"]:
                m = smp == s
                if int(m.sum()) >= 20:
                    d[s] = np.asarray((Xl[m] > 0).sum(0)).ravel() / int(m.sum()) * 100
            self.P[ln] = d

    def vals(self, ln: str, g: str, which: list[str]) -> list[float]:
        i = self.genes.get(g)
        d = self.P.get(ln) or {}
        return [] if i is None else [float(d[s][i]) for s in which if s in d]

    def present(self, ln, g) -> bool:
        v = self.vals(ln, g, self.case)
        return bool(v) and max(v) >= PRESENT

    def up(self, ln, g) -> str:
        """'all' (every disease sample above every other sample), 'ref' (above the reference only), or ''."""
        c = self.vals(ln, g, self.case)
        if not c or max(c) < PRESENT:
            return ""
        o, r = self.vals(ln, g, self.others), self.vals(ln, g, self.ref)
        if o and min(c) > max(o):
            return "all"
        if r and min(c) > max(r):
            return "ref"
        return ""

    def pct(self, ln, g) -> float:
        v = self.vals(ln, g, self.case)
        return max(v) if v else 0.0


HOUSE_SET: set[str] = set()


def _downstream(kb, receptors: list[str], steps: int = 3) -> set[str]:
    """Targets of the transcription factors reachable from the receptors in the curated signalling network."""
    sig, ct = kb.table("omnipath_signaling.csv"), kb.table("collectri.csv")
    if not hasattr(_downstream, "_g"):
        g: dict[str, set[str]] = {}
        for s, t, stim in zip(sig.source.astype(str), sig.target.astype(str), sig.stimulation):
            if stim:
                g.setdefault(s, set()).add(t)
        tfs: dict[str, set[str]] = {}
        for s, t, w in zip(ct.source.astype(str), ct.target.astype(str), ct.weight):
            if w > 0:
                tfs.setdefault(s, set()).add(t)
        _downstream._g, _downstream._tfs = g, tfs
    g, tfs = _downstream._g, _downstream._tfs
    seen, frontier = set(receptors), set(receptors)
    for _ in range(steps):
        frontier = {y for x in frontier for y in g.get(x, ())} - seen
        seen |= frontier
    return {t for x in seen if x in tfs for t in tfs[x]}


def build(tb, ledger_text: str = "", cap: int = 300, per_pair: int = 10) -> list[dict]:
    """Every candidate link, scored; the same data give the same list and ids."""
    pc = Pct(tb)
    lr = tb.kb.table("lr_consensus.csv")
    up_cache: dict[tuple[str, str], str] = {}

    def up(ln, g):
        k = (ln, g)
        if k not in up_cache:
            up_cache[k] = pc.up(ln, g)
        return up_cache[k]

    names = list(pc.genes)
    raised_in: dict[str, set[str]] = {}  # genes above every sample of every other group, per receiver
    expressed: dict[str, set[str]] = {}
    for ln in pc.lineages:
        d = pc.P[ln]
        if not all(s in d for s in pc.case) or not any(s in d for s in pc.others):
            raised_in[ln], expressed[ln] = set(), set()
            continue
        C = np.vstack([d[s] for s in pc.case])
        O = np.vstack([d[s] for s in pc.others if s in d])
        ok = C.max(0) >= PRESENT
        raised_in[ln] = {names[i] for i in np.where(ok & (C.min(0) > O.max(0)))[0] if not HOUSE.match(names[i])}
        expressed[ln] = {names[i] for i in np.where(ok)[0] if not HOUSE.match(names[i])}
    # receiver abundance: its share of all cells, per sample; the response of a receptor that moves cells (no
    # transcriptional footprint) is the receiver being more abundant in the disease than in the reference
    c = tb.cells
    share = {}
    smp = c.obs["sample"].to_numpy()
    lin = c.obs.lineage.to_numpy()
    for ln in pc.lineages:
        share[ln] = {s: float((lin[smp == s] == ln).mean()) * 100 for s in c.samples["sample"] if (smp == s).any()}
    def expanded(ln):
        cs = [share[ln][s] for s in pc.case if s in share[ln]]
        rs = [share[ln][s] for s in pc.ref if s in share[ln]]
        return bool(cs and rs and min(cs) > max(rs))
    down_cache: dict[str, set[str]] = {}
    low = ledger_text.upper()
    links = []
    for lig, rec in zip(lr.ligand.astype(str), lr.receptor.astype(str)):
        lp, rp = lig.split("_"), rec.split("_")
        if any(MATRIX.match(x) for x in lp) or any(x not in pc.genes for x in lp + rp):
            continue
        if rec not in down_cache:
            down_cache[rec] = _downstream(tb.kb, rp, steps=2) - HOUSE_SET
        targets = down_cache[rec]
        moves = len(targets) < 10  # no transcriptional footprint (a chemokine receptor, an adhesion receptor)
        for s in pc.lineages:
            if not all(pc.present(s, x) for x in lp):
                continue
            sig = [up(s, x) for x in lp]
            if not any(sig):
                continue
            for r in pc.lineages:
                if not all(pc.present(r, x) for x in rp):
                    continue
                ex, ra = expressed.get(r, set()), raised_in.get(r, set())
                if moves:
                    if s == r or not expanded(r):
                        continue
                    resp, enrich = [f"{r} more abundant"], 1.0
                else:
                    t_ex = targets & ex
                    resp = sorted(t_ex & ra - set(rp) - set(lp), key=lambda g: -pc.pct(r, g))
                    if len(resp) < 3 or not ex or not ra:
                        continue
                    enrich = (len(resp) / max(1, len(t_ex))) / (len(ra) / len(ex))
                    if enrich < 1.0:
                        continue
                spec = "all" in sig
                named = bool(lp[0] in low and rp[0] in low)
                score = (2.0 if spec else 1.0) + 0.5 * any(up(r, x) for x in rp) \
                    + (0.4 if moves else min(len(resp), 6) / 6 * 0.5 + min(enrich, 3) / 3 * 0.5) + (1.0 if named else 0)
                links.append({"sender": s, "ligand": lig, "receiver": r, "receptor": rec, "response": resp[:6],
                              "n_response": 0 if moves else len(resp), "kind": "recruits" if moves else "signals", "enrichment": round(enrich, 2), "specific": spec,
                              "receptor_raised": any(up(r, x) for x in rp),
                              "ligand_pct": round(max(pc.pct(s, x) for x in lp), 1),
                              "receptor_pct": round(min(pc.pct(r, x) for x in rp), 1),
                              "named": named, "score": round(score, 3)})
    links.sort(key=lambda x: (-x["score"], x["sender"], x["receiver"], x["ligand"], x["receptor"]))
    out, per, per_lig = [], Counter(), Counter()
    for x in links:  # no cell pair, and no ligand of one sender, may crowd out the rest
        k, kl = (x["sender"], x["receiver"]), (x["sender"], x["ligand"])
        if per[k] >= per_pair or per_lig[kl] >= 4:
            continue
        per[k] += 1
        per_lig[kl] += 1
        out.append(x)
        if len(out) >= cap:
            break
    out.sort(key=lambda x: (x["sender"], x["receiver"], -x["score"], x["ligand"]))
    for i, x in enumerate(out, 1):
        x["id"] = f"L{i}"
    return out


def effectors(tb, limit: int = 40) -> list[dict]:
    out = tb.striking(per_lineage=5, limit=limit)
    for i, x in enumerate(out, 1):
        x["id"] = f"E{i}"
    return out


def graph_text(links: list[dict]) -> str:
    return "\n".join(f"{x['id']}: {x['sender']} {x['ligand']} ({x['ligand_pct']}%, "
                     f"{'raised vs every group' if x['specific'] else 'raised vs reference'}) -> {x['receiver']} "
                     f"{x['receptor']} ({x['receptor_pct']}%{', raised' if x['receptor_raised'] else ''}) -> response "
                     + (f"{x['response'][0]}" if x.get("kind") == "recruits" else f"{'/'.join(x['response'])} ({x['n_response']} raised targets, {x['enrichment']}x background)")
                     + ("; named by the investigation" if x["named"] else "") for x in links)


# ---- 3. selection (model) ------------------------------------------------------------------------------------------
SELECT_SYSTEM = f"""You choose the disease's circuit from an evidence graph. {WORKFLOW}
The graph lists every cell-to-cell link the data support, each with an id: a ligand the sender makes (raised in the
disease), a curated receptor on the receiver, and response genes raised in the receiver downstream of that receptor.
You also get the effector candidates (each lineage's clearest disease differences, with ids), the disease phenotype
and features, and the team's evidence ledger (what the investigation concluded).
{PHENO_RULE}
{RANK_RULE}
Your job is to choose, not to write: a DRIVER (the most upstream cell, and the link ids it sends), the LINK IDS that
connect it, cell to cell, to a FINAL EFFECTOR (an effector id: the cell and genes that directly cause an observed
feature), and which feature. Include every link a clean, plausible story needs, including branches off the chain that
carry a key disease difference (a cell the chain recruits or sustains), and no link that does not serve the story.
The links must connect: each link's sender is the driver's cell or a receiver of an earlier link. Give up to three
readings; the second and third only where a genuinely different driver or effector is plausible.
Reply with JSON only: {{"readings": [{{"rank": int, "driver": {{"cell": lineage, "what": str (one line)}},
"links": [link ids, in story order], "effector": {{"id": effector id, "what": str (one line), "feature": str}},
"title": str (one line)}}]}}"""


def select(llm, tag: str, phenotype: str, items: str, ledger: str, links: list[dict], effs: list[dict]) -> list[dict]:
    user = (f"Disease phenotype: {phenotype}\n\nDISEASE FEATURES:\n{items}\n\nEVIDENCE LEDGER (the investigation's "
            f"conclusions):\n{ledger[:12000]}\n\nEVIDENCE GRAPH ({len(links)} links):\n{graph_text(links)}\n\n"
            "EFFECTOR CANDIDATES:\n" + "\n".join(f"{e['id']}: {e['lineage']} {e['gene']} {e['direction']} "
                                               f"(gap {e['gap']:.0f} points)" for e in effs))
    for t in (tag, tag + "#retry"):
        try:
            raw = parse_json(llm.complete(t, SELECT_SYSTEM, user)) or {}
        except Exception:  # noqa: BLE001
            continue
        rs = (raw.get("answer") or raw).get("readings") if isinstance(raw, dict) else None
        if rs:
            return [r for r in rs if isinstance(r, dict)]
    return []


def _clean(r: dict, ids: dict, eids: dict) -> dict | None:
    """Keep only real ids, and only links connected to the driver's cell."""
    drv = str((r.get("driver") or {}).get("cell") or "")
    chosen = [i for i in dict.fromkeys(str(x) for x in r.get("links") or []) if i in ids]
    reach, kept, changed = {drv.lower()}, [], True
    while changed:
        changed = False
        for i in chosen:
            if i not in kept and ids[i]["sender"].lower() in reach:
                kept.append(i)
                reach.add(ids[i]["receiver"].lower())
                changed = True
    if not kept:
        return None
    e = r.get("effector") or {}
    return {"driver": drv, "driver_what": str((r.get("driver") or {}).get("what") or ""), "links": kept,
            "effector": str(e.get("id") or "") if str(e.get("id") or "") in eids else "",
            "effector_what": str(e.get("what") or ""), "feature": str(e.get("feature") or ""),
            "title": str(r.get("title") or "")}


def vote(sels: list[list[dict]], ids: dict, eids: dict) -> list[dict]:
    """Group every selected reading by (driver cell, effector lineage); each group with two or more selections becomes
    a reading: links chosen by at least half of its selections, kept connected; ranked by group size."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for rs in sels:
        for r in rs:
            c = _clean(r, ids, eids)
            if not c:
                continue
            eff_lin = eids[c["effector"]]["lineage"] if c["effector"] else ""
            groups.setdefault((c["driver"].lower(), eff_lin.lower()), []).append({**c, "first": r.get("rank") == 1})
    out = []
    n = len(sels)
    for (drv, eff), rs in sorted(groups.items(), key=lambda kv: (-sum(x["first"] for x in kv[1]), -len(kv[1]))):
        if len(rs) < 2 and out:
            continue
        cnt = Counter(i for r in rs for i in r["links"])
        keep = [i for i, k in cnt.most_common() if k >= max(1, len(rs) / 2)]
        c = _clean({"driver": {"cell": rs[0]["driver"]}, "links": keep}, ids, eids) or {"links": keep}
        effc = Counter(r["effector"] for r in rs if r["effector"]).most_common(1)
        out.append({"driver": rs[0]["driver"], "driver_what": rs[0]["driver_what"], "links": c["links"],
                    "effector": effc[0][0] if effc else "", "effector_what": next((r["effector_what"] for r in rs
                    if effc and r["effector"] == effc[0][0]), ""), "feature": rs[0]["feature"],
                    "selections": len(rs), "as_lead": sum(r["first"] for r in rs), "of": n,
                    "link_votes": {i: cnt[i] for i in c["links"]}, "titles": [r["title"] for r in rs][:3]})
    return out[:3]


# ---- 5. PI and 6. story (model) ------------------------------------------------------------------------------------
PI_SYSTEM = f"""You are the PI reading the circuit the team chose from the evidence graph. {WORKFLOW}
{PHENO_RULE}
{RANK_RULE}
Each reading lists its driver, its links (each with its data legs, how many independent selections chose it, and a
literature grade with a quote) and its final effector. Judge the science: is each link's biology sound (does this
ligand act through this receptor on this kind of cell, is the response downstream of it)? Is the driver credible as
the start and the effector as the direct cause of an observed feature? Is a key step missing that a link in the graph
supplies? You may DROP a link (its id, with the reason) or ADD a link from the graph (its id, with the reason); you
may not invent links. Plausible inference is the standard; do not ask for proof.
Reply with JSON only: {{"readings": [{{"index": int, "drop": [{{"id": str, "why": str}}], "add": [{{"id": str,
"why": str}}], "assessment": str (2 to 4 sentences)}}]}}"""

STORY_SYSTEM = f"""You write the account of a chosen disease circuit for a scientist. {WORKFLOW}
{PHENO_RULE}
You get the driver, the links in order (sender, ligand, receiver, receptor, response) and the final effector. Write a
title (the integrated claim, one line) and a summary of 3 to 6 plain sentences: what starts it, how each cell acts on
the next, and how the effector produces the observed feature. Use only what is listed. No ids, no dashes.
Reply with JSON only: {{"title": str, "summary": str}}"""


def _link_line(x: dict, votes: int | None, n: int, lit: dict) -> str:
    lt = lit.get(_key(_as_synth(x))) or {}
    return (f"{x['id']}: {x['sender']} {x['ligand']} -> {x['receiver']} {x['receptor']} -> {'/'.join(x['response'])}; "
            f"data: ligand {x['ligand_pct']}% ({'disease-specific' if x['specific'] else 'vs reference'}), receptor "
            f"{x['receptor_pct']}%, {x['n_response']} response genes raised"
            + (f"; chosen by {votes} of {n} selections" if votes is not None else "")
            + f"; literature {lt.get('verdict', 'not checked')}" + (f" (PMID {lt['pmid']}: \"{lt['quote'][:160]}\")"
                                                                    if lt.get("pmid") else ""))


def _as_synth(x: dict) -> dict:
    return {"sender": x["sender"], "signal": x["ligand"].split("_"), "receiver": x["receiver"],
            "receptor": x["receptor"].split("_"), "response": x["response"]}


def run(llm, tb, phenotype: str, items: str, ledger: str, n: int = 5, log=print, literature: bool = True) -> dict:
    links = build(tb, ledger)
    ids = {x["id"]: x for x in links}
    effs = effectors(tb)
    eids = {e["id"]: e for e in effs}
    log(f"graph: {len(links)} links over {len({(x['sender'], x['receiver']) for x in links})} cell pairs; "
        f"{len(effs)} effector candidates")
    with ThreadPoolExecutor(max_workers=n) as ex:
        sels = list(ex.map(lambda k: select(llm, f"graph:select{k}", phenotype, items, ledger, links, effs),
                           range(1, n + 1)))
    log(f"selections: {[len(s) for s in sels]} readings each")
    readings = vote(sels, ids, eids)
    log(f"vote: {len(readings)} readings; lead {len(readings[0]['links']) if readings else 0} links")
    litc: dict = {}
    if literature:
        lit_check(llm, tb, [_as_synth(ids[i]) for r in readings for i in r["links"]], litc, log)
    body = "\n\n".join(f"READING {k} (chosen as lead by {r['as_lead']} of {r['of']} selections; {r['selections']} "
                       f"selections in all)\nDRIVER: {r['driver']}: {r['driver_what']}\nLINKS:\n"
                       + "\n".join(_link_line(ids[i], r["link_votes"].get(i), r["selections"], litc) for i in r["links"])
                       + f"\nEFFECTOR: {eids[r['effector']]['lineage'] + ' ' + eids[r['effector']]['gene'] if r['effector'] else '?'}"
                       f": {r['effector_what']} -> {r['feature']}" for k, r in enumerate(readings, 1))
    pi = {}
    for t in ("graph:pi", "graph:pi#retry"):
        try:
            pi = parse_json(llm.complete(t, PI_SYSTEM, f"Disease phenotype: {phenotype}\n\nDISEASE FEATURES:\n{items}"
                                         f"\n\n{body}\n\nEVIDENCE GRAPH (for additions):\n{graph_text(links)}")) or {}
            break
        except Exception:  # noqa: BLE001
            continue
    for v in (pi.get("readings") or []) if isinstance(pi, dict) else []:
        k = int(v.get("index") or 0) - 1
        if 0 <= k < len(readings):
            r = readings[k]
            drop = {str(d.get("id")) for d in v.get("drop") or [] if isinstance(d, dict)}
            add = [str(a.get("id")) for a in v.get("add") or [] if isinstance(a, dict) and str(a.get("id")) in ids]
            c = _clean({"driver": {"cell": r["driver"]}, "links": [i for i in r["links"] if i not in drop] + add},
                       ids, eids)
            r.update(links=c["links"] if c else r["links"], pi={"drop": v.get("drop"), "add": v.get("add"),
                                                                  "assessment": v.get("assessment")})
    log(f"PI: lead {len(readings[0]['links']) if readings else 0} links after review")
    for k, r in enumerate(readings, 1):
        e = eids.get(r["effector"]) or {}
        desc = (f"DRIVER: {r['driver']}: {r['driver_what']}\nLINKS:\n" + "\n".join(
            f"{ids[i]['sender']} {ids[i]['ligand']} -> {ids[i]['receiver']} {ids[i]['receptor']} -> "
            f"{'/'.join(ids[i]['response'])}" for i in r["links"])
            + f"\nEFFECTOR: {e.get('lineage', '?')} {e.get('gene', '')}: {r['effector_what']} -> {r['feature']}")
        try:
            s = parse_json(llm.complete(f"graph:story{k}", STORY_SYSTEM, f"Disease phenotype: {phenotype}\n\n{desc}")) or {}
        except Exception:  # noqa: BLE001
            s = {}
        r.update(title=str(s.get("title") or (r["titles"][0] if r["titles"] else "")), summary=str(s.get("summary") or ""))
    return {"links": links, "effectors": effs, "selections": sels, "readings": readings, "literature": litc,
            "pi": pi}


def circuits(res: dict) -> list[dict]:
    """Readings in the circuit format the pages read: one edge per link, then the effector step."""
    ids = {x["id"]: x for x in res["links"]}
    eids = {e["id"]: e for e in res["effectors"]}
    out = []
    for k, r in enumerate(res["readings"], 1):
        edges = []
        for i in r["links"]:
            x = ids[i]
            lt = res["literature"].get(_key(_as_synth(x))) or {}
            status = ("speculative" if lt.get("verdict") == "contradicted"
                      else "observed" if x["specific"] and (x["n_response"] >= 3 or x.get("kind") == "recruits") else "likely")
            edges.append({"source": x["sender"], "target": x["receiver"], "status": status, "ids": [i],
                          "via": f"{x['ligand']} → {x['receptor']} → {'/'.join(x['response'][:4])}",
                          "note": f"chosen by {r['link_votes'].get(i, '?')} of {r['selections']} selections; literature "
                                  f"{lt.get('verdict', 'not checked')}" + (f" (PMID {lt['pmid']})" if lt.get("pmid") else "")})
        e = eids.get(r["effector"]) or {}
        if e:
            edges.append({"source": e["lineage"], "target": r["feature"][:80] or "the observed lesion", "status": "likely",
                          "via": e["gene"], "ids": [r["effector"]], "arm": "effector", "note": r["effector_what"]})
        out.append({"rank": k, "title": r["title"], "summary": r["summary"], "root": f"{r['driver']}: {r['driver_what']}",
                    "edges": edges, "driver": {"cell": r["driver"], "what": r["driver_what"]},
                    "effector": {"cell": e.get("lineage"), "genes": [e.get("gene")], "what": r["effector_what"],
                                 "feature": r["feature"]},
                    "support": f"{r['as_lead']} of {r['of']}", "link_ids": r["links"], "loops": [], "phenotype": [],
                    "predictions": [], "unused": [], "confidence": ""})
    return out
