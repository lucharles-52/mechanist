import json

from conftest import make_cells
from test_runner import _cfg, _replay

from mechanist import live
from mechanist.llm import Replay
from mechanist.runner import Runner


def _drop(run, name, **msg):
    (run / "inbox").mkdir(parents=True, exist_ok=True)
    (run / "inbox" / name).write_text(json.dumps(msg))


def test_messages_are_numbered_delivered_once_and_read_from_their_stage(tmp_path):
    run = tmp_path / "r"
    run.mkdir()
    _drop(run, "a.json", kind="question", text="Could the IL-24 come from T cells?", by="x@y")
    _drop(run, "b.json", kind="gossip", text="not a kind")  # ignored
    _drop(run, "c.json", kind="fact", text="C5a is raised in wound fluid", source="PMID 123")
    assert [m["id"] for m in live.arrivals(run)] == ["N1", "N2"]
    assert live.arrivals(run) == []  # registered once
    order = ["load", "findings", "circuits"]
    got = live.take(run, "findings")
    assert [(m["id"], m["from_stage"]) for m in got] == [("N1", "findings"), ("N2", "findings")]
    _drop(run, "d.json", kind="steer", text="Rank the epidermal circuit first")
    got = live.take(run, "circuits")
    assert [m["from_stage"] for m in got] == ["findings", "findings", "circuits"]
    assert [m["id"] for m in live.applied(got, "findings", order)] == ["N1", "N2"]
    assert [m["id"] for m in live.applied(got, "circuits", order)] == ["N1", "N2", "N3"]
    assert live.applied(got, "load", order) == []
    text = live.notes_text(got)
    assert "N2 FACT" in text and "PMID 123" in text and "literature" in text and "weighed" in text


def test_replier_answers_each_message_once_and_never_fails_the_run(tmp_path):
    run = tmp_path / "r"
    run.mkdir()
    (run / "stages.json").write_text(json.dumps(["load", "circuits"]))
    _drop(run, "a.json", kind="question", text="Is the interferon arm real?")

    class Fake:
        name = "fake"
        seen = []

        def complete(self, tag, system, user, temperature=None):
            Fake.seen.append(user)
            return json.dumps({"reply": "Not looked at yet; the circuits stage takes it up."}), {}

    from mechanist.llm import LoggedLLM
    r = live.Replier(run, None, "ulcer")
    r._llm = LoggedLLM(Fake(), run / "chat")
    assert r.once() == 1 and r.once() == 0
    m = live.thread(run)[0]
    assert m["reply"].startswith("Not looked at yet") and "MESSAGE N1 (question)" in Fake.seen[0]
    assert "Building the circuits (next)" in Fake.seen[0]

    class Broken:
        name = "broken"

        def complete(self, *a, **k):
            raise RuntimeError("seat limit")
    _drop(run, "b.json", kind="steer", text="Look at fibroblasts")
    r._llm = LoggedLLM(Broken(), run / "chat2")
    assert r.once() == 1
    assert "could not be written" in live.thread(run)[1]["reply"]


def test_live_status_shows_stages_reasoning_and_chat(tmp_path):
    run = tmp_path / "r"
    run.mkdir()
    (run / "stages.json").write_text(json.dumps(["load", "findings", "circuits"]))
    ev = [{"stage": "load", "action": "start", "time": "t1"}, {"stage": "load", "action": "end", "time": "t2"},
          {"stage": "findings", "action": "start", "time": "t3"}, {"stage": "circuits:k1", "action": "pi_gate", "time": "t4"}]
    (run / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    (run / "transcript.jsonl").write_text(json.dumps({"time": "t5", "role": "hypothesizer", "tag": "x", "text": "IL36G?"}) + "\n")
    s = live.status(run, "p044")
    assert [x["state"] for x in s["stages"]] == ["done", "now", "next"]
    assert s["stage"] == "findings" and s["stage_label"] == "Scanning the data" and s["running"]
    assert s["reasoning"][-1]["text"] == "IL36G?" and s["chat"] == []


def test_a_message_reaches_later_stages_and_a_resume_rereads_it(projects, findings, tmp_path):
    run_dir = tmp_path / "runs" / "m"
    _drop(run_dir, "a.json", kind="steer", text="Weigh the fibroblast source first", by="pi@lab")

    class Recording(Replay):
        users: list = []

        def complete(self, tag, system, user, temperature=None):
            Recording.users.append(user)
            return super().complete(tag, system, user, temperature)
    Runner(_cfg(projects), run_dir, llm_backend=Recording(_replay(findings)), cells=make_cells()).run()
    m = live.thread(run_dir)[0]
    assert m["id"] == "N1" and m["from_stage"] == "load"  # arrived before the run: every stage reads it
    assert any("N1 STEER from pi@lab: Weigh the fibroblast source first" in u for u in Recording.users)
    assert json.loads((run_dir / "stages.json").read_text())[0] == "load"

    calls = (run_dir / "llm_calls.jsonl").read_text().count("\n")
    Runner(_cfg(projects), run_dir, llm_backend=Replay({}), cells=make_cells()).run()  # same notes, same fingerprints
    assert (run_dir / "llm_calls.jsonl").read_text().count("\n") == calls

    _drop(run_dir, "b.json", kind="question", text="Late question")  # the run is done: no stage left to read it
    Runner(_cfg(projects), run_dir, llm_backend=Replay({}), cells=make_cells()).run()
    assert (run_dir / "llm_calls.jsonl").read_text().count("\n") == calls
    assert [x["from_stage"] for x in live.thread(run_dir)] == ["load", None]


def _relay_module():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("live_relay", Path(__file__).parents[1] / "scripts" / "live.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_relay_waits_for_the_study_instead_of_pushing_under_an_empty_one(tmp_path, monkeypatch):
    mod = _relay_module()
    run = tmp_path / "p043_x"
    run.mkdir()  # the run has not written config.yaml yet when its relay starts
    pushed, passes = [], iter([True, True, False])  # two passes while the run goes, a last one after it ends

    def sleep(_):  # between the first and second pass the run writes its config
        (run / "config.yaml").write_text("study: p043\n")

    monkeypatch.setattr(mod, "alive", lambda pid: next(passes))
    monkeypatch.setattr(mod, "pull", lambda r: 0)
    monkeypatch.setattr(mod, "push", lambda r, study, running: pushed.append((study, running)) or True)
    monkeypatch.setattr(mod.time, "sleep", sleep)
    mod.relay(run, every=0, watch=None)
    assert pushed == [("p043", True), ("p043", False)]


def test_study_of_tolerates_a_missing_or_half_written_config(tmp_path):
    mod = _relay_module()
    assert mod.study_of(tmp_path) == ""
    (tmp_path / "config.yaml").write_text("study: [p043\n")  # caught mid-write
    assert mod.study_of(tmp_path) == ""
    (tmp_path / "config.yaml").write_text("study: p043\nmode: multi\n")
    assert mod.study_of(tmp_path) == "p043"


def test_the_portal_sees_agents_words_not_tool_traffic(tmp_path):
    run = tmp_path / "r"
    run.mkdir()
    turns = [
        {"role": "analyst Q51", "kind": "turn", "text": '["MITF", "STAT5A"]'},
        {"role": "analyst Q51", "kind": "turn",
         "text": 'Read the MITF contrasts in CHIT1+ myeloid cells → subset_contrast({"lineage": "Myeloid", "gene": "CHIT1"})'},
        {"role": "tool", "kind": "result", "text": "[R5432] subset_contrast: Within-sample contrast in Myeloid ..."},
        {"role": "analyst Q51", "kind": "turn",
         "text": "ANSWER (partial): CHIT1+ cells score lower on STAT5A targets (R5432) in every sample (R5385/R5386); "
                 "see MMP9&lt;sup&gt;+&lt;/sup&gt; cells and F0007."},
        {"role": "panel: Tissue biologist", "kind": "turn", "text": "HYPOTHESES: fibroblasts organize the aggregate"},
    ]
    (run / "transcript.jsonl").write_text("".join(json.dumps({"time": f"t{i}", **t}) + "\n" for i, t in enumerate(turns)))
    shown = live.status(run, "p043")["reasoning"]
    assert [(r["who"], r["text"]) for r in shown] == [
        ("Investigator", "Read the MITF contrasts in CHIT1+ myeloid cells"),
        ("Investigator", "Partly answered: CHIT1+ cells score lower on STAT5A targets in every sample; see MMP9+ cells."),
        ("Tissue biologist", "HYPOTHESES: fibroblasts organize the aggregate")]
    assert "R5432" in live.digest(run)  # the reply still reads the raw turns, ids included, to cite them
