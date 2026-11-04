"""The synthesis builder's readings: gene fields are lists whatever shape the model wrote them in."""

import types

from mechanist import synthesis


def test_a_gene_written_as_a_string_is_read_as_a_list(monkeypatch):
    # round e p033 replicate 2 died in lit_check on "signal": "CXCL13" (list + str); link_key read it letter by letter
    reading = {"rank": 1, "links": [{"sender": "B cells", "signal": "CXCL13", "receiver": "T cells",
                                     "receptor": "CXCR5, CCR7", "response": None}]}
    monkeypatch.setattr(synthesis, "_ask", lambda *a, **k: {"readings": [reading]})
    ln = synthesis.build(None, "t", "p", "", [], [], 1)[0]["links"][0]
    assert ln["signal"] == ["CXCL13"]
    assert ln["receptor"] == ["CXCR5", "CCR7"]
    assert ln["response"] == []
    tb = types.SimpleNamespace(cells=None)
    monkeypatch.setattr(synthesis, "norm_cell", lambda _tb, c: str(c or ""))
    assert synthesis.link_key(tb, ln) == [("B cells", "T cells", "CXCL13")]
