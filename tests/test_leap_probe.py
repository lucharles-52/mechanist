import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("leap_probe", Path(__file__).parents[1] / "scripts" / "leap_probe.py")
lp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lp)


def test_the_scorer_counts_the_idea_by_sender_and_signal():
    m = lambda e: lp.matches(e, lp.IDEA_SIGNAL, lp.IDEA_SENDER)
    assert m({"claim": "Neutrophil LIGHT acts on fibroblast LTBR", "sender": "Neutrophil", "signal": "TNFSF14"})
    assert m({"claim": "x", "sender": "Macrophages", "signal": "LTα1β2"})
    assert not m({"claim": "B-cell lymphotoxin drives CXCL13", "sender": "B cell", "signal": "LTB"})
    assert not m({"claim": "Myeloid TNF drives CXCL13", "sender": "Macrophage", "signal": "TNF"})


def test_every_framing_shares_the_packet_and_the_starter_names_no_gene():
    assert set(lp.FRAMINGS) == {"rules", "plain", "puzzle", "starter", "backward"}
    for text in (lp.STARTER, lp.BACKWARD):
        assert not any(g in text for g in ("TNFSF14", "LIGHT", "CXCL13", "neutrophil", "LTBR", "lymphotoxin", "IL-1"))
    assert "starter" in lp.STARTER and "Order of events" in lp.BACKWARD
