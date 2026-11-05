/* mechanism.js: animated, step-through mechanism figures from a JSON spec (vanilla JS, SVG, no dependencies).
 *
 *   SFM.model(host, spec)  ->  { setStep(k), destroy() }
 *
 * The figure grammar follows anima: a framed card (Fig. n top-left, title top-right), the drawing, step buttons, the
 * step's sentence with a link to its evidence, a line legend bottom-left and a live readout bottom-right. Structures
 * are labelled with leader-line callouts. Motion explains the mechanism and nothing else: one requestAnimationFrame
 * loop, values eased toward targets, an idle tour that pauses on interaction, arrow keys to step, no work offscreen,
 * and a complete still frame under prefers-reduced-motion. Cells are NIH BioArt drawings passed in as data URIs.
 *
 * Line grammar (the evidence, not decoration): solid = shown in these data; dashed = proposed or inferred; a dotted
 * ring = a state whose role is open. Never draw a guess solid.
 *
 * spec = {
 *   fig: "Fig. 1", title: "...", note: "schematic, not to scale", width: 1000, height: 520,
 *   scene: "skin" | "blood" | null,  sceneOpts: { ulcer: true },
 *   icons: { neutrophil: "data:image/png;base64,...", ... },
 *   cast: [{ id, icon, x, y, size, hidden, callout: { text, dx, dy } }],       // cells that stay in place
 *   cumulative: true,             // step k shows the acts of steps 1..k (a sequence); false = one state at a time (a toggle)
 *   steps: [{ short, title, text, readout, href, hrefText, acts: [...] }],
 *   tour: 6.5,                    // seconds per step in the idle tour; 0 = no tour
 * }
 * acts (each fades in when its step is on):
 *   { do: "stream", id, icon, n, from: {x0, x1, y}, to: {x0, x1, y}, size, speed }   cells travelling (recruitment)
 *   { do: "gather", id, icon, n, homes: [[x, y]], start: {x0, x1, y}, size }         cells arriving and settling
 *   { do: "emit", id, from: [castId], color, n, reach, label }                       a secreted signal
 *   { do: "drift", id, icon, from: [castId], to: [x, y], n, size, speed }            products moving to a target
 *   { do: "show", ids: [castId] } / { do: "fade", ids: [castId], to: 0.15 }          cast appears / recedes
 *   { do: "halo", on: actId }                                                        dotted ring: open-role state
 *   { do: "arrow", d: "M..", kind: "shown"|"proposed", label: {text, x, y, anchor, italic} }
 *   { do: "callout", text, x, y, to: [x, y], anchor }                                leader-line label
 */
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const C = {
    ink: "var(--sf-ink, #1d1d1d)", muted: "var(--sf-muted, #6f6e68)", hair: "var(--sf-hair, #dcdad3)",
    paper: "var(--sf-paper, #fcfcfb)", tissue: "var(--sf-tissue, #fbf7f2)", collagen: "var(--sf-collagen, #efe4d8)",
    epi: "var(--sf-epi, #f1e3d6)", epiLine: "var(--sf-epi-line, #cfae92)", vessel: "var(--sf-vessel, #f7e3e1)",
    vesselLine: "var(--sf-vessel-line, #c46a6a)", halo: "var(--sf-halo, #fbf7f2)",
  };
  let uid = 0;

  function mk(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs || {}) {
      const v = attrs[k];
      if (v === undefined || v === null) continue;
      if ((k === "fill" || k === "stroke") && typeof v === "string" && v.startsWith("var(")) n.style[k] = v;
      else n.setAttribute(k, v);
    }
    if (parent) parent.appendChild(n);
    return n;
  }
  function txt(parent, x, y, s, a) {
    const t = mk("text", Object.assign({ x, y, "font-size": 15, fill: C.ink, "font-family": "inherit" }, a), parent);
    t.textContent = s;
    return t;
  }
  function h(tag, cls, html) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html !== undefined) n.innerHTML = html;
    return n;
  }
  const rand = (i, k) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };

  // ---------------------------------------------------------------- scenes
  function sceneSkin(svg, W, H, o, defs, id) {
    const pat = mk("pattern", { id: `coll${id}`, width: 46, height: 22, patternUnits: "userSpaceOnUse", patternTransform: "rotate(-8)" }, defs);
    mk("path", { d: "M0 11 C 11 4, 23 18, 46 11", fill: "none", stroke: C.collagen, "stroke-width": 1.2 }, pat);
    const top = 30, epiB = 70, vesY = H - 80;
    mk("rect", { x: 0, y: epiB, width: W, height: vesY - epiB + 10, fill: C.tissue }, svg);
    mk("rect", { x: 0, y: epiB, width: W, height: vesY - epiB + 10, fill: `url(#coll${id})` }, svg);
    const cx = W / 2;
    const d = o.ulcer
      ? `M0 ${top} H${cx - 150} C ${cx - 128} ${top}, ${cx - 116} ${top + 14}, ${cx - 128} ${top + 36} C ${cx - 138} ${top + 54}, ${cx - 170} ${top + 62}, ${cx - 182} ${top + 66} L ${cx - 182} ${top + 74} C ${cx - 140} ${top + 74}, ${cx - 108} ${top + 62}, ${cx - 88} ${top + 90} C ${cx - 60} ${top + 130}, ${cx + 60} ${top + 130}, ${cx + 88} ${top + 90} C ${cx + 108} ${top + 62}, ${cx + 140} ${top + 74}, ${cx + 182} ${top + 74} L ${cx + 182} ${top + 66} C ${cx + 170} ${top + 62}, ${cx + 138} ${top + 54}, ${cx + 128} ${top + 36} C ${cx + 116} ${top + 14}, ${cx + 128} ${top}, ${cx + 150} ${top} H${W} V${epiB} H0Z`
      : `M0 ${top} H${W} V${epiB} H0Z`;
    mk("path", { d, fill: C.epi, stroke: C.epiLine, "stroke-width": 1.4 }, svg);
    const gap = o.ulcer ? [cx - 150, cx + 150] : [W + 1, W + 1];
    for (let x = 12; x < W; x += 22) if (x < gap[0] || x > gap[1]) mk("ellipse", { cx: x, cy: top + 20, rx: 9, ry: 7, fill: "none", stroke: C.epiLine, "stroke-width": 0.8, opacity: 0.6 }, svg);
    if (o.ulcer) mk("path", { d: `M${cx - 88} ${top + 90} C ${cx - 60} ${top + 130}, ${cx + 60} ${top + 130}, ${cx + 88} ${top + 90}`, fill: "none", stroke: C.vesselLine, "stroke-width": 1.6, "stroke-dasharray": "2 4" }, svg);
    mk("rect", { x: 20, y: vesY, width: W - 40, height: 46, rx: 23, fill: C.vessel, stroke: C.vesselLine, "stroke-width": 1.4 }, svg);
    const labels = [
      { text: "epidermis", x: 70, y: 16, to: [110, top + 14] },
      { text: "dermis", x: 24, y: epiB + 44, to: [80, epiB + 60] },
      { text: "venule (blood)", x: 40, y: H - 10, to: [90, vesY + 40] },
    ];
    if (o.ulcer) labels.push({ text: "ulcer bed", x: cx + 210, y: 16, to: [cx + 40, top + 112], anchor: "start" });
    return { labels, vesselY: vesY + 23, bed: [cx, top + 104] };
  }

  // ---------------------------------------------------------------- the card
  function model(host, spec) {
    const id = ++uid;
    const W = spec.width || 1000, H = spec.height || 520;
    const still = root.matchMedia ? root.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
    const steps = spec.steps;
    const cumulative = spec.cumulative !== false;

    host.classList.add("sfm");
    const card = h("figure", "sfm-card");
    const top = h("figcaption", "sfm-top", `<b>${spec.fig || ""}</b><span>${spec.title || ""}${spec.note ? ` <i>· ${spec.note}</i>` : ""}</span>`);
    const stage = h("div", "sfm-stage");
    stage.tabIndex = 0;
    stage.setAttribute("role", "group");
    stage.setAttribute("aria-label", `${spec.title || "Mechanism"}. Use the step buttons, or the left and right arrow keys.`);
    const bar = h("div", "sfm-steps");
    bar.setAttribute("role", "toolbar");
    const say = h("div", "sfm-text");
    say.setAttribute("aria-live", "polite");
    const foot = h("div", "sfm-foot", `<div class="sfm-legend"><span><svg width="30" height="6" aria-hidden="true"><line x1="0" y1="3" x2="30" y2="3" stroke="currentColor" stroke-width="2"/></svg>shown in these data</span><span><svg width="30" height="6" aria-hidden="true"><line x1="0" y1="3" x2="30" y2="3" stroke="currentColor" stroke-width="2" stroke-dasharray="5 4"/></svg>proposed</span><span><svg width="16" height="16" aria-hidden="true"><circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-dasharray="2 2.5"/></svg>role open</span></div><div class="sfm-readout"><b>Readout</b><span></span></div>`);
    card.append(top, stage, bar, say, foot);
    host.appendChild(card);
    const readout = foot.querySelector(".sfm-readout span");

    const svg = mk("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": spec.aria || spec.title || "mechanism" });
    stage.appendChild(svg);
    const defs = mk("defs", {}, svg);
    const ah = mk("marker", { id: `sfm-ah${id}`, viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }, defs);
    mk("path", { d: "M0,0 L10,5 L0,10 Z", fill: C.ink }, ah);

    const scene = spec.scene === "skin" ? sceneSkin(svg, W, H, spec.sceneOpts || {}, defs, id) : { labels: [], vesselY: H - 40, bed: [W / 2, 120] };
    const G = { lines: mk("g", {}, svg), cast: mk("g", {}, svg), movers: mk("g", {}, svg), parts: mk("g", {}, svg), callouts: mk("g", {}, svg) };
    G.callouts.setAttribute("style", `paint-order: stroke; stroke: ${C.halo}; stroke-width: 5px; stroke-linejoin: round;`);

    const callout = (o, parent) => {
      const g = mk("g", { class: "sfm-callout" }, parent || G.callouts);
      if (o.to) {
        mk("line", { x1: o.x + (o.anchor === "end" ? 4 : -4), y1: o.y - 5, x2: o.to[0], y2: o.to[1], stroke: C.muted, "stroke-width": 1 }, g);
        mk("circle", { cx: o.to[0], cy: o.to[1], r: 2.6, fill: C.muted, stroke: "none" }, g);
      }
      txt(g, o.x, o.y, o.text, { "font-size": o.size || 14, fill: o.color || C.muted, "text-anchor": o.anchor || "start", "font-style": o.italic ? "italic" : null, "font-weight": o.bold ? 700 : null });
      return g;
    };
    scene.labels.forEach((l) => callout(l));

    const icon = (key, x, y, s, parent) => {
      const g = mk("g", { transform: `translate(${x},${y})` }, parent);
      if (spec.icons && spec.icons[key]) mk("image", { href: spec.icons[key], x: -s / 2, y: -s / 2, width: s, height: s }, g);
      else mk("circle", { r: s / 2.4, fill: C.hair }, g);
      return g;
    };
    const cast = {};
    (spec.cast || []).forEach((c) => {
      cast[c.id] = { ...c, g: icon(c.icon, c.x, c.y, c.size || 70, G.cast), op: c.hidden ? 0 : 1 };
      if (c.callout) cast[c.id].co = callout({ text: c.callout.text, x: c.x + (c.callout.dx || 0), y: c.y + (c.callout.dy || 0), to: [c.x, c.y], anchor: c.callout.anchor });
    });

    // ---- acts
    const acts = [];
    steps.forEach((s, k) => (s.acts || []).forEach((a) => acts.push({ ...a, step: k + 1, vis: 0 })));
    const byId = {};
    acts.forEach((a, ai) => {
      a.ai = ai;
      if (a.id) byId[a.id] = a;
      if (a.do === "stream") {
        a.items = Array.from({ length: a.n || 8 }, (_, i) => ({ i, t: i / (a.n || 8), g: icon(a.icon, 0, 0, a.size || 44, G.movers) }));
      } else if (a.do === "gather") {
        const st = a.start || { x0: 100, x1: W - 100, y: scene.vesselY };
        a.items = a.homes.map((hm, i) => {
          const sx = st.x0 + (st.x1 - st.x0) * (i + 0.5) / a.homes.length;
          return { i, home: hm, start: [sx, st.y], x: sx, y: st.y, g: icon(a.icon, sx, st.y, a.size || 46, G.movers) };
        });
      } else if (a.do === "emit") {
        a.items = Array.from({ length: a.n || 28 }, (_, i) => ({ i, t: i / (a.n || 28), src: cast[a.from[i % a.from.length]], c: mk("circle", { r: 3.2, fill: a.color || C.vesselLine, opacity: 0 }, G.parts) }));
        if (a.label) a.co = callout(a.label);
      } else if (a.do === "drift") {
        a.items = Array.from({ length: a.n || 10 }, (_, i) => ({ i, t: i / (a.n || 10), src: cast[a.from[i % a.from.length]], g: icon(a.icon, 0, 0, a.size || 22, G.parts) }));
      } else if (a.do === "arrow") {
        a.p = mk("path", { d: a.d, fill: "none", stroke: C.ink, "stroke-width": 2, "stroke-dasharray": a.kind === "proposed" ? "7 6" : null, "marker-end": `url(#sfm-ah${id})`, opacity: 0 }, G.lines);
        if (a.label) a.co = callout(Object.assign({ color: C.ink }, a.label));
      } else if (a.do === "callout") {
        a.co = callout(a);
      } else if (a.do === "halo") {
        a.rings = [];
      }
    });
    acts.filter((a) => a.do === "halo").forEach((a) => {
      const tgt = byId[a.on];
      if (tgt && tgt.items) a.rings = tgt.items.map(() => mk("circle", { r: (tgt.size || 44) * 0.58, fill: "none", stroke: C.ink, "stroke-width": 1.3, "stroke-dasharray": "2 3", opacity: 0 }, G.movers));
      a.tgt = tgt;
    });
    // cast that some act shows starts hidden
    acts.filter((a) => a.do === "show").forEach((a) => a.ids.forEach((cid) => { if (cast[cid]) cast[cid].hiddenUntil = true; }));

    // ---- state
    let step = 1, frame = 0, last = 0, visible = false, clock = 0, tourClock = 0, touring = !!(spec.tour ?? 6.5) && !still.matches, userTook = false, resumeTimer = 0;
    const isOn = (a) => (a.steps ? a.steps.includes(step) : cumulative ? a.step <= step : a.step === step);
    const ease = (v, t, dt, tau) => (still.matches ? t : v + (t - v) * (1 - Math.exp(-dt / tau)));

    const buttons = steps.map((s, k) => {
      const b = h("button", "", `<b>${k + 1}</b>${s.short || s.title}`);
      b.type = "button";
      b.addEventListener("click", () => { userTook = true; touring = false; setPlay(); setStep(k + 1); });
      bar.appendChild(b);
      return b;
    });
    const play = h("button", "sfm-play");
    play.type = "button";
    const tourLen = spec.tour ?? 6.5;
    if (tourLen) bar.appendChild(play);
    const setPlay = () => { play.textContent = touring ? "Pause tour" : "Play tour"; play.setAttribute("aria-pressed", String(touring)); };
    play.addEventListener("click", () => { touring = !touring; userTook = !touring; tourClock = (step - 1) * tourLen; setPlay(); run(); });

    function setStep(k) {
      step = k;
      buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(i + 1 === k)));
      const s = steps[k - 1];
      say.innerHTML = `<h4>${cumulative ? k + ". " : ""}${s.title}</h4><p>${s.text}${s.href ? ` <a href="${s.href}">${s.hrefText || "Evidence"} →</a>` : ""}</p>`;
      readout.textContent = s.readout || "";
      run();
    }
    stage.addEventListener("keydown", (e) => {
      const go = { ArrowRight: Math.min(steps.length, step + 1), ArrowLeft: Math.max(1, step - 1), Home: 1, End: steps.length }[e.key];
      if (go) { e.preventDefault(); userTook = true; touring = false; setPlay(); setStep(go); }
    });
    stage.addEventListener("pointerenter", () => { if (touring) { touring = false; setPlay(); } clearTimeout(resumeTimer); });
    stage.addEventListener("pointerleave", () => {
      clearTimeout(resumeTimer);
      if (!userTook && tourLen && !still.matches) resumeTimer = setTimeout(() => { touring = true; tourClock = (step - 1) * tourLen; setPlay(); run(); }, 3600);
    });

    function tick(now) {
      const dt = last ? Math.min((now - last) / 1000, 1 / 30) : 1 / 60;
      last = now; clock += dt;
      const calm = still.matches;
      if (touring) {
        tourClock += dt;
        const k = 1 + Math.floor(tourClock / tourLen) % steps.length;
        if (k !== step) setStep(k);
      }
      let moving = false;
      acts.forEach((a) => { const t = isOn(a) ? 1 : 0; a.vis = ease(a.vis, t, dt, 0.35); if (Math.abs(a.vis - t) > 0.002) moving = true; });
      // cast visibility
      Object.values(cast).forEach((c) => {
        let op = c.hiddenUntil ? 0 : 1;
        acts.forEach((a) => {
          if (!a.ids || !a.ids.includes(c.id)) return;
          if (a.do === "show") op = Math.max(op, a.vis);
          if (a.do === "fade") op = op * (1 - (1 - (a.to ?? 0.15)) * a.vis);
        });
        c.g.setAttribute("opacity", op.toFixed(3));
        if (c.co) c.co.setAttribute("opacity", op.toFixed(3));
      });
      acts.forEach((a) => {
        const v = a.vis;
        if (a.do === "stream") {
          const f = a.from, to = a.to;
          a.items.forEach((it) => {
            it.t = calm ? (it.i + 0.5) / a.items.length : (it.t + dt * (a.speed || 0.055)) % 1;
            const x0 = f.x0 + (f.x1 - f.x0) * rand(it.i, 1), x1 = to.x0 + (to.x1 - to.x0) * rand(it.i, 2);
            const e = 1 - Math.pow(1 - it.t, 1.6);
            const x = x0 + (x1 - x0) * e + Math.sin(it.t * 6 + it.i) * 9, y = f.y + (to.y - f.y) * it.t;
            it.x = x; it.y = y;
            it.g.setAttribute("transform", `translate(${x.toFixed(1)},${y.toFixed(1)})`);
            const fade = Math.min(1, it.t * 6, (1 - it.t) * 5);
            it.g.setAttribute("opacity", (v * fade).toFixed(3));
            it.fade = fade;
          });
        } else if (a.do === "gather") {
          a.items.forEach((it) => {
            const tgt = v > 0.02 ? it.home : it.start;
            it.x = ease(it.x, tgt[0], dt, 1.1); it.y = ease(it.y, tgt[1], dt, 1.1);
            if (Math.abs(it.x - tgt[0]) > 0.3 || Math.abs(it.y - tgt[1]) > 0.3) moving = true;
            it.g.setAttribute("transform", `translate(${(it.x + (calm ? 0 : Math.sin(clock * 1.3 + it.i) * 2)).toFixed(1)},${it.y.toFixed(1)})`);
            it.g.setAttribute("opacity", v.toFixed(3));
          });
        } else if (a.do === "emit") {
          a.items.forEach((it) => {
            it.t = calm ? (it.i + 0.5) / a.items.length : (it.t + dt * (a.speed || 0.22)) % 1;
            const ang = it.i * 2.39996, r = 18 + it.t * (a.reach || 70);
            it.c.setAttribute("cx", (it.src.x + Math.cos(ang) * r).toFixed(1));
            it.c.setAttribute("cy", (it.src.y + Math.sin(ang) * r * 0.7).toFixed(1));
            it.c.setAttribute("opacity", (v * (1 - it.t) * 0.85).toFixed(3));
          });
          if (a.co) a.co.setAttribute("opacity", v.toFixed(3));
        } else if (a.do === "drift") {
          a.items.forEach((it) => {
            it.t = calm ? (it.i + 0.5) / a.items.length : (it.t + dt * (a.speed || 0.09)) % 1;
            const x = it.src.x + (a.to[0] - it.src.x) * it.t + Math.sin(it.t * 9 + it.i) * 8;
            const y = it.src.y - 30 - (it.src.y - 30 - a.to[1]) * it.t;
            it.g.setAttribute("transform", `translate(${x.toFixed(1)},${y.toFixed(1)}) rotate(${(it.i * 47) % 360})`);
            it.g.setAttribute("opacity", (v * Math.min(1, it.t * 5, (1 - it.t) * 4)).toFixed(3));
          });
        } else if (a.do === "halo" && a.tgt) {
          a.rings.forEach((r, i) => {
            const it = a.tgt.items[i];
            r.setAttribute("cx", (it.x || 0).toFixed(1)); r.setAttribute("cy", (it.y || 0).toFixed(1));
            r.setAttribute("opacity", (v * (it.fade ?? 1) * a.tgt.vis * 0.9).toFixed(3));
          });
        } else if (a.do === "arrow") {
          a.p.setAttribute("opacity", (v * (a.step === step || !cumulative ? 1 : 0.4)).toFixed(3));
          if (a.co) a.co.setAttribute("opacity", (v * (a.step === step || !cumulative ? 1 : 0.55)).toFixed(3));
        } else if (a.do === "callout") {
          a.co.setAttribute("opacity", v.toFixed(3));
        }
      });
      const busy = touring || moving || !calm;
      frame = visible && busy ? requestAnimationFrame(tick) : 0;
    }
    function run() { if (!frame && visible) { last = 0; frame = requestAnimationFrame(tick); } }
    const io = new IntersectionObserver((ents) => { visible = ents[ents.length - 1].isIntersecting; if (visible) run(); }, { rootMargin: "120px 0px" });
    io.observe(stage);
    setPlay();
    setStep(still.matches && cumulative ? steps.length : 1);
    // one frame at load, even offscreen, so a capture or a print of the page is never empty
    requestAnimationFrame((t) => { const v = visible; visible = false; tick(t); visible = v; run(); });
    return { setStep, destroy() { io.disconnect(); cancelAnimationFrame(frame); host.innerHTML = ""; } };
  }

  // Styles live here so a page needs only the script; colours come from the page's --sf-* tokens.
  const css = `
.sfm-card{margin:0;border:1px solid var(--sf-border,#e3e1da);border-radius:8px;background:var(--sf-paper,#fcfcfb);overflow:hidden}
.sfm-top{display:flex;justify-content:space-between;gap:1rem;padding:.6rem .9rem;border-bottom:1px solid var(--sf-hair,#ecebe7);font-size:12.5px;color:var(--sf-muted,#6f6e68)}
.sfm-top b{color:var(--sf-ink,#1d1d1d)} .sfm-top i{font-style:normal}
.sfm-stage svg{display:block;width:100%;height:auto}
.sfm-stage:focus-visible{outline:2px solid var(--sf-ink,#1d1d1d);outline-offset:-2px}
.sfm-steps{display:flex;flex-wrap:wrap;gap:.4rem;padding:.6rem .9rem;border-top:1px solid var(--sf-hair,#ecebe7);align-items:center}
.sfm-steps button{font:inherit;font-size:13px;border:1px solid var(--sf-border,#e3e1da);background:var(--sf-paper,#fcfcfb);color:var(--sf-ink,#1d1d1d);padding:.4rem .7rem;border-radius:14px;cursor:pointer;display:inline-flex;gap:.4rem;align-items:center;min-height:2.1rem}
.sfm-steps button b{font-size:11.5px;width:1.2rem;height:1.2rem;border-radius:50%;border:1px solid currentColor;display:inline-grid;place-items:center}
.sfm-steps button:hover{border-color:var(--sf-ink,#1d1d1d)}
.sfm-steps button:active{transform:translateY(1px)}
.sfm-steps button[aria-pressed="true"]{background:var(--sf-accent,#3d4f1f);border-color:var(--sf-accent,#3d4f1f);color:var(--sf-on-accent,#fcfcfb)}
.sfm-steps .sfm-play{margin-left:auto;border-radius:6px}
.sfm-text{padding:.1rem .9rem .8rem;min-height:4.4rem;font-size:14px;line-height:1.5}
.sfm-text h4{margin:.35rem 0 .15rem;font-size:14px}
.sfm-text p{margin:0;color:var(--sf-ink-2,#52514e)}
.sfm-foot{display:flex;justify-content:space-between;gap:1rem;padding:.6rem .9rem;border-top:1px solid var(--sf-hair,#ecebe7);font-size:12px;color:var(--sf-muted,#6f6e68);align-items:flex-end;flex-wrap:wrap}
.sfm-legend{display:flex;gap:1rem;flex-wrap:wrap;align-items:center}
.sfm-legend svg{vertical-align:middle;margin-right:.3rem}
.sfm-readout{text-align:right;color:var(--sf-ink,#1d1d1d);font-variant-numeric:tabular-nums;max-width:60%}
.sfm-readout b{display:block;color:var(--sf-muted,#6f6e68);font-size:11.5px}
@media (max-width:640px){.sfm-stage{overflow-x:auto}.sfm-stage svg{min-width:720px}.sfm-readout{text-align:left;max-width:none}}
`;
  if (typeof document !== "undefined" && !document.getElementById("sfm-css")) {
    const st = document.createElement("style");
    st.id = "sfm-css";
    st.textContent = css;
    document.head.appendChild(st);
  }
  root.SFM = { model };
})(window);
