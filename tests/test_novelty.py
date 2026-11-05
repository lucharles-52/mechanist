"""Stage 10 (novelty and publishability): the pieces code searches, the sweep reading, and the checks on the answer."""

from mechanist import investigate as inv
from mechanist.knowledge import Literature
from mechanist.records import ToolResult

CIRCUITS = [{"rank": 1, "support": "3 of 5",
             "driver": {"what": "COL1A1 PDGFB fusion"},
             "effector": {"genes": ["PDGFB", "PDGFRB", "DUSP6"]},
             "edges": [{"source": "Fibroblast", "target": "Fibroblast", "via": "PDGFB → PDGFRB → DUSP6"},
                       {"source": "Pericyte/Mural", "target": "Myeloid", "via": "CSF1 -> CSF1R; IL34 → CSF1R"}]},
            {"rank": 2, "support": "2 of 5",
             "edges": [{"source": "Fibroblast", "target": "Fibroblast", "via": "PDGFB → PDGFRB"}]}]


def _lit(rid, query, papers, hits, since=None):
    lines = [f"PMID {p['pmid']} ({p['year']}) {p['title']}" + "".join(f'\n  "{q}"' for q in p["quotes"]) for p in papers]
    return ToolResult(id=rid, tool="literature_search", args={"query": query}, ok=True,
                      summary=f"Europe PMC, query '{query}' — {hits} matching abstracts\n" + "\n".join(lines),
                      data={"query": query, "papers": papers, "hits": hits, "since": since})


def test_pieces_cover_circuits_links_and_genes():
    ps = inv.novelty_pieces(CIRCUITS, "dermatofibrosarcoma", limit=40)
    kinds = {p["kind"] for p in ps}
    assert kinds == {"circuit_disease", "circuit_elsewhere", "link_disease", "link_elsewhere", "gene_disease"}
    assert ps[0]["kind"] == "circuit_disease" and ps[0]["genes"] == ["PDGFB", "PDGFRB", "DUSP6"]
    assert ps[0]["query"] == "PDGFB PDGFRB DUSP6 dermatofibrosarcoma"
    link = next(p for p in ps if p["kind"] == "link_disease" and p["genes"] == ["PDGFB", "PDGFRB"])
    assert link["circuits"] == [1, 2] and link["query"].endswith("dermatofibrosarcoma")
    elsewhere = next(p for p in ps if p["kind"] == "link_elsewhere" and p["genes"] == ["CSF1", "CSF1R"])
    assert elsewhere["query"] == "CSF1 CSF1R myeloid"  # the receiving cell, not the disease
    assert [p["id"] for p in ps] == [f"N{i:02d}" for i in range(1, len(ps) + 1)]
    small = inv.novelty_pieces(CIRCUITS, "dermatofibrosarcoma", limit=3)
    assert sum(p["kind"].startswith("circuit") for p in small) == 4  # both circuits, with and without the disease, never cut


def test_sweep_reads_counts_and_naming_papers():
    piece = {"kind": "link_disease", "genes": ["PDGFB", "PDGFRB"]}
    named = _lit("R1", "q", [{"pmid": "1", "year": "2020", "title": "PDGFB and PDGFRB in dermatofibrosarcoma",
                              "quotes": []}], 12)
    assert inv.sweep_status(piece, named, ["dermatofibrosarcoma"])["code_status"] == "reported"
    other = _lit("R2", "q", [{"pmid": "2", "year": "2020", "title": "PDGFB in glioma", "quotes": []}], 12)
    assert inv.sweep_status(piece, other, ["dermatofibrosarcoma"])["code_status"] == "co-mentioned"
    assert inv.sweep_status(piece, _lit("R3", "q", [], 0), ["dermatofibrosarcoma"])["code_status"] == "none"


def test_check_novelty_backs_every_verdict():
    ps = inv.novelty_pieces(CIRCUITS, "dermatofibrosarcoma", limit=40)
    by = {tuple(p["genes"]) + (p["kind"],): p for p in ps}
    link = by[("PDGFB", "PDGFRB", "link_disease")]
    csf = by[("CSF1", "CSF1R", "link_disease")]
    dusp = by[("DUSP6", "gene_disease")]
    q = "Autocrine PDGFB signalling through PDGFRB drives dermatofibrosarcoma growth."
    paper = {"pmid": "111", "year": "2019", "title": "PDGFB PDGFRB dermatofibrosarcoma", "quotes": [q]}
    results = {"R10": _lit("R10", link["query"], [paper], 40),
               "R11": _lit("R11", csf["query"], [{"pmid": "222", "year": "2018", "title": "CSF1 CSF1R in dermatofibrosarcoma",
                                                  "quotes": ["CSF1 and CSF1R mark dermatofibrosarcoma macrophages."]}], 3),
               "R12": _lit("R12", "CSF1R fibroblast", [{"pmid": "333", "year": "2025", "title": "CSF1R in skin",
                                                       "quotes": ["CSF1R macrophages expand in fibrotic skin."]}], 5,
                           since=2024),
               "R13": _lit("R13", dusp["query"], [], 0)}
    link["rid"], csf["rid"], dusp["rid"] = "R10", "R11", "R13"
    for p in (link, csf, dusp):
        p["sweep"] = inv.sweep_status(p, results[p["rid"]], ["dermatofibrosarcoma"])
    ans = {"pieces": [{"id": link["id"], "status": "known_in_disease",
                       "prior": [{"pmid": "111", "quote": q, "id": "R10"},
                                 {"pmid": "999", "quote": "made up", "id": "R10"}]},
                      {"id": csf["id"], "status": "not_found"},  # the sweep found a paper naming it: contested
                      {"id": dusp["id"], "status": "not_found"},  # its own empty sweep backs it
                      {"id": "N99", "status": "not_found"}],
           "circuits": [{"rank": 1, "verdict": "new_combination", "closest_prior": [{"pmid": "111", "quote": q, "id": "R10"}],
                         "new_in_whole": "adds the myeloid arm"}, {"rank": 7, "verdict": "new"}],
           "claims": [{"claim": "PDGFB tracks the fusion", "novelty": "new", "pieces": [link["id"]],
                       "experiments": ["E1", "E77"], "evidence_ids": ["R10", "R404"]}],
           "recent": [{"pmid": "333", "quote": "CSF1R macrophages expand in fibrotic skin.", "id": "R12"},
                      {"pmid": "111", "quote": q, "id": "R10"}],  # a 2019 paper is not recent work
           "publishability": {"verdict": "needs_validation", "minimal_package": ["E1", "E5"], "story": "s"}}
    out, objs, dropped = inv.check_novelty(ans, ps, results, {"E1"}, {"R10", "R11", "R12", "R13"}, {1, 2},
                                           ["dermatofibrosarcoma"], since=2024)
    st = {p["id"]: p for p in out["pieces"]}
    assert st[link["id"]]["status"] == "known_in_disease" and [c["pmid"] for c in st[link["id"]]["prior"]] == ["111"]
    assert st[csf["id"]]["status"] == "contested" and any("called not found" in o for o in objs)
    assert st[dusp["id"]]["status"] == "not_found" and st[dusp["id"]]["searches"] == ["R13"]
    skipped = [p for p in out["pieces"] if p["by"].startswith("code")]
    assert skipped and all(p["prior"] == [] for p in skipped)
    assert [c["rank"] for c in out["circuits"]] == [1]
    claim = out["claims"][0]
    assert claim["experiments"] == ["E1"] and claim["evidence_ids"] == ["R10"]
    assert any("E77" in o for o in objs) and any("R404" in o for o in objs)
    assert any("known in this disease" in o for o in objs)  # called new, rests on a piece known in the disease
    assert [c["pmid"] for c in out["recent"]] == ["333"]
    assert out["publishability"]["minimal_package"] == ["E1"] and any("E5" in o for o in objs)
    whys = {d["why"] for d in dropped}
    assert {"quote not in that result", "no such piece", "published before 2024"} <= whys


def test_known_in_disease_needs_a_paper_naming_the_disease():
    ps = inv.novelty_pieces(CIRCUITS, "dermatofibrosarcoma", limit=40)
    p = next(x for x in ps if x["kind"] == "link_elsewhere")
    s = "CSF1 acts on CSF1R in liver macrophages."
    results = {"R1": _lit("R1", "CSF1 CSF1R", [{"pmid": "5", "year": "2020", "title": "Liver macrophages", "quotes": [s]}], 9)}
    out, _o, _d = inv.check_novelty({"pieces": [{"id": p["id"], "status": "known_in_disease",
                                                 "prior": [{"pmid": "5", "quote": s, "id": "R1"}]}]},
                                    ps, results, set(), set(results), {1, 2}, ["dermatofibrosarcoma"])
    got = next(x for x in out["pieces"] if x["id"] == p["id"])
    assert got["status"] == "known_elsewhere" and "names the disease" in got["flag"]


def test_literature_reports_hit_count_and_recent_filter(tmp_path):
    urls = []

    def fetch(url):
        urls.append(url)
        return {"hitCount": 42, "resultList": {"result": [{"pmid": "7", "pubYear": "2025", "title": "T",
                                                           "abstractText": "PDGFB is raised. Other."}]}}
    lit = Literature(tmp_path, set(), fetch=fetch)
    text, data = lit.search("PDGFB dermatofibrosarcoma", 3, since=2024)
    assert data["hits"] == 42 and data["since"] == 2024 and "42 matching abstracts" in text
    assert "PUB_YEAR" in urls[0] and "2024" in urls[0]
    _t, plain = lit.search("PDGFB dermatofibrosarcoma", 3)
    assert plain["since"] is None and "PUB_YEAR" not in urls[-1]


def test_novelty_settings_leave_other_stages_cached(tmp_path):
    import json

    from mechanist.llm import Replay
    from mechanist.runner import RunConfig, Runner
    base = {"study": "p033", "adapter": "p033", "disease": "PG", "projects_root": str(tmp_path)}
    fps = {}
    for name, extra in (("a", {}), ("b", {"disease_terms": ["pyoderma"], "novelty_since": 2020})):
        r = Runner(RunConfig(**base, **extra), tmp_path / name, llm_backend=Replay({}))
        r.fps = {}
        for stage in ("findings", "novelty"):
            r.stage(stage, [], lambda: {"x": 1})
        fps[name] = json.loads((tmp_path / name / "state.json").read_text())
    assert fps["a"]["findings"]["fingerprint"] == fps["b"]["findings"]["fingerprint"]
    assert fps["a"]["novelty"]["fingerprint"] != fps["b"]["novelty"]["fingerprint"]


def test_site_carries_the_novelty_stage():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("bs", Path(__file__).parents[1] / "scripts" / "build_site.py")
    bs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bs)
    assert bs.novelty_data({}) is None  # a run without the stage: no view, the nav link hides
    nv = {"pieces": [{"id": "N01", "kind": "link_disease", "genes": ["PDGFB", "PDGFRB"], "circuits": [1], "query": "q",
                      "sweep": {"hits": 7, "code_status": "reported", "naming": ["1"]}, "status": "known_in_disease",
                      "by": "senior author", "prior": [{"pmid": "1", "year": "2020", "title": "T", "quote": "Q", "id": "R1",
                                                        "extra": "not shown"}]}],
          "claims": [{"rank": 1, "claim": "c"}], "publishability": {"verdict": "not_yet"}, "dropped": [{}, {}],
          "since": 2024, "disease_terms": ["dermatofibrosarcoma"]}
    d = bs.novelty_data(nv)
    assert d["pieces"][0]["hits"] == 7 and d["pieces"][0]["sweep"] == "reported"
    assert set(d["pieces"][0]["prior"][0]) == {"pmid", "year", "title", "quote", "context", "id"}
    assert d["dropped"] == 2 and d["terms"] == ["dermatofibrosarcoma"] and d["claims"][0]["claim"] == "c"
    tpl = (Path(__file__).parents[1] / "src" / "mechanist" / "site_template.html").read_text()
    assert 'data-view="novelty"' in tpl and '"novelty","reasoning"' in tpl and "function novelty()" in tpl


def test_literature_names_expand_gene_symbols_and_until_bounds_the_years(tmp_path):
    import urllib.parse
    urls = []

    def fetch(url):
        urls.append(url)
        if "mygene" in url:
            return {"hits": [{"symbol": "TNFSF14", "name": "TNF superfamily member 14",
                              "alias": ["CD258", "HVEML", "LIGHT", "LTg"]}]} if "TNFSF14" in url else {"hits": []}
        return {"hitCount": 1, "resultList": {"result": []}}
    lit = Literature(tmp_path, set(), fetch=fetch)
    _t, d = lit.search("TNFSF14 CXCL13", 5, until=2016, names=True)
    q = urllib.parse.unquote_plus(urls[-1])
    assert '(TNFSF14 OR "TNF superfamily member 14" OR "HVEML" OR "LIGHT") AND CXCL13' in q
    assert "PUB_YEAR:[1900 TO 2016]" in q and d["until"] == 2016
    assert lit.gene_names("TNFSF14") == ["TNF superfamily member 14", "HVEML", "LIGHT"]  # cached, no new fetch
    assert sum("mygene" in u for u in urls) == 2  # TNFSF14 and CXCL13 once each
