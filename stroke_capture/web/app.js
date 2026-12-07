/* re:VIVE stroke library — static site (GitHub Pages). Data comes from data/*.json built by site_build.py. */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const fmt = (v, d = 1) => (v == null || isNaN(v)) ? "–" : (+v).toFixed(d);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const median = a => { if (!a.length) return null; const b = [...a].sort((x, y) => x - y); return b[b.length >> 1]; };
const dark = () => matchMedia("(prefers-color-scheme: dark)").matches;
const strokeColor = k => `hsl(${(k * 47 + 200) % 360} 72% ${dark() ? 66 : 40}%)`;

let DB = null, TRAIN = null, current = null;            // current = active PenPlayer
const motionCache = {};
async function getMotion(sid) {
  if (!motionCache[sid]) motionCache[sid] = fetch(`data/motion/${sid}.json`).then(r => r.ok ? r.json() : null);
  return motionCache[sid];
}

/* ---------- canvas helpers ---------- */
function hidpi(cv) {
  const r = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  cv.width = Math.max(1, Math.round(w * r)); cv.height = Math.max(1, Math.round(h * r));
  const c = cv.getContext("2d"); c.setTransform(r, 0, 0, r, 0, 0); return [c, w, h];
}
function fitBox(W, H, x0, x1, y0, y1, pad) {
  const sc = Math.min((W - 2 * pad) / Math.max(x1 - x0, 1e-6), (H - 2 * pad) / Math.max(y1 - y0, 1e-6));
  const ox = (W - (x1 - x0) * sc) / 2, oy = (H - (y1 - y0) * sc) / 2;
  return { X: x => ox + (x - x0) * sc, Y: y => H - (oy + (y - y0) * sc), sc };   // board y points up
}
function boundsOf(points, extent) {
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  points.forEach(p => { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); });
  if (extent) { x0 = Math.min(x0, extent[0]); x1 = Math.max(x1, extent[1]); y0 = Math.min(y0, extent[2]); y1 = Math.max(y1, extent[3]); }
  if (!isFinite(x0)) { x0 = 0; x1 = 100; y0 = 0; y1 = 100; }
  return [x0, x1, y0, y1];
}
function paper(ctx, T, extent, W, H) {
  ctx.fillStyle = css("--paper"); ctx.fillRect(0, 0, W, H);
  if (!extent) return;
  const x = T.X(extent[0]), y = T.Y(extent[3]), w = (extent[1] - extent[0]) * T.sc, h = (extent[3] - extent[2]) * T.sc;
  ctx.fillStyle = css("--panel"); ctx.fillRect(x, y, w, h);
  ctx.strokeStyle = css("--line"); ctx.lineWidth = 1;
  for (let g = Math.ceil(extent[0] / 50) * 50; g <= extent[1]; g += 50) { ctx.beginPath(); ctx.moveTo(T.X(g), y); ctx.lineTo(T.X(g), y + h); ctx.stroke(); }
  for (let g = Math.ceil(extent[2] / 50) * 50; g <= extent[3]; g += 50) { ctx.beginPath(); ctx.moveTo(x, T.Y(g)); ctx.lineTo(x + w, T.Y(g)); ctx.stroke(); }
  ctx.strokeStyle = css("--paper-edge"); ctx.lineWidth = 1.2; ctx.strokeRect(x, y, w, h);
}
function polyline(ctx, pts, T, color, width) {
  if (!pts.length) return;
  ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineJoin = ctx.lineCap = "round";
  ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(T.X(p[0]), T.Y(p[1])) : ctx.moveTo(T.X(p[0]), T.Y(p[1]))); ctx.stroke();
}
function dot(ctx, x, y, r, c) { ctx.fillStyle = c; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); }

/* ---------- synthetic motion from stroke lists (for model reconstructions) ---------- */
function motionFromStrokes(strokes, opts = {}) {
  const lift = opts.lift_mm ?? 25, travel = opts.travel_mm_s ?? 250, draw = opts.draw_mm_s ?? 120;
  const m = { t: [], x: [], y: [], z: [], ax: [], ay: [], az: [], k: [], pen_length_mm: 150, d_on: 2 };
  const axis = [0.22, -0.32, 0.92], n = Math.hypot(...axis), A = axis.map(v => v / n);
  let t = 0, prev = null;
  const push = (x, y, z, k) => { m.t.push(+t.toFixed(3)); m.x.push(x); m.y.push(y); m.z.push(z); m.ax.push(A[0]); m.ay.push(A[1]); m.az.push(A[2]); m.k.push(k); };
  strokes.forEach((s, k) => {
    const P = s.points; if (!P || !P.length) return;
    const start = P[0];
    if (prev) {
      for (let i = 1; i <= 8; i++) { t += 0.03; push(prev[0], prev[1], lift * i / 8, -1); }
      const d = Math.hypot(start[0] - prev[0], start[1] - prev[1]), steps = Math.max(4, Math.round(d / travel * 60));
      for (let i = 1; i <= steps; i++) { t += d / travel / steps; push(prev[0] + (start[0] - prev[0]) * i / steps, prev[1] + (start[1] - prev[1]) * i / steps, lift, -1); }
    } else push(start[0], start[1], lift, -1);
    for (let i = 1; i <= 8; i++) { t += 0.03; push(start[0], start[1], lift * (1 - i / 8), -1); }
    const t0 = t;
    P.forEach((p, i) => {
      if (p.length > 3 && p[3] != null) t = t0 + p[3];
      else if (i) t += Math.hypot(p[0] - P[i - 1][0], p[1] - P[i - 1][1]) / draw;
      push(p[0], p[1], p[2] ?? -1, k);
    });
    prev = P[P.length - 1];
  });
  return m;
}

/* ---------- the pen / brush player ---------- */
class PenPlayer {
  /* opts: motion, extent, t0, t1, focus (stroke idx to highlight), ghosts ([pts] drawn faint), label */
  constructor(host, opts) {
    this.o = opts; this.m = opts.motion; this.speed = opts.speed || 1; this.fastAir = opts.fastAir ?? true;
    const M = this.m, t0 = opts.t0 ?? -Infinity, t1 = opts.t1 ?? Infinity;
    this.idx = []; for (let i = 0; i < M.t.length; i++) if (M.t[i] >= t0 && M.t[i] <= t1) this.idx.push(i);
    host.innerHTML = `<div class="player"><canvas style="aspect-ratio:${opts.aspect || 1.35}"></canvas>
      <div class="ctrl"><button class="primary" data-a="play">Play</button>
        <input type="range" min="0" max="1000" value="0" step="1">
        <span class="time">0.0 / 0.0 s</span>
        <select data-a="speed">${[0.25, 0.5, 1, 2, 4, 8].map(s => `<option value="${s}" ${s == this.speed ? "selected" : ""}>${s}×</option>`).join("")}</select>
        <label><input type="checkbox" data-a="air" ${this.fastAir ? "checked" : ""}> fast-forward air moves</label></div>
      <div class="readout"><div><div class="k">Pen</div><div class="v" data-r="state">–</div></div>
        <div><div class="k">Height above board</div><div class="v" data-r="h">–</div></div>
        <div><div class="k">Speed</div><div class="v" data-r="v">–</div></div>
        <div><div class="k">Tilt from vertical</div><div class="v" data-r="tilt">–</div></div></div></div>`;
    this.cv = $("canvas", host); this.range = $("input[type=range]", host); this.timeEl = $(".time", host);
    this.btn = $("[data-a=play]", host); this.r = k => $(`[data-r=${k}]`, host);
    this.btn.onclick = () => this.playing ? this.pause() : this.play();
    $("[data-a=speed]", host).onchange = e => { this.speed = +e.target.value; };
    $("[data-a=air]", host).onchange = e => { const p = this.progress(); this.fastAir = e.target.checked; this.buildClock(); this.seekPlay(p * this.T); };
    this.range.oninput = () => { this.pause(); this.seekPlay(this.range.value / 1000 * this.T); };
    this.ro = new ResizeObserver(() => this.layout()); this.ro.observe(this.cv);
    if (!window.Pen3D) { this.onPen3d = () => this.layout(); window.addEventListener("pen3d", this.onPen3d, { once: true }); }
    this.buildClock(); this.layout(); this.seekPlay(0);
    if (opts.autoplay) this.play();
  }
  buildClock() {            // playback clock: real time, air moves optionally 4x faster
    const M = this.m, I = this.idx; this.w = new Float64Array(I.length);
    for (let j = 1; j < I.length; j++) {
      const a = I[j - 1], b = I[j]; let dt = Math.min(M.t[b] - M.t[a], 0.5);
      if (this.fastAir && M.k[a] < 0 && M.k[b] < 0) dt /= 4;
      this.w[j] = this.w[j - 1] + dt;
    }
    this.T = I.length ? this.w[I.length - 1] : 0;
  }
  penLen() { return window.Pen3D ? window.Pen3D.length : Math.min(110, this.m.pen_length_mm || 110); }
  progress() { return this.T ? this.pt / this.T : 0; }
  layout() {
    const [ctx, W, H] = hidpi(this.cv); this.ctx = ctx; this.W = W; this.H = H;
    const M = this.m, pts = this.idx.filter(i => M.k[i] >= 0).map(i => [M.x[i], M.y[i]]);   // frame the drawing, not where the pen was parked
    (this.o.ghosts || []).forEach(g => g.forEach(p => pts.push(p)));
    const [x0, x1, y0, y1] = boundsOf(pts, this.o.extent);
    const pad = 0.06 * Math.max(x1 - x0, y1 - y0), head = 0.62 * (70 + this.penLen());   // room for the raised pen
    this.Tf = fitBox(W, H, x0 - pad, x1 + pad, y0 - pad, y1 + pad + head, 14);
    this.ink = document.createElement("canvas"); this.ink.width = this.cv.width; this.ink.height = this.cv.height;
    this.inkCtx = this.ink.getContext("2d"); this.inkCtx.setTransform(this.cv.width / W, 0, 0, this.cv.height / H, 0, 0);
    this.inkTo = 0; this.drawFrame();
  }
  hk() { return this.Tf.sc * 0.55; }                   // oblique lift of height on screen
  lift(z) { z = Math.max(0, z); return 70 * (1 - Math.exp(-z / 70)); }   // soft cap: big lifts compressed
  inkUpTo(j) {
    const M = this.m, I = this.idx, c = this.inkCtx, T = this.Tf, focus = this.o.focus;
    if (j < this.inkTo) { c.clearRect(0, 0, this.W, this.H); this.inkTo = 0; }
    c.lineCap = c.lineJoin = "round";
    for (let q = Math.max(1, this.inkTo); q <= j; q++) {
      const a = I[q - 1], b = I[q]; if (M.k[b] < 0 || M.k[a] !== M.k[b]) continue;
      const press = Math.max(0, Math.min(6, -M.z[b]));
      c.strokeStyle = focus == null ? strokeColor(M.k[b]) : (M.k[b] === focus ? css("--accent") : css("--muted"));
      c.globalAlpha = focus == null || M.k[b] === focus ? 1 : 0.35;
      c.lineWidth = Math.max(1.4, (0.9 + press * 0.35) * T.sc);
      c.beginPath(); c.moveTo(T.X(M.x[a]), T.Y(M.y[a])); c.lineTo(T.X(M.x[b]), T.Y(M.y[b])); c.stroke();
    }
    c.globalAlpha = 1; this.inkTo = Math.max(this.inkTo, j);
  }
  sampleAt(pt) {           // interpolated pen state at playback time pt
    const I = this.idx, w = this.w, M = this.m; if (!I.length) return null;
    let lo = 0, hi = I.length - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (w[mid] <= pt) lo = mid; else hi = mid - 1; }
    const j = lo, a = I[j], b = I[Math.min(j + 1, I.length - 1)];
    const f = b === a ? 0 : Math.max(0, Math.min(1, (pt - w[j]) / ((w[j + 1] - w[j]) || 1)));
    const L = (arr) => arr[a] + (arr[b] - arr[a]) * f;
    const dt = M.t[b] - M.t[a], v = dt > 0 ? Math.hypot(M.x[b] - M.x[a], M.y[b] - M.y[a]) / dt : 0;
    const r = M.rx ? [L(M.rx), L(M.ry), L(M.rz)] : null;
    return { j, x: L(M.x), y: L(M.y), z: L(M.z), ax: L(M.ax), ay: L(M.ay), az: L(M.az), r, k: M.k[a], v, t: L(M.t) };
  }
  drawFrame() {
    const ctx = this.ctx, T = this.Tf, W = this.W, H = this.H, M = this.m; if (!ctx) return;
    paper(ctx, T, this.o.extent, W, H);
    (this.o.ghosts || []).forEach(g => { ctx.globalAlpha = 0.5; polyline(ctx, g, T, css("--line"), 1.6); ctx.globalAlpha = 1; });
    const s = this.sampleAt(this.pt || 0); if (!s) return;
    this.inkUpTo(s.j); ctx.drawImage(this.ink, 0, 0, W, H);
    // recent air path (last ~1.2 s), fading
    const I = this.idx, hk = this.hk();
    ctx.lineWidth = 1.2; ctx.strokeStyle = css("--muted");
    const tNow = M.t[I[s.j]];
    for (let q = s.j, n = 0; q > 0 && n < 80; q--, n++) {
      const a = I[q - 1], b = I[q]; if (tNow - M.t[b] > 1.2) break;
      if (M.k[b] >= 0) continue;
      ctx.globalAlpha = 0.5 * (1 - n / 80);
      ctx.beginPath(); ctx.moveTo(T.X(M.x[a]), T.Y(M.y[a]) - this.lift(M.z[a]) * hk); ctx.lineTo(T.X(M.x[b]), T.Y(M.y[b]) - this.lift(M.z[b]) * hk); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    this.drawPen(s);
    // readout
    const contact = s.k >= 0;
    this.r("state").textContent = contact ? `drawing · stroke ${s.k}` : "in the air";
    this.r("h").textContent = contact ? (s.z < 0 ? `pressing ${fmt(-s.z, 1)} mm` : `${fmt(s.z, 1)} mm`)
      : (s.z < 2 ? "resting, off the board" : `${fmt(s.z, 0)} mm`);
    this.r("v").textContent = `${fmt(s.v, 0)} mm/s`;
    this.r("tilt").textContent = `${fmt(Math.acos(Math.max(-1, Math.min(1, s.az))) * 180 / Math.PI, 0)}°`;
    this.timeEl.textContent = `${fmt(this.pt, 1)} / ${fmt(this.T, 1)} s`;
    this.range.value = Math.round(this.progress() * 1000);
  }
  drawPen(s) {
    if (window.Pen3D) return this.drawPen3D(s);
    const ctx = this.ctx, T = this.Tf, hk = this.hk(), L = this.penLen();
    const z = this.lift(s.z), tx = T.X(s.x), ty = T.Y(s.y) - z * hk;
    const topX = s.x + s.ax * L, topY = s.y + s.ay * L, topZ = z + Math.max(0, s.az) * L;
    const px = T.X(topX), py = T.Y(topY) - topZ * hk;
    // shadow on the board
    ctx.strokeStyle = css("--shadow"); ctx.lineCap = "round"; ctx.lineWidth = Math.max(5, 9 * T.sc / 1.2);
    ctx.beginPath(); ctx.moveTo(T.X(s.x), T.Y(s.y)); ctx.lineTo(T.X(topX), T.Y(topY)); ctx.stroke();
    if (s.z > 1) { ctx.setLineDash([3, 4]); ctx.lineWidth = 1; ctx.strokeStyle = css("--muted");
      ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(T.X(s.x), T.Y(s.y)); ctx.stroke(); ctx.setLineDash([]);
      dot(ctx, T.X(s.x), T.Y(s.y), 2.2, css("--muted")); }
    // body
    const bw = Math.max(7, 10 * T.sc / 1.2);
    ctx.strokeStyle = css("--pen"); ctx.lineWidth = bw;
    ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(px, py); ctx.stroke();
    ctx.strokeStyle = dark() ? "rgba(0,0,0,.25)" : "rgba(255,255,255,.35)"; ctx.lineWidth = bw * 0.3;
    ctx.beginPath(); ctx.moveTo(tx + (px - tx) * 0.12 - bw * 0.2, ty + (py - ty) * 0.12); ctx.lineTo(px - bw * 0.2, py); ctx.stroke();
    // tracker puck at the top
    dot(ctx, px, py, bw * 0.9, css("--pen"));
    dot(ctx, px, py, bw * 0.35, css("--accent"));
    // nib
    const contact = s.k >= 0;
    dot(ctx, tx, ty, contact ? 4.5 : 3, contact ? (this.o.focus == null ? strokeColor(s.k) : css("--accent")) : css("--muted"));
    if (contact) { ctx.strokeStyle = this.o.focus == null ? strokeColor(s.k) : css("--accent"); ctx.lineWidth = 1.5; ctx.globalAlpha = 0.5;
      ctx.beginPath(); ctx.arc(tx, ty, 9, 0, 7); ctx.stroke(); ctx.globalAlpha = 1; }
  }
  drawPen3D(s) {             // the Rhino pen model, technical display style (pen3d.js)
    const ctx = this.ctx, T = this.Tf, hk = this.hk(), L = this.penLen(), contact = s.k >= 0;
    const an = Math.hypot(s.ax, s.ay, s.az) || 1, a = [s.ax / an, s.ay / an, s.az / an];
    const z = this.lift(s.z), tx = T.X(s.x), ty = T.Y(s.y) - z * hk;
    ctx.strokeStyle = css("--shadow"); ctx.lineCap = "round"; ctx.lineWidth = Math.max(6, 22 * T.sc);
    ctx.beginPath(); ctx.moveTo(T.X(s.x), T.Y(s.y)); ctx.lineTo(T.X(s.x + a[0] * L), T.Y(s.y + a[1] * L)); ctx.stroke();
    if (s.z > 1) { ctx.setLineDash([3, 4]); ctx.lineWidth = 1; ctx.strokeStyle = css("--muted");
      ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(T.X(s.x), T.Y(s.y)); ctx.stroke(); ctx.setLineDash([]);
      dot(ctx, T.X(s.x), T.Y(s.y), 2.2, css("--muted")); }
    if (contact) { ctx.strokeStyle = this.o.focus == null ? strokeColor(s.k) : css("--accent"); ctx.lineWidth = 1.5; ctx.globalAlpha = 0.6;
      ctx.beginPath(); ctx.arc(tx, ty, 10, 0, 7); ctx.stroke(); ctx.globalAlpha = 1; }
    window.Pen3D.draw(ctx, this.W, this.H, T, hk, { x: s.x, y: s.y, z, a, r: s.r });
  }
  seekPlay(pt) { this.pt = Math.max(0, Math.min(this.T, pt)); this.drawFrame(); }
  play() {
    if (this.pt >= this.T) this.seekPlay(0);
    this.playing = true; this.btn.textContent = "Pause"; let last = performance.now();
    const tick = now => {
      if (!this.playing) return;
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      this.seekPlay(this.pt + dt * this.speed);
      if (this.pt >= this.T) { if (this.o.loop) { this.seekPlay(0); } else { this.pause(); return; } }
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }
  pause() { this.playing = false; this.btn.textContent = "Play"; cancelAnimationFrame(this.raf); }
  jumpToTime(realT) { const I = this.idx; let j = 0; while (j < I.length - 1 && this.m.t[I[j]] < realT) j++; this.seekPlay(this.w[j]); }
  destroy() { this.pause(); this.ro.disconnect(); if (this.onPen3d) window.removeEventListener("pen3d", this.onPen3d); }
}

/* ---------- training results: score by run + skill per target (diverging from 0) ---------- */
function resultCharts(host, runs, HEAD, LBL) {
  if (!runs.length) return;
  runs = [...runs].sort((a, b) => (a.id < b.id ? -1 : 1));          // in the order they were tried
  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, at, txt) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); if (txt != null) e.textContent = txt; return e; };
  const short = r => (r.name || r.id).replace(/^lstm_/, "").replace(/_/g, " ");
  const limOf = vals => { const m = Math.max(...vals.map(Math.abs)) * 1.3, st = m > 0.3 ? 0.1 : 0.05; return Math.max(0.1, Math.ceil(m / st) * st); };
  const pct = v => `${v > 0 ? "+" : v < 0 ? "\u2212" : ""}${Math.abs(100 * v).toFixed(0)}%`;
  function chart(title, sub, rows, W, labelW, lim) {             // rows: [{label, v, dots, tip}]
    const rowH = 30, top = 34, H = top + rows.length * rowH + 22, x0 = labelW, x1 = W - 46;
    const X = v => x0 + (v + lim) / (2 * lim) * (x1 - x0), svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": title });
    svg.appendChild(el("text", { x: 0, y: 13, class: "h" }, title));
    if (sub) svg.appendChild(el("text", { x: 0, y: 27 }, sub));
    for (const g of [-lim, -lim / 2, lim / 2, lim]) svg.appendChild(el("line", { x1: X(g), x2: X(g), y1: top - 4, y2: H - 20, stroke: "var(--line)", "stroke-width": 1 }));
    [-lim, 0, lim].forEach(g => svg.appendChild(el("text", { x: X(g), y: H - 6, "text-anchor": "middle" }, pct(g))));
    rows.forEach((r, i) => {
      const y = top + i * rowH, g = el("g", {}), v = r.v, bh = 14, yb = y + (rowH - bh) / 2;
      g.appendChild(el("title", {}, r.tip));
      g.appendChild(el("rect", { x: 0, y, width: W, height: rowH, fill: "transparent" }));          // hit target
      g.appendChild(el("text", { x: labelW - 8, y: y + rowH / 2 + 4, "text-anchor": "end" }, r.label));
      const xa = Math.min(X(0), X(v)), w = Math.max(1, Math.abs(X(v) - X(0)));
      g.appendChild(el("rect", { class: "bar", x: xa, y: yb, width: w, height: bh, rx: 3, fill: v >= 0 ? "var(--better)" : "var(--worse)" }));
      (r.dots || []).forEach(d => g.appendChild(el("circle", { cx: X(d), cy: y + rowH / 2, r: 3.2, fill: "var(--ink)", "fill-opacity": .55, stroke: "var(--panel)", "stroke-width": 1.5 })));
      const inCol = r.dots && r.dots.length;            // with fold dots: value in a column on the right
      g.appendChild(el("text", { class: "v", x: inCol ? x1 + 8 : v >= 0 ? X(v) + 6 : X(v) - 6, y: y + rowH / 2 + 4,
        "text-anchor": inCol || v >= 0 ? "start" : "end" }, pct(v)));
      svg.appendChild(g);
    });
    svg.appendChild(el("line", { x1: X(0), x2: X(0), y1: top - 6, y2: H - 18, stroke: "var(--muted)", "stroke-width": 1.5 }));
    return svg;
  }
  const box = document.createElement("div"); box.className = "panel rchart"; box.style.marginBottom = "12px";
  box.innerHTML = `<p class="lede" style="margin:0 0 10px">Bars right of the line (blue) beat the “average stroke” baseline on sessions the model never saw;
    left (red) is worse. Dots are the 5 cross-validation folds: tight dots = a result you can trust, spread dots = it depends on which sessions were held out.</p>`;
  box.appendChild(chart("Score by run", "mean skill on depth, speed and tilt, in the order the runs were tried",
    runs.map(r => ({ label: short(r), v: r.score, tip: `${r.name}: score ${pct(r.score)}\n${r.notes || ""}` })), 760, 150,
    limOf(runs.map(r => r.score))));
  const tlim = limOf(runs.flatMap(r => HEAD.flatMap(k => [r.metrics.skill[k], ...(r.metrics.folds || []).map(f => f.skill[k])])));
  const mult = document.createElement("div"); mult.className = "rmult"; mult.style.marginTop = "14px";
  HEAD.forEach(k => {
    const d = document.createElement("div");
    d.appendChild(chart(`Skill on ${LBL[k]}`, k === "depth_mm" && runs.some(r => (r.config || {}).depth === "session") ? "v3 measures depth relative to each session" : "", runs.map(r => ({
      label: short(r), v: r.metrics.skill[k], dots: (r.metrics.folds || []).map(f => f.skill[k]),
      tip: `${r.name} · ${LBL[k]}: ${pct(r.metrics.skill[k])}\nfolds: ${(r.metrics.folds || []).map(f => pct(f.skill[k])).join(", ")}` })), 760, 150, tlim));
    mult.appendChild(d);
  });
  box.appendChild(mult);
  const tbl = document.createElement("details");
  tbl.innerHTML = `<summary style="cursor:pointer;color:var(--muted);margin-top:10px">Show as table</summary><table class="kv"><tr><td><b>run</b></td><td><b>score</b></td>${HEAD.map(k => `<td><b>${LBL[k]}</b></td>`).join("")}</tr>` +
    runs.map(r => `<tr><td>${esc(r.name)}</td><td>${pct(r.score)}</td>${HEAD.map(k => `<td>${pct(r.metrics.skill[k])}</td>`).join("")}</tr>`).join("") + "</table>";
  box.appendChild(tbl);
  host.appendChild(box);
}

/* ---------- small charts ---------- */
function hist(host, title, vals, bins, unit) {
  const d = document.createElement("div"); d.className = "panel chart";
  d.innerHTML = `<h3>${esc(title)}</h3><canvas></canvas>`; host.appendChild(d);
  const [ctx, W, H] = hidpi($("canvas", d)); if (!vals.length) return;
  const lo = Math.min(...vals), hi = Math.max(...vals), w = (hi - lo) / bins || 1, c = new Array(bins).fill(0);
  vals.forEach(v => c[Math.min(bins - 1, Math.floor((v - lo) / w))]++);
  const m = Math.max(...c), pad = 22, bw = (W - 2 * pad) / bins;
  ctx.fillStyle = css("--accent");
  c.forEach((n, i) => { const h = n / m * (H - 2 * pad); ctx.fillRect(pad + i * bw + 1, H - pad - h, Math.max(1, bw - 2), h); });
  ctx.fillStyle = css("--muted"); ctx.font = "11px system-ui";
  ctx.textAlign = "left"; ctx.fillText(`${fmt(lo, 1)} ${unit}`, pad, H - 6);
  ctx.textAlign = "right"; ctx.fillText(`${fmt(hi, 1)} ${unit}`, W - pad, H - 6); ctx.fillText(`max ${m}`, W - pad, 12);
}
function lineChart(cv, series, xs, o = {}) {
  const [ctx, W, H] = hidpi(cv), pad = 30, top = o.xlabel === "" ? 3 : 8, bot = o.xlabel === "" ? 3 : pad;
  const all = series.flatMap(s => s.y).filter(v => v != null);
  if (!all.length) return;
  const lo = Math.min(...all), hi = Math.max(...all), x0 = xs[0], x1 = xs[xs.length - 1] || 1, ph = H - top - bot;
  ctx.strokeStyle = css("--line"); ctx.strokeRect(pad, top, W - pad - 8, ph);
  series.forEach(s => {
    ctx.strokeStyle = s.color; ctx.lineWidth = s.width || 2; ctx.setLineDash(s.dash || []); ctx.beginPath();
    s.y.forEach((v, i) => { const x = pad + (xs[i] - x0) / ((x1 - x0) || 1) * (W - pad - 8), y = top + (1 - (v - lo) / ((hi - lo) || 1)) * ph; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
    ctx.stroke(); ctx.setLineDash([]);
  });
  const dg = o.digits ?? 3;
  ctx.fillStyle = css("--muted"); ctx.font = "10.5px system-ui"; ctx.textAlign = "left"; ctx.textBaseline = "top";
  ctx.fillText(fmt(hi, dg), 2, top); ctx.textBaseline = "bottom"; ctx.fillText(fmt(lo, dg), 2, top + ph); ctx.textBaseline = "alphabetic";
  if (o.xlabel !== "") { ctx.textAlign = "center"; ctx.fillText(o.xlabel ?? "epoch", W / 2, H - 8); }
}

/* ---------- views ---------- */
const view = {};
const sessById = () => Object.fromEntries(DB.sessions.map(s => [s.id, s]));
const okStrokes = () => DB.strokes.filter(s => s.q === "ok");

view.overview = async app => {
  const ok = okStrokes(), L = ok.reduce((a, s) => a + s.len, 0), T = ok.reduce((a, s) => a + s.dur, 0);
  const okSess = DB.sessions.filter(s => s.status === "ok"), pct = Math.min(100, ok.length / 10);
  app.innerHTML = `<h2>Teaching a model to draw like a restorer</h2>
    <p class="lede">Every stroke here was drawn with a pen carrying an HTC Vive tracker on a calibrated board. We record where the
    tip enters and leaves the surface, its depth, speed and tilt, so a model can learn how façade details are drawn and later
    re-draw missing geometry from a photograph, stroke by stroke.</p>
    <section class="cards">
      <div class="card"><div class="k">Usable strokes</div><div class="v">${ok.length}</div><div class="bar"><i style="width:${pct}%"></i></div><div class="k">${fmt(pct, 1)}% of the 1000-stroke goal</div></div>
      <div class="card"><div class="k">Recording sessions</div><div class="v">${okSess.length}</div><div class="k">${DB.sessions.length - okSess.length} excluded</div></div>
      <div class="card"><div class="k">Drawn length</div><div class="v">${fmt(L / 1000, 2)} m</div></div>
      <div class="card"><div class="k">Time on the board</div><div class="v">${fmt(T / 60, 1)} min</div></div>
      <div class="card"><div class="k">Median stroke</div><div class="v">${fmt(median(ok.map(s => s.len)), 0)} mm</div></div>
    </section>
    <div class="two"><div id="feature"></div>
      <div class="panel"><h3>How a stroke is captured</h3>
        <table class="kv">
          <tr><td>Tracking</td><td>HTC Vive tracker + 2 base stations, ~90 samples/s</td></tr>
          <tr><td>Pen tip</td><td>pivot-calibrated offset from the tracker</td></tr>
          <tr><td>Board</td><td>plane fitted through touched corners (&lt;1 mm)</td></tr>
          <tr><td>Stroke starts</td><td>tip closer than 2 mm to the board</td></tr>
          <tr><td>Stroke ends</td><td>tip lifted more than 5 mm</td></tr>
          <tr><td>Per sample</td><td>time, position, depth (pressure), pen orientation</td></tr>
        </table>
        <p class="lede" style="margin:12px 0 0">Open <a href="#/drawings">Drawings</a> to replay whole sessions with the pen moving through the air,
        or <a href="#/strokes">Strokes</a> to browse every stroke.</p></div></div>`;
  const latest = okSess[okSess.length - 1];
  if (latest) {
    const m = await getMotion(latest.id);
    if (m && current === null) {
      const host = $("#feature"); if (!host) return;
      current = new PenPlayer(host, { motion: m, extent: latest.extent, speed: 2, autoplay: true, loop: true });
    }
  }
};

view.strokes = app => {
  const S = sessById();
  app.innerHTML = `<h2>Strokes</h2><p class="lede">Every recorded stroke. Click one to replay how the pen moved.</p>
    <div class="filters">
      <label>Session <select id="fS"><option value="">all</option>${DB.sessions.map(s => `<option value="${esc(s.id)}">${esc(s.label || s.id)} · ${esc(s.id)}</option>`).join("")}</select></label>
      <label><input type="checkbox" class="fq" value="ok" checked><span class="dot" style="background:var(--ok)"></span>ok</label>
      <label><input type="checkbox" class="fq" value="short"><span class="dot" style="background:var(--short)"></span>short</label>
      <label><input type="checkbox" class="fq" value="excluded"><span class="dot" style="background:var(--excluded)"></span>excluded</label>
      <label>Sort <select id="fO"><option value="order">recording order</option><option value="len">length</option><option value="dur">duration</option>
        <option value="spd">speed</option><option value="str">straightness</option><option value="dmin">pressure</option></select></label>
      <input type="search" id="fT" placeholder="search label or session"><span id="cnt"></span></div>
    <div class="grid" id="grid"></div>`;
  const io = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return; io.unobserve(e.target);
    const s = e.target._s, [ctx, W, H] = hidpi(e.target), b = boundsOf(s.pts);
    const T = fitBox(W, H, b[0], b[1], b[2], b[3], 12);
    ctx.fillStyle = css("--paper"); ctx.fillRect(0, 0, W, H);
    polyline(ctx, s.pts, T, css("--ink"), 1.8);
    dot(ctx, T.X(s.entry[0]), T.Y(s.entry[1]), 3.4, css("--entry")); dot(ctx, T.X(s.exit[0]), T.Y(s.exit[1]), 3.4, css("--exit"));
  }), { rootMargin: "400px" });
  const render = () => {
    const sid = $("#fS").value, qs = [...document.querySelectorAll(".fq:checked")].map(c => c.value), t = $("#fT").value.toLowerCase().trim(), key = $("#fO").value;
    let list = DB.strokes.filter(s => (!sid || s.s === sid) && qs.includes(s.q) && (!t || `${s.label} ${s.s}`.toLowerCase().includes(t)));
    if (key !== "order") list = [...list].sort((a, b) => key === "dmin" ? a.dmin - b.dmin : b[key] - a[key]);
    $("#cnt").textContent = `${list.length} strokes`;
    const g = $("#grid"); g.innerHTML = list.length ? "" : '<div class="empty">No strokes match the filters.</div>';
    const frag = document.createDocumentFragment();
    list.forEach(s => {
      const a = document.createElement("a"); a.className = "tile"; a.href = `#/stroke/${s.id}`; a.style.color = "inherit"; a.style.textDecoration = "none";
      a.innerHTML = `<canvas></canvas><div class="cap"><span><span class="dot" style="background:var(--${s.q})"></span> ${esc((S[s.s] || {}).label || s.s)} #${s.i}</span><span>${fmt(s.len, 0)} mm</span></div>`;
      const cv = $("canvas", a); cv._s = s; io.observe(cv); frag.appendChild(a);
    });
    g.appendChild(frag);
  };
  ["#fS", "#fO", "#fT"].forEach(s => $(s).addEventListener("input", render));
  document.querySelectorAll(".fq").forEach(c => c.addEventListener("change", render));
  render();
};

view.stroke = async (app, id) => {
  const s = DB.strokes.find(x => x.id === id); if (!s) { app.innerHTML = `<div class="empty">Stroke ${esc(id)} not found.</div>`; return; }
  const sess = sessById()[s.s] || {};
  app.innerHTML = `<a class="back" href="#/strokes">← all strokes</a><h2>${esc(sess.label || s.s)} · stroke ${s.i}</h2>
    <p class="lede">${esc(s.id)} · <span class="badge">${esc(s.q)}</span></p>
    <div class="two"><div id="pl"></div><div class="panel"><table class="kv">
      <tr><td>Length</td><td>${fmt(s.len)} mm</td></tr><tr><td>Duration</td><td>${fmt(s.dur, 2)} s</td></tr>
      <tr><td>Mean speed</td><td>${fmt(s.spd)} mm/s</td></tr><tr><td>Deepest press</td><td>${fmt(-s.dmin, 2)} mm into the board</td></tr>
      <tr><td>Straightness (chord ÷ length)</td><td>${fmt(s.str, 2)}</td></tr><tr><td>Direction entry → exit</td><td>${fmt(s.dir, 0)}°</td></tr>
      <tr><td>Entry point</td><td>${fmt(s.entry[0])}, ${fmt(s.entry[1])} mm</td></tr><tr><td>Exit point</td><td>${fmt(s.exit[0])}, ${fmt(s.exit[1])} mm</td></tr>
      <tr><td>Session</td><td><a href="#/drawing/${esc(s.s)}">${esc(s.s)}</a></td></tr></table>
      <canvas class="profile" id="prof"></canvas></div></div>`;
  profile($("#prof"), s);
  const m = sess.motion ? await getMotion(s.s) : null;
  if (!$("#pl")) return;
  const ghosts = DB.strokes.filter(o => o.s === s.s && o.id !== s.id && o.q !== "excluded").map(o => o.pts);
  if (m) current = new PenPlayer($("#pl"), { motion: m, extent: sess.extent, t0: s.t0 - 0.8, t1: s.t1 + 0.8, focus: s.i, ghosts: [], speed: 1, autoplay: true, aspect: 1.2 });
  else $("#pl").innerHTML = '<div class="empty">No motion data for this session.</div>';
};
function profile(cv, s) {
  const [ctx, W, H] = hidpi(cv), n = s.depth.length; if (!n) return;
  const pad = 24, plot = (arr, color, lo, hi, label, side) => {
    ctx.strokeStyle = color; ctx.lineWidth = 1.8; ctx.beginPath();
    arr.forEach((v, i) => { const x = pad + i * (W - 2 * pad) / (n - 1), y = H - pad - (v - lo) / ((hi - lo) || 1) * (H - 2 * pad); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke();
    ctx.fillStyle = color; ctx.font = "11px system-ui"; ctx.textAlign = side; ctx.fillText(label, side === "left" ? pad : W - pad, 12);
  };
  ctx.strokeStyle = css("--line"); ctx.strokeRect(pad, pad, W - 2 * pad, H - 2 * pad);
  plot(s.depth, css("--exit"), Math.min(...s.depth), Math.max(...s.depth), "depth along stroke", "left");
  plot(s.speed, css("--accent"), 0, Math.max(...s.speed), "speed", "right");
  ctx.fillStyle = css("--muted"); ctx.textAlign = "center"; ctx.fillText("entry → exit", W / 2, H - 6);
}

view.drawings = app => {
  app.innerHTML = `<h2>Drawings</h2><p class="lede">Each recording session as a drawing. Open one to replay the whole process, including
    how the pen travels through the air between strokes.</p>
    <div class="filters"><label><input type="checkbox" id="fx"> show excluded sessions</label></div><div class="sessions" id="sg"></div>`;
  const render = () => {
    const showX = $("#fx").checked, g = $("#sg"); g.innerHTML = "";
    DB.sessions.filter(s => showX || s.status === "ok").forEach(sess => {
      const ss = DB.strokes.filter(s => s.s === sess.id && (showX || s.q !== "excluded"));
      const a = document.createElement("a"); a.className = "scard"; a.href = `#/drawing/${sess.id}`; a.style.color = "inherit"; a.style.textDecoration = "none";
      a.innerHTML = `<canvas></canvas><div class="meta"><strong style="color:var(--ink)">${esc(sess.label || sess.id)}</strong><span>${ss.length} strokes${sess.status !== "ok" ? ' · <span class="badge">excluded</span>' : ""}</span></div>`;
      g.appendChild(a);
      const [ctx, W, H] = hidpi($("canvas", a)), b = boundsOf(ss.flatMap(s => s.pts), sess.extent), T = fitBox(W, H, b[0], b[1], b[2], b[3], 10);
      paper(ctx, T, sess.extent, W, H); ss.forEach(s => polyline(ctx, s.pts, T, strokeColor(s.i), 1.8));
    });
  };
  $("#fx").onchange = render; render();
};

view.drawing = async (app, sid) => {
  const sess = sessById()[sid]; if (!sess) { app.innerHTML = `<div class="empty">Session ${esc(sid)} not found.</div>`; return; }
  const ss = DB.strokes.filter(s => s.s === sid);
  app.innerHTML = `<a class="back" href="#/drawings">← all drawings</a><h2>${esc(sess.label || sid)}</h2>
    <p class="lede">${esc(sid)} · ${ss.length} strokes · ${fmt(sess.dur, 0)} s recorded${sess.note ? " · " + esc(sess.note) : ""}</p>
    <div class="two"><div id="pl"></div><div class="panel"><h3>Strokes in order</h3><p class="lede" style="margin:0 0 8px">Click to jump there.</p>
      <table class="kv" id="list">${ss.map(s => `<tr data-t="${s.t0}" style="cursor:pointer"><td><span class="dot" style="background:${strokeColor(s.i)}"></span> stroke ${s.i} <span class="badge">${esc(s.q)}</span></td>
      <td>${fmt(s.len, 0)} mm · ${fmt(s.dur, 1)} s · <a href="#/stroke/${esc(s.id)}">open</a></td></tr>`).join("")}</table></div></div>`;
  const m = sess.motion ? await getMotion(sid) : null;
  if (!$("#pl")) return;
  if (!m) { $("#pl").innerHTML = '<div class="empty">No motion data for this session.</div>'; return; }
  current = new PenPlayer($("#pl"), { motion: m, extent: sess.extent, speed: 1, autoplay: true });
  document.querySelectorAll("#list tr").forEach(tr => tr.onclick = e => { if (e.target.tagName === "A") return; current.jumpToTime(+tr.dataset.t - 0.6); current.play(); });
};

view.training = app => {
  const ok = okStrokes(), ds = TRAIN && TRAIN.dataset, runs = (TRAIN && TRAIN.runs) || [];
  app.innerHTML = `<h2>Training</h2><p class="lede">From recorded strokes to a model that re-draws façade details from a photograph, then the robot paints it.</p>
    <div class="stack">
      <section class="panel"><h3>1 · Dataset</h3>${ds ? `<p class="lede" style="margin:0 0 10px">Current export <code>${esc(ds.name)}</code>: ${ds.shape[0]} strokes × ${ds.shape[1]} points × ${ds.shape[2]} values
        (${ds.columns.map(esc).join(", ")}) from ${ds.sessions} sessions.</p>` : '<p class="lede">No dataset exported yet.</p>'}<div class="charts" id="charts"></div></section>
      <section class="panel"><h3>2 · Training runs</h3><div id="runs"></div></section>
      <section class="panel"><h3>3 · Reconstructions: image → strokes → robot</h3><div id="recons"></div></section>
    </div>`;
  const ch = $("#charts");
  hist(ch, "Stroke length", ok.map(s => s.len), 18, "mm"); hist(ch, "Duration", ok.map(s => s.dur), 18, "s");
  hist(ch, "Mean speed", ok.map(s => s.spd), 18, "mm/s"); hist(ch, "Deepest press", ok.map(s => -s.dmin), 18, "mm");
  const R = $("#runs");
  if (!runs.length) R.innerHTML = `<div class="empty">No training runs yet. Each run is a folder <code>stroke_capture/data/training/runs/&lt;run_id&gt;/run.json</code>:
    <pre>{"name": "baseline-v1", "date": "2026-12-05", "model": "stroke VAE", "dataset": "strokes_64",
 "notes": "first try",
 "metrics": {"epoch": [1, 2, 3], "train_loss": [0.9, 0.6, 0.5], "val_loss": [1.0, 0.7, 0.6]}}</pre></div>`;
  const HEAD = ["depth_mm", "speed_mm_s", "tilt_deg"], LBL = { depth_mm: "depth (pressure)", speed_mm_s: "speed", tilt_deg: "pen tilt" };
  const pct = v => v == null ? "–" : `${v > 0 ? "+" : ""}${(100 * v).toFixed(0)}%`;
  const col = v => v == null ? "var(--muted)" : v > 0 ? "var(--ok)" : "var(--exit)";
  const skillOf = r => { const m = r.metrics || {}; if (m.skill) return m.skill;
    if (m.test_mae_model && m.test_mae_baseline) return Object.fromEntries(Object.keys(m.test_mae_model).map(k => [k, 1 - m.test_mae_model[k] / m.test_mae_baseline[k]]));
    return null; };
  const scoreOf = r => r.score ?? (skillOf(r) ? HEAD.reduce((a, k) => a + (skillOf(r)[k] || 0), 0) / HEAD.length : null);
  if (runs.length) {                                    // leaderboard: best validated run first
    const lb = document.createElement("div"); lb.className = "panel"; lb.style.marginBottom = "12px";
    const sorted = [...runs].sort((p, q) => (!!q.validation - !!p.validation) || ((scoreOf(q) ?? -9) - (scoreOf(p) ?? -9)));
    lb.innerHTML = `<h3>Leaderboard</h3><p class="lede" style="margin:0 0 8px">Score = how much smaller the model's error is than the baseline
      (“every stroke drawn the average way”), on sessions it never trained on. Above 0 means the model learned something; aim to push it up run by run.</p>
      <table class="kv"><tr><td><b>run</b></td><td><b>score</b></td>${HEAD.map(k => `<td><b>${LBL[k]}</b></td>`).join("")}<td><b>tested on</b></td></tr>` +
      sorted.map(r => { const sk = skillOf(r) || {}, sc = scoreOf(r);
        return `<tr><td>${esc(r.name || r.id)}<div style="color:var(--muted);font-size:11.5px">${esc(r.date || "")}${r.notes ? " · " + esc(r.notes) : ""}</div></td>
          <td style="color:${col(sc)};font-weight:700">${pct(sc)}</td>${HEAD.map(k => `<td style="color:${col(sk[k])}">${pct(sk[k])}</td>`).join("")}
          <td style="color:var(--muted)">${esc(r.validation || "one held-out session (not comparable)")}</td></tr>`; }).join("") + `</table>`;
    R.appendChild(lb);
  }
  resultCharts(R, runs.filter(r => r.validation), HEAD, LBL);
  runs.forEach(r => {
    const d = document.createElement("div"); d.className = "panel"; d.style.marginBottom = "12px";
    const sk = skillOf(r), sc = scoreOf(r), mt = r.metrics || {};
    d.innerHTML = `<h3>${esc(r.name || r.id)} ${sc != null ? `<span class="badge" style="color:${col(sc)};border-color:currentColor">score ${pct(sc)}</span>` : ""}</h3>
      <p class="lede" style="margin:0 0 6px">${esc(r.date || "")} · ${esc(r.model || "")} · ${esc(r.dataset || "")}${r.validation ? " · " + esc(r.validation) : ""}${r.minutes ? ` · ${r.minutes} min` : ""}${r.notes ? "<br>" + esc(r.notes) : ""}</p>
      ${mt.epoch ? `<canvas class="loss" style="width:100%;height:180px;display:block"></canvas><div class="k" style="color:var(--muted);font-size:12px">
      <span class="dot" style="background:var(--accent)"></span> train loss &nbsp; <span class="dot" style="background:var(--exit)"></span> validation loss</div>` : ""}`;
    R.appendChild(d);
    if (mt.epoch) lineChart($("canvas.loss", d), [{ y: mt.train_loss || [], color: css("--accent") }, { y: mt.val_loss || [], color: css("--exit") }], mt.epoch);
    const mm = mt.test_mae_model, mb = mt.test_mae_baseline, sp = mt.skill_spread || {};
    if (mm && mb) {
      const t = document.createElement("table"); t.className = "kv"; t.style.marginTop = "10px";
      t.innerHTML = `<tr><td><b>error on unseen sessions (MAE)</b></td><td><b>baseline</b></td><td><b>model</b></td><td><b>skill</b></td></tr>` +
        Object.keys(mm).map(k => `<tr><td>${esc(k)}</td><td>${fmt(mb[k], 2)}</td><td>${fmt(mm[k], 2)}</td>
          <td style="color:${col(sk[k])};font-weight:600">${pct(sk[k])}${sp[k] != null ? ` <span style="color:var(--muted);font-weight:400">± ${(100 * sp[k]).toFixed(0)}% across folds</span>` : ""}</td></tr>`).join("");
      d.appendChild(t);
    }
    if (r.examples && r.examples.length) {              // real vs predicted along held-out strokes
      const ex = document.createElement("div");
      ex.innerHTML = `<h3 style="margin-top:14px">Strokes it never saw: real vs predicted</h3>
        <p class="lede" style="margin:0 0 8px">The model only gets the shape (left). It guesses how hard, how fast and how tilted the pen was along the stroke.
        <span class="dot" style="background:var(--ink)"></span> real &nbsp; <span class="dot" style="background:var(--accent)"></span> model &nbsp; <span class="dot" style="background:var(--muted)"></span> baseline</p>
        <div class="charts"></div>`;
      d.appendChild(ex);
      r.examples.forEach(e => {
        const c = document.createElement("div"); c.className = "panel chart";
        c.innerHTML = `<div style="display:grid;grid-template-columns:90px 1fr;gap:8px;align-items:start"><canvas class="shape" style="width:90px;height:90px"></canvas>
          <div>${HEAD.map(k => `<div style="font-size:11px;color:var(--muted)">${LBL[k]}</div><canvas data-k="${k}" style="width:100%;height:46px;display:block"></canvas>`).join("")}</div></div>
          <div style="font-size:11px;color:var(--muted);margin-top:4px"><a href="#/stroke/${esc(e.stroke_id)}">${esc(e.stroke_id)}</a></div>`;
        $(".charts", ex).appendChild(c);
        const [ctx, W, H] = hidpi($("canvas.shape", c)), P = e.path, xs0 = P.map(p => p[0]), ys0 = P.map(p => p[1]);
        const T = fitBox(W, H, Math.min(...xs0), Math.max(...xs0), Math.min(...ys0), Math.max(...ys0), 6);
        ctx.fillStyle = css("--paper"); ctx.fillRect(0, 0, W, H); polyline(ctx, P, T, css("--ink"), 2); dot(ctx, T.X(P[0][0]), T.Y(P[0][1]), 3, css("--entry"));
        HEAD.forEach(k => { const v = e[k], xs = v.real.map((_, i) => i);
          lineChart($(`canvas[data-k=${k}]`, c), [{ y: v.baseline, color: css("--muted"), width: 1.2, dash: [3, 3] }, { y: v.real, color: css("--ink"), width: 1.6 }, { y: v.model, color: css("--accent"), width: 1.6 }], xs, { xlabel: "", digits: 0 }); });
      });
    }
  });
  const C = $("#recons"), recs = runs.flatMap(r => (r.reconstructions || []).map(x => ({ ...x, run: r.name || r.id })));
  if (!recs.length) C.innerHTML = `<div class="empty">No reconstructions yet. For each test image, the model writes
    <code>runs/&lt;run_id&gt;/recon/&lt;name&gt;.json</code> next to the photo(s); the site then shows the original, an animation of the pen
    re-drawing it stroke by stroke, and the robot's painted result:
    <pre>{"title": "cornice, Carrer de Mallorca", "image": "cornice.jpg", "robot_photo": "cornice_robot.jpg",
 "extent": [0, 400, 0, 300],
 "strokes": [{"points": [[x_mm, y_mm, depth_mm, t_s], ...]}, ...],
 "metrics": {"ssim": 0.71, "chamfer_mm": 3.2}}</pre>
    Later, a live “upload an image” page needs the model running on a server; this static site shows precomputed results.</div>`;
  recs.forEach(rec => {
    const d = document.createElement("div"); d.className = "panel"; d.style.marginBottom = "12px";
    d.innerHTML = `<h3>${esc(rec.title || rec.id)}</h3><p class="lede" style="margin:0 0 10px">run ${esc(rec.run)}${rec.metrics ? " · " + Object.entries(rec.metrics).map(([k, v]) => `${esc(k)} ${fmt(v, 2)}`).join(" · ") : ""}</p>
      <div class="recon"><figure>${rec.image ? `<img src="${esc(rec.image)}" alt="input image">` : '<div class="empty">no image</div>'}<figcaption>Input photograph</figcaption></figure>
      <figure><div class="pl"></div><figcaption>Predicted strokes, re-drawn by the pen</figcaption></figure>
      <figure>${rec.robot_photo ? `<img src="${esc(rec.robot_photo)}" alt="robot result">` : '<div class="empty">not painted yet</div>'}<figcaption>Robot result</figcaption></figure></div>`;
    C.appendChild(d);
    if (rec.strokes && rec.strokes.length) {
      const p = new PenPlayer($(".pl", d), { motion: motionFromStrokes(rec.strokes), extent: rec.extent, speed: 2, fastAir: false, aspect: 1 });
      extraPlayers.push(p);
    }
  });
};
const extraPlayers = [];

/* ---------- AI: the system around the model (data/ai.json from stroke_capture/ai/results) ---------- */
let AI = null;
view.ai = async app => {
  if (AI === null) AI = await fetch("data/ai.json").then(r => r.ok ? r.json() : false).catch(() => false);
  const P = v => v == null ? "–" : `${(100 * v).toFixed(1)}%`;
  const S = v => v == null || !isFinite(v) ? "–" : `${v >= 0 ? "+" : ""}${(100 * v).toFixed(0)}%`;
  const T = v => v == null ? "–" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}`;
  const stages = [
    ["Perceive", "Facade photo → elements", "learned · Sanjana's DeepLabV3", "training script ready, not trained yet"],
    ["See lines", "Element → strokes", "image processing (not AI)", "works on drawings"],
    ["Decide", "Which stroke next, from which end", "learned · next-stroke policy", "beats the rule on recorded strokes"],
    ["Generate", "How each stroke is drawn", "learned · BiLSTM", "speed beats the baseline; pressure, tilt not yet"],
    ["Act", "Robot draws", "designed · robot CSV + safety limits", "not run on the robot yet"],
    ["Evaluate", "Robot vs original", "measurement", "tested on renderings"]];
  app.innerHTML = `<h2>Why this is AI, not just a trained model</h2>
    <p class="lede">A trained model is one function: input → output. re:VIVE <b>perceives</b> a facade photo, <b>decides</b> what to draw
      and in what order, <b>generates</b> the hand movement for each stroke, <b>acts</b> through a robot and <b>checks its own result</b>
      against the original. Every step that needs judgement is learned from recorded human drawing (learning from demonstration)
      and tested on drawings it has never seen. When a learned step doesn't beat a simple rule, we say so.</p>
    <section class="cards">${stages.map(([k, t, how, st]) => `<div class="card"><div class="k">${k}</div>
      <div style="font-weight:650;margin:2px 0 4px">${t}</div><div class="k">${how}</div><div class="k" style="margin-top:4px;color:var(--ink)">${st}</div></div>`).join("")}</section>
    <div id="ai-body"></div>`;
  const B = $("#ai-body");
  if (!AI) { B.innerHTML = `<div class="empty">No AI results yet: run the scripts in <code>stroke_capture/ai/</code> (see ai/README.md).</div>`; return; }
  const sec = (title, lede, html) => { const d = document.createElement("div"); d.className = "panel"; d.style.marginBottom = "14px";
    d.innerHTML = `<h3>${title}</h3>${lede ? `<p class="lede" style="margin:0 0 10px">${lede}</p>` : ""}${html}`; B.appendChild(d); return d; };
  const table = (head, rows, hiRow) => `<table class="kv"><tr>${head.map(h => `<td><b>${h}</b></td>`).join("")}</tr>${rows.map((r, ri) =>
    `<tr>${r.map((c, i) => `<td${ri === hiRow && i > 0 ? ' style="font-weight:700"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</table>`;

  if (AI.order) {
    const s = AI.order.summary, rows = [["rule (top-left, upper end first)", s.rule], ["nearest stroke next", s.nearest], ["learned model", s.model]];
    sec("Decide: drawing order and direction", `A photo shows the lines, not which came first or which end the pen started from. Our recordings do, so this is learned.
      Tested by leaving one drawing out (${AI.order.n_drawings} recorded drawings, ${AI.order.n_strokes} strokes).`,
      table(["order by", "direction right", "next stroke right", "whole-order agreement (tau)"],
        rows.map(([n, r]) => [n, P(r.direction_right), P(r.next_right), T(r.order_tau)]), 2) +
      `<p class="lede" style="margin:10px 0 0">Strongest learned cues: the pen starts where a stroke bends most (curls start at the centre), it continues next to the last stroke, long strokes come later.
      Nobody predicts the whole order well yet (tau ≈ 0).</p>`);
  }
  if (AI.photo) {
    const s = AI.photo.summary.split, j = AI.photo.summary.joined;
    const rows = [["rule", s.rule], ["nearest stroke", s.nearest], ["model trained on whole strokes", s.model_whole], ["model trained on photo pieces", s.model_pieces], ["… with pieces joined", j.model_pieces]];
    sec("Decide, on a photo: training on the pieces a photo gives", `In use, the model gets the lines traced from a photo, which breaks them into pieces
      (${AI.photo.n_recorded} recorded strokes → ${AI.photo.n_pieces} pieces). So every recorded drawing was rendered, traced like a photo, and the model trained on the pieces.`,
      table(["order by", "direction right", "next stroke right", "tau"], rows.map(([n, r]) => [n, P(r.direction_right), P(r.next_right), T(r.order_tau)]), 3) +
      `<p class="lede" style="margin:10px 0 0"><b>Result:</b> training on pieces improves the next-stroke guess (31% → 35%), but direction on pieces stays at about 50%
      for every method: a piece cut out of a line doesn't show where the pen started. Joining pieces doesn't help, because dense fills and hatching shatter into
      fragments. Next: use the ink width at each end of a line.</p>`);
  }
  if (AI.sim) {
    const s = AI.sim.summary, ks = [["real only", "real"], ["real + simulated, mixed", "mixed"], ["pre-train on simulated, then real", "pretrain"]];
    const tg = Object.keys(s.real.skill), nm = { depth: "pressure (depth)", speed: "speed", tilt: "tilt" };
    sec("Do simulated strokes help? (measured, not assumed)", `${AI.sim.n_real} real strokes + ${AI.sim.n_sim} simulated strokes from ${AI.sim.people} synthetic “people”.
      Scored only on real sessions the model never saw. Skill = how much smaller the error is than “every stroke drawn the average way”; above 0 = better.
      In brackets: lowest to highest of the 5 test groups.`,
      table(["trained on", ...tg.map(t => nm[t] || t), "score"], ks.map(([n, k]) => [n, ...tg.map(t => {
        const f = s[k].skill_folds?.[t] || []; return `${S(s[k].skill[t])}${f.length ? ` <span style="color:var(--muted);font-weight:400">(${S(Math.min(...f))} to ${S(Math.max(...f))})</span>` : ""}`; }), S(s[k].score)])) +
      `<p class="lede" style="margin:10px 0 0"><b>Result: no clear gain.</b> The differences are much smaller than the spread between test groups.
      Speed is learned in every setup; pressure and tilt aren't. Simulated strokes teach the rules we wrote, not the restorer's hand, so they don't replace recording.</p>`);
  }
  if (AI.sheets && AI.sheets.length) {
    sec("Data design: drawing sheets", `The model only knows what it has seen, and our recordings were mostly curls and fills. These 8 sheets of facade motifs are
      traced on the board, so every stroke is still a real hand.${AI.sheets_pdf ? ` <a href="${esc(AI.sheets_pdf)}">Printable PDF</a>.` : ""}`,
      `<div class="grid">${AI.sheets.map(x => `<figure style="margin:0"><img src="${esc(x.img)}" alt="${esc(x.title)}" style="width:100%;background:#fff;border:1px solid var(--line);border-radius:8px">
        <figcaption style="font-size:12px;color:var(--muted)">${esc(x.code)} · ${esc(x.title)}</figcaption></figure>`).join("")}</div>`);
  }
  if (AI.facade && AI.facade.img) {
    sec("Perceive: from a facade photo to elements", `Each element the segmentation finds (cornice, window, sill, door) becomes its own set of strokes, put in order
      by the learned model. Tested on a synthetic facade only: real photos need Sanjana's model to be trained.`,
      `<img src="${esc(AI.facade.img)}" alt="facade elements" style="width:100%;background:#fff;border-radius:8px">
       <p class="lede" style="margin:8px 0 0">${AI.facade.elements.map(e => `${esc(e.name)}: ${e.n_strokes} strokes`).join(" · ")}</p>`);
  }
  if (AI.compare && AI.compare.length) {
    sec("Evaluate: robot drawing vs original", `The robot's drawing is photographed and compared with the original on the same mm grid. This scores the whole system,
      not one model. Dark = both, blue = missed, red = extra. Tested on renderings until the robot has drawn.`,
      `<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(240px,1fr))">${AI.compare.map(x => `<figure style="margin:0"><img src="${esc(x.img)}" alt="" style="width:100%;background:#fff;border:1px solid var(--line);border-radius:8px">
        <figcaption style="font-size:12px;color:var(--muted)">${esc(x.caption)}</figcaption></figure>`).join("")}</div>`);
  }
};

/* ---------- router ---------- */
async function route() {
  if (current) { current.destroy(); current = null; }
  extraPlayers.splice(0).forEach(p => p.destroy());
  const parts = location.hash.replace(/^#\/?/, "").split("/"), app = $("#app");
  const tab = { "": "overview", strokes: "strokes", stroke: "strokes", drawings: "drawings", drawing: "drawings", training: "training", ai: "ai" }[parts[0]] || "overview";
  document.querySelectorAll("#tabs a").forEach(a => a.classList.toggle("on", a.dataset.tab === tab));
  window.scrollTo(0, 0);
  const name = { "": "overview", stroke: "stroke", drawing: "drawing" }[parts[0]] ?? parts[0];
  await (view[name] || view.overview)(app, decodeURIComponent(parts[1] || ""));
}
(async () => {
  try {
    [DB, TRAIN] = await Promise.all([fetch("data/index.json").then(r => r.json()), fetch("data/training.json").then(r => r.ok ? r.json() : null).catch(() => null)]);
  } catch (e) {
    $("#app").innerHTML = `<div class="empty">Could not load data/index.json. Open this site through a web server (python site_build.py --serve), not as a file.</div>`; return;
  }
  addEventListener("hashchange", route); route();
})();
