"""Phase 4 of the redesign (docs/REDESIGN.md, CF0-CF8): the circuit as configurations of the puzzles' explanations.

The players are each explained puzzle's lead and rival (phase 3), plus near rivals that bring a signal neither has
(an also-ran: within ALSO_RAN_MARGIN of the rival's score, its link not failed, up to PLAYERS_PER_PUZZLE players), so
a signal that lost the rival slot by a point in in-tissue scores still reaches the configurations. The specialists arrange them apart into
configurations: parts with one signal each, joined where one part's output is another's input, or kept apart. Code
tests every join and apart claim in the data and checks the rules (a recruited cell has a recruiter, a left-out puzzle
has a reason, the starter has nothing joined into it); the lead and the rival configuration are debated; the judge
ranks and names its overrides; a last critical pass attacks the lead's weakest join, which becomes the first
experiment."""

from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from mechanist import agents
from mechanist.explain import CHECK_TOOLS, MEMBERS, POINTS, READINGS, _card, _genes, _s, check_link, separation
from mechanist.synthesis import _ask
from mechanist.tools import MIN_PCT, ToolError

MAX_PER_MEMBER = 2
PARTS_PER_PLAYER = 2  # one signal per edge: a player may enter as two parts, one per signal
RULE_COST = 2  # points off a configuration's score per broken rule


# ---- CF0: the players and the tissue ----------------------------------------------------------------------------
PLAYERS_PER_PUZZLE = 4  # lead, rival and up to two also-rans
ALSO_RAN_MARGIN = 2  # an also-ran scores at least the rival's score minus this
TIE_MARGIN = 3  # a lead and rival with different starters this close in score are a tie, whatever the judge says


def players(explained: list[dict]) -> tuple[dict[str, dict], list[dict]]:
    """Each explained puzzle's lead and rival, as the judge named them, then also-rans in the judge's order: each brings
    a signal no chosen player has, scores within ALSO_RAN_MARGIN of the rival and its link is not failed. Puzzles with
    no players are said, with why."""
    out, notes = {}, []
    for p in explained:
        if p.get("status") != "explained":
            prem = ((p.get("judgment") or {}).get("premise") or {}).get("why") or \
                ((p.get("case") or {}).get("premise") or {}).get("basis", "")
            notes.append({"puzzle": p["id"], "status": p.get("status", ""), "why": _s(p.get("reason") or prem, 600)})
            continue
        j = p.get("judgment") or {}
        by = {e["id"]: e for e in p.get("explanations") or []}
        rank = j.get("ranking") or []
        chosen = [(role, by.get(j.get(role) or (p.get("provisional") or {}).get(role))) for role in ("lead", "rival")]
        chosen = [(r, e) for r, e in chosen if e is not None]
        if chosen:
            floor = int(chosen[-1][1].get("score") or 0) - ALSO_RAN_MARGIN
            order = [by[i] for i in rank if i in by] + sorted(
                (e for i, e in by.items() if i not in rank), key=lambda e: -int(e.get("score") or 0))
            for e in order:
                covered = {g for _, c in chosen for g in c["signal"]}
                if (len(chosen) < PLAYERS_PER_PUZZLE and e not in [c for _, c in chosen]
                        and set(e["signal"]) - covered and int(e.get("score") or 0) >= floor
                        and ((e.get("criteria") or {}).get("link") or {}).get("reading") != "not met"):
                    chosen.append(("also-ran", e))
        for role, e in chosen:
            pid = f"{p['id']}:{e['id']}"
            out[pid] = {"id": pid, "puzzle": p["id"], "role": role, "tie": bool(j.get("tie")), "title": e["title"],
                        "signal": list(e["signal"]), "sender": e["sender"], "receptor": list(e["receptor"]),
                        "kind": e.get("kind", "signal"), "effect": e.get("effect", "induces"),
                        "upstream": list(e.get("upstream") or []), "upstream_sender": e.get("upstream_sender", ""),
                        "pathway_asked": e.get("pathway_asked", ""),
                        "direction": p["observation"].get("direction", "up"),
                        "route": e.get("route", ""), "starter": e.get("starter", ""),
                        "responder": p["observation"]["cell"], "output": p["observation"]["gene"],
                        "observation": p["observation"], "score": int(e.get("score") or 0),
                        "rank": rank.index(e["id"]) + 1 if e["id"] in rank else None,
                        "readings": {k: v.get("reading") for k, v in (e.get("criteria") or {}).items()}}
    return out, notes


def player_text(x: dict) -> str:
    """One line on what a player claims: who sends what (or which pathway runs in the responding cells), whether it
    induces or represses, and whether the responding cells gain or lose the gene."""
    verb = "represses" if x.get("effect") == "represses" else "induces"
    change = "a loss of" if x.get("direction") == "down" else "a gain of"
    if x.get("kind") == "pathway":
        up = (f", set off by {'/'.join(x['upstream'])}" + (f" from {x['upstream_sender']}" if x.get("upstream_sender")
                                                          else "") if x.get("upstream") else "")
        return (f"{x['signal'][0]} activity in {x['responder']} itself{up}, {verb} {x['output']} ({change} "
                f"{x['output']} in {x['responder']})")
    return (f"{'/'.join(x['signal'])} from {x['sender']} via {'/'.join(x['receptor']) or '?'} {verb} {x['output']} "
            f"in {x['responder']} ({change} {x['output']})")


def composition(tb) -> dict[str, dict]:
    """Each cell type's share of the tissue per group, and whether the disease raises it (beyond, raised, not)."""
    groups, case = tb._groups(), tb.case
    out = {}
    for ln in sorted(map(str, tb.cells.obs.lineage.unique())):
        vals = tb._feature(f"lineage:{ln}")
        out[ln] = {"reading": separation(vals, groups, case),
                   "mean": {g: float(np.mean(v)) for g, ss in groups.items()
                            if (v := [vals[s] for s in ss if vals.get(s) is not None])}}
    return out


def case_text(puzzles: list[dict], explained: list[dict], ps: dict, notes: list[dict], comp: dict,
              phenotype: str) -> str:
    lines = []
    for p in explained:
        if p.get("status") != "explained":
            continue
        lines.append(f"{p['id']} {p['why']}")
        j = p.get("judgment") or {}
        for x in ps.values():
            if x["puzzle"] != p["id"]:
                continue
            r = ", ".join(f"{k} {v}" for k, v in x["readings"].items())
            lines.append(f"  {x['id']} ({x['role']}{', tied' if x['tie'] else ''}): {x['title']}. "
                         f"{player_text(x)}. Starter: {x['starter'][:300] or '?'}. Code's score {x['score']}; {r}.")
        if j.get("why"):
            lines.append(f"  The judge: {_s(j['why'], 700)}")
        if j.get("split_by"):
            lines.append(f"  Split by: {_s(j['split_by'], 300)}")
    for n in notes:
        lines.append(f"{n['puzzle']} has no players ({n['status']}): {n['why'][:400]}")
    comp_lines = [f"{ln}: {v['reading']} (" + ", ".join(f"{g} {m:.1f}%" for g, m in v["mean"].items()) + ")"
                  for ln, v in comp.items()]
    return "\n\n".join([
        f"Disease phenotype (study configuration, not data): {phenotype or '(not given)'}",
        "THE PUZZLES AND THEIR PLAYERS (lead, rival and near rivals bringing another signal, with code's "
        "readings):\n" + "\n".join(lines),
        "COMPOSITION, by code: each cell type's mean share of the cells per group, and whether the disease raises "
        "it:\n" + "\n".join(comp_lines),
        "THE PUZZLE LIST:\n" + "\n".join(f"{p['id']} {p['why']}" for p in puzzles)])


# ---- CF1-CF2: configurations proposed apart, merged -------------------------------------------------------------
def _norm(c: dict, member: str, ps: dict) -> dict | None:
    notes, parts, of_puzzle = [], [], {}
    for x in c.get("parts") or []:
        pid = _s(x.get("player"), 24) if isinstance(x, dict) else ""
        if pid not in ps:
            notes.append(f"part {pid!r} is not a player")
            continue
        if of_puzzle.setdefault(ps[pid]["puzzle"], pid) != pid:
            notes.append(f"{pid} dropped: one explanation per puzzle ({of_puzzle[ps[pid]['puzzle']]} is in)")
            continue
        own = {g.upper(): g for g in ps[pid]["signal"]}  # a pathway part is named as written ("NFkB", "TGFb")
        if ps[pid].get("kind") == "pathway":  # or by its TF symbol, the name its proposer used, or what sets it off
            alias = [ps[pid]["signal"][0].removesuffix(" regulon"), ps[pid].get("pathway_asked", "")]
            own.update({a.upper(): ps[pid]["signal"][0] for a in alias + ps[pid].get("upstream", []) if a})
        raw = _s(x.get("signal"), 60)
        sig = list(dict.fromkeys(own[g.upper()] for g in _genes(raw) + [raw] if g.upper() in own))
        if not sig:
            notes.append(f"part {pid}: {x.get('signal')!r} is not one of its signals ({', '.join(ps[pid]['signal'])})")
        for g in sig:
            if sum(p["player"] == pid for p in parts) < PARTS_PER_PLAYER and \
                    not any(p["player"] == pid and p["signal"] == g for p in parts):
                parts.append({"player": pid, "signal": g})
    if not parts:
        return None
    used = {p["player"] for p in parts}
    joins, apart = [], []
    for j in c.get("joins") or []:
        if not isinstance(j, dict):
            continue
        a, b, kind = _s(j.get("from"), 24), _s(j.get("to"), 24), j.get("kind")
        if a not in used or b not in used or a == b or kind not in ("feeds", "recruits"):
            notes.append(f"join {a} -> {b} ({kind}) dropped: both ends must be parts, kind feeds or recruits")
            continue
        cell = ""
        if kind == "recruits":  # the cell drawn in: the receiving part's sender or its responding cells
            want = _s(j.get("cell"), 80).lower()
            cell = next((x for x in (ps[b]["responder"], ps[b]["sender"]) if x.lower() == want), ps[b]["sender"])
        joins.append({"kind": kind, "from": a, "to": b, "via": (_genes(j.get("via")) or [""])[0],
                      "receptor": (_genes(j.get("receptor")) or [""])[0], "cell": cell,
                      "claim": _s(j.get("claim"), 400)})
    for j in c.get("apart") or []:
        if not isinstance(j, dict):
            continue
        a, b = _s(j.get("a"), 24), _s(j.get("b"), 24)
        if a not in used or b not in used or a == b:
            notes.append(f"apart {a} / {b} dropped: both must be parts")
            continue
        apart.append({"kind": "apart", "from": min(a, b), "to": max(a, b), "via": "", "receptor": "",
                      "cell": "", "claim": _s(j.get("claim"), 400)})
    st = c.get("starter") if isinstance(c.get("starter"), dict) else {"part": c.get("starter")}
    starter = _s(st.get("part"), 24)
    if starter not in used:
        notes.append(f"starter {starter!r} is not a part")
        starter = ""
    return {"title": _s(c.get("title"), 160), "proposers": [member], "starter": starter,
            "starter_why": _s(st.get("why"), 500), "parts": parts, "joins": joins + apart,
            "phenotype": _s(c.get("phenotype"), 600), "gaps": [_s(g, 200) for g in c.get("gaps") or []][:6],
            "left_out": [{"puzzle": _s(x.get("puzzle"), 8), "why": _s(x.get("why"), 300)}
                         for x in c.get("left_out") or [] if isinstance(x, dict)],
            "predicts": _s(c.get("predicts"), 400), "notes": notes}


def _key(c: dict) -> tuple:
    return (frozenset((p["player"], p["signal"]) for p in c["parts"]),
            frozenset((j["kind"], j["from"], j["to"], j["via"]) for j in c["joins"]), c["starter"])


def propose(llm, tag: str, text: str, ps: dict, workers: int = 4) -> list[dict]:
    def one(m):
        name, persona = agents.CONFERENCE_MEMBERS[m]
        ans = _ask(llm, f"{tag}:propose:{m}", agents.CONFIGURE_SYSTEM.format(role=name, persona=persona), text) or {}
        return m, [c for c in ans.get("configurations") or [] if isinstance(c, dict)][:MAX_PER_MEMBER]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        got = list(ex.map(one, MEMBERS))
    out: dict[tuple, dict] = {}
    for m, cs in got:
        for c in cs:
            n = _norm(c, m, ps)
            if n is None:
                continue
            k = _key(n)
            if k in out:
                out[k]["proposers"] = list(dict.fromkeys(out[k]["proposers"] + [m]))
            else:
                out[k] = n
    cs = list(out.values())
    for i, c in enumerate(cs, 1):
        c["id"] = f"K{i}"
    return cs


# ---- CF3: every join and apart claim tested, by code -----------------------------------------------------------
def _rho(data: dict) -> tuple[float | None, dict]:
    rho = data.get("rho_all")
    rho = None if rho is None or math.isnan(rho) else float(rho)
    within = {g: float(r) for g, r in (data.get("rho_within") or {}).items() if r is not None and not math.isnan(r)}
    return rho, within


def _within_text(within: dict) -> str:
    return ", ".join(f"within {g} {r:.2f}" for g, r in within.items()) or "no group has >= 4 samples"


def check_feeds(tb, j: dict, ps: dict) -> dict:
    """The sending part's output, made by its responding cells, against the receiving part's observation: the link
    rule of phase 3 (strong, specific, within a group, not following the sender's abundance)."""
    a, b = ps[j["from"]], ps[j["to"]]
    via = j["via"] or a["output"]
    effect = b.get("effect", "induces") if via in b["signal"] else "induces"  # a join names what the receiver says
    r = check_link(tb, {"signal": [via], "sender": a["responder"], "sender_in_data": True, "effect": effect},
                   b["observation"])
    if via not in b["signal"] or a["responder"].lower() != b["sender"].lower():
        r = {**r, "basis": f"{b['id']} names {'/'.join(b['signal'])} from {b['sender']}; this join sends {via} from "
                           f"{a['responder']}. " + r["basis"]}
    return r


def check_recruits(tb, j: dict, ps: dict, comp: dict) -> dict:
    """A chemokine from the sending part's responding cells draws in a cell of the receiving part (its sender or its
    responding cells): its receptor on the recruited cells, and the chemokine against their share of the tissue."""
    a, b = ps[j["from"]], ps[j["to"]]
    via, cell, rec = j["via"] or a["output"], j.get("cell") or b["sender"], j["receptor"]
    if cell not in comp:
        return {"reading": "not checked", "basis": f"{cell!r} is not a cell type in these data"}
    case_s = tb._groups().get(tb.case, [])
    rec_ok, rec_text = None, "no receptor named"
    if rec:
        try:
            v = [x for s in case_s if (x := tb._pct_table(tb.cells.gene(rec)).get(cell, {}).get(s)) is not None]
            pct = float(np.mean(v)) if v else None
            rec_ok = pct is not None and pct >= MIN_PCT
            rec_text = f"{rec} on {cell} in {tb.case}: " + (f"{pct:.0f}% of cells" if pct is not None else "too few cells")
        except ToolError:
            rec_text = f"{rec} is not in the single-cell object"
    try:
        _t, data, _c = tb.covary(f"{via}@{a['responder']}", f"lineage:{cell}")
        rho, within = _rho(data)
    except Exception as exc:  # noqa: BLE001 - a check that cannot run is said, not hidden
        return {"reading": "not met" if rec_ok is False else "not checked", "basis": f"{rec_text}; link: {exc}"}
    share = comp.get(cell, {}).get("reading", "not measured")
    basis = (f"{rec_text}. {via}@{a['responder']} against {cell} share of cells: "
             + (f"Spearman {rho:.2f}" if rho is not None else "not computable") + f"; {_within_text(within)}. "
             f"{cell} share in the disease: {share}.")
    if rec_ok is False:
        return {"reading": "not met", "basis": basis, "rho": rho, "within": within}
    if rho is None:
        return {"reading": "not checked", "basis": basis}
    holds = any(r >= 0.3 for r in within.values())
    reading = "met" if rho >= 0.5 and holds and rec_ok else "partly" if rho >= 0.5 else "not met"
    return {"reading": reading, "basis": basis, "rho": rho, "within": within}


def check_apart(tb, j: dict, ps: dict) -> dict:
    """Two parts kept apart: their observations should not move together within a group (across groups both rise
    with the disease, which says nothing)."""
    a, b = ps[j["from"]], ps[j["to"]]
    fa, fb = f"{a['output']}@{a['responder']}", f"{b['output']}@{b['responder']}"
    try:
        _t, data, _c = tb.covary(fa, fb)
    except Exception as exc:  # noqa: BLE001
        return {"reading": "not checked", "basis": f"{type(exc).__name__}: {exc}"}
    rho, within = _rho(data)
    if not within:
        return {"reading": "not checked", "basis": f"{fa} against {fb}: no group has >= 4 samples, so whether they "
                                                   f"move together beyond the group contrast cannot be read"}
    top = max(within.values())
    reading = "met" if top < 0.3 else "not met" if top >= 0.5 else "partly"
    return {"reading": reading, "rho": rho, "within": within,
            "basis": f"{fa} against {fb}: across samples " + (f"{rho:.2f}" if rho is not None else "-")
                     + f" (the group contrast alone raises both); {_within_text(within)}"
                     + ("; they move together within a group, so a join may connect them" if top >= 0.5 else "")}


def register(cs: list[dict], ps: dict, tb, comp: dict) -> dict[str, dict]:
    """Every distinct join across configurations gets one id and one test: a join is the same claim wherever it
    appears."""
    reg: dict[tuple, dict] = {}
    for c in cs:
        c["join_ids"] = []
        for j in c["joins"]:
            k = (j["kind"], j["from"], j["to"], j["via"], j["receptor"], j.get("cell", ""))
            if k not in reg:
                reg[k] = {**j, "id": f"J{len(reg) + 1}"}
            c["join_ids"].append(reg[k]["id"])
            c["join_ids"] = list(dict.fromkeys(c["join_ids"]))
    out = {j["id"]: j for j in reg.values()}
    for j in out.values():
        r = (check_feeds(tb, j, ps) if j["kind"] == "feeds" else check_recruits(tb, j, ps, comp)
             if j["kind"] == "recruits" else check_apart(tb, j, ps))
        j.update({"reading": r["reading"], "basis": r["basis"], "by": "code",
                  **{k: r[k] for k in ("rho", "within") if k in r}})
    return out


def rules(c: dict, ps: dict, comp: dict, puzzle_ids: set[str]) -> list[str]:
    """CF3: what every configuration must do; each broken rule is said and costs the score."""
    broken = []
    used = {p["player"] for p in c["parts"]}
    joins = [j for j in c["joins"] if j["kind"] != "apart"]
    recruited = {(j.get("cell") or ps[j["to"]]["sender"]).lower() for j in joins if j["kind"] == "recruits"}
    gaps = " ".join(c["gaps"]).lower()
    for s in sorted({ps[p]["sender"] for p in used}):
        if comp.get(s, {}).get("reading") in ("beyond", "raised") and s.lower() not in recruited \
                and s.lower() not in gaps:
            broken.append(f"{s} is raised in the tissue ({comp[s]['reading']}) but nothing recruits it and it is not "
                          f"named as a gap")
    covered = {ps[p]["puzzle"] for p in used} | {x["puzzle"] for x in c["left_out"] if x["why"]}
    broken += [f"{p} left out without a reason" for p in sorted(puzzle_ids - covered)]
    if not c["starter"]:
        broken.append("no starter named")
    elif c["starter"] in {j["to"] for j in joins}:
        broken.append(f"the starter {c['starter']} has a join into it")
    linked = {j["from"] for j in c["joins"]} | {j["to"] for j in c["joins"]}
    if len(used) > 1:
        broken += [f"{p} is neither joined nor kept apart" for p in sorted(used - linked)]
    return broken


def score(c: dict, ps: dict, reg: dict) -> int:
    """Its players' criteria met (each counted once), its joins' readings, less its broken rules."""
    return (sum(ps[p]["score"] for p in {x["player"] for x in c["parts"]})
            + sum(POINTS.get(reg[j]["reading"], 0) for j in c["join_ids"]) - RULE_COST * len(c["rules"]))


def common_ground(cs: list[dict]) -> dict:
    """Parts and joins every configuration shares: drawn once."""
    if not cs:
        return {"parts": [], "joins": []}
    parts = set.intersection(*({(p["player"], p["signal"]) for p in c["parts"]} for c in cs))
    joins = set.intersection(*(set(c["join_ids"]) for c in cs))
    return {"parts": [f"{p}:{g}" for p, g in sorted(parts)], "joins": sorted(joins, key=lambda x: int(x[1:]))}


def _starter(c: dict, ps: dict) -> tuple[str, frozenset]:
    p = ps.get(c["starter"])
    if p is None:
        return "", frozenset()
    return p["sender"].lower(), frozenset(x["signal"] for x in c["parts"] if x["player"] == c["starter"])


def head_to_head(cs: list[dict], ps: dict) -> tuple[dict | None, dict | None]:
    ranked = sorted(cs, key=lambda c: (-c["score"], int(c["id"][1:])))
    if not ranked:
        return None, None
    lead = ranked[0]
    ls, lsig = _starter(lead, ps)
    rival = next((c for c in ranked[1:] if _starter(c, ps)[0] != ls or not (_starter(c, ps)[1] & lsig)), None)
    return lead, rival


# ---- CF5-CF6: the debate and the judge --------------------------------------------------------------------------
def table_text(cs: list[dict], ps: dict, reg: dict) -> str:
    out = []
    for c in cs:
        out.append(f"{c['id']} [{', '.join(c['proposers'])}] {c['title']}. Code's score {c['score']}. Starter "
                   f"{c['starter'] or '?'}: {c['starter_why'][:300] or '?'}")
        for p in c["parts"]:
            x = ps[p["player"]]
            out.append(f"   part {x['id']}: {p['signal']} from {x['sender']} -> {x['output']} in {x['responder']} "
                       f"(puzzle {x['puzzle']}, score {x['score']})")
        for jid in c["join_ids"]:
            j = reg[jid]
            what = (f"{j['from']} and {j['to']} kept apart" if j["kind"] == "apart" else
                    f"{j['from']} {j['kind']} {j['to']} via {j['via'] or '?'}"
                    + (f" (draws in {j['cell']}" + (f", receptor {j['receptor']}" if j["receptor"] else "") + ")"
                       if j["kind"] == "recruits" else ""))
            out.append(f"   {jid} {what}: {j['reading']} - {j['basis'][:700]}"
                       + (f" | claim: {j['claim'][:200]}" if j["claim"] else ""))
        out.append(f"   phenotype: {c['phenotype'][:300] or '?'}; gaps: {'; '.join(c['gaps']) or 'none named'}; "
                   f"left out: {'; '.join(x['puzzle'] + ' ' + x['why'][:120] for x in c['left_out']) or 'none'}")
        if c["rules"]:
            out.append("   rules broken: " + "; ".join(c["rules"]))
    return "\n".join(out)


def debate(llm, tag: str, tb, cs: list[dict], ps: dict, reg: dict, lead: dict, rival: dict, case: str,
           rounds: int = 2, max_checks: int | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """Lead against rival configuration; a message is posted only if it changes a join's reading with a card, brings
    a result, or asks for a check (run at once)."""
    posted, dropped, cards = [], [], []
    at_stake = set(lead["join_ids"]) | set(rival["join_ids"])
    max_checks = len(MEMBERS) * rounds if max_checks is None else max_checks  # one check per member per round
    for r in range(1, rounds + 1):
        for m in MEMBERS:
            name, persona = agents.CONFERENCE_MEMBERS[m]
            user = "\n\n".join([case, f"HEAD TO HEAD: the lead {lead['id']} against the rival {rival['id']}.",
                                "THE TWO CONFIGURATIONS:\n" + table_text([lead, rival], ps, reg),
                                "CHECKS RUN SO FAR (cards):\n" + ("\n\n".join(
                                    f"{c['id']} {c['tool']}({json.dumps(c['args'])}) asked by {c['asked_by']}:\n"
                                    f"{c['summary']}" for c in cards) or "(none)"),
                                "THE DEBATE SO FAR:\n" + ("\n".join(f"{p['id']} {p['speaker']}: {p['text']}"
                                                                    for p in posted) or "(nothing posted yet)"),
                                f"Round {r} of {rounds}. Tools you may ask for: {', '.join(CHECK_TOOLS)}."])
            d = _ask(llm, f"{tag}:debate:{r}:{m}", agents.CONFIGURE_DEBATE_SYSTEM.format(role=name, persona=persona),
                     user) or {}
            msg = {"id": f"T{len(posted) + len(dropped) + 1}", "round": r, "speaker": m, "kind": _s(d.get("kind"), 20),
                   "text": _s(d.get("text"), 1200)}
            ev = [x for x in map(str, d.get("evidence") or []) if x in {c["id"] for c in cards if c.get("ok")}]
            if msg["kind"] == "check" and isinstance(d.get("check"), dict) and len(cards) < max_checks:
                ch = d["check"]
                card = _card(tb, len(cards) + 1, _s(ch.get("tool"), 40),
                             ch.get("args") if isinstance(ch.get("args"), dict) else {}, m)
                card["why"] = _s(ch.get("why"), 400)
                cards.append(card)
                msg["card"] = card["id"]
                posted.append(msg)
            elif msg["kind"] == "reading" and ev and d.get("join") in at_stake and d.get("reading") in READINGS:
                j = reg[d["join"]]
                msg.update({"join": j["id"], "from": j["reading"], "to": d["reading"], "evidence": ev})
                j.setdefault("debate_readings", []).append({k: msg[k] for k in ("from", "to", "evidence", "speaker",
                                                                                 "text")})
                j["reading"] = d["reading"]
                posted.append(msg)
            elif msg["kind"] == "result" and ev:
                msg["evidence"] = ev
                posted.append(msg)
            else:
                msg["why_dropped"] = ("no change, result or check" if msg["kind"] not in ("check", "reading", "result")
                                      else "its evidence is not a card that ran" if not ev and msg["kind"] != "check"
                                      else "malformed, not a join at stake, or over the check budget")
                dropped.append(msg)
    return posted, dropped, cards


def judge(llm, tag: str, case: str, cs: list[dict], ps: dict, reg: dict, lead: dict | None, rival: dict | None,
          posted: list[dict], cards: list[dict]) -> dict:
    user = "\n\n".join([case, "THE CONFIGURATIONS (code's readings; joins changed in the debate carry the new "
                              "reading):\n" + table_text(cs, ps, reg),
                        f"Code's provisional lead {lead['id'] if lead else '-'}, rival {rival['id'] if rival else '-'}.",
                        "CARDS:\n" + ("\n\n".join(f"{c['id']} {c['tool']}: {c['summary'][:2500]}" for c in cards)
                                      or "(none)"),
                        "DEBATE:\n" + ("\n".join(f"{p['id']} {p['speaker']}: {p['text']}" for p in posted) or "(none)")])
    d = _ask(llm, f"{tag}:judge", agents.CONFIGURE_JUDGE_SYSTEM, user) or {}
    ids = [c["id"] for c in cs]
    order = sorted(cs, key=lambda c: (-c["score"], int(c["id"][1:])))
    ranking = [i for i in dict.fromkeys(d.get("ranking") or []) if i in ids]
    ranking += [c["id"] for c in order if c["id"] not in ranking]
    overrides = [{"configuration": o.get("configuration"), "why": _s(o.get("why"), 600)}
                 for o in d.get("overrides") or [] if isinstance(o, dict) and o.get("configuration") in ids]
    sc = {c["id"]: c["score"] for c in cs}
    said = {o["configuration"] for o in overrides}
    unstated = [f"{a} above {b}" for k, a in enumerate(ranking) for b in ranking[k + 1:]
                if sc[b] > sc[a] and a not in said]
    lead_id = d.get("lead") if d.get("lead") in ids else (ranking[0] if ranking else None)
    rival_id = d.get("rival") if d.get("rival") in ids and d.get("rival") != lead_id else next(
        (i for i in ranking if i != lead_id), None)
    return {"ranking": ranking, "lead": lead_id, "rival": rival_id, "tie": bool(d.get("tie")),
            "split_by": _s(d.get("split_by"), 600), "why": _s(d.get("why"), 2000),
            "common_ground": _s(d.get("common_ground"), 800), "gaps": [_s(g, 200) for g in d.get("gaps") or []][:8],
            "overrides": overrides, "unstated_overrides": unstated}


def code_tie(verdict: dict, cs: list[dict], ps: dict) -> dict:
    """The judge's lead and rival are a tie when their scores sit within TIE_MARGIN and they start differently: the
    data have not separated the starters, so both are reported with the experiment that splits them."""
    by = {c["id"]: c for c in cs}
    lead, rival = by.get(verdict.get("lead")), by.get(verdict.get("rival"))
    if not (lead and rival):
        return verdict
    gap = abs(lead["score"] - rival["score"])
    if gap > TIE_MARGIN or _starter(lead, ps)[0] == _starter(rival, ps)[0] and _starter(lead, ps)[1] & _starter(rival, ps)[1]:
        return verdict
    return {**verdict, "tie": True, "tie_by": "judge" if verdict.get("tie") else "code",
            "starters": [{"configuration": c["id"], "starter": c["starter"], "score": c["score"]} for c in (lead, rival)],
            "tie_why": f"lead and rival differ by {gap} points (a tie is within {TIE_MARGIN}) and start differently"}


# ---- CF7-CF8: the last critical pass and the first experiment ----------------------------------------------------
def _experiment(x) -> dict:
    x = x if isinstance(x, dict) else {}
    return {k: _s(x.get(k), 400) for k in ("system", "perturb", "measure", "breaks_if")}


def last_pass(llm, tag: str, case: str, c: dict, ps: dict, reg: dict, workers: int = 4) -> tuple[list[dict], dict]:
    """Each specialist attacks the lead configuration's weakest join; one call reads the attacks and names the join
    the first experiment tests."""
    if not c["join_ids"]:
        return [], {"join": None, "why": "the lead configuration has no joins to attack", "experiment": _experiment({}),
                    "favours": ""}
    body = "\n\n".join([case, "THE LEADING CONFIGURATION:\n" + table_text([c], ps, reg)])

    def one(m):
        name, persona = agents.CONFERENCE_MEMBERS[m]
        d = _ask(llm, f"{tag}:attack:{m}", agents.CONFIGURE_ATTACK_SYSTEM.format(role=name, persona=persona),
                 body) or {}
        return {"speaker": m, "join": d.get("join") if d.get("join") in c["join_ids"] else None,
                "why": _s(d.get("why"), 800), "experiment": _experiment(d.get("experiment"))}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        attacks = list(ex.map(one, MEMBERS))
    valid = [a for a in attacks if a["join"]]
    if not valid:
        return attacks, {"join": None, "why": "no attack named a join of the lead", "experiment": _experiment({}),
                         "favours": ""}
    d = _ask(llm, f"{tag}:weakest", agents.CONFIGURE_WEAKEST_SYSTEM, body + "\n\nTHE ATTACKS:\n" + "\n".join(
        f"{a['speaker']} on {a['join']}: {a['why']} Experiment: {json.dumps(a['experiment'])}" for a in valid)) or {}
    jid = d.get("join") if d.get("join") in c["join_ids"] else valid[0]["join"]
    return attacks, {"join": jid, "why": _s(d.get("why"), 800), "experiment": _experiment(d.get("experiment")),
                     "favours": _s(d.get("favours"), 400),
                     **({} if d.get("join") in c["join_ids"] else {"note": "the call named no join of the lead; the "
                                                                            "first attack's join is kept"})}


# ---- the run ------------------------------------------------------------------------------------------------------
def configure(llm, tag: str, tb, puzzles: list[dict], explained: list[dict], phenotype: str, rounds: int = 2,
              workers: int = 4) -> dict:
    ps, notes = players(explained)
    comp = composition(tb)
    text = case_text(puzzles, explained, ps, notes, comp, phenotype)
    res = {"players": ps, "no_players": notes, "composition": comp}
    if not ps:
        return {**res, "status": "no players", "configurations": [], "joins": {}}
    cs = propose(llm, tag, text, ps, workers)
    reg = register(cs, ps, tb, comp)
    explained_ids = {p["puzzle"] for p in ps.values()}
    for c in cs:
        c["rules"] = rules(c, ps, comp, explained_ids)
        c["score"] = score(c, ps, reg)
    lead, rival = head_to_head(cs, ps)
    posted, dropped, cards = (debate(llm, tag, tb, cs, ps, reg, lead, rival, text, rounds) if lead and rival
                              else ([], [], []))
    for c in cs:  # readings the debate changed count in the score the judge sees
        c["score"] = score(c, ps, reg)
    verdict = code_tie(judge(llm, tag, text, cs, ps, reg, lead, rival, posted, cards), cs, ps) if cs else {}
    by = {c["id"]: c for c in cs}
    top = by.get(verdict.get("lead"))
    attacks, first = last_pass(llm, tag, text, top, ps, reg, workers) if top else ([], {})
    keep = [by[i] for i in (verdict.get("lead"), verdict.get("rival")) if i in by]
    return {**res, "status": "configured" if cs else "no configurations", "configurations": cs, "joins": reg,
            "provisional": {"lead": lead["id"] if lead else None, "rival": rival["id"] if rival else None},
            "common_ground": {"all": common_ground(cs), "lead_and_rival": common_ground(keep)},
            "debate": posted, "dropped": dropped, "cards": cards, "judgment": verdict, "attacks": attacks,
            "first_experiment": first}


def run(runner, source, explanations_dir, rounds: int = 2) -> dict:
    """Phase 4 on a source run's records and a phase 2-3 run's explanations, written to configurations.json."""
    from pathlib import Path

    from mechanist.records import Finding

    src, exd = Path(source), Path(explanations_dir)
    ex = json.loads((exd / "explanations.json").read_text())
    pz = json.loads((exd.parent / ex["puzzles_run"] / "puzzles.json").read_text())
    rows = json.loads((src / "findings.json").read_text())["findings"]
    tb = runner.toolbox([Finding.model_validate(f) for f in rows])
    out = configure(runner.llm, "configure", tb, pz["puzzles"], ex["puzzles"], runner.cfg.disease_phenotype or "",
                    rounds)
    res = {"source": src.name, "explanations_run": exd.name, **out}
    (runner.dir / "configurations.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    return res
