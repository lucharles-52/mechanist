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
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from mechanist import agents
from mechanist import investigate as inv
from mechanist.records import Dataset, Finding, Hypothesis, Question, ToolCall, ToolResult

LEDGER = ("load", "findings", "dossier", "check", "chase", "revise")


class ConferenceError(RuntimeError):
    """The conference cannot start on this source run (its message says what to fix)."""
ROLES = tuple(agents.CONFERENCE_MEMBERS)
SPECIALISTS = ("clinician", "immunologist", "tissue", "outsider")
SCIENTIST_KINDS = ("question", "fact", "steer", "answer", "idea", "result")
FACT_KINDS = ("fact", "result", "answer")
_REF = re.compile(r"\b([RF]\d{1,5}|[CEPX]\d{1,3})\b")
TESTS = ("sufficiency", "necessity", "order", "function")
# a proposal made apart (the leap probe's puzzle-and-starter framing, which reached LIGHT in 5 of 5 samples on p033)
ALONE = ("Propose 1-3 whole explanations for the question on your own: nobody else's proposals are shown to you, and "
         "yours is posted beside theirs. Work from the puzzle: what is surprising and what any explanation must account "
         "for. The puzzles are the clinician's reading: check a claim in them against the data before you rely on it "
         "(a claim about every sender rests only on the genes its result tested). Ask what started it and what keeps it "
         "going. A self-sustaining loop needs a starter: for each explanation, say what produced the first of the "
         "signal before any recruited cells were there, which cells are present earlier in this disease, and what they "
         "make, raised here beyond the comparator, that is known to induce the response directly or through a receptor "
         "the responding cells carry (each proposal's starter). Weigh every signal this disease raises beyond every "
         "comparator before you choose, and the analyst's upstream screen if it is on the record: each candidate "
         "sender, its receptor on the responding cells, and whether every disease sample is above every comparator. "
         "Use text and propose.")
STOP = frozenset(("the", "and", "for", "with", "that", "this", "from", "what", "which", "were", "was", "have", "has",
                  "their", "there", "these", "those", "does", "into", "than", "then", "only", "also", "about",
                  "would", "could", "should", "your", "each", "other", "more", "most", "when", "where", "while",
                  "been", "being", "both", "either", "any", "some", "such", "them", "they", "very", "just", "over",
                  "under", "after", "before", "known", "know", "tell", "give", "data", "case", "lesion", "lesions",
                  "patient", "patients"))
SAME_TOPIC = 0.38  # word overlap at which a new question to the scientist repeats an open one (calibrated on M1)
_SYMBOL = re.compile(r"\b[A-Z][A-Z0-9]{1,9}(?:-[A-Z0-9]{1,4})?\b")
# The close is what the scientist reads. Written as a commitment, in this order, because the first closes led with
# the answer and then buried it in hedges, and one ended on a caveat without ever naming the next experiment.
CLOSE = """Close the conference for the scientist. Say what you think is going on, in this order, and keep to it:
1. OUR ANSWER: the leading explanation in one or two plain sentences, stated as the conference's best reading of
   what is happening in this tissue. Name it (E id) and say it as a claim, not as an uncertainty.
2. THE RIVAL: the closest explanation that is still live, in one sentence, and the single observation that would
   tell it from the leader.
3. HOW TO SETTLE IT: the first experiment from the plan, by X id, what it measures, and what each of the two
   predicts. If a result the scientist can get from records or the clinic would move it more, say that instead.
4. HOW SURE, AND WHAT WOULD BREAK IT: your confidence as a judgment, labelled as one, in a few words; then the one
   or two things that most weaken the leader, and what finding would prove it wrong.
Write for a biologist reading quickly: plain sentences about cells and signals, no more than six or seven result
ids in the whole message, and no lists of what the data cannot do. "The data cannot say" is not a conclusion: every
conference ends with a best reading and a way to test it, however provisional. Do not end on a caveat or on what is
impossible here; the last sentence names the next thing to do. The plan's predictions are frozen now.
Use text and done."""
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
    # who proposes apart, before anyone sees another's proposal (the circuit stage's independent attempts reached
    # LIGHT on p033 where one shared transcript did not)
    independent: list[str] = field(default_factory=lambda: ["outsider", "immunologist", "tissue", "clinician"])

    @classmethod
    def from_yaml(cls, path: Path) -> ConferenceConfig:
        return cls(**yaml.safe_load(path.read_text()))


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _s(x, cap: int = 2000) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()[:cap]


def _ids(x) -> list[str]:
    return [_s(i, 20) for i in (x if isinstance(x, list) else [x] if x else []) if _s(i, 20)]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9-]{3,}", str(text).lower()) if w not in STOP}


def same_topic(a: str, b: str) -> bool:
    """Two questions on one topic: much of the shorter one's words are in the other."""
    return _overlap(a, b) >= SAME_TOPIC


APART = ("text", "to", "reply_to", "puzzles", "propose", "ask_you", "check")


def apart(d: dict) -> dict:
    """A draft made apart sees no one else's explanations, so any E id it writes names its own proposals: keep only
    what adds to the conference (puzzles, proposals with their own starters, a question, a check), and drop an
    "E1:" its author put in front of a title (M1c: an immunologist's "starter for E1" overwrote Fresh eyes' E1)."""
    out = {k: v for k, v in d.items() if k in APART}
    if isinstance(out.get("propose"), list):
        out["propose"] = [{**e, "title": re.sub(r"^\s*E\d+\s*[:.)-]\s*", "", str(e.get("title") or ""))}
                          if isinstance(e, dict) else e for e in out["propose"]]
    return out


def _overlap(a, b) -> float:
    x, y = _words(a), _words(b)
    return len(x & y) / min(len(x), len(y)) if x and y else 0.0


def one_part(question: str) -> str:
    """"" when a check asks one thing (at most two sentences and 45 words, one question, no steps); else why not.
    On M1 the checks written as several steps came back partial or unanswered."""
    q = _s(question, 4000)
    sentences = [x for x in re.split(r"(?<=[.?!])\s+(?=[A-Z])", q) if x]
    if len(sentences) > 2 or len(q.split()) > 45 or q.count("?") > 1 or re.search(
            r"\b(step \d|\(\d\)|\d\)\s|first,|second,)", q, re.IGNORECASE):
        return ("a check asks ONE thing in one sentence of at most 45 words; this one has several parts: ask the "
                "first part only, and the rest later if it still matters")
    return ""


class Conference:
    def __init__(self, runner, cfg: ConferenceConfig):
        self.r = runner
        self.cfg = cfg
        self.dir: Path = runner.dir
        self.turns: list[dict] = []
        self.replay: list[dict] = []
        self.results: dict[str, ToolResult] = {}  # the ledger's and the conference's, by id
        self.mine: list[ToolResult] = []  # the conference's own (conference_results.json)
        self._issues: list[str] = []  # what the last _apply refused, said back to the member once
        self._dry_state: dict = {}  # the comparison as the last _apply left it (a dry run's copy)
        self._last_close: str | None = None  # the moderator's last round close (a disagreement it picked carries over)

    # ---- setup -----------------------------------------------------------------------------------------------
    def setup(self) -> None:
        """Copy the frozen evidence from the source run (once) and build the case packet."""
        led = self.dir / "ledger"
        led.mkdir(exist_ok=True)
        src = Path(self.cfg.source)
        from mechanist import build
        build.require_same(src)  # SPEC S7: the ledger was made by this code tree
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
        if not fs:
            # p061 (31 October): a source run whose findings scan wrote an empty list silently disabled the raised
            # ligands, the upstream screen and the autocrine check, and three openly autocrine explanations took the
            # top three ranks unflagged. A conference without findings is not worth running.
            raise ConferenceError(
                f"{src.name} has no findings ({src / 'findings.json'} lists none), so the conference would have no "
                f"ligands raised beyond the comparator, no cell types and no gene names: its starter test, upstream "
                f"screen and autocrine check would all pass or fail by default. Fix the source run's findings stage "
                f"first (a single-patient design needs per-sample comparisons), then start the conference on it.")
        self.finding_ids = {f.id for f in fs}
        shown = [f for f in fs if f.id in set(ctx["findings"]["digest_ids"])]
        shown = sorted(sorted(shown, key=lambda f: -f.priority)[: self.r.cfg.investigate_digest], key=lambda f: f.id)
        base = agents.build_context(ds, shown, ctx["findings"]["chance_separations"])
        base += "\n\nDo we see the pathology? (the team's check):\n" + agents.check_text(ctx["check"].get("summary") or {})
        if self.r.cfg.design == "index_patient":  # one patient (or a few): comparisons are per sample, as in the pipeline
            base += "\n\n" + agents.INDEX_PATIENT.format(patient=self.r.cfg.disease)
        base += agents.lab_text(self.r.cfg.lab_results)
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
        self.raised = self.tb.raised_ligands(self.disease)  # ligand -> cell types raising it beyond every comparator
        self.genes = {f.feature for f in fs} | set(self.raised)
        self.lineages = sorted({f.cell_type for f in fs if f.cell_type})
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
    def chat_text(self, upto: int | None = None) -> str:
        names = {k: n for k, (n, _b) in agents.CONFERENCE_MEMBERS.items()} | {"you": "the scientist", "all": "all"}
        out = []
        for t in self.turns[:upto]:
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

    def comparison_text(self, puzzles_only: bool = False) -> str:
        st = self.state
        by = {e["id"]: e for e in st["explanations"]}
        out = ["Puzzles:"] + ([f"- {p['id']}: {p['text']} (why surprising: {p['why']}; any explanation must account "
                               f"for: {p['must_explain']})" for p in st["puzzles"]] or ["- (none yet)"])
        if puzzles_only:  # a proposal made apart sees the case and the puzzles, not the others' explanations
            return "\n".join(out + [f"Asked the scientist ({a['id']}): {a['question']}" for a in st["asks"]])
        out.append("Explanations, best first:")
        for k, eid in enumerate(st["ranking"], 1):
            e = by[eid]
            out.append(f"{k}. {e['id']} [{e['by']}] {e['title']}: {e['claim']} Starts: {e['starts']}. Maintains: "
                       f"{e['maintains']}. {e['sender']} -[{e['signal']}]-> {e['receptor']} on {e['responder']}. "
                       f"Explains: {', '.join(e['puzzles']) or '-'}. Awkward: {e['awkward'] or '-'}. Bridge: "
                       f"{e['bridge'] or '-'}. Predictions: {' | '.join(e['predictions']) or '-'}. "
                       + self.starter_text(e)
                       + (f" LOWERED: {e['lowered']['reason']} ({e['lowered']['basis']})" if e.get("lowered") else ""))
        if not st["ranking"]:
            out.append("- (none yet)")
        if st["disagreement"]:
            d = st["disagreement"]
            out.append(f"Now on: {d['text']} (between {', '.join(d['between']) or '-'}; {d['member']} answers)")
        if st["explanations"]:
            out.append("Starters side by side (code's reading; an autocrine starter does not explain a difference "
                       "from the comparator):")
            for e in st["explanations"]:
                raised = (self.raised_in(e["starter"]["signal"], e["starter"]["from"]) if e.get("starter")
                          else self.raised_in(f"{e['starts']} {e['signal']}"))
                out.append(f"- {e['id']}: {(e.get('starter') or {}).get('signal') or '(none given)'} from "
                           f"{(e.get('starter') or {}).get('from') or '?'} — {self.raised_words(raised)}"
                           + ("; autocrine" if self.autocrine(e) else ""))
        for c in st["checks"]:
            out.append(f"Check {c['id']} ({c['turn']}): {c['question']} -> {c['status']}")
        for u in st["unsplit"]:
            out.append(f"Cannot split {', '.join(u['between'])}" + (f" with {u['check']}" if u["check"] else "")
                       + f": {u['why']}")
        for a in st["asks"]:
            out.append(f"Asked the scientist ({a['id']}, {a['turn']}; do not ask again): {a['question']} Default until "
                       f"answered: {a['default']}" + (f" ANSWERED in {a['answered']}" if a.get("answered") else ""))
        for f in st["facts"]:
            out.append(f"From the scientist ({f['turn']}, {f['kind']}): {f['text']}" + (f" [{f['source']}]" if f["source"] else ""))
        for x in st["plan"]["experiments"]:
            out.append(f"Planned {x['id']}: {x['title']} ({x['tests']}; {x['system']}; readout {x['readout']}). "
                       + " ".join(f"{k}: {v}." for k, v in x["predictions"].items()))
        return "\n".join(out)

    # ---- a member speaks -------------------------------------------------------------------------------------
    def _draft(self, speaker: str, instruction: str, tag: str, dossier: bool = True, view: int | None = None):
        """One model call for a member's message. view: only the first `view` turns are shown (a proposal made
        apart), and only the puzzles of the comparison."""
        name, brief = agents.CONFERENCE_MEMBERS[speaker]
        user = agents.CONFERENCE_USER.format(
            packet=self.packet(dossier), chat=self.chat_text(view), comparison=self.comparison_text(view is not None),
            name=name, brief=brief, instruction=instruction, form=agents.CONFERENCE_FORM)
        return agents.conference_turn(self.r.llm, tag, user)

    def _say(self, speaker: str, step: str, instruction: str, reply_to: str = "", dossier: bool = True,
             idea: bool = False, free: str = "", view: int | None = None, prepared: dict | None = None,
             need_starters: bool = False) -> dict | None:
        """One member's message. free: the mark of a turn whose job is to open or to ask (the moderator's opening
        and widening question), posted even when it changes nothing in the comparison. view and prepared: a
        proposal made apart (drafted already, in parallel with the others). need_starters: every explanation must
        leave this turn with a starter."""
        old = self._reuse(step)
        if old is not None:
            if old.get("kind") == "message":
                self._apply(speaker, old.get("data") or {}, old, idea)
            return self._post(old)
        self._doing(speaker, "writing")
        tag = f"conference:{len(self.turns) + 1:03d}:{speaker}"
        d, note = None, ""
        for attempt in range(2):
            got = (prepared if attempt == 0 and prepared is not None else
                   self._draft(speaker, instruction + note, tag + ("#again" if attempt else ""), dossier, view))
            if got is None:
                break
            if view is not None:
                got = apart(got)
            bad = self._unknown(got)
            preview = self._apply(speaker, got, None, idea, dry=True)
            issues = list(self._issues)
            if need_starters:
                bare = [e["id"] for e in self._dry_state["explanations"] if not e.get("starter")]
                if bare:
                    issues.append(f"give a starter for every explanation: {', '.join(bare)} still have none")
            if (preview or free) and not bad and not issues:
                d = got
                break
            d = got
            note = ("\n\nYOUR LAST DRAFT could not be posted as it was: " + "; ".join(
                ([f"it cites ids the conference does not have ({', '.join(bad)})"] if bad else []) + issues
                + ([] if preview or free else [STILL])) + ". Write it again so it does.")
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
        if not marks:
            self.r.event(stage="conference", action="dropped", speaker=speaker, step=step, text=text[:300])
            return None
        turn["marks"] = marks
        turn["attachments"] = [m for m in _REF.findall(text) if m in self.results]
        return self._post(turn)

    def _apply(self, speaker: str, d: dict, turn: dict | None, idea: bool = False, dry: bool = False) -> list[str]:
        """Check a turn's structured parts and apply them to the live comparison; returns its marks (what was learned
        or changed). dry: only say what the marks would be."""
        st = json.loads(json.dumps(self.state)) if dry else self.state
        self._dry_state = st
        tid = turn["id"] if turn else "T?"
        marks: list[str] = []
        issues: list[str] = []  # parts refused, said back to the member once (_say)
        by = {e["id"]: e for e in st["explanations"]}
        own: list[dict] = []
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
                 "predictions": [_s(e.get("prediction"), 600)] if _s(e.get("prediction")) else [], "lowered": None,
                 "starter": None}
            st["explanations"].append(x)
            st["ranking"].append(eid)
            by[eid] = x
            marks.append(f"proposed {eid}: {x['title']}")
            sv = e.get("starter") if isinstance(e.get("starter"), dict) else {}
            if _s(sv.get("signal")):
                own.append({**sv, "id": eid})  # a proposal that carries its own starter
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
        given = {}
        for sv in [*(d.get("starters") if isinstance(d.get("starters"), list) else []), *own]:
            if isinstance(sv, dict) and _s(sv.get("id"), 10) in by and _s(sv.get("signal")):
                given[_s(sv.get("id"), 10)] = sv
        for sv in given.values():
            e = by[_s(sv.get("id"), 10)]
            e["starter"] = {k: _s(sv.get(k), 600) for k in ("signal", "from", "receptor", "known")} | {"turn": tid}
            raised = self.raised_in(e["starter"]["signal"], e["starter"]["from"])
            e["starter"]["raised"] = raised
            marks.append(f"starter for {e['id']}: {e['starter']['signal'][:60]} from {e['starter']['from'][:40] or '?'} ("
                         + self.raised_words(raised) + ")")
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
                                                       self.r.cfg.lab_results, _s(lw.get("quote"), 3000))
            if v in ("weakened", "rejected"):
                e["lowered"] = {"reason": _s(lw.get("reason"), 600), "basis": b, "control": control, "turn": tid,
                                "quote": inv.quoted_passage(lw.get("quote"))
                                if b in inv.STANDING_BASES else "",
                                "scope": "the disease" if v == "rejected" else "these patients"}
                st["ranking"] = [i for i in st["ranking"] if i != e["id"]] + [e["id"]]
                marks.append(f"lowered {e['id']} for {e['lowered']['scope']}"
                             + (f" (control {control['id']})" if control else ""))
            else:
                marks.append(f"{e['id']} stays: {note.split(':')[0]}")
        ch = d.get("check") if isinstance(d.get("check"), dict) else {}
        if len(_s(ch.get("question"))) >= 10 and len(st["checks"]) < self.cfg.checks:
            why = one_part(ch.get("question"))
            if why:
                issues.append(why)
            else:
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
        again = next((a for a in st["asks"] if not a.get("answered") and same_topic(a["question"], ak.get("question"))),
                     None) if len(_s(ak.get("question"))) >= 10 else None
        if again:
            issues.append(f"the scientist has already been asked this ({again['id']}, still open): do not ask again; "
                          f"refer to {again['id']} and go on with its default")
        elif len(_s(ak.get("question"))) >= 10:
            st["asks"].append({"id": f"A{len(st['asks']) + 1}", "turn": tid, "question": _s(ak.get("question"), 600),
                               "why": _s(ak.get("why"), 600), "default": _s(ak.get("default"), 600)})
            marks.append(f"asked you: {_s(ak.get('question'), 90)}")
        xs = []
        if d.get("experiments") and st["moment"] != "plan":
            issues.append("experiments belong in the plan at the end of the conference; here add a prediction to an "
                          "explanation (revise) instead")
        for x in d.get("experiments") or [] if isinstance(d.get("experiments"), list) and st["moment"] == "plan" else []:
            preds = x.get("predictions") if isinstance(x, dict) and isinstance(x.get("predictions"), dict) else {}
            preds = {k: _s(v, 600) for k, v in preds.items() if k in by and _s(v)}
            if not _s(x.get("title")) or len(preds) < 2:  # an experiment that cannot tell two explanations apart
                continue
            if any(_overlap(x.get("title"), y["title"]) >= 0.6 for y in st["plan"]["experiments"]):
                continue  # the same experiment again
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
        self._issues = issues
        return marks

    def raised_in(self, text: str, cells: str = "") -> dict[str, list[str]]:
        """The ligands named in text that this disease raises beyond every comparator, with the cell types raising
        them; given the cells a starter names, only those of them (a ligand raised elsewhere does not count)."""
        out = {g: self.raised[g] for g in dict.fromkeys(_SYMBOL.findall(str(text or ""))) if g in self.raised}
        if cells:
            low = str(cells).lower()
            out = {g: [c for c in cs if c.lower() in low] for g, cs in out.items()}
            out = {g: cs for g, cs in out.items() if cs}
        return out

    @staticmethod
    def raised_words(raised: dict[str, list[str]]) -> str:
        return ("raised beyond the comparator: " + "; ".join(f"{g} in {', '.join(c)}" for g, c in raised.items())
                if raised else "not raised beyond the comparator in the cells named")

    def autocrine(self, e: dict) -> bool:
        """The starter comes from the responding cells themselves: it is part of the program it is meant to start,
        so it needs its own cause and cannot be what began the difference."""
        st = e.get("starter") or {}
        frm, to = str(st.get("from") or "").lower(), f"{e.get('responder', '')} {e.get('receptor', '')}".lower()
        return bool(frm) and any(c.lower() in frm and c.lower() in to for c in self.lineages)

    def starter_text(self, e: dict) -> str:
        """How code reads an explanation's first signal: its starter if one was given, else what it says starts it."""
        st = e.get("starter")
        text = st["signal"] if st else f"{e['starts']} {e['signal']}"
        raised = self.raised_in(text, st["from"]) if st else self.raised_in(text)
        named = [g for g in dict.fromkeys(_SYMBOL.findall(text)) if g in self.genes]
        head = (f"Starter: {st['signal']} from {st['from'] or '?'} via {st['receptor'] or '?'}." if st else
                "Starter not yet given.")
        if raised:
            head += " Raised beyond every comparator in the cells that send it: " + "; ".join(
                f"{g} ({', '.join(c)})" for g, c in raised.items()) + "."
        else:
            head += (f" None of {', '.join(named)} is raised beyond every comparator in the cells that send it."
                     if named else " It names no signal raised beyond every comparator in the cells that send it.")
        return head + (" AUTOCRINE: the responding cells make it themselves, so it is part of the program it is "
                       "meant to start and needs its own cause; being raised in those cells is what is to be "
                       "explained, not an explanation of it." if self.autocrine(e) else "")

    # ---- the analyst's checks --------------------------------------------------------------------------------
    def _check(self, asked: dict) -> dict | None:
        """Run the check a turn asked for as one investigation thread with the tools; post it as a card, then the
        analyst says what it means."""
        ch = (asked.get("data") or {}).get("check") or {}
        if (len(_s(ch.get("question"))) < 10 or len(self.state["checks"]) >= self.cfg.checks
                or one_part(ch.get("question"))):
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
                                                                     pool, self.results, self.r.cfg.lab_results,
                                                                     _s(c.get("quote"), 3000))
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
        self._screen()
        self._independent()
        self._say_and_check("moderator", "ideas:widen",
                            "Widen the field before the rounds. Choose the most useful of these and ask one member by "
                            "role to answer it: could a causal direction be reversed; do two explanations share an "
                            "upstream cause; is a compensatory response being mistaken for a driver. (What started each "
                            "explanation is asked of every one of them next, so leave that out.) Use text and to.",
                            free="widened the field")
        ask = next((t["to"] for t in self.turns if t["step"] == "ideas:widen"), "outsider")
        self._say_and_check(ask if ask in SPECIALISTS else "outsider", "ideas:widened",
                            "Answer the moderator's widening question. Propose the explanations it produces, each "
                            "whole and developed (start, upkeep, bridge, prediction), or develop an existing one "
                            "(revise). Use text, propose and revise.")
        self._say_and_check("outsider", "ideas:starters", self.starter_question(), need_starters=True)
        self._say_and_check("moderator", "ideas:field",
                            "Set the field for the rounds. Rank the explanations for the question by how well each "
                            "accounts for both the start (its starter, and whether that signal is raised beyond the "
                            "comparator) and the upkeep (rank, with the reason). Pick the first disagreement: where the leading explanations predict different "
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
                                    "these data could settle it, ask the analyst (check)." + self.starter_gaps())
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
                f"with why)." + self.starter_gaps()
                + (" This is the last round: stop the rounds." if rnd == self.cfg.rounds else "")
                + (f" Do not stop before round {self.cfg.min_rounds}." if rnd < self.cfg.min_rounds else ""))
            self._last_close = close["id"] if close else None

    def screen_target(self) -> tuple[str, str] | None:
        """(gene, cell type) when the question asks what induces a gene the study measures in a cell type it names
        ("why do fibroblasts make CXCL13, what induces it?"); None for any other question."""
        q = self.cfg.question
        if not inv.UPSTREAM_WORDS.search(q):
            return None
        genes = [g for g in dict.fromkeys(_SYMBOL.findall(q)) if g in self.genes]
        cells = [c for c in self.lineages if re.search(rf"\b{re.escape(c.lower())}s?\b", q.lower())]
        return (genes[0], cells[0]) if genes and cells else None

    def _screen(self) -> None:
        """The analyst's upstream screen goes on the record before anyone proposes: every ligand raised in the disease
        whose receptor the responding cells carry, ranked, with the cells that send it and the routes to the gene's
        activating transcription factors. On p033 the inducer the scientist reached was fifth on this screen, and
        reached the conference only as the cut-off end of one ledger answer; members chose among the signals the
        ledger had already tested. Run by code (one deterministic call), posted as a card; no one reads it aloud."""
        target = self.screen_target()
        if target is None:
            return
        gene, cell = target
        cid = f"C{len(self.state['checks']) + 1}"
        old = self._reuse(f"check:{cid}")
        if old is not None:
            self._post(old)
            self.state["checks"].append({"id": cid, "turn": old["reply_to"], "question": old["card"]["question"],
                                         "status": old["card"]["status"]})
            return
        rid = f"R{self.first_rid + len(self.state['checks']) * (self.r.cfg.thread_steps + 2):04d}"
        self._doing("analyst", f"running the upstream screen for {gene} in {cell}")
        res = self.tb.run(ToolCall(tool="upstream_screen", args={"gene": gene, "cell": cell}), rid)
        self.mine.append(res)
        self.results[rid] = res
        (self.dir / "conference_results.json").write_text(json.dumps([x.model_dump() for x in self.mine],
                                                                     ensure_ascii=False))
        if not res.ok:
            self.r.event(stage="conference", action="no screen", gene=gene, cell=cell, why=res.summary[:300])
            return
        table = res.summary.split("\nC. Matrix")[0].split("\nNext:")[0].strip()  # candidates, receptors, routes
        question = f"What could induce {gene} in {cell}? The upstream screen, run before anyone proposes."
        opening = next((t["id"] for t in self.turns if t["step"] == "framing:open"), "")
        card = {"id": cid, "question": question, "asked_by": "moderator", "status": "answered", "answer": table,
                "result_ids": [rid], "tools": ["upstream_screen"], "candidates": [],
                "results": [{"id": rid, "tool": res.tool, "args": res.args, "ok": True,
                             "summary": agents.clip(res.summary, 9000)}],
                "decisive_observation": "", "observable_here": ""}
        self.state["checks"].append({"id": cid, "turn": opening, "question": question, "status": "answered"})
        self._post({"id": self._tid(), "at": _now(), "step": f"check:{cid}", "kind": "card", "speaker": "analyst",
                    "to": "all", "reply_to": opening, "text": f"Ran the upstream screen: what could induce {gene} in "
                    f"{cell}", "card": card, "moment": self.state["moment"], "round": self.state["round"],
                    "marks": [f"{cid}: the upstream screen for {gene} in {cell}"], "attachments": [rid]})

    def _independent(self) -> None:
        """Proposals made apart: each member in cfg.independent drafts from the case and the puzzles alone, none
        seeing another's, all at once; then they are posted in a fixed order. One shared transcript steers every
        member the same way (on p033 one puzzle generalised five tested genes to "no innate signal is PG-specific"
        and nobody went past it); the circuit stage's independent attempts are how the pipeline reached LIGHT."""
        view = len(self.turns)
        steps = {w: f"ideas:alone:{w}" for w in self.cfg.independent if w in SPECIALISTS}
        done = {t.get("step") for t in self.replay}
        todo = [w for w, st in steps.items() if st not in done]
        if todo:
            for w in todo:
                self._doing(w, "writing on their own")

            def draft(item):
                k, w = item
                return w, self._draft(w, ALONE, f"conference:a{k}:{w}", dossier=w != "outsider", view=view)
            with ThreadPoolExecutor(max_workers=len(todo)) as ex:
                drafts = dict(ex.map(draft, enumerate(todo, 1)))
        else:
            drafts = {}
        for w, st in steps.items():
            self._say_and_check(w, st, ALONE, dossier=w != "outsider", view=view, prepared=drafts.get(w))

    def starter_question(self) -> str:
        """The loop-starter step (M0's leap probe: asked plainly, it reached neutrophil LIGHT in 5 of 5 samples), put
        about every explanation on the table, with code's reading of each one's first signal."""
        by = {e["id"]: e for e in self.state["explanations"]}
        rows = "\n".join(f"- {i} {by[i]['title']}: {self.starter_text(by[i])}" for i in self.state["ranking"])
        return ("THE STARTER QUESTION, for every explanation on the table. A self-sustaining loop needs a starter. For "
                "each explanation, say what produced the first of the signal that induces the observation in question "
                "before any recruited cells were there: which cells are present earlier in this disease, and what they "
                "make, raised here beyond the comparator, that is known to induce the response in the responding cells "
                "directly or through a receptor they carry. How code reads each explanation's first signal now:\n"
                f"{rows}\nWeigh every signal this disease raises beyond every comparator (the list in the case material) "
                "and the analyst's upstream screen if it is on the record, not only the signals already named. A "
                "starter the comparator shares cannot by itself explain a difference the comparator lacks: say what "
                "else would. Give each explanation its starter (starters). Where a raised signal from cells present "
                "early would start the program better than anything on the table, propose that explanation, whole. "
                "Use text, starters, propose and revise.")

    def starter_gaps(self) -> str:
        """What the moderator must weigh before it ranks: starters not shown to be raised in the cells that send
        them, and starters the responding cells make themselves (F2b ranked an autocrine starter first on a test
        that an autocrine signal passes by definition)."""
        gaps, auto = [], []
        for e in self.state["explanations"]:
            raised = (self.raised_in(e["starter"]["signal"], e["starter"]["from"]) if e.get("starter")
                      else self.raised_in(f"{e['starts']} {e['signal']}"))
            if not raised:
                gaps.append(e["id"])
            elif self.autocrine(e):
                auto.append(e["id"])
        out = ""
        if gaps:
            out += (f" Starters missing or not raised in the cells that send them: {', '.join(gaps)}. Before one of "
                    f"them is ranked first, put the starter question to its proposer.")
        if auto:
            out += (f" Autocrine starters (the responding cells make the signal themselves): {', '.join(auto)}. Such "
                    f"a starter passes 'raised beyond every comparator in these cells' by definition, so it cannot "
                    f"be the reason to rank one explanation above another; say what causes it, or rank on what each "
                    f"explanation explains and predicts.")
        if len(self.state["explanations"]) > 1:
            out += (" When you rank, compare the leader's starter with the others' on the same test (the starters "
                    "side by side in the live comparison) and say why it wins; do not call one 'the only' starter "
                    "that meets a test others also meet.")
        return out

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
        self._say_and_check("moderator", "plan:close", CLOSE)


def start(source: Path, run_dir: Path, question: str, **kw) -> tuple:
    """A Runner for a new conference run on the source run's configuration, and the conference's settings."""
    from mechanist.runner import RunConfig, Runner
    run_dir.mkdir(parents=True, exist_ok=True)
    yml = run_dir / "conference.yaml"
    cfg = (ConferenceConfig.from_yaml(yml) if yml.exists() else
           ConferenceConfig(question=question, source=str(source.resolve()), **kw))
    rc = RunConfig.from_yaml(Path(cfg.source) / "config.yaml")
    return Runner(rc, run_dir), cfg
