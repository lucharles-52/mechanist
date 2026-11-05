"""The memory probe: citations come out of the phenotype, and its answers are scored by the benchmark's matcher."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import memory_probe  # noqa: E402

P061 = ("Patient: lesional skin from one man with DRESS. OBSERVED IN THIS PATIENT (clinical history from the case "
        "report, Kim et al. 2020): a severe rash. Data GSE132802 (PMID 31959990).")


def test_the_scrubbed_phenotype_names_no_paper():
    s = memory_probe.scrub(P061)
    assert "Kim" not in s and "2020" not in s and "GSE" not in s and "PMID" not in s
    assert "a severe rash" in s and "OBSERVED IN THIS PATIENT" in s


def test_a_probe_circuit_is_scored_like_a_run_circuit():
    spec = [{"via": ["JAK\\d?", "STAT\\d?"], "target": ["T cells?"]}]
    hit = {"rank": 1, "edges": [{"source": "Keratinocytes", "via": "IL-15 via JAK1/STAT5", "target": "CD8 T cells"}]}
    miss = {"rank": 2, "edges": [{"source": "T cells", "via": "TNF", "target": "Keratinocytes"}]}
    assert memory_probe.carries(hit, spec) and not memory_probe.carries(miss, spec)
