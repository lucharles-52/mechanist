"""figlayer: per-sample figures behind the page's comparison rows (synthetic data only)."""
from mechanist import figlayer

GROUPS = {"Dz": ["d1", "d2", "d3", "d4"], "Other": ["o1", "o2", "o3"], "Reference": ["r1", "r2", "r3"]}


def _analyses():
    return [
        {"id": "a1", "tool": "gene_profile", "data": {"IL1B": {"Myeloid": {
            "d1": 10.0, "d2": 12.0, "d3": 14.0, "d4": None, "o1": 30.0, "o2": 35.0, "o3": 40.0,
            "r1": 20.0, "r2": 22.0, "r3": 24.0}}}},
        {"id": "a2", "tool": "lineage_share", "args": {"lineage": "T cell"},
         "data": {"pct": {"d1": 1.0, "d2": 2.0, "d3": 3.0, "d4": 4.0, "o1": 9.0, "o2": 8.0, "o3": 7.0,
                          "r1": 2.0, "r2": 2.5, "r3": 3.0}}},
        {"id": "a3", "tool": "robustness", "data": {"feature": "IL1B@Myeloid",
                                                     "loo": {"Dz": {"min": 9, "max": 13, "worst_without": "d3"}}}},
    ]


def _data(rows):
    return {"groups": GROUPS, "ruled_out": {"whats_new": [{"contrast": rows}], "answers": []}}


def test_measured_row_gets_figure_and_missing_sample_is_left_out():
    row = {"measure": "Myeloid IL1B", "disease": "12%", "comparator": "Other 35%", "normal": "22%"}
    out = figlayer.attach(_data([row]), _analyses())
    assert out == {"rows": 1, "figures": 1}
    v = row["fig"]["views"][0]
    assert v["groups"] == ["Dz", "Other", "Reference"]
    assert [s for s, _ in v["pts"]["Dz"]] == ["d1", "d2", "d3"]  # d4 is None: not drawn as zero
    assert v["med"]["Dz"] == 12.0 and v["med"]["Other"] == 35.0


def test_subset_rows_get_no_figure():
    rows = [{"measure": "Myeloid PLIN2+ IL1B"}, {"measure": "Myeloid IL1B (10x only)"}, {"measure": "IL1B score"}]
    assert figlayer.attach(_data(rows), _analyses())["figures"] == 0
    assert all("fig" not in r for r in rows)


def test_step_text_uses_drawn_numbers_and_grammar():
    row = {"measure": "T cell share", "disease": "2.5% (n=4)", "comparator": "Other"}
    figlayer.attach(_data([row]), _analyses())
    says = [s["say"] for s in row["fig"]["views"][0]["steps"]]
    assert "T cell cells" not in says[0]
    assert "Reported" not in says[1]  # same number as the drawn median, only n added
    assert "4 of 4 Dz samples sit below the lowest Other sample." in says[2]


def test_one_hit_reads_singular():
    a = _analyses()
    a[0]["data"]["IL1B"]["Myeloid"].update({"d1": 25.0, "d2": 26.0, "d3": 45.0})
    row = {"measure": "Myeloid IL1B", "comparator": "Other"}
    figlayer.attach(_data([row]), a)
    assert any("1 of 3 Dz samples sits above" in s["say"] for s in row["fig"]["views"][0]["steps"])


def test_reported_text_kept_when_it_adds():
    assert figlayer._adds("13.1%", 12.0)
    assert figlayer._adds("12.0% without d3", 12.0)
    assert not figlayer._adds("12.03% (n=3)", 12.0)
    assert not figlayer._adds("", 12.0)


def test_comparator_echo_is_dropped():
    row = {"measure": "Myeloid IL1B", "comparator": "Other 35%"}
    figlayer.attach(_data([row]), _analyses())
    assert not any("Reported: Other" in s["say"] for s in row["fig"]["views"][0]["steps"])
    row = {"measure": "Myeloid IL1B", "comparator": "Other 35% (p=0.01)"}
    figlayer.attach(_data([row]), _analyses())
    assert any("Reported: Other 35% (p=0.01)" in s["say"] for s in row["fig"]["views"][0]["steps"])


def test_two_tissues_figure_draws_only_its_own_tissue():
    """SPEC I4: a merged tool result (by_tissue) is indexed per sample, and a figure draws the groups of the tissue
    whose samples were measured, never the other tissue's."""
    skin = {"Dz": ["d1", "d2", "d3"], "Other": ["o1", "o2"], "Reference": ["r1", "r2"]}
    blood = {"Dz": ["b1", "b2", "b3"], "Healthy": ["h1", "h2"]}
    an = [{"id": "a1", "tool": "gene_profile", "data": {"by_tissue": {
        "skin": {"IL1B": {"Myeloid": {"d1": 10.0, "d2": 12.0, "d3": 14.0, "o1": 30.0, "o2": 35.0, "r1": 20.0, "r2": 22.0}}},
        "blood": {"CXCL8": {"Myeloid": {"b1": 50.0, "b2": 52.0, "b3": 54.0, "h1": 5.0, "h2": 6.0}}}}}}]
    rows = [{"measure": "Myeloid IL1B"}, {"measure": "Myeloid CXCL8"}]
    data = {"groups": {**skin}, "tissue_groups": {"skin": skin, "blood": blood},
            "ruled_out": {"whats_new": [{"contrast": rows}], "answers": []}}
    assert figlayer.attach(data, an) == {"rows": 2, "figures": 2}
    s, b = rows[0]["fig"]["views"][0], rows[1]["fig"]["views"][0]
    assert (s["tissue"], s["groups"]) == ("skin", ["Dz", "Other", "Reference"])
    assert (b["tissue"], b["groups"]) == ("blood", ["Dz", "Healthy"])
    assert [x for x, _ in b["pts"]["Dz"]] == ["b1", "b2", "b3"]


def test_a_row_that_names_its_tissue_gets_that_tissues_figure():
    """SPEC I4: a [blood] row whose gene was measured in both tissues draws the blood samples, even when skin has
    more disease samples."""
    skin = {"Dz": ["d1", "d2", "d3", "d4"], "Reference": ["r1", "r2"]}
    blood = {"Dz": ["b1", "b2"], "Healthy": ["h1", "h2"]}
    an = [{"id": "a1", "tool": "gene_profile", "data": {"by_tissue": {
        "skin": {"SPP1": {"Myeloid": {"d1": 10.0, "d2": 12.0, "d3": 14.0, "d4": 15.0, "r1": 2.0, "r2": 3.0}}},
        "blood": {"SPP1": {"Myeloid": {"b1": 5.0, "b2": 6.0, "h1": 1.0, "h2": 1.5}}}}}}]
    rows = [{"measure": "Myeloid SPP1", "plain": "[blood] monocytes make more SPP1"}, {"measure": "Myeloid SPP1"}]
    data = {"groups": {**skin}, "tissue_groups": {"skin": skin, "blood": blood},
            "ruled_out": {"whats_new": [{"contrast": rows}], "answers": []}}
    figlayer.attach(data, an)
    assert rows[0]["fig"]["views"][0]["tissue"] == "blood"
    assert rows[1]["fig"]["views"][0]["tissue"] == "skin"
