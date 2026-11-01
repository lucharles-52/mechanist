import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("retention_audit", Path(__file__).parents[1] / "scripts" / "retention_audit.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)

CASE = ra.Case({"id": "light", "study": "pX", "signal": ["TNFSF14", "LIGHT"], "sender": ["Neutrophils?", "Macrophages?"],
                "target": ["Fibroblasts?"], "product": ["CXCL13"]})
EDGE = {"source": "Neutrophil", "via": "TNFSF14 → LTBR → CXCL13", "target": "Fibroblast", "status": "likely"}


def _ctx(final=(), title="IL-1α converts fibroblasts", attempts=(EDGE,)):
    return {"circuits": {"attempts": [{"attempt": 1, "circuits": [{"rank": 1, "title": "x", "edges": list(attempts)}]}],
                         "circuits": [{"rank": 1, "title": title, "summary": "", "edges": list(final)}]}}


def test_where_an_idea_ends():
    assert ra.audit(_ctx(attempts=()), CASE)["verdict"] == "never"
    assert ra.audit(_ctx(), CASE)["verdict"] == "dropped"  # in an attempt, not in the final circuits
    assert ra.audit(_ctx(final=[EDGE]), CASE)["verdict"] == "buried"  # an edge only, never named
    r = ra.audit(_ctx(final=[EDGE], title="Neutrophil LIGHT starts fibroblast CXCL13"), CASE)
    assert (r["verdict"], r["final_rank"], r["first_step"], r["final_status"]) == ("kept", 1, True, ["likely"])


def test_a_reversed_or_other_sender_does_not_count():
    b_cell = {**EDGE, "source": "B cell"}
    assert ra.audit(_ctx(attempts=(b_cell,)), CASE)["verdict"] == "never"
    # free text is counted apart and never decides the verdict: it cannot be read for direction
    ctx = _ctx(attempts=())
    ctx["chase"] = {"questions": [{"id": "Q1", "text": "x", "answer": "Fibroblasts receive TNFSF14 from neutrophils."}]}
    r = ra.audit(ctx, CASE)
    assert r["verdict"] == "never" and r["text_mentions"] == {"investigation": 1}


def test_where_an_idea_ends_in_a_conference(tmp_path):
    import json

    def run(name, explanations, ranking, experiments=()):
        d = tmp_path / name
        d.mkdir()
        (d / "conference_state.json").write_text(json.dumps({"explanations": explanations, "ranking": ranking,
                                                             "plan": {"experiments": list(experiments)},
                                                             "finished": "2026-10-31T22:00:00"}))
        (d / "conference.jsonl").write_text(json.dumps({"kind": "message", "text": "LIGHT acts on fibroblasts."}) + "\n")
        return d
    il1 = {"id": "E1", "by": "immunologist", "turn": "T003", "sender": "Macrophage", "signal": "IL1A",
           "responder": "Fibroblast", "lowered": None}
    light = {"id": "E2", "by": "tissue", "turn": "T004", "sender": "", "signal": "",
             "starter": {"signal": "TNFSF14", "from": "neutrophils", "receptor": "LTBR on fibroblasts"}, "lowered": None}
    assert ra.audit_conference(run("a", [il1], ["E1"]), CASE)["verdict"] == "never"
    r = ra.audit_conference(run("b", [il1, light], ["E1", "E2"], [{"id": "X1", "predictions": {"E2": "up", "E1": "-"}}]),
                            CASE)
    assert (r["verdict"], r["carriers"], r["developed"], r["mentions"]) == ("ranked 2 of 2", ["E2 by tissue (T004)"],
                                                                            ["X1"], 1)
    assert ra.audit_conference(run("c", [light], ["E2"]), CASE)["verdict"] == "ranked 1 of 1 (first)"
    gone = dict(light, lowered={"reason": "control", "scope": "these patients"})
    assert ra.audit_conference(run("d", [il1, gone], ["E1", "E2"]), CASE)["verdict"] == "lowered"
