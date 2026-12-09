/**
 * Tracing a photo in the browser, for when the team's analysis server (Bo/server) cannot be
 * reached, as on the shared link. It finds the ink the same way the compare view does
 * (compare.ts inkMask: uneven light removed, hysteresis), thins it to one-pixel lines
 * (Zhang–Suen), follows those into strokes and writes a PATH-ONLY robot file in the pipeline's
 * exact format: every line at one even speed (120 mm/s), pen upright, pressed 1 mm.
 *
 * What it does not do: the learned order, direction, speed, pressure and tilt. Those need the
 * team's Python model on the server; a project traced here says so (tracer = BROWSER_TRACER),
 * and is offered "Analyse again" as soon as a server is running.
 */
import { inkMask, placeOnSheet } from "./compare";
import { HEADER } from "./robotCsv";

export const BROWSER_TRACER = "browser-1";
/** mm per pixel of the traced grid. */
export const TRACE_MM = 0.5;
/** Strokes shorter than this are dust or paper texture, not lines. */
const MIN_STROKE_MM = 2;
/** Robot targets along a stroke, at most this far apart (the pipeline's spacing). */
const STEP_MM = 2;
const DRAW_SPEED = 120;
const TRAVEL_SPEED = 150;
const HOVER_Z = 20;
const PRESS_Z = -1;

export type Pt = [number, number];

/** Zhang–Suen thinning: ink areas become lines one pixel wide, in place of a copy. */
export function thin(mask: Uint8Array, w: number, h: number): Uint8Array {
  const m = mask.slice();
  const at = (x: number, y: number) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : m[y * w + x]!);
  let changed = true;
  const del: number[] = [];
  while (changed) {
    changed = false;
    for (let pass = 0; pass < 2; pass++) {
      del.length = 0;
      for (let y = 0; y < h; y++)
        for (let x = 0; x < w; x++) {
          if (!m[y * w + x]) continue;
          const p2 = at(x, y - 1), p3 = at(x + 1, y - 1), p4 = at(x + 1, y), p5 = at(x + 1, y + 1);
          const p6 = at(x, y + 1), p7 = at(x - 1, y + 1), p8 = at(x - 1, y), p9 = at(x - 1, y - 1);
          const b = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9;
          if (b < 2 || b > 6) continue;
          const seq = [p2, p3, p4, p5, p6, p7, p8, p9, p2];
          let a = 0;
          for (let k = 0; k < 8; k++) if (!seq[k] && seq[k + 1]) a++;
          if (a !== 1) continue;
          if (pass === 0 ? p2 * p4 * p6 || p4 * p6 * p8 : p2 * p4 * p8 || p2 * p6 * p8) continue;
          del.push(y * w + x);
        }
      for (const i of del) m[i] = 0;
      if (del.length) changed = true;
    }
  }
  return m;
}

const N8: Pt[] = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 1], [-1, 1], [-1, -1], [1, -1]]; // straight first

/**
 * Follow a one-pixel skeleton into polylines (pixel coordinates). Lines are walked from their
 * free ends first, so a stroke runs end to end; branches stop where they meet a line already
 * walked (that meeting point is kept, so the drawing stays connected); closed loops come last.
 */
export function traceSkeleton(sk: Uint8Array, w: number, h: number): Pt[][] {
  const on = (x: number, y: number) => x >= 0 && y >= 0 && x < w && y < h && sk[y * w + x] === 1;
  const seen = new Uint8Array(w * h);
  const degree = (x: number, y: number) => N8.reduce((n, [dx, dy]) => n + (on(x + dx, y + dy) ? 1 : 0), 0);
  const out: Pt[][] = [];
  const walk = (sx: number, sy: number) => {
    const line: Pt[] = [[sx, sy]];
    seen[sy * w + sx] = 1;
    let [x, y] = [sx, sy];
    for (;;) {
      const next = N8.find(([dx, dy]) => on(x + dx, y + dy) && !seen[(y + dy) * w + x + dx]);
      if (!next) {
        // join the line it runs into, if any (not the pixel it just came from)
        const prev = line[line.length - 2];
        const join = N8.find(([dx, dy]) => on(x + dx, y + dy) && seen[(y + dy) * w + x + dx] && !(prev && prev[0] === x + dx && prev[1] === y + dy));
        if (join && line.length > 1) line.push([x + join[0], y + join[1]]);
        break;
      }
      x += next[0];
      y += next[1];
      seen[y * w + x] = 1;
      line.push([x, y]);
    }
    if (line.length > 1) out.push(line);
  };
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (on(x, y) && !seen[y * w + x] && degree(x, y) === 1) walk(x, y);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (on(x, y) && !seen[y * w + x]) walk(x, y);
  return out;
}

const len = (s: readonly Pt[]) => s.reduce((d, p, k) => (k ? d + Math.hypot(p[0] - s[k - 1]![0], p[1] - s[k - 1]![1]) : 0), 0);

/** Even points along a polyline, at most `step` apart, first and last kept. */
export function resample(s: readonly Pt[], step = STEP_MM): Pt[] {
  const total = len(s);
  const n = Math.max(1, Math.ceil(total / step));
  const out: Pt[] = [s[0]!];
  let seg = 1;
  let acc = 0; // length up to s[seg-1]
  for (let k = 1; k <= n; k++) {
    const target = (total * k) / n;
    while (seg < s.length - 1 && acc + Math.hypot(s[seg]![0] - s[seg - 1]![0], s[seg]![1] - s[seg - 1]![1]) < target) {
      acc += Math.hypot(s[seg]![0] - s[seg - 1]![0], s[seg]![1] - s[seg - 1]![1]);
      seg++;
    }
    const a = s[seg - 1]!;
    const b = s[seg]!;
    const d = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const t = Math.min(1, Math.max(0, (target - acc) / d));
    out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
  }
  return out;
}

/** Order strokes as a plotter would: start top-left, then always the nearest free end next. */
export function orderStrokes(strokes: Pt[][]): Pt[][] {
  const left = strokes.slice();
  const out: Pt[][] = [];
  let pos: Pt = [0, Number.POSITIVE_INFINITY]; // top-left of a y-up sheet
  while (left.length) {
    let best = 0;
    let flip = false;
    let bestD = Number.POSITIVE_INFINITY;
    left.forEach((s, k) => {
      const a = s[0]!;
      const b = s[s.length - 1]!;
      const da = Number.isFinite(pos[1]) ? Math.hypot(a[0] - pos[0], a[1] - pos[1]) : a[0] - a[1];
      const db = Number.isFinite(pos[1]) ? Math.hypot(b[0] - pos[0], b[1] - pos[1]) : b[0] - b[1];
      if (da < bestD) [bestD, best, flip] = [da, k, false];
      if (db < bestD) [bestD, best, flip] = [db, k, true];
    });
    const s = left.splice(best, 1)[0]!;
    const run = flip ? s.slice().reverse() : s;
    out.push(run);
    pos = run[run.length - 1]!;
  }
  return out;
}

const f4 = (v: number) => (Math.round(v * 1e4) / 1e4).toString();

/** A path-only robot file in the pipeline's exact format (see robotCsv.ts and the samples). */
export function pathOnlyCsv(strokes: readonly Pt[][]): string {
  const lines: string[] = [HEADER.join(",")];
  const travel = (k: number, p: Pt) => lines.push([k, -1, "travel", f4(p[0]), f4(p[1]), HOVER_Z.toFixed(1), "0.0", "0.0", "-1.0", TRAVEL_SPEED.toFixed(1), ""].join(","));
  strokes.forEach((s, k) => {
    if (k > 0) travel(k, strokes[k - 1]![strokes[k - 1]!.length - 1]!);
    travel(k, s[0]!);
    let t = 0;
    s.forEach((p, i) => {
      if (i) t += Math.hypot(p[0] - s[i - 1]![0], p[1] - s[i - 1]![1]) / DRAW_SPEED;
      lines.push([k, i, "draw", f4(p[0]), f4(p[1]), PRESS_Z.toFixed(1), "0.0", "0.0", "-1.0", DRAW_SPEED.toFixed(1), f4(t)].join(","));
    });
  });
  const last = strokes[strokes.length - 1];
  if (last) travel(strokes.length, last[last.length - 1]!);
  return lines.join("\n") + "\n";
}

/**
 * Strokes in sheet mm (x right, y up, as the robot file) from an ink mask on a grid of
 * `cell` mm whose top row is the top of the sheet.
 */
export function maskToStrokes(mask: Uint8Array, w: number, h: number, sheetH: number, cell = TRACE_MM): Pt[][] {
  const lines = traceSkeleton(thin(mask, w, h), w, h)
    .map((l) => l.map(([x, y]): Pt => [(x + 0.5) * cell, sheetH - (y + 0.5) * cell]))
    .filter((l) => len(l) >= MIN_STROKE_MM);
  return orderStrokes(lines.map((l) => resample(l)));
}

export interface BrowserTrace {
  csv: string;
  strokes: number;
  sheet_mm: [number, number];
}

/** Trace a photo on a sheet of sheetW × sheetH mm (placed without stretching, as the server does). */
export async function tracePhoto(photo: Blob, sheetW: number, sheetH: number): Promise<BrowserTrace> {
  let bmp: ImageBitmap;
  try {
    bmp = await createImageBitmap(photo);
  } catch {
    throw new Error("This browser cannot open that photo. Save it as JPG or PNG and try again.");
  }
  const w = Math.round(sheetW / TRACE_MM);
  const h = Math.round(sheetH / TRACE_MM);
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d", { willReadFrequently: true });
  if (!g) throw new Error("This browser cannot read the photo.");
  g.fillStyle = "#fff";
  g.fillRect(0, 0, w, h);
  const r = placeOnSheet(bmp.width, bmp.height, sheetW, sheetH);
  g.drawImage(bmp, r.x / TRACE_MM, r.y / TRACE_MM, r.w / TRACE_MM, r.h / TRACE_MM);
  bmp.close();
  const px = g.getImageData(0, 0, w, h).data;
  const v = new Float32Array(w * h);
  for (let i = 0; i < v.length; i++) v[i] = Math.min(px[i * 4]!, px[i * 4 + 1]!, px[i * 4 + 2]!) / 255;
  await new Promise((res) => setTimeout(res, 0)); // let the stage list paint
  const strokes = maskToStrokes(inkMask(v, w, h, TRACE_MM), w, h, sheetH);
  if (!strokes.length) throw new Error("No lines were found in this photo. Try a sharper photo with darker lines.");
  return { csv: pathOnlyCsv(strokes), strokes: strokes.length, sheet_mm: [sheetW, sheetH] };
}
