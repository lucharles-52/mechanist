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
