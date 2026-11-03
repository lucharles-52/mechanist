"""A run shown as a case-conference group chat: every agent turn as a message by role, tool results as attachments
under the turn that asked for them, a divider per stage, and a pinned panel with the run's progress and what the team
has so far. Reads runs/<id>/transcript.jsonl and the stage outputs; writes one self-contained page.

    uv run python scripts/conference_view.py runs/<run> [--out page.html] [--title "p033 Case Conference"]

Changes nothing in the run, makes no model calls. Today's pipeline runs its agents one after another and they do not
address each other; this view shows a real run in the chat layout of docs/REBUILD.md section 4a, so the gap the
rebuild closes can be seen on real data. Rebuild the page as the run goes on.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation_view import channel

TOOLCALL = re.compile(r"^(?P<purpose>.*?)\s*→\s*(?P<tool>\w+)\((?P<args>.*)\)\s*$", re.S)
LABELS = ("THREADS", "HYPOTHESES", "MODEL", "LINKAGE", "PLAN", "QUESTIONS")


def member(role: str, tag: str) -> tuple[str, str, str]:
    """(key, name, what they do) for a transcript role; 'agent' turns are told apart by their tag."""
    r = role or ""
    if r.startswith("analyst"):
        return "analyst", "Analyst", "runs checks on the data" + (f" · on {r.split()[1]}" if len(r.split()) > 1 else "")
    if r.startswith("linkage scholar"):
        return "linkage", "Linkage scholar", "places each link across medicine"
    if r.startswith("panel:"):
        name = r.split(":", 1)[1].strip()
        return "panel:" + name, name, "specialist, proposes mechanisms"
    if r in ("PI", "PI (candidates)") or (r == "agent" and re.search(r"gate|critic", tag)):
        return "pi", "PI (moderator)", "reviews each stage"
    if r == "agent":
        for pat, key, name, what in ((r"^synthesis:curate", "curator", "Curator", "lists the recurring pieces"),
                                     (r"^synthesis:build", "builder", "Builder", "wires the pieces into circuits"),
                                     (r"^synthesis:literature", "litcheck", "Literature check", "grades each link"),
                                     (r"^therapy", "pharm", "Pharmacologist", "drugs for circuit steps"),
                                     (r"^novelty", "senior", "Senior author", "what is new and publishable"),
                                     (r"^(drylab|ruled_out)", "analyst", "Analyst", "runs checks on the data")):
            if re.search(pat, tag):
                return key, name, what
        return "team", "Team member", "agent"
    names = {"disease scholar": ("scholar", "Disease scholar", "what the field knows"),
             "planner": ("planner", "Planner", "chooses the questions to ask"),
             "summariser": ("summariser", "Summariser", "writes up a stage"),
             "synthesizer": ("synth", "Synthesizer", "builds the evidence ledger"),
             "literature scout": ("scout", "Literature scout", "checks hypotheses against papers"),
             "hypothesizer": ("hyp", "Hypothesizer", "drafts circuits"),
             "experimentalist": ("exp", "Experimentalist", "designs the bench work")}
    return names.get(r, (r or "team", r.title() or "Team member", "agent"))


def _brief(obj) -> list[str]:
    """A parsed answer as a few readable lines."""
    if isinstance(obj, dict):
        if isinstance(obj.get("answer"), str):
            return [obj["answer"]]
        if isinstance(obj.get("circuits"), list):
            return [f"Circuit {c.get('rank', i)}: {c.get('title', '')}" for i, c in enumerate(obj["circuits"], 1)
                    if isinstance(c, dict)]
        if isinstance(obj.get("arms"), list):
            return [f"{len(obj['arms'])} recurring pieces (arms)"] + [f"{a.get('id')}: {a.get('title', '')}"
                                                                     for a in obj["arms"][:8] if isinstance(a, dict)]
        if isinstance(obj.get("readings"), list):
            return [f"Reading {r.get('rank')}: {r.get('title', '')}" for r in obj["readings"] if isinstance(r, dict)]
        lists = {k: v for k, v in obj.items() if isinstance(v, list) and v}
        if lists:
            out = [f"{k.replace('_', ' ')}: {len(v)}" for k, v in lists.items()]
            first = next((x.get("text") for v in lists.values() for x in v if isinstance(x, dict) and x.get("text")), "")
            return out[:8] + ([f"First: {first[:400]}"] if first else [])
        return [json.dumps(obj, ensure_ascii=False)[:500]]
    if isinstance(obj, list):
        return [", ".join(map(str, obj))[:400]]
    return [str(obj)[:500]]


def message(t: dict) -> dict:
    """One transcript turn as a chat message: text paragraphs, an optional label, bullet points and a tool call."""
    text = str(t.get("text") or "").strip()
    out: dict = {"label": "", "paras": [], "bullets": [], "call": None}
    m = TOOLCALL.match(text)
    if m and len(m.group("tool")) < 40:
        out["paras"] = [m.group("purpose").strip() or "(no stated purpose)"]
        out["call"] = {"tool": m.group("tool"), "args": m.group("args")[:300]}
        return out
    if text.startswith("VERDICT"):
        head, _, rest = text.partition(" | ")
        verdict, _, assessment = head.partition(":")
        out["label"] = verdict.replace("VERDICT", "").strip() or "review"
        out["paras"] = [assessment.strip()]
        demands = re.sub(r"^\d+ demands?:\s*", "", rest.strip())
        out["bullets"] = [d.strip() for d in demands.split("; ") if d.strip()][:8]
        return out
    if text.startswith("ANSWER"):
        head, _, body = text.partition(":")
        status = re.search(r"\((.*?)\)", head)
        out["label"] = f"answer · {status.group(1)}" if status else "answer"
        body = body.strip()
        try:
            out["paras"] = _brief(json.loads(body))
        except ValueError:
            out["paras"] = [body[:1500]]
        return out
    lab = next((x for x in LABELS if text.startswith(x + ":")), None)
    if lab:
        out["label"] = lab.lower()
        parts = [p.strip() for p in text[len(lab) + 1:].split(" | ") if p.strip()]
        out["paras"], out["bullets"] = parts[:1], parts[1:12]
        return out
    if text[:1] in "[{":
        try:
            out["paras"] = _brief(json.loads(text))
            return out
        except ValueError:
            pass
    out["paras"] = [text[:1500]]
    return out


def full_results(run: Path) -> dict[str, str]:
    """Tool results as the stages saved them (the transcript keeps a 500-character display copy of each)."""
    out: dict[str, str] = {}
    for f in run.glob("*.json"):
        try:
            d = json.loads(f.read_text())
        except ValueError:
            continue
        for r in (d.get("results") or []) + (d.get("final_results") or []) if isinstance(d, dict) else []:
            if isinstance(r, dict) and r.get("id") and r.get("summary"):
                out.setdefault(str(r["id"]), f"[{r['id']}] {r.get('tool', '')}: {r['summary']}")
    return out


def build(run: Path) -> dict:
    rows = [json.loads(x) for x in (run / "transcript.jsonl").read_text().splitlines() if x.strip()]
    full = full_results(run)
    msgs, by_tag, members, last_channel = [], {}, {}, None
    for t in rows:
        if t.get("kind") == "result":
            target = by_tag.get(t.get("for"))
            if target is not None and target["call"] is not None:
                text = full.get(str(t.get("tag")), str(t.get("text") or ""))
                target["call"].setdefault("results", []).append(text[:3500])
            continue
        if t.get("kind") == "note":
            msgs.append({"sys": str(t.get("text") or "")[:300], "time": str(t.get("time", ""))[11:16]})
            continue
        tag = str(t.get("tag") or "")
        ch = channel(tag)
        if ch and ch[0] != last_channel:
            msgs.append({"stage": ch[1]})
            last_channel = ch[0]
        key, name, what = member(str(t.get("role") or ""), tag)
        members.setdefault(key, {"name": name, "what": what.split(" · ")[0], "turns": 0})
        members[key]["turns"] += 1
        m = {"who": key, "name": name, "what": what, "tag": tag, "time": str(t.get("time", ""))[11:16],
             "model": t.get("model") or "", **message(t)}
        msgs.append(m)
        by_tag[tag] = m
    state = json.loads((run / "state.json").read_text()) if (run / "state.json").exists() else {}
    stages = json.loads((run / "stages.json").read_text()) if (run / "stages.json").exists() else list(state)
    progress = [{"stage": s, "status": (state.get(s) or {}).get("status", "to come")} for s in stages]
    nxt = next((p for p in progress if p["status"] != "complete"), None)
    if nxt is not None and nxt["status"] == "to come":  # only finished stages are recorded: the first other is under way
        nxt["status"] = "running"
    sofar = {"title": "", "items": []}
    for name, title in (("circuits", "Circuits"), ("candidates", "Candidate mechanisms"), ("generate", "Proposed mechanisms")):
        p = run / f"{name}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text())
        items = (d.get("circuits") if isinstance(d, dict) and name == "circuits" else
                 d.get("hypotheses") if isinstance(d, dict) else d) or []
        sofar = {"title": title, "items": [f"{x.get('rank', x.get('id', ''))} · {x.get('title', '')}".strip(" ·")
                                           for x in items if isinstance(x, dict)][:8]}
        break
    if not sofar["items"] and (run / "dossier.json").exists():
        dz = json.loads((run / "dossier.json").read_text()).get("dossier") or {}
        sofar = {"title": "What the field knows (dossier)",
                 "items": [f"{k.replace('_', ' ')}: {len(v)} items" for k, v in dz.items() if isinstance(v, list) and v]}
    cfg = (run / "config.yaml").read_text() if (run / "config.yaml").exists() else ""
    study = re.search(r"^study:\s*(\S+)", cfg, re.M)
    disease = re.search(r"^disease:\s*(.+)$", cfg, re.M)
    return {"run": run.name, "study": study.group(1) if study else "", "disease": disease.group(1).strip() if disease else "",
            "messages": msgs, "members": members, "progress": progress, "sofar": sofar,
            "turns": sum(1 for m in msgs if m.get("who")), "results": sum(len((m.get("call") or {}).get("results", []))
                                                                       for m in msgs if m.get("who"))}


def page(data: dict, title: str) -> str:
    return TEMPLATE.replace("__TITLE__", title).replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))


TEMPLATE = r"""<title>__TITLE__</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
/* Layout: members rail | the run as a chat | pinned case panel. Tokens from DESIGN.md (cl_analysis "Lab Notebook"). */
:root { --paper:#f7f6f2; --sheet:#fcfcfb; --shade:#f0efec; --rule:#e3e1da; --ink:#0b0b0b; --ink-soft:#52514e; --pencil:#6e6c64;
  --olive:#55702a; --olive-wash:#e6ebd9; --caution-wash:#fff4d6; --caution-rule:#a8801f; --caution-ink:#8a5a00;
  --ok:#2f6b2f; --ok-wash:#e8f0e2; --bad:#b23a2e;
  --sans: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --paper:#121211; --sheet:#1a1a19; --shade:#242422; --rule:#34342f;
  --ink:#ffffff; --ink-soft:#c3c2b7; --pencil:#8f8e86; --olive:#b7c98f; --olive-wash:#2c3320; --caution-wash:#3a3017; --caution-rule:#a8862f;
  --caution-ink:#e0b04f; --ok:#8fc28a; --ok-wash:#1f2b1d; --bad:#ff8a7a; color-scheme: dark; } }
:root[data-theme="dark"] { --paper:#121211; --sheet:#1a1a19; --shade:#242422; --rule:#34342f; --ink:#ffffff; --ink-soft:#c3c2b7; --pencil:#8f8e86;
  --olive:#b7c98f; --olive-wash:#2c3320; --caution-wash:#3a3017; --caution-rule:#a8862f; --caution-ink:#e0b04f; --ok:#8fc28a; --ok-wash:#1f2b1d;
  --bad:#ff8a7a; color-scheme: dark; }
* { box-sizing: border-box; }
body { background: var(--paper); color: var(--ink); font: 400 14px/1.45 var(--sans); margin: 0; }
:focus-visible { outline: 2px solid var(--olive); outline-offset: 1px; }
.top { background: var(--sheet); border-bottom: 1px solid var(--rule); padding-block: 10px;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.top-row, .wrap { max-width: 1360px; margin: 0 auto; }
.top-row { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; }
.brand { font-weight: 700; font-size: 15px; } .brand small { display: block; font-weight: 400; font-size: 12px; color: var(--pencil); }
.spacer { flex: 1; }
.btn { background: var(--sheet); border: 1px solid var(--rule); border-radius: 6px; padding: 3px 9px; font-size: 12px; cursor: pointer; color: var(--ink); }
.btn[aria-pressed="true"] { background: var(--olive); border-color: var(--olive); color: var(--sheet); }
.wrap { padding-block: 14px 30px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.notice { background: var(--caution-wash); border: 1px solid var(--caution-rule); border-radius: 8px; padding: 9px 14px; font-size: 13px; }
.notice b { color: var(--caution-ink); }
.grid { display: grid; grid-template-columns: 210px minmax(0, 1fr) 330px; gap: 16px; margin-top: 14px; align-items: start; }
.grid > * { min-width: 0; }
.rail, .panel { position: sticky; top: 12px; display: flex; flex-direction: column; gap: 12px; }
.label { font-size: 12px; font-weight: 600; color: var(--ink-soft); }
.members { list-style: none; margin: 6px 0 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.members li { display: flex; align-items: center; gap: 8px; padding: 4px 6px; border-radius: 6px; font-size: 13px; cursor: pointer; }
.members li.off { opacity: .45; }
.members li small { display: block; font-size: 11px; color: var(--pencil); line-height: 1.2; }
.members li .n { margin-left: auto; font-size: 11px; color: var(--pencil); font-variant-numeric: tabular-nums; }
.av { flex: none; width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font-size: 10px; font-weight: 700;
  background: var(--shade); border: 1px solid var(--rule); color: var(--ink-soft); }
.av.pi { background: var(--olive-wash); border-color: var(--olive); color: var(--olive); }
.ai { font-size: 10px; font-weight: 600; letter-spacing: .04em; border: 1px solid var(--rule); border-radius: 4px; padding: 0 4px; color: var(--pencil); }
.chat { background: var(--sheet); border: 1px solid var(--rule); border-radius: 10px; }
.chat-head { padding: 12px 16px; border-bottom: 1px solid var(--rule); }
.chat-head h1 { font-size: 15px; margin: 0 0 2px; } .chat-head p { margin: 0; font-size: 12px; color: var(--ink-soft); }
.feed { padding: 4px 16px 12px; }
.stagebar { margin: 14px 0 4px; padding: 6px 10px; background: var(--shade); border: 1px solid var(--rule); border-radius: 6px; font-size: 12px; font-weight: 600; color: var(--ink-soft); }
.sys { font-size: 11px; color: var(--pencil); padding: 4px 0 4px 38px; }
.msg { display: flex; gap: 10px; padding: 9px 0; border-top: 1px solid var(--rule); }
.stagebar + .msg { border-top: 0; }
.body { min-width: 0; flex: 1; }
.meta { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; }
.meta .name { font-weight: 700; } .meta .role { font-size: 12px; color: var(--ink-soft); }
.meta time { font-size: 11px; color: var(--pencil); margin-left: auto; font-variant-numeric: tabular-nums; }
.lab { display: inline-block; font-size: 11px; border: 1px solid var(--rule); border-radius: 14px; padding: 0 8px; color: var(--ink-soft); margin-top: 3px; }
.lab.revise { border-color: var(--caution-rule); background: var(--caution-wash); color: var(--caution-ink); }
.lab.pass, .lab.sign_off { border-color: var(--ok); color: var(--ok); background: var(--ok-wash); }
.text { margin-top: 3px; max-width: 75ch; } .text p { margin: 0 0 5px; overflow-wrap: anywhere; }
.text ul { margin: 2px 0 0; padding-left: 18px; } .text li { margin-bottom: 2px; overflow-wrap: anywhere; }
.att { margin-top: 5px; border: 1px solid var(--rule); border-radius: 8px; background: var(--paper); font-size: 12px; max-width: 75ch; }
.att summary { cursor: pointer; padding: 5px 10px; list-style: none; color: var(--ink-soft); }
.att summary::-webkit-details-marker { display: none; }
.att summary::before { content: "▸ "; color: var(--pencil); } .att[open] summary::before { content: "▾ "; }
.att pre { margin: 0; padding: 4px 10px 8px; white-space: pre-wrap; overflow-wrap: anywhere; font: 11.5px/1.45 var(--mono); color: var(--ink-soft); max-height: 320px; overflow: auto; }
.card { background: var(--sheet); border: 1px solid var(--rule); border-radius: 8px; padding: 12px 14px; }
.card h2 { font-size: 13px; margin: 0 0 6px; } .card p, .card li { font-size: 12.5px; } .card p { margin: 0 0 6px; color: var(--ink-soft); }
.card ul { margin: 0; padding-left: 16px; }
.prog { list-style: none; margin: 0; padding: 0; font-size: 12px; columns: 2; }
.prog li { padding: 1px 0; } .prog .complete { color: var(--ok); } .prog .running { color: var(--caution-ink); font-weight: 600; } .prog .to-come { color: var(--pencil); }
.composer { border-top: 1px solid var(--rule); padding: 10px 16px; font-size: 12px; color: var(--pencil); background: var(--shade); border-radius: 0 0 10px 10px; }
@media (max-width: 1100px) { .grid { grid-template-columns: minmax(0, 1fr) 300px; } .rail { display: none; } }
@media (max-width: 760px) { .grid { grid-template-columns: minmax(0, 1fr); } .panel { position: static; order: -1; } .meta time { margin-left: 0; } }
</style>
<header class="top"><div class="top-row">
  <div class="brand" id="brand"></div><span class="spacer"></span>
  <span class="label">Show</span>
  <button class="btn" id="fAll" aria-pressed="true" type="button">Everything</button>
  <button class="btn" id="fTalk" aria-pressed="false" type="button">Reviews and answers only</button>
</div></header>
<div class="wrap">
  <div class="notice" role="note"><b>A real run, shown as a chat.</b> Every message below is an actual turn of this Mechanist run, in the order it ran; tool results open under the turn that asked for them. Today's pipeline runs its agents one after another, and they do not yet address or answer each other: that is what the case conference (docs/REBUILD.md, section 4a) will change. Agents are AI; what they write is for generating hypotheses.</div>
  <div class="grid">
    <aside class="rail" aria-label="Members"><div><div class="label">Members (click to hide or show)</div><ul class="members" id="members"></ul></div></aside>
    <main class="chat" aria-label="The run">
      <div class="chat-head"><h1 id="head"></h1><p id="sub"></p></div>
      <div class="feed" id="feed"></div>
      <div class="composer">Writing to this run goes through the portal's live inbox (docs/LIVE.md); this view only reads the record.</div>
    </main>
    <aside class="panel" aria-label="The run so far">
      <div class="card"><h2>Where the run is</h2><ul class="prog" id="prog"></ul></div>
      <div class="card"><h2 id="sofarH">What the team has so far</h2><ul id="sofar"></ul></div>
      <div class="card"><h2>How to read it</h2><p>The PI's reviews are the moderator's messages; analysts each pursue one question (Q ids) with tool calls; the hypothesizer drafts circuits; the curator and builders merge them. A verdict "revise" sends the stage back with the listed demands.</p></div>
    </aside>
  </div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
(() => {
  const D = JSON.parse(document.getElementById("data").textContent);
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const ini = (n) => n.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  $("#brand").innerHTML = `${esc(D.study)} · ${esc(D.disease)}<small>Mechanist run ${esc(D.run)} as a case conference</small>`;
  $("#head").textContent = `${D.turns} turns, ${D.results} tool results`;
  $("#sub").textContent = "Newest at the bottom. Rebuilt from the run's transcript; it changes nothing in the run.";
  const hidden = new Set();
  let talkOnly = false;
  function msg(m) {
    if (m.stage) return `<div class="stagebar">${esc(m.stage)}</div>`;
    if (m.sys) return talkOnly ? "" : `<div class="sys">${esc(m.time)} · ${esc(m.sys)}</div>`;
    if (hidden.has(m.who)) return "";
    if (talkOnly && !m.label) return "";
    const lab = m.label ? `<span class="lab ${esc(m.label.split(" ")[0])}">${esc(m.label)}</span>` : "";
    const paras = m.paras.map((p) => `<p>${esc(p)}</p>`).join("");
    const bullets = m.bullets.length ? `<ul>${m.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : "";
    const call = m.call ? `<details class="att"><summary>ran ${esc(m.call.tool)}(${esc(m.call.args.slice(0, 120))}) · ${(m.call.results || []).length} result${(m.call.results || []).length === 1 ? "" : "s"}</summary>${(m.call.results || []).map((r) => `<pre>${esc(r)}</pre>`).join("")}</details>` : "";
    return `<article class="msg"><span class="av ${m.who === "pi" ? "pi" : ""}" aria-hidden="true">${esc(ini(m.name))}</span><div class="body">
      <div class="meta"><span class="name">${esc(m.name)}</span><span class="ai">AI</span><span class="role">${esc(m.what)}</span><time>${esc(m.time)}</time></div>
      ${lab}<div class="text">${paras}${bullets}</div>${call}</div></article>`;
  }
  function render() { $("#feed").innerHTML = D.messages.map(msg).join(""); }
  $("#members").innerHTML = Object.entries(D.members).map(([k, v]) =>
    `<li data-k="${esc(k)}" tabindex="0"><span class="av ${k === "pi" ? "pi" : ""}">${esc(ini(v.name))}</span><span>${esc(v.name)}<small>${esc(v.what)}</small></span><span class="n">${v.turns}</span></li>`).join("");
  document.querySelectorAll("#members li").forEach((li) => {
    const toggle = () => { const k = li.dataset.k; hidden.has(k) ? hidden.delete(k) : hidden.add(k); li.classList.toggle("off"); render(); };
    li.addEventListener("click", toggle);
    li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
  });
  $("#fAll").addEventListener("click", () => { talkOnly = false; $("#fAll").setAttribute("aria-pressed", "true"); $("#fTalk").setAttribute("aria-pressed", "false"); render(); });
  $("#fTalk").addEventListener("click", () => { talkOnly = true; $("#fTalk").setAttribute("aria-pressed", "true"); $("#fAll").setAttribute("aria-pressed", "false"); render(); });
  $("#prog").innerHTML = D.progress.map((p) => `<li class="${esc(p.status.replace(" ", "-"))}">${p.status === "complete" ? "✓" : p.status === "running" ? "▶" : "·"} ${esc(p.stage)}</li>`).join("");
  $("#sofarH").textContent = D.sofar.title || "What the team has so far";
  $("#sofar").innerHTML = (D.sofar.items.length ? D.sofar.items : ["Nothing yet"]).map((x) => `<li>${esc(x)}</li>`).join("");
  render();
})();
</script>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--title", default="")
    a = ap.parse_args()
    data = build(a.run)
    out = a.out or a.run / "conference.html"
    out.write_text(page(data, a.title or f"{data['study']} Case Conference"))
    print(f"wrote {out}: {data['turns']} turns, {data['results']} tool results, {len(data['members'])} members")


if __name__ == "__main__":
    main()
