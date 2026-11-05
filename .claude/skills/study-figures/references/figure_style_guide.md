# Visual conventions

## Geometry and type
- White canvas; 180mm /510.23622pt main-figure width.
- Arial or Helvetica. At final figure size: titles7pt, axis labels6pt,
  ticks/legend5.5pt, bold lowercase panel letters9pt. These match the current
  artwork, not a claim about any journal's latest requirements. Increase sizes
  when panels become crowded; check the destination journal before submission.
- Plain, regular-weight titles. Only panel letters are bold by default.
- Thin0.5pt black/gray axes; remove top/right borders. No decorative boxes.
- Align plot rectangles, not just titles. Reserve label and legend space explicitly.
- Keep categorical order stable: Mel. (Int.), Mel. (Ext.), Lung (Int.), Lung (Ext.), MCC.
- Cohort-colored short rules beneath cohort labels are optional visual identifiers.

## Color semantics
- Method colors: fixed per method in style.json (Okabe-Ito family);
  non-adversarial KAN pink; limited annotation lavender.
- Cohort colors are separate from method colors; use the map in style.json.
- Do not change a method's color between panels to make a result look stronger.
- Phenotype display names in the style file are melanoma-specific; change Tumor's
  display name for other histologies rather than labeling every tumor melanoma.

## Plotting
- Translucent bars (alpha0.5) with thin matching outline.
- Small faint points show observations; larger opaque points show summaries.
- Thin gray connectors for paired observations. Avoid inventing pairings by row order.
- Error bars are computed outside plotting primitives. SEM, SD, bootstrap CI and
  posterior intervals are different; state the correct definition in captions.
- Bar plots start at zero. Use a dot/interval plot if a nonzero range is necessary.
- Heatmaps: one sequential scale for nonnegative scores, diverging scale for signed
  changes. Explicitly document row normalization, column normalization or raw values.
- Curves: thin1pt lines; shaded bands light enough to see overlaps.
- KM: step curves, same group colors between methods, solid/dashed for method.
  Risk tables, censor markers and confidence intervals require corresponding data;
  the basic example deliberately does not fabricate them.
- Missing is blank, not zero. Add a concise caption note identifying missing bars.
- Put experimental units, exclusions, statistical tests and long explanations in
  the caption/metadata; keep axes and legends sufficient to understand the plot.

## SVG delivery
SVG plots are resolution-independent; no DPI switch makes them sharper. Keep text,
points, lines and axes as vectors. Microscopy panels remain raster at source pixel
resolution. Never substitute a small preview PNG as the master figure.

Export a separate300–600DPI PNG for slides or quick review. Display software can
show a blurry scaled thumbnail even when the source SVG is sharp. Inspect the SVG
in a browser at200–400% zoom and at its final physical print size.

Preserve your editable original, source table, script, version and exclusions.
The JSON metadata files record display assumptions, not automatic validation.
