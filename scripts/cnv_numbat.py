"""Copy-number tumour calls for a study's cells (allele-aware, numbat), written as a per-cell annotation Mechanist reads.

    uv run --extra cells python scripts/cnv_numbat.py submit --config configs/p062_dfsp_claude.yaml
    uv run --extra cells python scripts/cnv_numbat.py collect --config ...      (run by the job; safe to rerun)

For each 10x sample with a Cell Ranger BAM: allele counts at common SNPs per cell (cellsnp-lite) and population
phasing (Eagle2, 1000 Genomes hg38), then numbat with the same sample's immune and endothelial cells as the expression
reference. Each cell gets cnv_call: tumour (p_cnv >= 0.9), non-tumour (<= 0.1) or uncertain, cnv_p and cnv_clone.
A sample whose calls reach more than 5% of its reference cells (immune, endothelial) has an artefact pattern (seen in
p062 DS16 and DS21): its calls are marked unreliable and its cells left uncertain. A sample with no copy-number change
(often a balanced translocation) gives no tumour calls; absence of a gain is not absence of tumour.

Writes runs/annotations/<study>/cnv_numbat.tsv (every run of the study reads it: cell_annotations,
annotation_contrast, state_markers('cnv_call=tumour@<lineage>'), compute) and runs/annotations/<study>/numbat/ (per
sample inputs, outputs, segments and a QC table). Needs the numbat container (NUMBAT_SIF) and samtools-free BAM access;
the pileup and numbat jobs run on Slurm (genoa-lrg-mem).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

MECH = Path(__file__).resolve().parents[1]
SIF = Path(os.environ.get("NUMBAT_SIF", MECH.parent / "Software" / "containers" / "numbat-rbase.sif"))
REFERENCE = re.compile(r"\b(T|B|NK|Plasma|Lymph|Myeloid|Macrophage|Monocyte|Dendritic|Mast|Neutrophil|Endotheli|Immune)",
                       re.IGNORECASE)
P_TUMOUR, P_NORMAL, ARTEFACT = 0.9, 0.1, 0.05
MAX_CHROMS, MIN_ALLELE_LLR = 10, 10.0  # changes on >10 chromosomes, or none with allele support: an artefact pattern


def load(config: Path):
    from mechanist.runner import RunConfig, Runner
    cfg = RunConfig.from_yaml(config)
    r = Runner(cfg, MECH / "runs" / "_cnv_tmp")
    spec = r.study().cells
    if spec is None:
        raise SystemExit("this study has no single-cell object")
    return cfg, spec


def prepare(config: Path) -> tuple[str, Path, list[str]]:
    """Per 10x sample: its cells (id, barcode, label, whether a reference cell), its filtered matrix and its BAM."""
    import anndata as ad
    cfg, spec = load(config)
    out = MECH / "runs" / "annotations" / cfg.study / "numbat"
    out.mkdir(parents=True, exist_ok=True)
    a = ad.read_h5ad(spec.path, backed="r")
    obs = a.obs
    grp = obs[spec.group_col].astype(str).map(spec.group_map)
    obs = obs[grp.notna().to_numpy()]
    lineage = (obs[spec.lineage_col].astype(str) if spec.lineage_col
               else obs[spec.state_col].astype(str).map(spec.state_to_lineage).fillna("Unmapped"))
    src_col = next((c for c in obs.columns if c.lower() in ("source_path", "path", "data_path")), None)
    if src_col is None:
        raise SystemExit("the cell object has no per-sample source_path column: cannot find the BAMs")
    samples = []
    for s, idx in obs.groupby(spec.sample_col, observed=True).groups.items():
        src = Path(str(obs.loc[idx[0], src_col]))
        bam = src / "outs" / "possorted_genome_bam.bam"
        mtx = src / "outs" / "filtered_feature_bc_matrix"
        if not bam.exists() or not mtx.is_dir():
            print(f"{s}: no Cell Ranger BAM and matrix at {src}; skipped")
            continue
        d = out / str(s)
        d.mkdir(exist_ok=True)
        ids = pd.Index(idx).astype(str)
        barcodes = [re.sub(rf"^{re.escape(str(s))}[_:-]", "", c) for c in ids]  # pipeline ids are <sample>_<barcode>
        lab = lineage.loc[idx].to_numpy()
        pd.DataFrame({"cell": ids, "barcode": barcodes, "label": lab,
                      "reference": [bool(REFERENCE.search(str(x))) for x in lab]}).to_csv(d / "cells.tsv", sep="\t",
                                                                                        index=False)
        pd.Series(barcodes).to_csv(d / "barcodes.tsv", index=False, header=False)
        if not (d / "matrix").exists():
            (d / "matrix").symlink_to(mtx)
        (d / "bam.txt").write_text(str(bam))
        samples.append(str(s))
    (out / "samples.json").write_text(json.dumps(samples))
    return cfg.study, out, samples


def submit(config: Path) -> None:
    study, out, samples = prepare(config)
    if not samples:
        raise SystemExit("no 10x sample with a BAM")
    logs = out / "logs"
    logs.mkdir(exist_ok=True)
    uv = MECH.parent / "Projects" / ".cl_analysis" / "llm" / "bin" / "uv"
    arr = out / "numbat.sbatch"
    arr.write_text(f"""#!/bin/bash -l
#SBATCH -J cnv-{study}
#SBATCH -p genoa-lrg-mem
#SBATCH -c 16
#SBATCH -t 1-00:00:00
#SBATCH --array=0-{len(samples) - 1}
#SBATCH -o {logs}/numbat_%A_%a.out
set -euo pipefail
module load apptainer/1.4.1
SAMPLES=({' '.join(samples)})
S=${{SAMPLES[$SLURM_ARRAY_TASK_ID]}}
D="{out}/$S"
if [ ! -s "$D/pileup/${{S}}_allele_counts.tsv.gz" ]; then
  mkdir -p "$D/pileup"
  apptainer exec --bind /vast,/ceph "{SIF}" Rscript /numbat/inst/bin/pileup_and_phase.R --label "$S" --samples "$S" \\
    --bams "$(cat $D/bam.txt)" --barcodes "$D/barcodes.tsv" --outdir "$D/pileup" \\
    --gmap /Eagle_v2.4.1/tables/genetic_map_hg38_withX.txt.gz \\
    --snpvcf /data/genome1K.phase3.SNP_AF5e2.chr1toX.hg38.vcf --paneldir /data/1000G_hg38 --ncores "$SLURM_CPUS_PER_TASK"
fi
apptainer exec --bind /vast,/ceph "{SIF}" Rscript "{MECH}/scripts/cnv_numbat.R" "$D" "$SLURM_CPUS_PER_TASK" || echo "numbat found nothing or failed for $S"
""")
    r = subprocess.run(["sbatch", "--parsable", str(arr)], capture_output=True, text=True, check=True)
    job = r.stdout.strip().split(";")[0]
    col = out / "collect.sbatch"
    col.write_text(f"""#!/bin/bash -l
#SBATCH -J cnv-collect-{study}
#SBATCH -p genoa-std-mem
#SBATCH -c 2
#SBATCH -t 0-01:00:00
#SBATCH --dependency=afterany:{job}
#SBATCH -o {logs}/collect_%j.out
cd "{MECH}" && UV_CACHE_DIR="{MECH.parent}/Projects/.cl_analysis/llm/runtime/cache/uv" "{uv}" run --extra cells python \\
  scripts/cnv_numbat.py collect --config "{config.resolve()}"
""")
    r2 = subprocess.run(["sbatch", "--parsable", str(col)], capture_output=True, text=True, check=True)
    print(f"{study}: numbat array {job} for {len(samples)} samples; collect job {r2.stdout.strip()}")


def collect(config: Path) -> None:
    """Every sample's numbat cell calls in one per-cell table, with the artefact rule applied; a QC row per sample."""
    from mechanist.runner import RunConfig
    study = RunConfig.from_yaml(config).study
    out = MECH / "runs" / "annotations" / study / "numbat"
    rows, qc = [], []
    for s in json.loads((out / "samples.json").read_text()):
        d = out / s
        cells = pd.read_csv(d / "cells.tsv", sep="\t")
        post = sorted((d / "numbat").glob("clone_post_*.tsv"))
        segs = sorted((d / "numbat").glob("segs_consensus_*.tsv"))
        if not post:
            qc.append({"sample": s, "status": "no copy-number change found", "tumour": 0, "reference_tumour_pct": None,
                       "segments": ""})
            continue
        cp = pd.read_csv(post[-1], sep="\t").set_index("cell")
        m = cells.set_index("barcode").join(cp[["p_cnv", "clone_opt"]], how="left")
        call = np.where(m.p_cnv >= P_TUMOUR, "tumour", np.where(m.p_cnv <= P_NORMAL, "non-tumour", "uncertain"))
        call = np.where(m.p_cnv.isna(), "uncertain", call)
        ref = m.reference.to_numpy(bool)
        ref_pct = float((call[ref] == "tumour").mean() * 100) if ref.any() else None
        seg = pd.read_csv(segs[-1], sep="\t") if segs else pd.DataFrame()
        seg = seg[seg.get("cnv_state", pd.Series(dtype=str)) != "neu"] if len(seg) else seg
        seg_txt = "; ".join(f"chr{r.CHROM}:{int(r.seg_start)}-{int(r.seg_end)} {r.cnv_state}" for r in seg.itertuples()) \
            if len(seg) else ""
        status = "ok"
        chroms = seg["CHROM"].nunique() if len(seg) else 0
        allele = float(seg["LLR_y"].max()) if len(seg) and "LLR_y" in seg else 0.0
        why = ("calls reach the reference cells" if ref_pct is not None and ref_pct > ARTEFACT * 100
               else f"changes on {chroms} chromosomes" if chroms > MAX_CHROMS
               else "no change has allele support" if allele < MIN_ALLELE_LLR else "")
        if why:
            status, call = f"unreliable ({why})", np.full(len(call), "uncertain", dtype=object)
        qc.append({"sample": s, "status": status, "tumour": int((call == "tumour").sum()),
                   "reference_tumour_pct": None if ref_pct is None else round(ref_pct, 2), "chromosomes": chroms,
                   "max_allele_llr": round(allele, 1), "segments": seg_txt})
        rows.append(pd.DataFrame({"cell": m["cell"].to_numpy(), "cnv_call": call, "cnv_p": m.p_cnv.to_numpy(),
                                  "cnv_clone": m.clone_opt.to_numpy(), "cnv_sample_status": status}))
    pd.DataFrame(qc).to_csv(out / "qc.tsv", sep="\t", index=False)
    if rows:
        pd.concat(rows).to_csv(out.parent / "cnv_numbat.tsv", sep="\t", index=False)
    print(pd.DataFrame(qc).to_string(index=False))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["prepare", "submit", "collect"])
    ap.add_argument("--config", type=Path, required=True)
    a = ap.parse_args()
    {"prepare": lambda c: print(prepare(c)), "submit": submit, "collect": collect}[a.cmd](a.config)


if __name__ == "__main__":
    main()
