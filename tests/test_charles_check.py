"""mechanist.charles_check: the charles-humanizer rules a page build can check (9 Dec 2026)."""

from mechanist import charles_check as cc


def rules(text):
    return {h["rule"] for h in cc.strong(text)}


def test_tier1_words_fail():
    assert "7 AI vocabulary" in rules("Additionally, SPP1 macrophages underscore the role of lipid uptake.")
    assert "35 overwrought word" in rules("The data reveal a multifaceted picture of the lesion.")
    assert "1 significance" in rules("IL1B plays a pivotal role in the granuloma.") or \
        "7 AI vocabulary" in rules("IL1B plays a pivotal role in the granuloma.")


def test_tier2_patterns_fail():
    assert "30 interpretive rider" in rules("SPP1 is higher in NXG than sarcoidosis, suggesting lipid-laden macrophages.")
    assert "3 -ing rider" in rules("CHIT1 is low in NXG, highlighting a different macrophage state.")
    assert "8 copula avoidance" in rules("TREM2 serves as a marker of foam cells in this lesion.")
    assert "9 negative parallelism" in rules("NXG is not just a xanthoma but a granuloma with IL-1 output.")
    assert "33 extraposed frame" in rules("It is likely that paraprotein drives the lipid uptake.")
    assert "23 filler" in rules("Cells were pooled in order to reach 50 per patient.")
    assert "28 signposting" in rules("Taken together, NXG differs from sarcoidosis.")


def test_plain_results_prose_passes():
    text = ("In NXG skin, SPP1 macrophages are 31% of myeloid cells against 8% in sarcoidosis and 2% in "
            "non-lesional skin. IFNG is low in all three NXG lesions. Cells were counted per patient.")
    assert cc.strong(text) == []


def test_neutral_participles_and_code_are_not_strong():
    assert cc.strong("Counts were compared across patients, using pseudobulk per sample.") == []
    assert cc.strong("The function `highlight_genes()` colours the panel.") == []


def test_document_verdict():
    good = ["IL1B is higher in NXG than in sarcoidosis in every patient we measured."]
    bad = good + ["Overall, these findings underscore a crucial role for foam cells."]
    assert cc.check_document(good)["passes"] is True
    r = cc.check_document(bad)
    assert r["passes"] is False and r["failing_passages"] == 1


def test_repeated_skeletons():
    s = [f"SPP1 macrophages in NXG patient {i} express more IL1B than sarcoid macrophages do here." for i in range(5)]
    assert cc.repeated_skeletons(s)


def test_direction_pairs_are_not_puffery():
    assert cc.strong("Search whether foam-cell formation suppresses or enhances interferon programs.") == []
    assert "7 AI vocabulary" in rules("Paraprotein enhances lipid uptake.")


def test_hygiene_swaps_characters_only():
    assert cc.hygiene("FCGR1A rose to 15–50% via paraprotein–LDL.") == "FCGR1A rose to 15 to 50% via paraprotein-LDL."
    assert cc.hygiene("GranCon1 4%, NXGcon2 —") == "GranCon1 4%, NXGcon2 n/a"
    assert cc.hygiene("NOT DISCRIMINATING — most genes") == "NOT DISCRIMINATING: most genes"
    assert cc.hygiene("plain text") == "plain text"


def test_hygiene_keeps_verbatim_text():
    d = {"title": "IgG–LDL loads macrophages", "trace": [["IgG–LDL"]],
         "results": {"R1": {"tool": "literature_search", "summary": "quoted — abstract"}},
         "papers": [{"pmid": "1", "title": "A–B"}]}
    c = cc.hygiene_data(d)
    assert c["title"] == "IgG-LDL loads macrophages"
    assert c["trace"] == d["trace"] and c["results"] == d["results"] and c["papers"] == d["papers"]
    html = '<p>IgG–LDL</p><script>x="a–b"</script><blockquote>A—B</blockquote>'
    assert cc.hygiene_html(html) == '<p>IgG-LDL</p><script>x="a–b"</script><blockquote>A—B</blockquote>'


def test_signposting_only_opens_a_sentence():
    assert cc.strong("Drugs that break more of the circuits overall, come first.") == []
    assert "28 signposting" in rules("IL1B is high. Overall, NXG differs from sarcoidosis.")


def test_hygiene_cleans_svg_labels():
    html = '<svg><title>B cell (IgG–LDL → FCGR1A)</title><style>a{content:"–"}</style></svg>'
    assert cc.hygiene_html(html) == '<svg><title>B cell (IgG-LDL → FCGR1A)</title><style>a{content:"–"}</style></svg>'


def test_hygiene_cleans_label_attributes():
    html = '<svg aria-label="IgG–LDL load" data-x="a–b"><title>x</title></svg>'
    assert cc.hygiene_html(html) == '<svg aria-label="IgG-LDL load" data-x="a–b"><title>x</title></svg>'
