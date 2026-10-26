# One sample's copy-number calls with numbat (called by scripts/cnv_numbat.py inside the numbat container).
# Expression reference: the same sample's non-tumour reference cells (immune, endothelial), aggregated per label, so
# no healthy atlas from another study is used as a baseline.
#   Rscript cnv_numbat.R <sample_dir> <ncores>
# sample_dir holds: matrix/ (10x filtered matrix), cells.tsv (cell, barcode, label, reference), pileup/<sample>_allele_counts.tsv.gz
suppressPackageStartupMessages({library(numbat); library(Matrix); library(data.table)})
args <- commandArgs(trailingOnly = TRUE)
d <- args[1]; ncores <- as.integer(args[2]); s <- basename(d)
cells <- fread(file.path(d, "cells.tsv"))
m <- readMM(file.path(d, "matrix", "matrix.mtx.gz"))
feat <- fread(file.path(d, "matrix", "features.tsv.gz"), header = FALSE)
bc <- fread(file.path(d, "matrix", "barcodes.tsv.gz"), header = FALSE)$V1
keep <- if (ncol(feat) >= 3) feat$V3 == "Gene Expression" else rep(TRUE, nrow(feat))
m <- as(m[keep, ], "CsparseMatrix")
rownames(m) <- make.unique(feat$V2[keep]); colnames(m) <- bc
m <- m[, intersect(cells$barcode, colnames(m))]
ref <- cells[reference == TRUE & barcode %in% colnames(m), .(cell = barcode, group = label)]
if (nrow(ref) < 50) stop("fewer than 50 reference cells in ", s)
lambdas <- aggregate_counts(m[, ref$cell], as.data.frame(ref))
al <- fread(file.path(d, "pileup", paste0(s, "_allele_counts.tsv.gz")))
al <- al[cell %in% colnames(m)]
out <- file.path(d, "numbat"); dir.create(out, showWarnings = FALSE)
run_numbat(m, lambdas, as.data.frame(al), genome = "hg38", t = 1e-5, ncores = ncores, plot = TRUE, out_dir = out,
           max_entropy = 0.8)
cat("done\n")
