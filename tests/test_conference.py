"""The case conference (mechanist/conference.py) end to end on the synthetic study, with a scripted model: turns,
marks, checks as cards, the scientist's messages taken up next, the evidence policy on lowering, the frozen plan and a
resume that replays the record without a model call."""

import json

from conftest import make_cells
from test_runner import _cfg

from mechanist.conference import Conference, ConferenceConfig
from mechanist.llm import Replay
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
            _turn("I disagree: B cells arrive late, so they cannot start it.",
                  revise=[{"id": "E4", "prediction": "early lesions have CXCL13+ fibroblasts before B cells"}]),
        ],
        "immunologist": [
            _turn("Thank you: neutrophils first fits a myeloid starter.", reply_to="T003",
                  confirms={"what": "neutrophils come first", "ids": ["R0001"]}),
            _turn("B-cell lymphotoxin keeps it going.", propose=[{"title": "B-cell LTB loop",
                                                                   "claim": "B-cell LTB maintains CXCL13."}]),
            _turn("My answer.", lower=[{"id": "E4", "reason": "LIGHT is rare", "basis": "data"},
                                       {"id": "E3", "reason": "no TNF response", "basis": "data",
                                        "result_ids": ["R0001"], "control": ctl}]),
        ],
        "tissue": [
            _turn("Fibroblasts carry LTBR [R9999]."),
            _turn("Fibroblasts carry LTBR; E1 needs that.", revise=[{"id": "E1", "prediction": "LTBR on fibroblasts"}]),
        ],
        "analyst": [
            _turn("C1 cannot tell E4 from E2.", cannot_split={"between": ["E4", "E2"], "check": "C1",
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


def test_a_conference_runs_takes_up_the_scientist_and_freezes_its_plan(projects, tmp_path):
    src = _source(projects, tmp_path)
    run = tmp_path / "conf"
    kc = ConferenceConfig(question="Why do PG fibroblasts make CXCL13?", source=str(src), rounds=2, min_rounds=1,
                          checks=2)
    script = _script(run)
    state = Conference(Runner(_cfg(projects), run, llm_backend=script, cells=make_cells()), kc).run()
    turns = [json.loads(x) for x in (run / "conference.jsonl").read_text().splitlines()]
    steps = [t["step"] for t in turns]
    # the scientist's fact, arriving while the clinician spoke, is posted next and the immunologist answers it next
    i = steps.index("scientist:20261031T120000Z-aa")
    assert steps[i - 1] == "framing:puzzles" and steps[i + 1] == "reply:20261031T120000Z-aa"
    assert turns[i + 1]["speaker"] == "immunologist" and turns[i]["to"] == "immunologist"
    assert state["facts"][0]["source"] == "PMID 222"
    # Fresh eyes proposes before seeing the dossier; the others see it
    assert "WHAT THE FIELD KNOWS" not in script.users["outsider"][0]
    assert "WHAT THE FIELD KNOWS" in script.users["immunologist"][0]
    # a draft citing an id the conference does not have is sent back once
    assert "could not be posted" in script.users["tissue"][1] and "R9999" in script.users["tissue"][1]
    assert "R9999" not in json.dumps(turns)
    # the check comes back as a card under the turn that asked for it, then the analyst reads it
    card = next(t for t in turns if t["kind"] == "card")
    asked = next(t for t in turns if t["step"] == "ideas:field")
    assert card["reply_to"] == asked["id"] and card["card"]["result_ids"] == ["R1001"]
    assert card["card"]["candidates"][0]["verdict"] == "not_distinguished"  # a data-only rejection without control
    assert turns[turns.index(card) + 1]["step"] == "read:C1"
    assert "cannot split E4 and E2 with C1" in turns[turns.index(card) + 1]["marks"]
    # lowering needs a positive control: without one the explanation stays
    ans = next(t for t in turns if t["step"] == "round1:answer")
    assert any(m.startswith("E4 stays") for m in ans["marks"])
    assert "lowered E3 for these patients (control R0001)" in ans["marks"]
    assert state["ranking"][0] == "E4" and state["ranking"][-1] == "E3"
    # every posted message records what it changed; the opening and widening turns are marked for their job
    assert all(t["marks"] for t in turns if t["kind"] == "message")
    assert turns[0]["marks"] == ["opened the question"]
    assert state["done"] and state["plan"]["frozen_at"] and state["plan"]["experiments"][0]["id"] == "X1"
    assert state["finished"] and json.loads((run / "conference_now.json").read_text())["doing"] == "finished"

    class Silent:
        name = "silent"  # not the script's name, so nothing can come from the call cache either

        def complete(self, *a, **k):
            raise AssertionError("a resumed conference replays its record")
        chat = complete
    again = Conference(Runner(_cfg(projects), run, llm_backend=Silent(), cells=make_cells()), kc).run()
    assert [json.loads(x)["id"] for x in (run / "conference.jsonl").read_text().splitlines()] == [t["id"] for t in turns]
    assert again["ranking"] == state["ranking"] and again["plan"]["experiments"] == state["plan"]["experiments"]
