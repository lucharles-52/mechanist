/* figures.js: the lab figure style for interactive web reports (vanilla JS, SVG, no dependencies).
 *
 * The print kit (python/figstyle) sets figures in points at 180 mm; this is its screen twin. Same
 * grammar: white ground, Arial/Helvetica, thin axes with no top/right spine, faint individual points, one heavier
 * summary mark, bold lowercase panel letters, regular-weight titles. Every mark is one observational unit (a donor
 * or a sample, never a cell); hover or focus shows which one. Nothing here computes statistics: pass the numbers
 * the results already hold, and say in the caption what the summary mark is.
 *
 *   SF.strip(el, spec)    one column per group, one dot per sample, a summary tick; optional log axis
 *   SF.scatter(el, spec)  two measures per sample, coloured by group; optional arrows between samples
 *   SF.lines(el, spec)    one line per sample or series over an ordered axis (deciles, stages)
 *   SF.panels(el, spec)   several populations side by side on one shared y axis (small multiples)
 *   SF.heatmap(el, spec)  signed scores, rows x comparisons; blank = not significant
 *   SF.ranges(el, spec)   rows of measures: comparator groups as range bars, focus samples as named points
 *
 * Shared spec keys: letter ("a"), title, caption-free (captions live in the page), height, groups [{id, label,
 * color}], marks [{at: group|sample, text}] for field-guide pointer arrows. Colours come from the page's group map
 * so a group is the same colour in every figure.
 */
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const ST = {
    // Colours are CSS custom properties so a page's light and dark themes both apply; the fallbacks are the light values.
    font: "inherit",
    ink: "var(--sf-ink, #1d1d1d)", axis: "var(--sf-axis, #3a3a3a)", muted: "var(--sf-muted, #767676)", hair: "var(--sf-hair, #d9d9d9)",
    paper: "var(--sf-paper, #ffffff)",
    title: 13.5, label: 12, tick: 11, letter: 16,
    point: 3.6, pointOpacity: 0.62, summaryW: 28, named: 4.6,
  };
  const reduce = root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs || {}) {
      const v = attrs[k];
      if (v === undefined || v === null) continue;
      // presentation attributes cannot hold var(); colours that are custom properties go through style
      if ((k === "fill" || k === "stroke") && typeof v === "string" && v.startsWith("var(")) n.style[k] = v;
      else n.setAttribute(k, v);
    }
    if (parent) parent.appendChild(n);
    return n;
  }
  function text(parent, x, y, s, attrs) {
    const t = el("text", Object.assign({ x, y, "font-family": ST.font, "font-size": ST.tick, fill: ST.ink }, attrs), parent);
    t.textContent = s;
    return t;
  }
  const fmt = (v, d) => (v === null || v === undefined || Number.isNaN(v)) ? "no data"
    : Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(d ?? 1) : v.toFixed(d ?? (Math.abs(v) < 0.1 && v !== 0 ? 3 : 1));

  // ---------------------------------------------------------------- scales
  function linear(d0, d1, r0, r1) {
    const f = (v) => r0 + (v - d0) / (d1 - d0 || 1) * (r1 - r0);
    f.domain = [d0, d1];
    return f;
  }
  function logScale(d0, d1, r0, r1) {
    const a = Math.log10(d0), b = Math.log10(d1);
    const f = (v) => r0 + (Math.log10(Math.max(v, d0)) - a) / (b - a) * (r1 - r0);
    f.domain = [d0, d1];
    f.log = true;
    return f;
  }
  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }
  function ticksFor(s, n) {
    const [a, b] = s.domain;
    if (s.log) {
      const out = [];
      for (let e = Math.ceil(Math.log10(a)); e <= Math.floor(Math.log10(b)); e++) out.push(Math.pow(10, e));
      return out;
    }
    const step = niceMax((b - a) / (n || 4));
    const out = [];
    for (let v = Math.ceil(a / step) * step; v <= b + 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }
  const tickLabel = (v) => v >= 1000 ? (v / 1000) + "k" : v < 0.01 && v > 0 ? v.toExponential(0) : String(+v.toFixed(3));

  // ---------------------------------------------------------------- frame
  function frame(host, spec, w, h) {
    host.classList.add("sf");
    const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", role: "img",
      "aria-label": spec.aria || spec.title || "figure", style: "display:block;overflow:visible" }, host);
    if (spec.letter) text(svg, 0, 15, spec.letter, { "font-size": ST.letter, "font-weight": 700 });
    if (spec.title) text(svg, spec.letter ? 22 : 0, 15, spec.title, { "font-size": ST.title });
    return svg;
  }
  function yAxis(g, s, x, y0, y1, label, pad) {
    el("line", { x1: x, x2: x, y1: s(s.domain[0]), y2: s(s.domain[1]), stroke: ST.axis, "stroke-width": 1 }, g);
    for (const v of ticksFor(s, 4)) {
      const y = s(v);
      el("line", { x1: x - 4, x2: x, y1: y, y2: y, stroke: ST.axis, "stroke-width": 1 }, g);
      text(g, x - 7, y + 4, tickLabel(v), { "text-anchor": "end", fill: ST.axis });
    }
    if (label) text(g, x - (pad || 40), (y0 + y1) / 2, label,
      { "font-size": ST.label, "text-anchor": "middle", transform: `rotate(-90 ${x - (pad || 40)} ${(y0 + y1) / 2})` });
  }

  // ---------------------------------------------------------------- tooltip
  let tip;
  function showTip(evt, html) {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "sf-tip";
      tip.setAttribute("role", "status");
      document.body.appendChild(tip);
    }
    tip.innerHTML = html;
    tip.style.opacity = 1;
    const r = (evt.target.getBoundingClientRect && evt.target.getBoundingClientRect()) || { left: evt.clientX, top: evt.clientY, width: 0 };
    const x = Math.min(root.innerWidth - 230, Math.max(8, r.left + r.width / 2 + 12));
    tip.style.left = x + "px";
    tip.style.top = (r.top + root.scrollY - 8) + "px";
  }
  function hideTip() { if (tip) tip.style.opacity = 0; }
  function interactive(node, html) {
    node.setAttribute("tabindex", "0");
    node.setAttribute("aria-label", html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim());
    node.style.cursor = "default";
    node.addEventListener("pointerenter", (e) => { showTip(e, html); node.classList.add("sf-hot"); });
    node.addEventListener("pointerleave", () => { hideTip(); node.classList.remove("sf-hot"); });
    node.addEventListener("focus", (e) => { showTip(e, html); node.classList.add("sf-hot"); });
    node.addEventListener("blur", () => { hideTip(); node.classList.remove("sf-hot"); });
  }

  // ---------------------------------------------------------------- field-guide pointer (Peterson arrow)
  // A short black arrow with a solid head that points at the one mark carrying the claim, text at its tail.
  function pointer(g, x, y, dx, dy, label, side) {
    const x0 = x + dx, y0 = y + dy;
    const len = Math.hypot(dx, dy), ux = -dx / len, uy = -dy / len;
    const tipX = x - ux * 0, tipY = y - uy * 0;
    el("line", { x1: x0, y1: y0, x2: tipX - ux * 7, y2: tipY - uy * 7, stroke: ST.ink, "stroke-width": 1.3, class: "sf-pointer" }, g);
    const px = -uy, py = ux;
    el("path", { d: `M${tipX},${tipY} L${tipX - ux * 8 + px * 3.6},${tipY - uy * 8 + py * 3.6} L${tipX - ux * 8 - px * 3.6},${tipY - uy * 8 - py * 3.6}Z`,
      fill: ST.ink, class: "sf-pointer" }, g);
    if (label) {
      const anchor = side || (dx > 0 ? "start" : dx < 0 ? "end" : "middle");
      const lines = String(label).split("\n");
      lines.forEach((ln, i) => text(g, x0 + (anchor === "start" ? 4 : anchor === "end" ? -4 : 0),
        y0 + (dy < 0 ? -6 - (lines.length - 1 - i) * 13 : 13 + i * 13), ln,
        { "text-anchor": anchor, "font-size": ST.tick + 0.5, "font-style": "italic", class: "sf-pointer" }));
    }
  }

  // ---------------------------------------------------------------- entrance (once, visible by default)
  function reveal(svg, nodes) {
    if (reduce || !("IntersectionObserver" in root) || !nodes.length) return;
    nodes.forEach((n) => { n.style.opacity = 0; n.style.transform = "translateY(6px)"; });
    const io = new IntersectionObserver((ents) => {
      if (!ents[ents.length - 1].isIntersecting) return;
      io.disconnect();
      nodes.forEach((n, i) => {
        n.style.transition = `opacity 420ms ease ${Math.min(i * 14, 520)}ms, transform 520ms cubic-bezier(.2,.7,.2,1) ${Math.min(i * 14, 520)}ms`;
        n.style.opacity = "";
        n.style.transform = "";
      });
    }, { rootMargin: "0px 0px -12% 0px" });
    io.observe(svg);
    setTimeout(() => nodes.forEach((n) => { n.style.opacity = ""; n.style.transform = ""; }), 4000);
  }

  // deterministic jitter so a re-render never moves a point
  function jitter(key, width) {
    let h = 2166136261;
    for (const c of String(key)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
    return ((h >>> 0) / 4294967295 - 0.5) * width;
  }
  function median(a) {
    const s = a.filter((v) => v !== null && !Number.isNaN(v)).sort((x, y) => x - y);
    if (!s.length) return null;
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  // ---------------------------------------------------------------- strip: one dot per sample, by group
  function strip(host, spec) {
    const groups = spec.groups;
    const colW = spec.colWidth || 64;
    const L = 58, R = 16, T = 34, B = 44;
    const W = Math.max(spec.minWidth || 0, L + R + colW * groups.length);
    const H = spec.height || 230;
    const svg = frame(host, spec, W, H);
    const vals = spec.points.map((p) => p.value).filter((v) => v !== null && !Number.isNaN(v));
    const y = spec.log
      ? logScale(spec.min || 0.01, spec.max || niceMax(Math.max(...vals)), H - B, T)
      : linear(0, spec.max || niceMax(Math.max(...vals) * 1.05), H - B, T);
    const g = el("g", {}, svg);
    yAxis(g, y, L, T, H - B, spec.ylabel);
    const marks = [];
    groups.forEach((gr, i) => {
      const cx = L + colW * (i + 0.5);
      text(g, cx, H - B + 17, gr.short || gr.label, { "text-anchor": "middle", "font-size": ST.tick });
      el("line", { x1: cx - 12, x2: cx + 12, y1: H - B + 24, y2: H - B + 24, stroke: gr.color, "stroke-width": 2.2 }, g);
      const pts = spec.points.filter((p) => p.group === gr.id);
      const labels = [];
      const m = spec.summary === "mean" ? pts.reduce((a, p) => a + (p.value || 0), 0) / (pts.length || 1) : median(pts.map((p) => p.value));
      if (pts.length > 1 && m !== null) {
        const sm = el("line", { x1: cx - ST.summaryW / 2, x2: cx + ST.summaryW / 2, y1: y(m), y2: y(m), stroke: ST.ink, "stroke-width": 2, class: "sf-summary" }, g);
        interactive(sm, `<b>${gr.label}</b>: ${spec.summary === "mean" ? "mean" : "median"} ${fmt(m)}${spec.unit || ""} · ${pts.length} samples`);
      }
      pts.forEach((p) => {
        if (p.value === null || Number.isNaN(p.value)) return;
        const named = !!p.label;
        const cx2 = cx + (named ? (p.dx ?? -4) : jitter(p.sample, colW * 0.46));
        const c = el("circle", { cx: cx2, cy: y(p.value), r: named ? ST.named : ST.point,
          fill: p.hollow ? ST.paper : gr.color, "fill-opacity": named ? 1 : ST.pointOpacity,
          stroke: p.hollow || named ? gr.color : "none", "stroke-width": named ? 1.4 : 1, class: "sf-pt" }, g);
        interactive(c, `<b>${p.sample}</b>${p.who ? " · " + p.who : ""}<br>${gr.label}: ${fmt(p.value)}${spec.unit || ""}${p.note ? "<br><i>" + p.note + "</i>" : ""}`);
        marks.push(c);
        if (named) labels.push({ x: cx2 + (p.labelSide === "left" ? -8 : 8), y: y(p.value) + 4, s: p.label, left: p.labelSide === "left" });
      });
      labels.sort((a, b) => a.y - b.y);
      for (let k = 1; k < labels.length; k++) if (labels[k].y - labels[k - 1].y < 12) labels[k].y = labels[k - 1].y + 12;
      labels.forEach((lb) => text(g, lb.x, lb.y, lb.s, { "font-size": ST.tick, "text-anchor": lb.left ? "end" : "start", fill: ST.ink }));
    });
    (spec.marks || []).forEach((mk) => {
      const i = groups.findIndex((gr) => gr.id === mk.at);
      if (i < 0) return;
      const cx = L + colW * (i + 0.5);
      pointer(g, cx + (mk.offset || 0), y(mk.value), mk.dx ?? 34, mk.dy ?? -26, mk.text);
    });
    reveal(svg, marks);
    return svg;
  }

  // ---------------------------------------------------------------- scatter
  function scatter(host, spec) {
    const L = 58, R = 18, T = 34, B = 46;
    const W = spec.width || 460, H = spec.height || 300;
    const svg = frame(host, spec, W, H);
    const pts = spec.points.filter((p) => p.x !== null && p.y !== null && !Number.isNaN(p.x) && !Number.isNaN(p.y));
    const x = spec.xlog ? logScale(spec.xmin || 0.01, spec.xmax || niceMax(Math.max(...pts.map((p) => p.x))), L, W - R)
      : linear(0, spec.xmax || niceMax(Math.max(...pts.map((p) => p.x))), L, W - R);
    const y = spec.ylog ? logScale(spec.ymin || 0.01, spec.ymax || niceMax(Math.max(...pts.map((p) => p.y))), H - B, T)
      : linear(0, spec.ymax || niceMax(Math.max(...pts.map((p) => p.y))), H - B, T);
    const g = el("g", {}, svg);
    yAxis(g, y, L, T, H - B, spec.ylabel);
    el("line", { x1: L, x2: W - R, y1: H - B, y2: H - B, stroke: ST.axis, "stroke-width": 1 }, g);
    for (const v of ticksFor(x, 5)) {
      el("line", { x1: x(v), x2: x(v), y1: H - B, y2: H - B + 4, stroke: ST.axis }, g);
      text(g, x(v), H - B + 17, tickLabel(v), { "text-anchor": "middle", fill: ST.axis });
    }
    text(g, (L + W - R) / 2, H - 8, spec.xlabel || "", { "text-anchor": "middle", "font-size": ST.label });
    const gc = Object.fromEntries(spec.groups.map((gr) => [gr.id, gr]));
    const marks = [];
    const at = {};
    pts.forEach((p) => {
      const gr = gc[p.group] || { color: ST.muted, label: p.group };
      const named = !!p.label;
      const c = el("circle", { cx: x(p.x), cy: y(p.y), r: named ? ST.named : ST.point, fill: gr.color,
        "fill-opacity": named ? 1 : ST.pointOpacity, stroke: named ? ST.paper : "none", "stroke-width": 1, class: "sf-pt" }, g);
      interactive(c, `<b>${p.sample}</b>${p.who ? " · " + p.who : ""} · ${gr.label}<br>${spec.xname || "x"}: ${fmt(p.x)}${spec.xunit || ""}<br>${spec.yname || "y"}: ${fmt(p.y)}${spec.yunit || ""}`);
      marks.push(c);
      at[p.sample] = [x(p.x), y(p.y)];
      if (named) text(g, x(p.x) + (p.labelSide === "left" ? -8 : 8), y(p.y) + 4, p.label,
        { "font-size": ST.tick, "text-anchor": p.labelSide === "left" ? "end" : "start" });
    });
    (spec.arrows || []).forEach((a) => {
      const p0 = at[a.from], p1 = at[a.to];
      if (!p0 || !p1) return;
      const dx = p1[0] - p0[0], dy = p1[1] - p0[1], d = Math.hypot(dx, dy), ux = dx / d, uy = dy / d;
      const sx = p0[0] + ux * 8, sy = p0[1] + uy * 8, ex = p1[0] - ux * 9, ey = p1[1] - uy * 9;
      const mx = (sx + ex) / 2 + uy * 22, my = (sy + ey) / 2 - ux * 22;
      el("path", { d: `M${sx},${sy} Q${mx},${my} ${ex},${ey}`, fill: "none", stroke: ST.ink, "stroke-width": 1.1, "stroke-dasharray": a.dashed ? "4 3" : null }, g);
      const tx = ex - (mx - ex) * 0.0, ty = ey;
      const ax = ex - mx, ay = ey - my, al = Math.hypot(ax, ay), vx = ax / al, vy = ay / al;
      el("path", { d: `M${tx},${ty} L${tx - vx * 7 - vy * 3},${ty - vy * 7 + vx * 3} L${tx - vx * 7 + vy * 3},${ty - vy * 7 - vx * 3}Z`, fill: ST.ink }, g);
      if (a.text) text(g, mx + (a.tdx || 4), my + (a.tdy || 0), a.text, { "font-style": "italic", "font-size": ST.tick + 0.5 });
    });
    if (spec.note) text(g, W - R, T + 2, spec.note, { "text-anchor": "end", "font-size": ST.label });
    (spec.marks || []).forEach((mk) => { const p = at[mk.at]; if (p) pointer(g, p[0], p[1], mk.dx ?? 30, mk.dy ?? -28, mk.text); });
    reveal(svg, marks);
    return svg;
  }

  // ---------------------------------------------------------------- lines: ordered x, one line per series
  function lines(host, spec) {
    const L = 58, R = spec.right || 96, T = 34, B = 46;
    const W = spec.width || 460, H = spec.height || 260;
    const svg = frame(host, spec, W, H);
    const all = spec.series.flatMap((s) => s.values.filter((v) => v !== null));
    const lo = spec.min ?? Math.min(0, ...all), hi = spec.max ?? niceMax(Math.max(...all));
    const y = linear(lo, hi, H - B, T);
    const n = spec.xticks.length;
    const x = (i) => L + 10 + i * (W - L - R - 20) / (n - 1);
    const g = el("g", {}, svg);
    yAxis(g, y, L, T, H - B, spec.ylabel);
    el("line", { x1: L, x2: W - R, y1: H - B, y2: H - B, stroke: ST.axis }, g);
    if (lo < 0 && hi > 0) el("line", { x1: L, x2: W - R, y1: y(0), y2: y(0), stroke: ST.hair, "stroke-dasharray": "3 3" }, g);
    spec.xticks.forEach((t, i) => {
      el("line", { x1: x(i), x2: x(i), y1: H - B, y2: H - B + 4, stroke: ST.axis }, g);
      text(g, x(i), H - B + 17, t, { "text-anchor": "middle", fill: ST.axis });
    });
    text(g, (L + W - R) / 2, H - 8, spec.xlabel || "", { "text-anchor": "middle", "font-size": ST.label });
    const marks = [];
    const ends = [];
    spec.series.forEach((s) => {
      const d = s.values.map((v, i) => v === null ? null : `${x(i)},${y(v)}`).filter(Boolean);
      const p = el("polyline", { points: d.join(" "), fill: "none", stroke: s.color, "stroke-width": s.bold ? 2.2 : 1.2,
        "stroke-opacity": s.bold ? 1 : 0.75, "stroke-dasharray": s.dash || null, class: "sf-line" }, g);
      marks.push(p);
      s.values.forEach((v, i) => {
        if (v === null) return;
        const c = el("circle", { cx: x(i), cy: y(v), r: s.bold ? 3.4 : 2.4, fill: s.color, class: "sf-pt" }, g);
        interactive(c, `<b>${s.label}</b><br>${spec.xticks[i]}: ${fmt(v, 2)}${spec.unit || ""}`);
      });
      const last = s.values.length - 1;
      if (s.values[last] !== null) ends.push({ y: y(s.values[last]), s });
    });
    ends.sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 13) ends[i].y = ends[i - 1].y + 13;
    ends.forEach((e) => text(g, W - R + 8, e.y + 4, e.s.label, { fill: e.s.color, "font-size": ST.tick, "font-weight": e.s.bold ? 700 : 400 }));
    (spec.marks || []).forEach((mk) => pointer(g, x(mk.i), y(mk.value), mk.dx ?? 30, mk.dy ?? -28, mk.text));
    reveal(svg, marks);
    return svg;
  }

  // ---------------------------------------------------------------- ranges: comparator ranges as bars, named points
  function ranges(host, spec) {
    const L = spec.left || 110, R = 22, T = 40, rowH = spec.rowHeight || 38, B = 40;
    const W = spec.width || 520, H = T + rowH * spec.rows.length + B;
    const svg = frame(host, spec, W, H);
    const x = linear(0, spec.max || 100, L, W - R);
    const g = el("g", {}, svg);
    el("line", { x1: L, x2: W - R, y1: H - B + 6, y2: H - B + 6, stroke: ST.axis }, g);
    for (const v of ticksFor(x, 5)) {
      el("line", { x1: x(v), x2: x(v), y1: H - B + 6, y2: H - B + 10, stroke: ST.axis }, g);
      text(g, x(v), H - B + 23, tickLabel(v), { "text-anchor": "middle", fill: ST.axis });
    }
    text(g, (L + W - R) / 2, H - 2, spec.xlabel || "", { "text-anchor": "middle", "font-size": ST.label });
    const gc = Object.fromEntries(spec.groups.map((gr) => [gr.id, gr]));
    const marks = [];
    spec.rows.forEach((row, i) => {
      const cy = T + rowH * (i + 0.5);
      text(g, L - 12, cy + 4, row.label, { "text-anchor": "end", "font-size": ST.label, "font-style": row.italic === false ? "normal" : "italic" });
      el("line", { x1: L, x2: W - R, y1: cy, y2: cy, stroke: ST.hair, "stroke-width": 1 }, g);
      (row.ranges || []).forEach((r, k) => {
        const gr = gc[r.group];
        const yy = cy - 7 + k * 6;
        const b = el("rect", { x: x(r.lo), y: yy - 2.5, width: Math.max(2, x(r.hi) - x(r.lo)), height: 5, fill: gr.color, "fill-opacity": 0.32,
          stroke: gr.color, "stroke-width": 0.8 }, g);
        interactive(b, `<b>${gr.label}</b> range for ${row.label}: ${fmt(r.lo)} to ${fmt(r.hi)}${spec.unit || ""} (${r.n} samples)`);
      });
      // named points; labels that would collide merge into one ("RD05 · RD21")
      const shown = [];
      (row.points || []).forEach((p) => {
        const gr = gc[p.group];
        const c = el("circle", { cx: x(p.value), cy: cy + 6, r: ST.named, fill: gr.color, stroke: ST.paper, "stroke-width": 1, class: "sf-pt" }, g);
        interactive(c, `<b>${p.label}</b> · ${gr.label}: ${row.label} ${fmt(p.value)}${spec.unit || ""}`);
        marks.push(c);
        if (p.show) {
          const near = shown.find((q) => Math.abs(q.x - x(p.value)) < 34);
          if (near) { near.names.push(p.label); near.x = (near.x + x(p.value)) / 2; } else shown.push({ x: x(p.value), names: [p.label] });
        }
      });
      shown.forEach((q) => text(g, q.x, cy + 22, q.names.join(" · "), { "text-anchor": "middle", "font-size": ST.tick - 0.5, fill: ST.ink }));
    });
    reveal(svg, marks);
    return svg;
  }

  // ---------------------------------------------------------------- panels: several populations, one shared y axis
  // One picture per finding: each population is a panel of group columns (one dot per sample, a tick at the mean or
  // median), all on the same y scale so panels compare by eye. Panel titles sit above; groups are labelled once per
  // panel and carry a colour rule.
  function panels(host, spec) {
    const groups = spec.groups, P = spec.panels;
    const colW = spec.colWidth || 40, gap = 26, L = 54, R = 8, T = spec.title ? 62 : 40, B = 40;
    const pw = colW * groups.length;
    const W = L + R + P.length * pw + (P.length - 1) * gap, H = spec.height || 250;
    const svg = frame(host, spec, W, H);
    svg.style.maxWidth = Math.round(W * 1.15) + "px";   // a two-panel chart must not blow up to the card's width
    const g = el("g", {}, svg);
    const all = P.flatMap((pn) => pn.points.map((p) => p.value)).filter((v) => v !== null && !Number.isNaN(v));
    const y = linear(0, spec.max || niceMax(Math.max(...all) * 1.05), H - B, T);
    yAxis(g, y, L, T, H - B, spec.ylabel, 40);
    for (const v of ticksFor(y, 4)) if (v > 0) el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: ST.hair, "stroke-width": 1, "stroke-dasharray": "2 4" }, g);
    const marks = [];
    P.forEach((pn, k) => {
      const x0 = L + 8 + k * (pw + gap);
      text(g, x0 + pw / 2, T - 16, pn.title, { "text-anchor": "middle", "font-size": ST.label + 1, "font-weight": 600 });
      if (k) el("line", { x1: x0 - gap / 2, x2: x0 - gap / 2, y1: T - 4, y2: H - B + 30, stroke: ST.hair, "stroke-width": 1 }, g);
      groups.forEach((gr, i) => {
        const cx = x0 + colW * (i + 0.5);
        text(g, cx, H - B + 15, gr.short || gr.label, { "text-anchor": "middle", "font-size": ST.tick - 1, fill: ST.axis });
        el("line", { x1: cx - 9, x2: cx + 9, y1: H - B + 21, y2: H - B + 21, stroke: gr.color, "stroke-width": 2.4 }, g);
        const pts = pn.points.filter((p) => p.group === gr.id && p.value !== null && !Number.isNaN(p.value));
        const vals = pts.map((p) => p.value);
        const m = spec.summary === "median" ? median(vals) : vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
        if (m !== null && pts.length > 1) {
          const sm = el("line", { x1: cx - colW * 0.38, x2: cx + colW * 0.38, y1: y(m), y2: y(m), stroke: ST.ink, "stroke-width": 2.2, class: "sf-summary" }, g);
          interactive(sm, `<b>${pn.title} · ${gr.label}</b><br>${spec.summary === "median" ? "median" : "mean"} ${fmt(m)}${spec.unit || ""} · ${pts.length} samples`);
        }
        pts.forEach((p) => {
          const c = el("circle", { cx: cx + jitter(p.sample + pn.title, colW * 0.5), cy: y(p.value), r: ST.point + 0.4, fill: gr.color,
            "fill-opacity": 0.72, stroke: ST.paper, "stroke-width": 0.8, class: "sf-pt" }, g);
          interactive(c, `<b>${p.sample}</b> · ${gr.label}<br>${pn.title}: ${fmt(p.value)}${spec.unit || ""}`);
          marks.push(c);
        });
      });
    });
    reveal(svg, marks);
    return svg;
  }

  // ---------------------------------------------------------------- heatmap: signed scores, rows x columns
  // Diverging around zero: up colour for positive, down colour for negative, opacity by size; a blank cell is "not
  // significant / not tested" and shows a dash, never a zero.
  function heatmap(host, spec) {
    let cols = spec.cols, rows = spec.rows;
    if (spec.dropEmpty !== false) {  // a comparison or a row with nothing significant says nothing; drop it
      const keep = cols.map((_, j) => rows.some((r) => r.v[j] !== null));
      cols = cols.filter((_, j) => keep[j]);
      rows = rows.map((r) => ({ ...r, v: r.v.filter((_, j) => keep[j]) })).filter((r) => r.v.some((v) => v !== null));
    }
    if (spec.sort !== false) {
      const score = (r) => { const v = r.v.filter((x) => x !== null); return v.reduce((a, b) => a + b, 0) / (v.length || 1); };
      rows = [...rows].sort((a, b) => score(b) - score(a));
    }
    const L = spec.left || 70, T = spec.top || 58, cw = spec.cellW || 74, ch = spec.cellH || 26;
    const W = L + cw * cols.length + 12, H = T + ch * rows.length + 46;
    const svg = frame(host, spec, W, H);
    const g = el("g", {}, svg);
    const vmax = spec.max || Math.max(1e-9, ...rows.flatMap((r) => r.v.filter((x) => x !== null).map(Math.abs)));
    const up = spec.up || "#d6463f", down = spec.down || "#2a78d6";
    cols.forEach((c, j) => {
      const x = L + cw * (j + 0.5);
      const [a, bb] = String(c).split(/ vs /);   // "Sweet vs Healthy" -> two short lines
      text(g, x, T - 22, a, { "text-anchor": "middle", "font-size": ST.tick, "font-weight": 600 });
      if (bb) text(g, x, T - 8, "vs " + bb, { "text-anchor": "middle", "font-size": ST.tick - 1, fill: ST.muted });
    });
    // colour key
    const ky = T + ch * rows.length + 22;
    [[-1, `higher in the second group`], [1, `higher in the first group`]].forEach(([sgn, lab], k) => {
      const kx = L + k * 190;
      el("rect", { x: kx, y: ky - 9, width: 14, height: 11, rx: 2, fill: sgn > 0 ? (spec.up || "#d6463f") : (spec.down || "#2a78d6"), "fill-opacity": 0.8 }, g);
      text(g, kx + 20, ky, lab, { "font-size": ST.tick - 1, fill: ST.muted });
    });
    const marks = [];
    rows.forEach((r, i) => {
      const y = T + ch * i;
      text(g, L - 8, y + ch / 2 + 4, r.label, { "text-anchor": "end", "font-size": ST.tick });
      r.v.forEach((v, j) => {
        const x = L + cw * j;
        const cell = el("rect", { x: x + 1, y: y + 1, width: cw - 2, height: ch - 2, rx: 2,
          fill: v === null ? ST.hair : v > 0 ? up : down, "fill-opacity": v === null ? 0.35 : 0.15 + 0.75 * Math.min(1, Math.abs(v) / vmax) }, g);
        text(g, x + cw / 2, y + ch / 2 + 4, v === null ? "–" : (v > 0 ? "+" : "") + v.toFixed(1),
          { "text-anchor": "middle", "font-size": ST.tick - 1, fill: v !== null && Math.abs(v) / vmax > 0.6 ? "#ffffff" : ST.ink });
        interactive(cell, `<b>${r.label}</b> · ${cols[j]}<br>${v === null ? "not significant" : (spec.measure || "score") + " " + fmt(v, 2)}`);
        marks.push(cell);
      });
    });
    reveal(svg, marks);
    return svg;
  }

  root.SF = { strip, panels, scatter, lines, ranges, heatmap, pointer, style: ST };
})(window);
