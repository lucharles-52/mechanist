from mechanist import arms, signalling


def _step(src, tgt, via, status="likely"):
    return {"source": src, "target": tgt, "via": via, "status": status, "ids": [], "note": ""}


def _link(a, b, src, tgt, via, votes=5):
    return {"from": a, "to": b, "relation": "drives", "votes": votes, "builders": 5, "step": _step(src, tgt, via)}


def _plan(links, parallel=(), extra_arms=()):
    """A p061-shaped reading: myeloid IL-15 reaches T cells through a majority link, and the arm behind it (A19) says
    what the receptor turns on inside the T cell."""
    plan = {"arms": [
        {"id": "A7", "title": "antigen drives cycling T cells", "attempts": [1, 2],
         "steps": [_step("drug/HLA antigen", "T cell", "TCR engagement", "speculative")]},
        {"id": "A19", "title": "mregDC hub supplies IL-15", "attempts": [1],
         "steps": [_step("Myeloid", "Myeloid", "maturation (LAMP3, CCR7)"),
                   _step("Myeloid", "T cell", "IL-15 trans-presentation -> IL2RB/IL2RG-STAT5", "observed"),
                   _step("Myeloid", "T cell", "CCL17 -> CCR4", "observed")]},
        {"id": "A20", "title": "cycling cytotoxic state", "attempts": [1, 2], "steps": [_step("Fibroblast", "T cell", "IL7")]},
        {"id": "A9", "title": "T cells make IFN-gamma", "attempts": [1, 2], "steps": [_step("T cell", "tissue", "IFNG")]},
        {"id": "A10", "title": "IFN-gamma induces CXCL9/10", "attempts": [1, 2],
         "steps": [_step("T cell", "Myeloid", "IFN-gamma onto IFNGR -> STAT1 -> CXCL9", "observed")]},
        {"id": "A12", "title": "IFN-gamma writes a STAT1 field", "attempts": [1, 2],
         "steps": [_step("T cell", "Epithelial", "IFNGR-JAK1/STAT1 -> GBP1", "observed")]},
        {"id": "A22", "title": "keratinocyte stress", "attempts": [1, 2], "steps": [_step("Epithelial", "Epithelial", "ISG")]},
        *extra_arms]}
    plan["readings"] = [{"rank": 1, "title": "antigen-driven T cells", "summary": "", "root": "A7",
                         "arms": [], "parallel": list(parallel), "links": links,
                         "driver": {"arm": "A7", "what": "drug or viral antigen"},
                         "effector": {"arm": "A22", "cell": "Epithelial", "genes": ["MKI67"], "what": "proliferate",
                                      "feature": "scaling dermatitis"}}]
    return arms.tidy(plan)


LINKS = [_link("A19", "A20", "Myeloid", "T cell", "IL15 → IL2RB → MKI67"),
         _link("A9", "A10", "T cell", "Myeloid", "IFNG → IFNGR1 → CXCL9/STAT1"),
         _link("A12", "A22", "T cell", "Epithelial", "IFNG → IFNGR1 → GBP1", votes=1)]  # a minority link: listed


def test_a_wired_arms_named_signalling_step_is_drawn():
    c = arms.spine(_plan(LINKS), 5)[0]
    jak = [e for e in c["edges"] if "STAT5" in e["via"]]
    assert len(jak) == 1 and jak[0]["source"] == "Myeloid" and jak[0]["target"] == "T cell"
    assert jak[0]["status"] == "observed" and "arm A19" in jak[0]["note"]
    assert jak[0] not in c["inside"].get("myeloid", [])
    # the link it explains is still drawn, unchanged
    assert any(e["via"] == "IL15 → IL2RB → MKI67" for e in c["edges"])


def test_a_step_already_named_by_a_drawn_step_is_not_repeated():
    c = arms.spine(_plan(LINKS), 5)[0]
    # A10 names STAT1 between T cells and myeloid cells, and the drawn A9 -> A10 link already names it
    assert sum("STAT1" in e["via"] for e in c["edges"]) == 1
    # an arm naming more of the same pathway (JAK1, STAT2) adds no near copy of a link that already names STAT1
    plan = _plan(LINKS, extra_arms=[{"id": "A33", "title": "more", "attempts": [1, 2],
                                     "steps": [_step("T cell", "Myeloid", "IFNG -> JAK1/JAK2 -> STAT1/STAT2")]}])
    plan["readings"][0]["links"].append(_link("A10", "A33", "Myeloid", "Myeloid", "CXCL9 → CXCR3"))
    c = arms.spine(arms.tidy(plan), 5)[0]
    assert not any("STAT2" in e["via"] for e in c["edges"])


def test_arms_wired_only_by_a_minority_link_or_parallel_stay_undrawn():
    c = arms.spine(_plan(LINKS, parallel=["A30"], extra_arms=[
        {"id": "A30", "title": "parallel IL-22", "attempts": [1, 2],
         "steps": [_step("T cell", "Epithelial", "IL22 -> IL22RA1 -> STAT3")]}]), 5)[0]
    vias = " ".join(e["via"] for e in c["edges"])
    assert "GBP1" not in vias  # A12's JAK1/STAT1 step: its only link is a minority link, listed under the circuit
    assert "STAT3" not in vias  # a parallel arm is listed beside the circuit, not drawn
    assert c["minority"] and c["parallel_arms"][0]["id"] == "A30"


def test_a_signalling_step_inside_one_cell_is_drawn_on_that_cell():
    plan = _plan(LINKS + [_link("A19", "A31", "Myeloid", "Myeloid", "CCL19 → CCR7", votes=5)], extra_arms=[
        {"id": "A31", "title": "interferon field in myeloid cells", "attempts": [1, 2],
         "steps": [_step("Myeloid", "Myeloid", "type I IFN -> JAK1-STAT1/STAT2/IRF9 -> MX1")]}])
    c = arms.spine(plan, 5)[0]
    inside = [e for e in c["edges"] if arms._cell(e["source"]) == arms._cell(e["target"]) == "myeloid"]
    assert inside and "STAT2" in inside[0]["via"]


def test_a_signalling_step_with_no_receiving_cell_is_a_note():
    plan = _plan(LINKS, extra_arms=[{"id": "A32", "title": "systemic STAT3", "attempts": [1, 2],
                                     "steps": [_step("T cell", "serum cytokines", "STAT3 activation")]}])
    plan["readings"][0]["links"].append(_link("A19", "A32", "Myeloid", "T cell", "IL6 → IL6R"))
    c = arms.spine(arms.tidy(plan), 5)[0]
    assert not any("STAT3 activation" in e["via"] for e in c["edges"])


def test_named_signalling_reads_the_run_words():
    assert signalling.named("IL2RB/IL2RG-STAT5 and pSTAT3, STAT5A") == ["STAT5", "STAT3"]
    assert signalling.named("an IFN/JAK-STAT field") == ["JAK-STAT"]
    assert signalling.named("IL15 → IL2RB") == []


def test_a_named_step_keeps_only_the_receptors_it_names():
    s = signalling.step_for("IL15/IL7/IL6 → IL2RB/IL7R/IL6R → MKI67", "trans-presented IL-15 signals through STAT5")
    assert s["source"] == "named" and s["receptors"] == ["IL2RB", "IL7R"]
    assert s["jaks"] == ["JAK1", "JAK3"] and s["stats"] == ["STAT5"]
    assert signalling.step_for("IL15 → IL2RB → MKI67")["source"] == "known"  # receptor biology only: not drawn
    s = signalling.step_for("cell-intrinsic STAT1 (inferred)")  # no listed receptor: the named step itself
    assert s["source"] == "named" and s["stats"] == ["STAT1"] and s["text"] == "STAT1"


def test_a_signalling_step_adds_detail_never_a_new_cell_or_pair():
    extra = [{"id": "A34", "title": "NK interferon", "attempts": [1, 2],
              "steps": [_step("NK cell", "Myeloid", "IFN-γ → IFNGR → STAT1 raising GBP1")]},
             {"id": "A35", "title": "stromal activation", "attempts": [1, 2],
              "steps": [_step("Fibroblast", "T cell", "STAT3/NF-κB activation → T-cell CXCR3")]},
             {"id": "A36", "title": "priming", "attempts": [1, 2],
              "steps": [_step("T cell", "Myeloid", "IFNG → JAK-STAT priming")]}]
    links = [_link("A19", "A20", "Myeloid", "T cell", "IL15 → IL2RB → MKI67"),
             _link("A20", "A34", "Fibroblast", "Myeloid", "CSF1 → CSF1R"),
             _link("A20", "A35", "Fibroblast", "T cell", "IL7 → IL7R"),
             _link("A20", "A36", "T cell", "Myeloid", "IFNG → IFNGR1")]
    c = arms.spine(_plan(links, extra_arms=extra), 5)[0]
    vias = [e["via"] for e in c["edges"]]
    assert not any("GBP1" in v for v in vias)  # NK cells -> myeloid cells: a pair the circuit does not draw
    assert not any("NF-κB" in v for v in vias)  # STAT3 before the first arrow is the sender's, not the T cell's
    assert not any("priming" in v for v in vias)  # "JAK-STAT" alone is a mention, not a step
    assert any("STAT5" in v for v in vias)  # the arm step that does name it is drawn
