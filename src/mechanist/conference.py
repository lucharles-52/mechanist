"""The case conference (docs/REBUILD.md, sections 4 and 4a). Members talk in one shared chat about one question; the
analyst runs checks with the study's tools when a disagreement needs one, and each check comes back as one card, not
as chat; the conference ends with a plan whose predictions are frozen. The scientist is a member: a message that
arrives in runs/<run>/inbox/ is read before the next turn, and that turn takes it up.

    runs/<run>/conference.yaml          the question, the source run and the budget
    runs/<run>/conference.jsonl         every turn in order (messages, cards, the scientist's messages): the record
    runs/<run>/conference_state.json    the live comparison: puzzles, explanations, ranking, checks, plan
    runs/<run>/conference_now.json      who is speaking or working now, for the page
    runs/<run>/conference_results.json  the analyst's tool results, in full
    runs/<run>/ledger/                  the frozen evidence it starts from, copied from the source run

A resumed conference replays its recorded turns in order (no model call) and goes on from the first one missing, so
a scientist's message is read at the same place again.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from mechanist import agents
from mechanist import investigate as inv
from mechanist.records import Dataset, Finding, Hypothesis, Question, ToolCall, ToolResult

LEDGER = ("load", "findings", "dossier", "check", "chase", "revise")
ROLES = tuple(agents.CONFERENCE_MEMBERS)
SPECIALISTS = ("clinician", "immunologist", "tissue", "outsider")
SCIENTIST_KINDS = ("question", "fact", "steer", "answer", "idea", "result")
FACT_KINDS = ("fact", "result", "answer")
_REF = re.compile(r"\b([RF]\d{1,5}|[CEPX]\d{1,3})\b")
TESTS = ("sufficiency", "necessity", "order", "function")
STILL = ("it moved nothing (no explanation, prediction, ranking with a reason, check, finding that a check cannot split "
         "two explanations, confirmation with a cited id, or question to the scientist)")


@dataclass
class ConferenceConfig:
    question: str
    source: str
    rounds: int = 5  # conference rounds at most; the moderator may stop earlier, never before min_rounds
    min_rounds: int = 2
    checks: int = 8  # analyst checks in the whole conference
    ask_wait: int = 0  # seconds to wait for the scientist's answer to a question, only while someone has the page open

    @classmethod
    def from_yaml(cls, path: Path) -> ConferenceConfig:
        return cls(**yaml.safe_load(path.read_text()))


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _s(x, cap: int = 2000) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()[:cap]


def _ids(x) -> list[str]:
    return [_s(i, 20) for i in (x if isinstance(x, list) else [x] if x else []) if _s(i, 20)]


class Conference:
    def __init__(self, runner, cfg: ConferenceConfig):
        self.r = runner
        self.cfg = cfg
        self.dir: Path = runner.dir
        self.turns: list[dict] = []
        self.replay: list[dict] = []
        self.results: dict[str, ToolResult] = {}  # the ledger's and the conference's, by id
        self.mine: list[ToolResult] = []  # the conference's own (conference_results.json)

    # ---- setup -----------------------------------------------------------------------------------------------
    def setup(self) -> None:
        """Copy the frozen evidence from the source run (once) and build the case packet."""
        led = self.dir / "ledger"
        led.mkdir(exist_ok=True)
        src = Path(self.cfg.source)
        for name in LEDGER:
            if not (led / f"{name}.json").exists():
                shutil.copy2(src / f"{name}.json", led / f"{name}.json")
        (self.dir / "conference.yaml").write_text(yaml.safe_dump(asdict(self.cfg), sort_keys=False))
        ctx = {n: json.loads((led / f"{n}.json").read_text()) for n in LEDGER}
        ds = Dataset.model_validate(ctx["load"])
        self.disease = self.r.cfg.disease
        self.reference = ds.reference_group
        self.comparators = [g for g in ds.groups if g not in (self.disease, self.reference)]
        fs = [Finding.model_validate(f) for f in ctx["findings"]["findings"]]
        self.finding_ids = {f.id for f in fs}
        shown = [f for f in fs if f.id in set(ctx["findings"]["digest_ids"])]
        shown = sorted(sorted(shown, key=lambda f: -f.priority)[: self.r.cfg.investigate_digest], key=lambda f: f.id)
        base = agents.build_context(ds, shown, ctx["findings"]["chance_separations"])
        base += "\n\nDo we see the pathology? (the team's check):\n" + agents.check_text(ctx["check"].get("summary") or {})
        self.dossier = agents.dossier_text(ctx["dossier"].get("dossier") or {})
        qs = [Question.model_validate(q) for q in ctx["chase"]["questions"] + ctx["revise"].get("final_questions", [])]
        for r in ctx["chase"]["results"] + ctx["revise"].get("final_results", []):
            self.results[r["id"]] = ToolResult.model_validate(r)
        self.ledger_log = agents.thread_log(qs, cap=320)
        top = max([int(i[1:]) for i in self.results if i[1:].isdigit()] + [0])
        self.first_rid = (top // 1000 + 1) * 1000 + 1
        self.tb = self.r.toolbox(fs)
        if self.tb.has_cells:
            _ = self.tb.cells
        self.differences = self.tb.difference_account()
        self.signals = self.tb.raised_signals(self.disease)
        self.phenotype = self.r.cfg.disease_phenotype or "(not given)"
        contract = (f"THE QUESTION: {self.cfg.question}\nDisease: {self.disease}. Comparator disease(s): "
                    f"{', '.join(self.comparators) or 'none'}. Normal skin: {self.reference}. Every difference names "
                    f"all three. Scope: these patients' tissue and this disease.")
        self.base = base
        self.packet_core = "\n\n".join([
            contract, f"Disease phenotype (study configuration, not data): {self.phenotype}", base, self.differences,
            self.signals, "WHAT THE INVESTIGATION FOUND (the frozen evidence ledger: earlier questions, answers and "
                          "their result ids; cite the ids):\n" + self.ledger_log])
        rp = self.dir / "conference_results.json"
        if rp.exists():
            self.mine = [ToolResult.model_validate(x) for x in json.loads(rp.read_text())]
            self.results.update({x.id: x for x in self.mine})
        tp = self.dir / "conference.jsonl"
        if tp.exists():
            self.replay = [json.loads(ln) for ln in tp.read_text().splitlines() if ln.strip()]
        self.state = {
            "question": self.cfg.question, "disease": self.disease, "comparators": self.comparators,
            "reference": self.reference, "study": self.r.cfg.study, "run": self.dir.name, "source": src.name,
            "members": {k: {"name": n, "brief": b} for k, (n, b) in agents.CONFERENCE_MEMBERS.items()},
            "moment": "framing", "round": 0, "puzzles": [], "explanations": [], "ranking": [], "disagreement": None,
            "checks": [], "unsplit": [], "asks": [], "facts": [], "plan": {"experiments": [], "treatments": [],
                                                                          "frozen_at": None},
            "done": None, "started": _now(), "finished": None, "updated": _now()}

    def packet(self, dossier: bool = True) -> str:
        return self.packet_core + ("\n\nWHAT THE FIELD KNOWS (the team's literature dossier):\n" + self.dossier
                                   if dossier else "")

    # ---- records ---------------------------------------------------------------------------------------------
    def _write_state(self) -> None:
        self.state["updated"] = _now()
        p = self.dir / "conference_state.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1, ensure_ascii=False))
        tmp.replace(p)

    def _doing(self, speaker: str | None, doing: str) -> None:
        p = self.dir / "conference_now.json"
        p.write_text(json.dumps({"speaker": speaker, "doing": doing, "since": _now()}))

    def _reuse(self, step: str) -> dict | None:
        """The recorded turn at this place, when the conference is being resumed and it is this step."""
        i = len(self.turns)
        if i < len(self.replay):
            if self.replay[i].get("step") == step:
                return self.replay[i]
            self._truncate(i)  # the record went another way from here (code changed): continue fresh
        return None

    def _truncate(self, i: int) -> None:
        self.replay = self.replay[:i]
        (self.dir / "conference.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in self.replay))

    def _post(self, turn: dict) -> dict:
        if len(self.turns) >= len(self.replay):
            with (self.dir / "conference.jsonl").open("a") as fh:
                fh.write(json.dumps(turn, ensure_ascii=False) + "\n")
        self.turns.append(turn)
        self._write_state()
        return turn

    def _tid(self) -> str:
        return f"T{len(self.turns) + 1:03d}"

    def _known(self) -> set[str]:
        st = self.state
        return (set(self.results) | self.finding_ids | {c["id"] for c in st["checks"]}
                | {e["id"] for e in st["explanations"]} | {p["id"] for p in st["puzzles"]}
                | {x["id"] for x in st["plan"]["experiments"]})

    def _unknown(self, d: dict) -> list[str]:
        known = self._known()
        text = json.dumps(d, ensure_ascii=False)
        new_e = len(d.get("propose") or []) if isinstance(d.get("propose"), list) else 0
        new_p = len(d.get("puzzles") or []) if isinstance(d.get("puzzles"), list) else 0
        soon = ({f"E{len(self.state['explanations']) + k}" for k in range(1, new_e + 1)}
                | {f"P{len(self.state['puzzles']) + k}" for k in range(1, new_p + 1)}
                | {f"X{k}" for k in range(1, 10)} | {f"C{len(self.state['checks']) + 1}"})
        out = []
        for m in _REF.findall(text):
            if m in known or m in soon or inv.normalize_id(m) in known:
                continue
            out.append(m)
        return list(dict.fromkeys(out))

    # ---- the scientist ---------------------------------------------------------------------------------------
    def _inbox(self) -> list[dict]:
        """New messages from the scientist, posted as turns in arrival order (replayed ones come from the record)."""
        new = []
        while len(self.turns) < len(self.replay) and self.replay[len(self.turns)].get("kind") == "scientist":
            t = self.replay[len(self.turns)]
            self._apply_scientist(t)
            new.append(self._post(t))
        if len(self.turns) < len(self.replay):
            return new
        seen = {t.get("message") for t in self.turns if t.get("kind") == "scientist"}
        folder = self.dir / "inbox"
        for p in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            if p.stem in seen or p.name.endswith(".portal.json"):
                continue
            try:
                m = json.loads(p.read_text())
            except ValueError:
                continue
            kind = _s(m.get("kind"), 20).lower()
            to = _s(m.get("to"), 20).lower()
            t = {"id": self._tid(), "at": _now(), "step": f"scientist:{p.stem}", "kind": "scientist", "speaker": "you",
                 "message": p.stem, "by": _s(m.get("by"), 120), "sent_at": _s(m.get("at"), 40),
                 "msg_kind": kind if kind in SCIENTIST_KINDS else "question", "to": to if to in ROLES else "all",
                 "reply_to": _s(m.get("reply_to"), 10), "text": _s(m.get("text"), 4000),
                 "source": _s(m.get("source"), 500), "moment": self.state["moment"], "round": self.state["round"],
                 "marks": [], "attachments": []}
            if not t["text"]:
                continue
            self._apply_scientist(t)
            new.append(self._post(t))
        return new

    def _apply_scientist(self, t: dict) -> None:
        if t["msg_kind"] in FACT_KINDS:
            self.state["facts"].append({"turn": t["id"], "kind": t["msg_kind"], "text": t["text"], "source": t["source"]})
        if t["msg_kind"] == "answer":
            for a in self.state["asks"]:
                if not a.get("answered") and (not t["reply_to"] or t["reply_to"] == a["turn"]):
                    a["answered"] = t["id"]
                    break

    def _take_up(self) -> None:
        """Every new message from the scientist is answered next: by the member it is addressed to, else the
        moderator."""
        for t in self._inbox():
            who = t["to"] if t["to"] in ROLES else "moderator"
            src = f" (source: {t['source']})" if t["source"] else ""
            how = {"fact": "It is a fact with its source: weigh it as evidence and say what it changes.",
                   "result": "It is a bench result: bench evidence outranks any correlation in these data; say what "
                             "it changes for each explanation it bears on.",
                   "steer": "It is a steer: follow it unless the data argue against it, and if they do, say why.",
                   "idea": "It is an explanation they propose: add it with propose (title it as theirs), develop "
                           "it to its strongest version, and say how it compares.",
                   "answer": "It answers a question the conference asked them: use it, and say what it changes.",
                   "question": "It is a question: answer it directly, with the evidence."}[t["msg_kind"]]
            self._say(who, f"reply:{t['message']}",
                      f"The scientist wrote [{t['id']}]: \"{t['text']}\"{src}. Take it up now, before anything "
                      f"else, replying to {t['id']}. {how}", reply_to=t["id"], idea=t["msg_kind"] == "idea")

    def _watching(self) -> bool:
        p = self.dir / ".watching"
        return p.exists() and time.time() - p.stat().st_mtime < 60

    def _wait_for_answer(self) -> None:
        """A question to the scientist waits a set time, only while someone has the page open; then the conference
        goes on with its stated default."""
        if not self.cfg.ask_wait or len(self.turns) < len(self.replay) or not self._watching():
            return
        self._doing("you", "waiting for your answer")
        end = time.time() + self.cfg.ask_wait
        folder = self.dir / "inbox"
        seen = {t.get("message") for t in self.turns if t.get("kind") == "scientist"}
        while time.time() < end:
            if folder.is_dir() and any(p.stem not in seen for p in folder.glob("*.json")
                                       if not p.name.endswith(".portal.json")):
                return
            time.sleep(3)

    # ---- what the members read -------------------------------------------------------------------------------
    def chat_text(self) -> str:
        names = {k: n for k, (n, _b) in agents.CONFERENCE_MEMBERS.items()} | {"you": "the scientist", "all": "all"}
        out = []
        for t in self.turns:
            if t["kind"] == "card":
                c = t["card"]
                out.append(f"[{t['id']}] CARD {c['id']} (the analyst's check, asked in {t['reply_to']}): {c['question']} "
                           f"-> {c['status']}: {c['answer']} (results: {', '.join(c['result_ids']) or 'none'})"
                           + (f" Would separate them: {c['decisive_observation']}" if c.get("decisive_observation") else ""))
            elif t["kind"] == "scientist":
                out.append(f"[{t['id']}] THE SCIENTIST ({t['msg_kind']}) to {names.get(t['to'], 'all')}: {t['text']}"
                           + (f" (source: {t['source']})" if t["source"] else ""))
            else:
                head = names[t["speaker"]] + (f" to {names.get(t['to'], t['to'])}" if t["to"] != "all" else "")
                out.append(f"[{t['id']}] {head}" + (f" (re {t['reply_to']})" if t["reply_to"] else "") + f": {t['text']}"
                           + (f"  <{'; '.join(t['marks'])}>" if t["marks"] else ""))
        return "\n".join(out) or "(nothing yet)"

    def comparison_text(self) -> str:
        st = self.state
        by = {e["id"]: e for e in st["explanations"]}
        out = ["Puzzles:"] + ([f"- {p['id']}: {p['text']} (why surprising: {p['why']}; any explanation must account "
                               f"for: {p['must_explain']})" for p in st["puzzles"]] or ["- (none yet)"])
        out.append("Explanations, best first:")
        for k, eid in enumerate(st["ranking"], 1):
            e = by[eid]
            out.append(f"{k}. {e['id']} [{e['by']}] {e['title']}: {e['claim']} Starts: {e['starts']}. Maintains: "
                       f"{e['maintains']}. {e['sender']} -[{e['signal']}]-> {e['receptor']} on {e['responder']}. "
                       f"Explains: {', '.join(e['puzzles']) or '-'}. Awkward: {e['awkward'] or '-'}. Bridge: "
                       f"{e['bridge'] or '-'}. Predictions: {' | '.join(e['predictions']) or '-'}."
                       + (f" LOWERED: {e['lowered']['reason']} ({e['lowered']['basis']})" if e.get("lowered") else ""))
        if not st["ranking"]:
            out.append("- (none yet)")
        if st["disagreement"]:
            d = st["disagreement"]
            out.append(f"Now on: {d['text']} (between {', '.join(d['between']) or '-'}; {d['member']} answers)")
        for c in st["checks"]:
            out.append(f"Check {c['id']} ({c['turn']}): {c['question']} -> {c['status']}")
        for u in st["unsplit"]:
            out.append(f"Cannot split {', '.join(u['between'])}" + (f" with {u['check']}" if u["check"] else "")
                       + f": {u['why']}")
        for a in st["asks"]:
            out.append(f"Asked the scientist ({a['turn']}): {a['question']} Default until answered: {a['default']}"
                       + (f" ANSWERED in {a['answered']}" if a.get("answered") else ""))
        for f in st["facts"]:
            out.append(f"From the scientist ({f['turn']}, {f['kind']}): {f['text']}" + (f" [{f['source']}]" if f["source"] else ""))
        for x in st["plan"]["experiments"]:
            out.append(f"Planned {x['id']}: {x['title']} ({x['tests']}; {x['system']}; readout {x['readout']}). "
                       + " ".join(f"{k}: {v}." for k, v in x["predictions"].items()))
        return "\n".join(out)

    # ---- a member speaks -------------------------------------------------------------------------------------
    def _say(self, speaker: str, step: str, instruction: str, reply_to: str = "", dossier: bool = True,
             idea: bool = False, free: str = "") -> dict | None:
        """One member's message. free: the mark of a turn whose job is to open or to ask (the moderator's opening
        and widening question), posted even when it changes nothing in the comparison."""
        old = self._reuse(step)
        if old is not None:
            if old.get("kind") == "message":
                self._apply(speaker, old.get("data") or {}, old, idea)
            return self._post(old)
        name, brief = agents.CONFERENCE_MEMBERS[speaker]
        self._doing(speaker, "writing")
        tag = f"conference:{len(self.turns) + 1:03d}:{speaker}"
        d, note = None, ""
        for attempt in range(2):
            user = agents.CONFERENCE_USER.format(
                packet=self.packet(dossier), chat=self.chat_text(), comparison=self.comparison_text(), name=name,
                brief=brief, instruction=instruction + note, form=agents.CONFERENCE_FORM)
            got = agents.conference_turn(self.r.llm, tag + ("#again" if attempt else ""), user)
            if got is None:
                break
            bad = self._unknown(got)
            preview = self._apply(speaker, got, None, idea, dry=True)
            if (preview or got.get("check") or free) and not bad:
                d = got
                break
            d = got
            note = ("\n\nYOUR LAST DRAFT could not be posted: " + "; ".join(
                ([f"it cites ids the conference does not have ({', '.join(bad)})"] if bad else [])
                + ([] if preview or got.get("check") or free else [STILL]))
                    + ". Write it again so it does.")
        if d is None:
            self.r.event(stage="conference", action="no turn", speaker=speaker, step=step)
            return None
        bad = self._unknown(d)
        text = _s(d.get("text"), 2500) + (f" [not found in this conference: {', '.join(bad)}]" if bad else "")
        to = _s(d.get("to"), 20).lower()
        rt = _s(d.get("reply_to"), 10) or reply_to
        turn = {"id": self._tid(), "at": _now(), "step": step, "kind": "message", "speaker": speaker,
                "to": to if to in ROLES or to == "you" else "all",
                "reply_to": rt if rt in {t["id"] for t in self.turns} else reply_to,
                "text": text, "moment": self.state["moment"], "round": self.state["round"], "marks": [],
                "attachments": [], "data": {k: v for k, v in d.items() if k not in ("text", "to", "reply_to")}}
        marks = self._apply(speaker, turn["data"], turn, idea) or ([free] if free else [])
        if not marks and not turn["data"].get("check"):
            self.r.event(stage="conference", action="dropped", speaker=speaker, step=step, text=text[:300])
            return None
        turn["marks"] = marks
        turn["attachments"] = [m for m in _REF.findall(text) if m in self.results]
        return self._post(turn)

    def _apply(self, speaker: str, d: dict, turn: dict | None, idea: bool = False, dry: bool = False) -> list[str]:
        """Check a turn's structured parts and apply them to the live comparison; returns its marks (what was learned
        or changed). dry: only say what the marks would be."""
        st = json.loads(json.dumps(self.state)) if dry else self.state
        tid = turn["id"] if turn else "T?"
        marks: list[str] = []
        by = {e["id"]: e for e in st["explanations"]}
        made = []
        for p in d.get("puzzles") or [] if isinstance(d.get("puzzles"), list) else []:
            if isinstance(p, dict) and _s(p.get("text")):
                pid = f"P{len(st['puzzles']) + 1}"
                st["puzzles"].append({"id": pid, "text": _s(p.get("text"), 600), "why": _s(p.get("why"), 600),
                                      "must_explain": _s(p.get("must_explain"), 600), "turn": tid})
                made.append(pid)
        if made:
            marks.append(f"named puzzles {made[0]}–{made[-1]}" if len(made) > 1 else f"named puzzle {made[0]}")
        for e in d.get("propose") or [] if isinstance(d.get("propose"), list) else []:
            if not isinstance(e, dict) or not _s(e.get("title")) or not _s(e.get("claim")):
                continue
            eid = f"E{len(st['explanations']) + 1}"
            x = {"id": eid, "by": "you" if idea else speaker, "turn": tid, "title": _s(e.get("title"), 120),
                 **{k: _s(e.get(k), 800) for k in ("claim", "starts", "maintains", "sender", "signal", "receptor",
                                                   "responder", "awkward", "bridge")},
                 "puzzles": [p for p in _ids(e.get("puzzles")) if p in {q["id"] for q in st["puzzles"]}],
                 "predictions": [_s(e.get("prediction"), 600)] if _s(e.get("prediction")) else [], "lowered": None}
            st["explanations"].append(x)
            st["ranking"].append(eid)
            by[eid] = x
            marks.append(f"proposed {eid}: {x['title']}")
        for v in d.get("revise") or [] if isinstance(d.get("revise"), list) else []:
            if not isinstance(v, dict) or _s(v.get("id"), 10) not in by:
                continue
            e = by[_s(v.get("id"), 10)]
            changed = [k for k in ("claim", "starts", "maintains", "bridge", "awkward") if _s(v.get(k))]
            for k in changed:
                e[k] = _s(v.get(k), 800)
            if _s(v.get("prediction")):
                e["predictions"].append(_s(v.get("prediction"), 600))
                marks.append(f"added a prediction to {e['id']}")
            if changed:
                marks.append(f"developed {e['id']}")
        rk = d.get("rank") if isinstance(d.get("rank"), dict) else {}
        order = [i for i in dict.fromkeys(_ids(rk.get("order"))) if i in by]
        if order and len(_s(rk.get("reason"))) >= 10:
            new = order + [i for i in st["ranking"] if i not in order]
            if new != st["ranking"]:
                marks.append(f"ranked {new[0]} first" if new[0] != (st["ranking"] or [None])[0] else
                             "re-ranked: " + " > ".join(new[:4]))
                st["ranking"] = new
            st["rank_reason"] = _s(rk.get("reason"), 800)
        for lw in d.get("lower") or [] if isinstance(d.get("lower"), list) else []:
            if not isinstance(lw, dict) or _s(lw.get("id"), 10) not in by:
                continue
            e = by[_s(lw.get("id"), 10)]
            basis = _s(lw.get("basis"), 20).lower()
            cited = [inv.cited_id(i, self.results) for i in _ids(lw.get("result_ids"))]
            ctl = lw.get("control") if isinstance(lw.get("control"), dict) else None
            pool = [i for i in cited if i] + ([inv.cited_id(ctl.get("id"), self.results)] if ctl else []) + (
                [inv.cited_id(ctl.get("known_by"), self.results)] if ctl else [])
            v, b, control, note = inv.evidence_verdict("rejected" if basis in ("bench", "literature") else "weakened",
                                                       basis, ctl, [i for i in pool if i], self.results,
                                                       self.r.cfg.lab_results)
            if v in ("weakened", "rejected"):
                e["lowered"] = {"reason": _s(lw.get("reason"), 600), "basis": b, "control": control, "turn": tid,
                                "scope": "the disease" if v == "rejected" else "these patients"}
                st["ranking"] = [i for i in st["ranking"] if i != e["id"]] + [e["id"]]
                marks.append(f"lowered {e['id']} for {e['lowered']['scope']}"
                             + (f" (control {control['id']})" if control else ""))
            else:
                marks.append(f"{e['id']} stays: {note.split(':')[0]}")
        ch = d.get("check") if isinstance(d.get("check"), dict) else {}
        if len(_s(ch.get("question"))) >= 10 and len(st["checks"]) < self.cfg.checks:
            marks.append("asked the analyst for a check")
        cs = d.get("cannot_split") if isinstance(d.get("cannot_split"), dict) else {}
        between = [i for i in _ids(cs.get("between")) if i in by]
        if len(between) >= 2:
            st["unsplit"].append({"between": between, "check": _s(cs.get("check"), 10), "why": _s(cs.get("why"), 600),
                                  "turn": tid})
            marks.append(f"cannot split {' and '.join(between)}" + (f" with {_s(cs.get('check'), 10)}"
                                                                   if _s(cs.get("check")) else ""))
        cf = d.get("confirms") if isinstance(d.get("confirms"), dict) else {}
        if _s(cf.get("what")) and any(i in self._known() or inv.normalize_id(i) in self._known() for i in _ids(cf.get("ids"))):
            marks.append(f"confirmed: {_s(cf.get('what'), 90)}")
        dg = d.get("disagreement") if isinstance(d.get("disagreement"), dict) else {}
        if len(_s(dg.get("text"))) >= 10:
            member = _s(dg.get("member"), 20).lower()
            st["disagreement"] = {"text": _s(dg.get("text"), 600), "between": [i for i in _ids(dg.get("between"))
                                                                              if i in by],
                                  "member": member if member in SPECIALISTS + ("analyst", "experimentalist") else "",
                                  "turn": tid, "round": st["round"]}
            marks.append(f"now on: {_s(dg.get('text'), 90)}")
        ak = d.get("ask_you") if isinstance(d.get("ask_you"), dict) else {}
        if len(_s(ak.get("question"))) >= 10:
            st["asks"].append({"id": f"A{len(st['asks']) + 1}", "turn": tid, "question": _s(ak.get("question"), 600),
                               "why": _s(ak.get("why"), 600), "default": _s(ak.get("default"), 600)})
            marks.append(f"asked you: {_s(ak.get('question'), 90)}")
        xs = []
        for x in d.get("experiments") or [] if isinstance(d.get("experiments"), list) else []:
            preds = x.get("predictions") if isinstance(x, dict) and isinstance(x.get("predictions"), dict) else {}
            preds = {k: _s(v, 600) for k, v in preds.items() if k in by and _s(v)}
            if not _s(x.get("title")) or len(preds) < 2:  # an experiment that cannot tell two explanations apart
                continue
            xid = f"X{len(st['plan']['experiments']) + 1}"
            tests = _s(x.get("tests"), 20).lower()
            st["plan"]["experiments"].append({"id": xid, "title": _s(x.get("title"), 200),
                                              "tests": tests if tests in TESTS else "other",
                                              "system": _s(x.get("system"), 300), "readout": _s(x.get("readout"), 300),
                                              "predictions": preds, "turn": tid})
            xs.append(xid)
        if xs:
            marks.append(f"planned {xs[0]}–{xs[-1]}" if len(xs) > 1 else f"planned {xs[0]}")
        trs = [t for t in d.get("treatments") or [] if isinstance(t, dict) and _s(t.get("target"))] if isinstance(
            d.get("treatments"), list) else []
        if trs:
            st["plan"]["treatments"] = [{"rank": int(t.get("rank") or k) if str(t.get("rank") or k).isdigit() else k,
                                         "target": _s(t.get("target"), 120), "drug": _s(t.get("drug"), 200),
                                         "explanations": [i for i in _ids(t.get("explanations")) if i in by],
                                         "why": _s(t.get("why"), 600), "against": _s(t.get("against"), 600)}
                                        for k, t in enumerate(trs, 1)]
            marks.append(f"ranked {len(trs)} treatments (research only)")
        dn = d.get("done") if isinstance(d.get("done"), dict) else {}
        if speaker == "moderator" and _s(dn.get("why")) and (
                st["moment"] == "plan" or (st["moment"] == "round" and st["round"] >= self.cfg.min_rounds)):
            st["done"] = {"why": _s(dn.get("why"), 600), "turn": tid, "round": st["round"]}
            marks.append("closed the rounds" if st["moment"] == "round" else "closed the conference")
        return marks

    # ---- the analyst's checks --------------------------------------------------------------------------------
    def _check(self, asked: dict) -> dict | None:
        """Run the check a turn asked for as one investigation thread with the tools; post it as a card, then the
        analyst says what it means."""
        ch = (asked.get("data") or {}).get("check") or {}
        if len(_s(ch.get("question"))) < 10 or len(self.state["checks"]) >= self.cfg.checks:
            return None
        cid = f"C{len(self.state['checks']) + 1}"
        step = f"check:{cid}"
        old = self._reuse(step)
        if old is not None:
            card = self._post(old)
            self.state["checks"].append({"id": cid, "turn": asked["id"], "question": old["card"]["question"],
                                         "status": old["card"]["status"]})
        else:
            q = Question(id=cid, kind=inv.normalize_kind(ch.get("kind")), text=_s(ch.get("question"), 800),
                         cells=[_s(c, 60) for c in ch.get("cells") or [] if _s(c)][:4],
                         genes=[_s(g, 30) for g in ch.get("genes") or [] if _s(g)][:8], why=_s(ch.get("why"), 600))
            k = len(self.state["checks"])
            base = self.first_rid + k * (self.r.cfg.thread_steps + 2)
            own: list[ToolResult] = []
            self._doing("analyst", f"running check {cid}")

            def execute(tool, args):
                res = self.tb.run(ToolCall(tool=tool, args=args), f"R{base + len(own):04d}")
                own.append(res)
                self._doing("analyst", f"running check {cid}: {tool}")
                return res
            hyps = [Hypothesis(id=e["id"], title=f"{e['title']}: {e['claim']}", disease=self.disease)
                    for e in self.state["explanations"]]
            log = self.ledger_log + "".join(f"\n{c['id']} (this conference) {c['question']} -> {c['status']}"
                                            for c in self.state["checks"])
            system, user = agents.thread_prompt(self.base + "\n\n" + self.differences, self.phenotype, hyps,
                                                self.tb.catalog_text(), log, q, None, self.r.cfg.thread_steps,
                                                self.signals if inv.asks_upstream(q) else "")
            ans, _steps = agents.run_thread(self.r.llm, f"conference:{cid}", system, user, execute,
                                            self.r.cfg.thread_steps, self.r.cfg.thread_result_cap)
            self.mine += own
            self.results.update({x.id: x for x in own})
            (self.dir / "conference_results.json").write_text(json.dumps([x.model_dump() for x in self.mine],
                                                                         ensure_ascii=False))
            ans = ans or {}
            pool = [x.id for x in own]
            cands = []
            for c in ans.get("candidates") or []:
                if isinstance(c, dict) and _s(c.get("ligand")):
                    v, _basis, _control, note = inv.evidence_verdict(c.get("verdict"), c.get("basis"), c.get("control"),
                                                                     pool, self.results, self.r.cfg.lab_results)
                    cands.append({"ligand": _s(c.get("ligand"), 60), "sender": _s(c.get("sender"), 60),
                                  "receptor": _s(c.get("receptor"), 60), "verdict": v, "note": note,
                                  "reason": _s(c.get("reason"), 400)})
            status = _s(ans.get("status"), 30) or "no answer"
            card = {"id": cid, "question": q.text, "asked_by": asked["speaker"], "status": status,
                    "answer": _s(ans.get("answer"), 1500) or "The check ended without an answer.",
                    "result_ids": pool, "tools": [x.tool for x in own], "candidates": cands,
                    "results": [{"id": x.id, "tool": x.tool, "args": x.args, "ok": x.ok,
                                 "summary": agents.clip(x.summary, 1500)} for x in own],
                    "decisive_observation": _s(ans.get("decisive_observation"), 400),
                    "observable_here": _s(ans.get("observable_here"), 20)}
            n = len(own)
            card_turn = {"id": self._tid(), "at": _now(), "step": step, "kind": "card", "speaker": "analyst",
                         "to": "all", "reply_to": asked["id"], "text": f"Ran a check: {q.text}", "card": card,
                         "moment": self.state["moment"], "round": self.state["round"],
                         "marks": [f"{cid}: {n} result{'s' if n != 1 else ''}"], "attachments": pool}
            self.state["checks"].append({"id": cid, "turn": asked["id"], "question": q.text, "status": status})
            card = self._post(card_turn)
        c = card["card"]
        shown = agents.results_text([self.results[i] for i in c["result_ids"] if i in self.results], cap=1200)
        self._say("analyst", f"read:{cid}",
                  f"You ran {cid} (the card {card['id']}, asked by the {asked['speaker']} in {asked['id']}). Its full "
                  f"results:\n{shown}\nTell the conference what it shows for the disagreement now worked on, in plain "
                  f"words, citing its result ids. Say which explanation it favours and why; use cannot_split when it "
                  f"cannot tell them apart, confirms when it confirms the current assessment, and lower only with a "
                  f"positive control.", reply_to=card["id"])
        return card

    def _say_and_check(self, speaker: str, step: str, instruction: str, **kw) -> dict | None:
        """Take up the scientist's new messages, then this turn, then the check it asked for (if any)."""
        self._take_up()
        t = self._say(speaker, step, instruction, **kw)
        if t is not None:
            if (t.get("data") or {}).get("ask_you"):
                self._wait_for_answer()
            if (t.get("data") or {}).get("check"):
                self._check(t)
        return t

    # ---- the conference --------------------------------------------------------------------------------------
    def run(self) -> dict:
        self.setup()
        self._write_state()
        self._framing()
        self._ideas()
        self._rounds()
        self._plan()
        self._take_up()
        self.state["finished"] = _now()
        self.state["moment"] = "closed"
        self._write_state()
        self._doing(None, "finished")
        return self.state

    def _framing(self) -> None:
        st = self.state
        st["moment"] = "framing"
        self._say_and_check("moderator", "framing:open",
                            "Open the conference. State the question as a contract: what is to be explained, against "
                            "which comparator disease and normal skin, in these patients or the disease. Say what is "
                            "established about timing in this disease, and ask the clinician for the puzzles. Do not "
                            "summarise the literature's account of the disease yet: Fresh eyes proposes before hearing "
                            "it. Use text and to.", free="opened the question")
        self._say_and_check("clinician", "framing:puzzles",
                            "Name 3-6 puzzles for this question: observations that are surprising, why, and what any "
                            "explanation must account for (the comparator that lacks it, the cells involved, what it "
                            "sits with). Ask what is known about which cells come first. If something only the "
                            "scientist can tell (the clinical course, a treatment response) would change the work, "
                            "ask them (ask_you) with the default you will assume. Use text, puzzles and ask_you.")

    def _ideas(self) -> None:
        self.state["moment"] = "ideas"
        self._say_and_check("outsider", "ideas:outsider",
                            "Propose 1-2 whole explanations for the question from the puzzles and the data alone. You "
                            "have not seen the literature dossier; do not reach for the disease's usual account. Each "
                            "explanation says what starts it and what keeps it going. Use text and propose.",
                            dossier=False)
        for who in ("immunologist", "tissue", "clinician"):
            self._say_and_check(who, f"ideas:{who}",
                                "Propose 1-2 whole explanations from your field that are not yet on the table, or "
                                "develop one that is (revise); say plainly what does not fit in the others. Use text, "
                                "propose and revise; reply to the message you engage with.")
        self._say_and_check("moderator", "ideas:widen",
                            "Widen the field before the rounds. Choose the most useful of these and ask one member by "
                            "role to answer it: what produced the first of each loop's signal before its recruited "
                            "cells were there (which cells are present earlier in this disease, and what they make, "
                            "raised beyond the comparator, that induces it); could a causal direction be reversed; do "
                            "two explanations share an upstream cause; is a compensatory response being mistaken for a "
                            "driver. Use text and to.", free="widened the field")
        ask = next((t["to"] for t in self.turns if t["step"] == "ideas:widen"), "outsider")
        self._say_and_check(ask if ask in SPECIALISTS else "outsider", "ideas:widened",
                            "Answer the moderator's widening question. Propose the explanations it produces, each "
                            "whole and developed (start, upkeep, bridge, prediction), or develop an existing one "
                            "(revise). Use text, propose and revise.")
        self._say_and_check("moderator", "ideas:field",
                            "Set the field for the rounds. Rank the explanations for the question (rank, with the "
                            "reason). Pick the first disagreement: where the leading explanations predict different "
                            "things that matter for the question, and name the member who answers (disagreement). If "
                            "a check in these data could settle it, ask the analyst (check, with what it should split).")

    def _rounds(self) -> None:
        st = self.state
        st["moment"] = "round"
        for rnd in range(1, self.cfg.rounds + 1):
            if st["done"]:
                break
            st["round"] = rnd
            dis = st["disagreement"]
            if not dis or (rnd > 1 and (dis.get("round") != rnd - 1 or dis.get("turn") != self._last_close)):
                self._say_and_check("moderator", f"round{rnd}:pick",
                                    "Pick the disagreement that matters most for the question now, between the leading "
                                    "explanations, and name the member who answers (disagreement). If a check in "
                                    "these data could settle it, ask the analyst (check).")
            dis = st["disagreement"] or {}
            by = {e["id"]: e for e in st["explanations"]}
            member = dis.get("member") or next((by[i]["by"] for i in dis.get("between", []) if by[i]["by"] in SPECIALISTS),
                                               "immunologist")
            member = member if member in SPECIALISTS + ("experimentalist",) else "immunologist"
            self._say_and_check(member, f"round{rnd}:answer",
                                f"The moderator asked you: {dis.get('text') or 'take up the leading disagreement'}. "
                                f"Answer it with the evidence: argue your case, develop your explanation to its "
                                f"strongest version (revise: bridge, prediction), or concede and say why. If a check in "
                                f"these data would settle a point, ask the analyst (check).")
            rivals = [by[i]["by"] for i in dis.get("between", []) if i in by and by[i]["by"] in SPECIALISTS
                      and by[i]["by"] != member]
            spoken = {t["speaker"] for t in self.turns if t.get("round") == rnd}
            rival = rivals[0] if rivals else next((s for s in SPECIALISTS if s not in spoken and s != member), "clinician")
            self._say_and_check(rival, f"round{rnd}:rival",
                                f"Answer the {agents.CONFERENCE_MEMBERS[member][0]}: push back where the argument or "
                                f"the evidence fails, or agree and say what that changes. Add a prediction that tells "
                                f"your explanation from theirs, or say that no check here can split them "
                                f"(cannot_split).")
            close = self._say_and_check(
                "moderator", f"round{rnd}:close",
                f"Close round {rnd}. Update the ranking with the reason, citing what changed (rank). Then either pick "
                f"the next disagreement (disagreement, and a check if one in these data would settle it) or, if the "
                f"remaining disagreement needs new evidence or one explanation clearly leads, stop the rounds (done, "
                f"with why)." + (" This is the last round: stop the rounds." if rnd == self.cfg.rounds else "")
                + (f" Do not stop before round {self.cfg.min_rounds}." if rnd < self.cfg.min_rounds else ""))
            self._last_close = close["id"] if close else None

    _last_close: str | None = None

    def _plan(self) -> None:
        st = self.state
        st["moment"] = "plan"
        st["done"] = None
        lead = ", ".join(st["ranking"][:4])
        self._say_and_check("experimentalist", "plan:experiments",
                            f"Write the plan: 2-4 experiments that separate the leading explanations ({lead}). For "
                            f"each: what it tests (sufficiency, necessity, order or function), the system (the "
                            f"patients' own cells first), the readout, and what each of at least two explanations "
                            f"predicts it will show (experiments). Order them by what they would change. Use text and "
                            f"experiments.")
        self._say_and_check("clinician", "plan:treatments",
                            "Rank treatments for the leading explanations (research only, not advice for a patient): "
                            "for each, the target, a drug, which explanations it follows from, why, and what argues "
                            "against it. Use text and treatments.")
        if st["plan"]["experiments"]:
            st["plan"]["frozen_at"] = _now()
        self._say_and_check("moderator", "plan:close",
                            "Close the conference for the scientist: the leading explanation for the question and how "
                            "sure the conference is (a judgment, labelled as one), the strongest evidence for and "
                            "against it, what would prove it wrong, and the first experiment. The plan's predictions "
                            "are frozen now. Use text and done.")


def start(source: Path, run_dir: Path, question: str, **kw) -> tuple:
    """A Runner for a new conference run on the source run's configuration, and the conference's settings."""
    from mechanist.runner import RunConfig, Runner
    run_dir.mkdir(parents=True, exist_ok=True)
    yml = run_dir / "conference.yaml"
    cfg = (ConferenceConfig.from_yaml(yml) if yml.exists() else
           ConferenceConfig(question=question, source=str(source.resolve()), **kw))
    rc = RunConfig.from_yaml(Path(cfg.source) / "config.yaml")
    return Runner(rc, run_dir), cfg
