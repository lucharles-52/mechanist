---
name: study-figures
description: Make the lab's data figures and animated mechanism figures, for web report pages (interactive, per donor, light and dark themes) and for print (SVG/PDF from Python or Matplotlib). Charts - per-donor strips, scatters with rho and before/after arrows, ordered lines, range plots - in one consistent style; animated step-through mechanism figures (anima grammar: framed card, leader-line callouts, idle tour, live readout) built from a JSON spec with NIH BioArt cells. Use when plotting study results for a Report tab, a Mechanist page, a lab-meeting figure or a manuscript panel, when turning a working model or circuit into an animated figure, or when the user mentions "our figure style", BioArt in a figure, or anima-style animation. Not for static circuit diagrams to print (bioart-circuits) or slide decks (bioart-pptx).
---

# Study figures

One figure grammar for everything the lab shows, on screen and in print, so a Report tab, a Mechanist page and a
manuscript panel look like the same lab made them. It folds together the lab's manuscript figure kit (the look), K-Dense
scientific-visualization (truthful encodings, colour audit), neuromechanist scientific-figure (exact size, font minima,
mandatory visual QA) and anima (motion that explains a mechanism). BioArt supplies the cells.

```
SK=.claude/skills/study-figures   # in the Mechanist repo; also installed at ~/.claude/skills/study-figures
assets/figures.js      SF.strip, SF.scatter, SF.lines, SF.ranges, SF.pointer        charts for web pages
assets/mechanism.js    SFM.model(host, spec)                                         animated mechanism figures
python/bioart_icons.py icon_set(), LINEAGE, BEIGE: tinted BioArt cells as data URIs, with credit lines
python/figstyle/       standard-library SVG plotting for print; lab.mplstyle for Matplotlib; plot_csv.py
references/            figure_style_guide.md, style_gallery.png (look first), journal_specs.md, color_palettes.md
scripts/screenshot.py  desktop 1440 + phone 390 captures with reduced motion, console errors printed
```

Worked example (a full Report page with three animated figures and eleven charts):
`/vast/projects/thl/understanding-mole/Projects/scripts/report_redesign/` (`build_report_page.py`, `content.py`,
`report_page_template.html`). Copy its `data()` / `models()` split: numbers come from the results tables in Python,
the page only draws them.

## 1. Before drawing: five facts

1. **Unit of observation**: donor or sample, never cells. Say it in the caption. With 2-3 patients a group, name them
   on the figure (PG4, RD21, RD05).
2. **The claim**, in one sentence. The figure exists so a reader can check it.
3. **Comparators** in one fixed order for the whole page.
4. **Summary mark and spread**: median tick, mean, range bar or CI, named in the caption. The plotting layer computes
   no statistics; pass numbers the results tables already hold.
5. **Missing data**: blank, never zero; values at a log floor are said to be at the floor.

## 2. The look

- Thin axes, no top/right spine, ticks outward, no gridlines, no box around a panel; bold lowercase panel letter,
  regular-weight title.
- Individual observations small and faint; one heavier summary mark; named samples larger, opaque, labelled.
- Bars start at zero; prefer dots when there are few observations. Heatmaps: sequential for non-negative values,
  diverging around zero for signed changes, normalisation stated.
- **Group colours are semantic and fixed** for a whole page (Okabe-Ito family): one disease, one colour, every panel.
  Lineage tints for cell drawings (`LINEAGE`) are a separate muted set and never reuse a group colour.
- Text uses the host page's font (`font-family: inherit`). Print: Arial/Helvetica at 180 mm, panel letter 9 pt, title
  7 pt, labels 6 pt, ticks 5.5 pt.

## 3. Charts on a web page (figures.js)

Inline `assets/figures.js` (no network at view time). Colours are CSS custom properties with light fallbacks, so the
host page sets them per theme: `--sf-ink`, `--sf-axis`, `--sf-muted`, `--sf-hair`, `--sf-paper`.

```js
SF.strip(el, { letter: "a", title: "Fibroblasts making CXCL13", ylabel: "% of fibroblasts", unit: "%",
  groups: [{ id: "PG", label: "PG", color: "#d55e00", short: "PG" }, ...],
  points: [{ sample: "PG4L", who: "PG4", group: "PG", value: 29.4, label: "PG4" }, ...],   // label = named point
  marks: [{ at: "PG post", value: 0.84, text: "RD21 after\nrituximab", dx: -30, dy: -40 }], log: false });
SF.scatter(el, { xlabel, ylabel, points: [{ sample, group, x, y, label }], note: "rho +0.64 · 35 samples",
  arrows: [{ from: "SweetPat14", to: "RD21L", text: "rituximab" }] });                       // one patient, before -> after
SF.lines(el, { xticks: ["RD05", "RD21", "PG4"], series: [{ label, color, values, bold, dash }] });
SF.ranges(el, { rows: [{ label: "PDE4D", ranges: [{ group, lo, hi, n }], points: [{ group, label, value, show }] }] });
```

Every mark is focusable and hoverable; the tooltip names sample, patient and value with its unit (style `.sf-tip` on
the host). A pointer arrow (`marks`) goes on the one mark that carries the claim; a panel that needs two arrows is two
panels. Points fade up once when scrolled into view, and not at all under reduced motion.

## 4. Animated mechanism figures (mechanism.js)

`SFM.model(host, spec)` draws a framed card in the anima grammar: `Fig. n` and the title on top, the drawing, step
buttons, the step's sentence with a link to its evidence, a line legend, and a live readout of the number behind the
current step. Structures carry leader-line callouts. One rAF loop eases every value toward its target; an idle tour
advances the steps and pauses on hover or a click, resuming 3.6 s after the pointer leaves unless the reader took
control; arrow keys step; nothing runs offscreen; under reduced motion it shows a complete still frame.

```js
SFM.model(el, {
  fig: "Fig. 1", title: "The working model, in the order cells arrive", note: "schematic, not to scale",
  scene: "skin", sceneOpts: { ulcer: true },          // built-in: skin (epidermis, dermis, venule, optional ulcer)
  icons: { neutrophil: "data:image/png;base64,..." }, // from python/bioart_icons.icon_set
  cast: [{ id: "fib0", icon: "fibroblast", x: 250, y: 250, size: 92, callout: { text: "fibroblast", dx: 70, dy: -50 } }],
  cumulative: true,                                   // a sequence (step k shows steps 1..k); false = a toggle between states
  tour: 6.5,                                          // seconds per step; 0 turns the tour off
  steps: [{ short: "Recruit", title, text, readout: "SELL+ lesion neutrophils, median: PG 17% · ulcer 1.9%", href: "#p1", hrefText: "Plate 1",
            acts: [{ do: "stream", id: "neut", icon: "neutrophil", n: 9, from: { x0: 90, x1: 910, y: 452 }, to: { x0: 440, x1: 560, y: 150 } },
                   { do: "arrow", d: "M150 432 C ...", kind: "shown", label: { text: "young neutrophils keep arriving", x: 46, y: 424 } }] }],
});
```

Acts: `stream` (cells travelling: recruitment), `gather` (cells arriving and settling at `homes`), `emit` (a secreted
signal radiating from cast cells), `drift` (products moving to a point), `show` / `fade` (cast appears or recedes),
`halo` (dotted ring on another act's cells: a state whose role is open), `arrow` (solid `shown` or dashed `proposed`,
with a label), `callout` (leader-line label). Drawing units are the spec's `width` x `height` (default 1000 x 520).
Theme tokens: `--sf-tissue`, `--sf-collagen`, `--sf-epi`, `--sf-epi-line`, `--sf-vessel`, `--sf-vessel-line`,
`--sf-halo`, `--sf-accent`, `--sf-on-accent`, `--sf-border`, `--sf-ink-2` (light fallbacks built in).

Rules that make it honest:
- **Line grammar is the evidence**: solid = shown in these data; dashed = proposed or inferred; dotted ring = role open.
  Never draw a guess solid.
- **Every readout number comes from the results tables** (compute it in Python, as `models()` does in the example);
  never an illustrative number.
- **Steps follow the order cells arrive**: what starts the process, then what sustains it.
- A toggle figure (`cumulative: false`) compares states the data really contain: PG lesion vs ulcer, one patient
  before and after a drug.
- Label the drawing "schematic, not to scale"; literal structure first (anima), a metaphor only when named as one.
- One BioArt family per figure (the beige line-art family has every immune cell); tint by lineage; put the credit lines
  `icon_set` returns in the page footer.

### From a Mechanist circuit

A Mechanist circuit already has what a spec needs: its cells (cast, BioArt id per lineage), its steps in arrival order
(from -> to, mediator, status) and the measurement behind each step. Map each step to one spec step: a recruitment
step to `stream`, a secreted mediator to `emit` from the sender, a cell arriving to `gather` near the receiver, the
link itself to an `arrow` whose `kind` is `shown` when the step was seen in the data or at the bench and `proposed`
when inferred or speculative, and a state of open role to `halo`. The readout is the step's own measurement (the share
of cells expressing the gene, per group). Place cells by tissue layer (skin scene: epidermis y 30-70, dermis 70-440,
venule y ~463 in the default 1000 x 520 drawing) and keep the main path on one line, left to right.

## 5. Print figures (Python)

`python3 $SK/python/plot_csv.py data.csv --groups ... --methods ... --output out.svg` for grouped mean/SEM,
`from figstyle import Figure, STYLE` for SVG-native panels (see references/figure_style_guide.md), or
`plt.style.use("$SK/python/lab.mplstyle")` with `figsize=(180/25.4, h_mm/25.4)`. Keep text as SVG text; check the
journal's width and font minimum in references/journal_specs.md and never scale a panel below it.

## 6. QA: one round, at most one confirm round

```bash
cd /vast/projects/thl/understanding-mole/Projects
export UV_CACHE_DIR=$PWD/.cl_analysis/uv-cache PLAYWRIGHT_BROWSERS_PATH=$PWD/.cl_analysis/playwright-browsers
.cl_analysis/llm/bin/uv run --offline --with playwright==1.63.0 python $SK/scripts/screenshot.py file://<page> <out-prefix>
```

Read both captures (slice tall pages): labels colliding with axes or each other, named points unlabelled, a group's
colour changing between panels, callouts crossing cells, the figure at 390 px, console errors (printed). For print,
render to PNG and read it at final size. Captions and any prose go through `humanizer_academic`, and its checker run
with `--original` must show no number added.
