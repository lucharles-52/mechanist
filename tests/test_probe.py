"""record.probe on the Reasoning tab: how each candidate idea was probed and where it ended (scripts/build_site.py)."""
import importlib.util
from pathlib import Path


def _bs():
    spec = importlib.util.spec_from_file_location("bs", Path(__file__).parents[1] / "scripts" / "build_site.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


CTX = {
    "candidates": {"hypotheses": [
        {"id": "H1", "title": "H2: Lipoprotein uptake by macrophages in a low interferon niche", "summary": "", "predictions": [1, 2]},
        {"id": "H2", "title": "H3 (new): Hypoxic necrobiosis of collagen", "summary": ""},
        {"id": "H3", "title": "Mast cell degranulation", "summary": "", "non_mechanistic": True}]},
    "chase": {"questions": [{"id": "Q1", "hypothesis_ids": ["H1"]}, {"id": "Q2", "hypothesis_ids": ["H1", "H2"]}, {"id": "Q3"}],
              "model": {"title": "Lipoprotein uptake macrophage state, interferon poor", "confidence": "Moderate.",
                        "alternatives": [{"rank": 2, "title": "Hypoxic necrobiosis", "confidence": "low"}]},
              "pi_objections": [{"id": "M.C1", "kind": "small_n", "target": "x", "text": "t"},
                                {"id": "M.C2", "kind": "confound", "target": "y", "text": "u", "valid": False}]},
    "drylab": {"changes": [{"circuit": 2, "edge": 1, "from": "speculative", "to": "likely", "rank_now": 3},
                           {"circuit": 2, "edge": 0, "from": "", "to": "", "rank_now": 3}]},
}


def test_probe_links_questions_fates_and_moves():
    p = _bs().probe_data(CTX)
    h = {x["id"]: x for x in p["hyps"]}
    assert h["H1"]["qs"] == ["Q1", "Q2"] and h["H2"]["qs"] == ["Q2"] and h["H3"]["qs"] == []
    assert h["H1"]["title"].startswith("Lipoprotein") and h["H2"]["title"].startswith("Hypoxic")  # run labels stripped
    assert h["H1"]["fate"] == 1 and h["H2"]["fate"] == 2
    assert h["H3"]["fate"] is None and h["H3"]["nonmech"]  # no clear match: left unmatched, not guessed
    assert [o["id"] for o in p["objections"]] == ["M.C1"]  # invalid objections dropped
    assert p["moves"] == [{"circuit": 2, "edge": 1, "from": "speculative", "to": "likely", "step": None, "rank_now": 3}]
    assert p["rank_now"] == {"2": 3}


def test_probe_empty_run():
    p = _bs().probe_data({})
    assert p["hyps"] == [] and p["final"] == [] and p["objections"] == [] and p["moves"] == []
