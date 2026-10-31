"""The difference account for studies with many patients (p043: 22 sarcoidosis patients, empty account in every run):
groups that differ as a whole, and changes carried by a subset of patients."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
from scipy import sparse

from mechanist import tools as T
from mechanist.records import ToolCall
from mechanist.tools import CellData, Toolbox

GROUPS = {"Dis": [f"D{i}" for i in range(1, 9)], "Other": [f"O{i}" for i in range(1, 9)],
          "Norm": [f"N{i}" for i in range(1, 9)]}
GENES = ["WHOLE", "SUBSET", "FLAT"]


def _toolbox():
    """WHOLE: higher in Dis as a whole, but one Dis sample is low and one comparator sample high (no every-sample
    separation). SUBSET: high in 3 of 8 Dis samples only. FLAT: the same everywhere. B cells: a larger share in Dis as
    a whole, with one Dis sample low."""
    rng = np.random.default_rng(0)
    obs, rows = [], []
    for g, ss in GROUPS.items():
        for k, s in enumerate(ss):
            dis = g == "Dis"
            whole = (0.10 if k == 0 else 0.40 + 0.02 * k) if dis else (0.30 if (g == "Other" and k == 0) else 0.12)
            subset = 0.50 if dis and k < 3 else 0.05
            for i in range(60):
                obs.append({"sample": s, "group": g, "lineage": "Fibroblast", "state": "fib"})
                rows.append([int(rng.random() < whole), int(rng.random() < subset), int(rng.random() < 0.2)])
            n_b = (8 if k == 0 else 30) if dis else 10
            for _ in range(n_b):
                obs.append({"sample": s, "group": g, "lineage": "B cell", "state": "b"})
                rows.append([0, 0, int(rng.random() < 0.2)])
    cells = CellData.from_frame(pd.DataFrame(obs), sparse.csr_matrix(np.array(rows, dtype=float)), GENES)
    ds = SimpleNamespace(study="pX", groups=GROUPS, reference_group="Norm")
    study = SimpleNamespace(dataset=ds, standard_contrast=None)
    return Toolbox(study, [], cells, primary="Dis")


def test_group_contrast_and_fdr():
    a, b = np.array([[5.0], [6.0], [7.0], [8.0], [9.0]]), np.array([[1.0], [2.0], [3.0], [4.0], [5.0]])
    auc, p = T.group_contrast(a, b)
    assert 0.95 < auc[0] <= 1.0 and p[0] < 0.05
    assert np.allclose(T._bh([0.01, 0.04, 0.03]), [0.03, 0.04, 0.04])


def test_many_patients_get_a_difference_account():
    tb = _toolbox()
    ch = tb._changes("Fibroblast")
    assert not ch["rows"]["up_all"]  # nothing puts every Dis sample beyond every comparator sample
    d = ch["donor"]
    assert [g for _s, g, _d in d["up"]] == ["WHOLE"] and d["n"] == {"Dis": 8, "Other": 8, "Norm": 8}
    assert [(k, g, cs) for k, g, cs in d["subset"]] == [(3, "SUBSET", ["D1", "D2", "D3"])]
    text = tb.difference_account()
    assert "DONOR-AWARE DIFFERENCES (Dis 8 samples against Other 8, Norm 8)" in text
    assert "WHOLE (AUC" in text and "SUBSET (3/8)" in text and "FLAT" not in text
    assert "B cell share of all cells up" in text
    assert [x["gene"] for x in tb.striking()] == ["WHOLE"]  # the coverage check has something to send threads to
    r = tb.run(ToolCall(tool="lineage_changes", args={"lineage": "Fibroblast"}), "R1")
    assert r.ok and "DIFFERENT AS A WHOLE" in r.summary and r.data["donor"]["subset"][0]["gene"] == "SUBSET"


def test_small_studies_keep_the_every_sample_rule_only(study, findings, cells):
    tb = Toolbox(study, findings, cells)
    ch = tb._changes("Fibroblast")
    assert ch["donor"] is None and "DONOR-AWARE" not in tb.difference_account()


def test_genes_carried_over_from_other_cells_are_counted_not_listed():
    """On p043, T-cell genes showed up "in" fibroblasts of the T-cell-rich patients: carry-over, not expression."""
    tb = _toolbox()
    tb._made_elsewhere = lambda g, ln, case, floor=50: " [made mostly by T cell]" if g == "SUBSET" and floor <= 10 else ""
    text = tb.difference_account()
    assert "SUBSET (3/8)" not in text and "Left out as likely carried over" in text and "Fibroblast 1 (SUBSET)" in text
