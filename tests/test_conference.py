"""The case conference (mechanist/conference.py) end to end on the synthetic study, with a scripted model: turns,
marks, checks as cards, the scientist's messages taken up next, the evidence policy on lowering, the frozen plan and a
resume that replays the record without a model call."""

import json

from conftest import make_cells
from test_runner import _cfg

from mechanist.conference import Conference, ConferenceConfig
from mechanist.llm import Replay
from mechanist.records import ToolResult
from mechanist.runner import Runner

LEDGER_RESULTS = [
    {"id": "R0001", "tool": "gene_profile", "args": {"gene": "CXCL13"}, "ok": True,
     "summary": "CXCL13 in Fibroblast: PG 30% of cells, SW 2%, Normal 1%.", "data": {}},
    {"id": "R0002", "tool": "literature_search", "args": {"query": "LTBR CXCL13 stromal"}, "ok": True,
     "summary": "PMID 111: LTBR signalling induces CXCL13 in stromal cells.", "data": {"papers": [{"pmid": "111"}]}},
]


def _source(projects, tmp_path):
    src = tmp_path / "src"
    Runner(_cfg(projects), src, llm_backend=Replay({}), cells=make_cells()).run(stop_after="findings")
    (src / "dossier.json").write_text(json.dumps({"dossier": {"defining_features": [{"text": "Neutrophilic ulcers."}]}}))
    (src / "check.json").write_text(json.dumps({"summary": {}}))
    q = {"id": "Q01", "kind": "presence", "text": "Is CXCL13 up in fibroblasts?", "status": "answered",
         "answer": "Yes [R0001].", "answer_ids": ["R0001"], "result_ids": ["R0001"]}
    (src / "chase.json").write_text(json.dumps({"questions": [q], "results": LEDGER_RESULTS}))
    (src / "revise.json").write_text(json.dumps({}))
    return src


def _turn(text, **kw):
    return json.dumps({"text": text, **kw})


class Script:
    """Answers by role, in order; the analyst's thread by step. Drops a message from the scientist into the inbox
    while the clinician names the puzzles, as if it arrived mid-conference."""
    name = "script"

    def __init__(self, run, queues, thread):
        self.run, self.queues, self.thread, self.users = run, queues, thread, {}

    def complete(self, tag, system, user, temperature=None):
        role = tag.split(":")[2].split("#")[0]
        self.users.setdefault(role, []).append(user)
        if role == "clinician" and len(self.users[role]) == 1:
            (self.run / "inbox").mkdir(exist_ok=True)
            (self.run / "inbox" / "20261031T120000Z-aa.json").write_text(json.dumps(
                {"kind": "fact", "text": "Neutrophils are the first cells in early PG lesions.", "source": "PMID 222",
                 "by": "lab@x.edu", "to": "immunologist"}))
        return self.queues[role].pop(0), {}

    def chat(self, tag, messages, temperature=None):
        return self.thread.pop(0), {}


def _script(run):
    ctl = {"id": "R0001", "shows": "CXCL13 detected in PG fibroblasts", "known_by": "R0002"}
    q = {
        "moderator": [
            _turn("We explain why PG fibroblasts make CXCL13, against Sweet syndrome and normal skin. Clinician, the "
                  "puzzles?", to="clinician"),
            _turn("Before the rounds: what produced the first CXCL13 inducer before B cells arrived? Fresh eyes?",
                  to="outsider"),
            _turn("E4 leads; the question is whether the first inducer is neutrophil LIGHT or B-cell LTB.",
                  rank={"order": ["E4", "E1", "E2", "E3"], "reason": "E4 explains P1 and the timing"},
                  disagreement={"text": "Is the first inducer neutrophil LIGHT or B-cell lymphotoxin?",
                                "between": ["E4", "E2"], "member": "immunologist"},
                  check={"question": "Do PG neutrophils make TNFSF14 beyond the comparators?", "kind": "upstream",
                         "cells": ["Neutrophil"], "genes": ["TNFSF14"], "splits": ["E4", "E2"]}),
            _turn("E4 stays first; the rest needs an experiment.", rank={"order": ["E4", "E2"], "reason": "C1 and P1"},
                  done={"why": "the remaining disagreement needs a perturbation"}),
            _turn("Neutrophil LIGHT acting on LTBR is our leading explanation (a judgment); X1 tests it first.",
                  done={"why": "plan written"}),
        ],
        "clinician": [
            _turn("Three puzzles.", puzzles=[{"text": "CXCL13 in PG fibroblasts", "why": "not in SW",
                                              "must_explain": "absent in Sweet"}],
                  ask_you={"question": "Were these lesions early or late?", "why": "timing", "default": "late"}),
            _turn("From the clinic: B-cell aggregates appear late.",
                  propose=[{"title": "TNF-driven stroma", "claim": "TNF from macrophages induces CXCL13."}]),
            _turn("Treatments, research only.", treatments=[{"rank": 1, "target": "TNFSF14", "drug": "anti-LIGHT",
                                                            "explanations": ["E4"], "why": "blocks the starter"}]),
        ],
        "outsider": [
            _turn("Fibroblasts acting like lymphoid stroma.",
                  propose=[{"title": "Lymphoid-like stroma", "claim": "An LTBR ligand turns fibroblasts lymphoid.",
                            "puzzles": ["P1"]}]),
            _turn("The starter could be neutrophil LIGHT.",
                  propose=[{"title": "Neutrophil LIGHT starter", "claim": "Neutrophil TNFSF14 acts on fibroblast LTBR.",
                            "starts": "neutrophils, first in", "bridge": "LIGHT reaches LTBR in this tissue",
                            "prediction": "LTBR blockade lowers CXCL13 in co-culture"}]),
            _turn("Starters for two.", starters=[
                {"id": "E1", "signal": "TNF", "from": "macrophages", "receptor": "TNFRSF1A"},
                {"id": "E4", "signal": "TNFSF14 (LIGHT)", "from": "neutrophils", "receptor": "LTBR"}]),
            _turn("Starters for each.", starters=[
                {"id": "E1", "signal": "TNF", "from": "macrophages", "receptor": "TNFRSF1A"},
                {"id": "E2", "signal": "LTB", "from": "B cells", "receptor": "LTBR"},
                {"id": "E3", "signal": "TNF", "from": "macrophages", "receptor": "TNFRSF1A"},
                {"id": "E4", "signal": "TNFSF14 (LIGHT)", "from": "neutrophils", "receptor": "LTBR"}]),
            _turn("I disagree: B cells arrive late, so they cannot start it.",
                  experiments=[{"title": "LIGHT on fibroblasts", "predictions": {"E4": "a", "E2": "b"}}]),
            _turn("I disagree: B cells arrive late, so they cannot start it.",
                  revise=[{"id": "E4", "prediction": "early lesions have CXCL13+ fibroblasts before B cells"}]),
        ],
        "immunologist": [
            _turn("B-cell lymphotoxin keeps it going.", propose=[{"title": "E1: B-cell LTB loop",
                                                                   "claim": "B-cell LTB maintains CXCL13."}],
                  starters=[{"id": "E1", "signal": "LTB", "from": "T cells"}],  # its own E1, drafted apart
                  rank={"order": ["E1"], "reason": "my own explanation is the better one"}),
            _turn("Thank you: neutrophils first fits a myeloid starter.", reply_to="T003",
                  confirms={"what": "neutrophils come first", "ids": ["R0001"]}),
            _turn("My answer.", lower=[{"id": "E4", "reason": "LIGHT is rare", "basis": "data"},
                                       {"id": "E3", "reason": "no TNF response", "basis": "data",
                                        "result_ids": ["R0001"], "control": ctl}]),
        ],
        "tissue": [
            _turn("Fibroblasts carry LTBR [R9999]."),
            _turn("Fibroblasts carry LTBR, so any explanation must say what reaches it.",
                  puzzles=[{"text": "PG fibroblasts carry LTBR", "why": "a receptor without a named ligand",
                            "must_explain": "which LTBR ligand is present early"}]),
        ],
        "analyst": [
            _turn("C2 cannot tell E4 from E2.", cannot_split={"between": ["E4", "E2"], "check": "C2",
                                                              "why": "both ligands act on LTBR"}),
        ],
        "experimentalist": [
            _turn("Plan.", experiments=[{"title": "LIGHT vs LTB on patient fibroblasts", "tests": "sufficiency",
                                         "system": "patient fibroblasts", "readout": "CXCL13",
                                         "predictions": {"E4": "LIGHT induces it", "E2": "only LTB does"}}]),
        ],
    }
    thread = [json.dumps({"purpose": "neutrophil LIGHT", "tool": "gene_profile", "args": {"gene": "TNFSF14"}}),
              json.dumps({"answer": {"status": "partial", "answer": "TNFSF14 is low in every group.",
                                     "answer_ids": [], "candidates": [{"ligand": "TNFSF14", "sender": "Neutrophil",
                                                                       "verdict": "rejected", "basis": "data"}]}})]
    return Script(run, q, thread)


def test_a_conference_runs_takes_up_the_scientist_and_freezes_its_plan(projects, tmp_path, monkeypatch):
    from mechanist.tools import Toolbox
    monkeypatch.setattr(Toolbox, "raised_ligands", lambda self, d: {"TNFSF14": ["Neutrophil", "Macrophage"], "INHBA": ["Fibroblast"]})
    screen = ("UPSTREAM SCREEN: why do Fibroblast cells make CXCL13?\nCandidate senders, ranked: LTB@B cell, "
              "TNFSF14@Neutrophil\nA. Signals from OTHER cell types: TNFSF14 from Neutrophil -> LTBR [every PG sample > "
              "every comparator]\nC. Matrix, adhesion ligands: COL1A1@Fibroblast\nNext: judge these as a scientist")
    real_run = Toolbox.run

    def run(self, call, rid):  # the synthetic study has no knowledge base, so no screen of its own
        if call.tool == "upstream_screen":
            return ToolResult(id=rid, tool=call.tool, args=call.args, ok=True, summary=screen)
        return real_run(self, call, rid)
    monkeypatch.setattr(Toolbox, "run", run)
    src = _source(projects, tmp_path)
    run = tmp_path / "conf"
    kc = ConferenceConfig(question="Why do PG fibroblasts make CXCL13?", source=str(src), rounds=2, min_rounds=1,
                          checks=3)  # the screen, the field's check, and room to test one more
    script = _script(run)
    conf = Conference(Runner(_cfg(projects), run, llm_backend=script, cells=make_cells()), kc)
    state = conf.run()
    turns = [json.loads(x) for x in (run / "conference.jsonl").read_text().splitlines()]
    steps = [t["step"] for t in turns]
    # the scientist's fact, arriving while the clinician spoke, is posted next and the immunologist answers it next
    i = steps.index("scientist:20261031T120000Z-aa")
    assert steps[i + 1] == "reply:20261031T120000Z-aa" and steps.index("framing:puzzles") < i
    # the question asks what induces a gene in a named cell type: the analyst's upstream screen is on the record
    # before anyone proposes, and the proposals made apart read it (without the matrix list or the thread advice)
    screen = turns[steps.index("check:C1")]
    assert steps.index("framing:puzzles") < steps.index("check:C1") < steps.index("ideas:alone:outsider")
    assert screen["reply_to"] == "T001" and screen["card"]["result_ids"] == ["R1001"] and not any(
        t["step"] == "read:C1" for t in turns)
    assert "TNFSF14@Neutrophil" in script.users["outsider"][0] and "C. Matrix" not in script.users["outsider"][0]
    assert conf.screen_target() == ("CXCL13", "Fibroblast")
    assert turns[i + 1]["speaker"] == "immunologist" and turns[i]["to"] == "immunologist"
    assert state["facts"][0]["source"] == "PMID 222"
    # Fresh eyes proposes before seeing the dossier; the others see it
    assert "WHAT THE FIELD KNOWS" not in script.users["outsider"][0]
    assert "WHAT THE FIELD KNOWS" in script.users["immunologist"][0]
    # a draft citing an id the conference does not have is sent back once
    assert "could not be posted" in script.users["tissue"][1] and "R9999" in script.users["tissue"][1]
    assert "R9999" not in json.dumps(turns)
    # the check comes back as a card under the turn that asked for it, then the analyst reads it
    card = next(t for t in turns if t["step"] == "check:C2")
    asked = next(t for t in turns if t["step"] == "ideas:field")
    assert card["reply_to"] == asked["id"] and card["card"]["result_ids"] == ["R1011"]
    assert card["card"]["candidates"][0]["verdict"] == "not_distinguished"  # a data-only rejection without control
    assert turns[turns.index(card) + 1]["step"] == "read:C2"
    assert "cannot split E4 and E2 with C2" in turns[turns.index(card) + 1]["marks"]
    # lowering needs a positive control: without one the explanation stays
    ans = next(t for t in turns if t["step"] == "round1:answer")
    assert any(m.startswith("E4 stays") for m in ans["marks"])
    assert "lowered E3 for these patients (control R0001)" in ans["marks"]
    assert state["ranking"][0] == "E4" and state["ranking"][-1] == "E3"
    # every posted message records what it changed; the opening and widening turns are marked for their job
    assert all(t["marks"] for t in turns if t["kind"] == "message")
    assert turns[0]["marks"] == ["opened the question"]
    assert state["done"] and state["plan"]["frozen_at"] and state["plan"]["experiments"][0]["id"] == "X1"
    # the close is a commitment: the answer first, the rival, how to settle it, and only then how sure
    close = script.users["moderator"][-1]
    assert "1. OUR ANSWER" in close and "2. THE RIVAL" in close and "3. HOW TO SETTLE IT" in close
    assert '"The data cannot say" is not a conclusion' in close and "the last sentence names the next thing to do" in close
    # every explanation gets the starter question after the widening, before the field is set; code reads each
    # starter against the signals the disease raises beyond every comparator
    assert steps.index("ideas:widened") < steps.index("ideas:starters") < steps.index("ideas:field")
    # the four proposals were drafted apart: none saw another's, and they are posted in a fixed order
    assert [x for x in steps if x.startswith("ideas:alone:")] == [
        "ideas:alone:outsider", "ideas:alone:immunologist", "ideas:alone:tissue", "ideas:alone:clinician"]
    assert "Lymphoid-like stroma" not in script.users["immunologist"][0]
    assert "B-cell LTB loop" not in script.users["tissue"][0] and "Lymphoid-like" not in script.users["clinician"][1]
    assert "check a claim in them against the data" in script.users["tissue"][0]
    # ids written in a proposal made apart name its own proposals: they touch nothing already on the table
    alone = next(t for t in turns if t["step"] == "ideas:alone:immunologist")
    assert alone["marks"] == ["proposed E2: B-cell LTB loop"] and set(alone["data"]) <= {"propose"}
    assert "give a starter for every explanation: E2, E3 still have none" in script.users["outsider"][3]
    assert all(e["starter"] for e in state["explanations"])
    asked = script.users["outsider"][2]
    assert "THE STARTER QUESTION" in asked and "E1 Lymphoid-like stroma: Starter not yet given." in asked
    marks = next(t for t in turns if t["step"] == "ideas:starters")["marks"]
    assert "starter for E1: TNF from macrophages (not raised beyond the comparator in the cells named)" in marks
    assert "starter for E4: TNFSF14 (LIGHT) from neutrophils (raised beyond the comparator: TNFSF14 in Neutrophil)" in marks
    assert conf.raised_in("TNFSF14", "keratinocytes") == {}  # raised, but not by the cells the starter names
    assert "Raised beyond every comparator in the cells that send it: TNFSF14 (Neutrophil)." in conf.comparison_text()
    # a starter the responding cells make themselves is marked, and cannot be the reason to rank it first
    auto = {"id": "E9", "by": "tissue", "responder": "Fibroblast", "receptor": "ACVR1B", "starts": "", "signal": "",
            "starter": {"signal": "INHBA", "from": "collagen-rich fibroblasts (autocrine)", "receptor": "ACVR1B"}}
    assert conf.autocrine(auto) and "AUTOCRINE" in conf.starter_text(auto)
    assert not conf.autocrine({**auto, "starter": {"signal": "TNFSF14", "from": "neutrophils", "receptor": "LTBR"}})
    conf.state["explanations"].append(auto)
    gaps = conf.starter_gaps()
    assert "Autocrine starters (the responding cells make the signal themselves): E9" in gaps
    assert "do not call one 'the only' starter" in gaps
    assert "- E9: INHBA from collagen-rich fibroblasts (autocrine)" in conf.comparison_text()
    conf.state["explanations"].pop()
    # experiments belong in the plan: a draft that plans one during the ideas is sent back, and nothing is planned
    assert "experiments belong in the plan" in script.users["outsider"][5]
    assert all(x["turn"] >= next(t["id"] for t in turns if t["moment"] == "plan") for x in state["plan"]["experiments"])
    # a question already asked of the scientist, and a check in several parts, are refused and said back
    assert conf._apply("immunologist", {"ask_you": {"question": "Were these lesions early or late when biopsied?"}},
                       None, dry=True) == [] and "already been asked this (A1" in conf._issues[0]
    assert conf._apply("moderator", {"check": {"question": "Score hypoxia. Then score TLR. Then compare per sample."}},
                       None, dry=True) == [] and "ONE thing" in conf._issues[0]
    assert state["finished"] and json.loads((run / "conference_now.json").read_text())["doing"] == "finished"

    class Silent:
        name = "silent"  # not the script's name, so nothing can come from the call cache either

        def complete(self, *a, **k):
            raise AssertionError("a resumed conference replays its record")
        chat = complete
    again = Conference(Runner(_cfg(projects), run, llm_backend=Silent(), cells=make_cells()), kc).run()
    assert [json.loads(x)["id"] for x in (run / "conference.jsonl").read_text().splitlines()] == [t["id"] for t in turns]
    assert again["ranking"] == state["ranking"] and again["plan"]["experiments"] == state["plan"]["experiments"]


def test_a_source_run_without_findings_is_refused(projects, tmp_path):
    """p061's findings scan wrote an empty list from a 19,012-gene object; the conference then had no raised
    ligands, no cell types and no gene names, so its starter test, screen and autocrine check all ran blind."""
    import json

    import pytest

    from mechanist.conference import ConferenceError
    src = _source(projects, tmp_path)
    (src / "findings.json").write_text(json.dumps({"findings": [], "digest_ids": [], "chance_separations": {}}))
    kc = ConferenceConfig(question="Why?", source=str(src), rounds=1, min_rounds=1, checks=1)
    conf = Conference(Runner(_cfg(projects), tmp_path / "empty", llm_backend=Replay({}), cells=make_cells()), kc)
    with pytest.raises(ConferenceError, match="has no findings"):
        conf.run()


def test_the_screen_runs_only_for_a_gene_in_a_named_cell_type():
    from types import SimpleNamespace

    from mechanist.conference import Conference
    c = Conference.__new__(Conference)
    c.genes, c.lineages = {"CXCL13", "TNFSF14"}, ["B cell", "Fibroblast", "T/NK"]
    ask = lambda q: Conference.screen_target(SimpleNamespace(cfg=SimpleNamespace(question=q), genes=c.genes,
                                                            lineages=c.lineages))
    assert ask("Why do fibroblasts in PG lesions make CXCL13, and what induces it?") == ("CXCL13", "Fibroblast")
    assert ask("What drives this patient's skin disease?") is None  # no gene named
    assert ask("What recruits the T cells that dominate these lesions?") is None  # no gene named
    assert ask("Do fibroblasts express CXCL13?") is None  # not a question about a cause


def test_one_open_question_per_topic_and_one_part_checks():
    from mechanist.conference import one_part, same_topic
    site = "For PG4L and SweetPat14, do you know the biopsy site (border or ulcer base) and the lesion's age?"
    assert same_topic(site, "Was PG4L taken from the open ulcer base or bed, or from the intact violaceous border?")
    assert not same_topic(site, "Do the patients have IBD or a monoclonal gammopathy (especially IgA)?")
    assert one_part("Do CXCL13+ collagen-rich fibroblasts in both PG samples carry an LTBR response that Sweet lacks?") == ""
    assert one_part("Step 1 of the split C6. Take marker-clean macrophages only. Per sample, print the hypoxia score.")
    assert one_part("Score hypoxia in fibroblasts. Then score the TLR response. Then compare them per sample.")
