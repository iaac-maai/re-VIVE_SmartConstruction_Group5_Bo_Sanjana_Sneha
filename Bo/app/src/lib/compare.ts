import type { RobotRow } from "./robotCsv";

/**
 * Compare: how close is the robot's path to the ink in the original photo?
 * Both are laid on the same sheet grid (CELL_MM per cell). Then, with a tolerance of TOL_MM:
 *   coverage  = share of the photo's ink that has robot path within reach (nothing left out)
 *   precision = share of the robot path that lies on ink (nothing invented)
 *   distance  = mean distance from ink to the nearest path, mm
 * The same idea as stroke_capture/ai/compare_result.py, simplified for the browser.
 */
export const CELL_MM = 0.25;
export const TOL_MM = 1;
/** The server's rule (pipeline.load_photo): within 8 % of the sheet's shape, the photo is the sheet. */
const SAME_SHAPE = 0.08;

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Where the photo lies on the sheet, mm from the top-left: edge to edge, or fitted and centred. */
export function placeOnSheet(iw: number, ih: number, sheetW: number, sheetH: number): Rect {
  if (Math.abs(iw / ih / (sheetW / sheetH) - 1) <= SAME_SHAPE) return { x: 0, y: 0, w: sheetW, h: sheetH };
  const s = Math.min(sheetW / iw, sheetH / ih);
  const w = iw * s;
  const h = ih * s;
  return { x: (sheetW - w) / 2, y: (sheetH - h) / 2, w, h };
}

/**
 * Ink from brightness (0 = black, 1 = white; the darkest colour channel, so blue ink counts).
 * Uneven light is removed first: paper brightness is the 90th percentile of every 10 mm block.
 */
export function inkMask(v: Float32Array, w: number, h: number, cellMm = CELL_MM): Uint8Array {
  const B = Math.max(4, Math.round(10 / cellMm));
  const bw = Math.ceil(w / B);
  const bh = Math.ceil(h / B);
  const paper = new Float32Array(bw * bh);
  for (let by = 0; by < bh; by++)
    for (let bx = 0; bx < bw; bx++) {
      const vals: number[] = [];
      for (let y = by * B; y < Math.min(h, (by + 1) * B); y++) for (let x = bx * B; x < Math.min(w, (bx + 1) * B); x++) vals.push(v[y * w + x]!);
      vals.sort((a, b) => a - b);
      paper[by * bw + bx] = vals[Math.floor(0.9 * (vals.length - 1))] ?? 1;
    }
  const bgAt = (x: number, y: number) => {
    // bilinear between block centres
    const fx = Math.min(Math.max(x / B - 0.5, 0), bw - 1);
    const fy = Math.min(Math.max(y / B - 0.5, 0), bh - 1);
    const x0 = Math.floor(fx);
    const y0 = Math.floor(fy);
    const x1 = Math.min(x0 + 1, bw - 1);
    const y1 = Math.min(y0 + 1, bh - 1);
    const ax = fx - x0;
    const ay = fy - y0;
    const p = (i: number, j: number) => paper[j * bw + i]!;
    return (p(x0, y0) * (1 - ax) + p(x1, y0) * ax) * (1 - ay) + (p(x0, y1) * (1 - ax) + p(x1, y1) * ax) * ay;
  };
  const dark = new Float32Array(w * h);
  let max = 0;
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const d = Math.min(1, Math.max(0, 1 - v[y * w + x]! / Math.max(bgAt(x, y), 0.05)));
      dark[y * w + x] = d;
      if (d > max) max = d;
    }
  const out = new Uint8Array(w * h);
  if (max < 0.12) return out; // blank paper
  // hysteresis, as on the server: faint parts of a line count only where they touch clearly dark ink
  const hi = Math.max(0.18, otsu(dark));
  const lo = hi * 0.5;
  const stack: number[] = [];
  for (let i = 0; i < out.length; i++)
    if (dark[i]! > hi) {
      out[i] = 1;
      stack.push(i);
    }
  while (stack.length) {
    const i = stack.pop()!;
    const x = i % w;
    const y = (i - x) / w;
    for (let dy = -1; dy <= 1; dy++)
      for (let dx = -1; dx <= 1; dx++) {
        const nx = x + dx;
        const ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue;
        const j = ny * w + nx;
        if (!out[j] && dark[j]! > lo) {
          out[j] = 1;
          stack.push(j);
        }
      }
  }
  return out;
}

function otsu(d: Float32Array): number {
  const bins = 64;
  const hist = new Float64Array(bins);
  for (const x of d) hist[Math.min(bins - 1, Math.floor(x * bins))]!++;
  const total = d.length;
  let sum = 0;
  for (let i = 0; i < bins; i++) sum += i * hist[i]!;
  let wB = 0;
  let sumB = 0;
  let best = 0;
  let at = 0;
  for (let i = 0; i < bins; i++) {
    wB += hist[i]!;
    if (!wB) continue;
    const wF = total - wB;
    if (!wF) break;
    sumB += i * hist[i]!;
    const between = wB * wF * (sumB / wB - (sum - sumB) / wF) ** 2;
    if (between > best) {
      best = between;
      at = i;
    }
  }
  return (at + 1) / bins;
}

/** The drawn part of the robot path as grid cells (rows in mm, y up, on a sheet sheetH tall). */
export function pathMask(rows: readonly RobotRow[], sheetH: number, w: number, h: number, cellMm = CELL_MM): Uint8Array {
  const out = new Uint8Array(w * h);
  const put = (xMm: number, yMm: number) => {
    const c = Math.floor(xMm / cellMm);
    const r = Math.floor((sheetH - yMm) / cellMm);
    if (c >= 0 && c < w && r >= 0 && r < h) out[r * w + c] = 1;
  };
  for (let k = 1; k < rows.length; k++) {
    const a = rows[k - 1]!;
    const b = rows[k]!;
    if (a.kind !== "draw" || b.kind !== "draw" || a.stroke !== b.stroke) {
      if (b.kind === "draw") put(b.x, b.y);
      continue;
    }
    const n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / (cellMm / 2)));
    for (let i = 0; i <= n; i++) put(a.x + ((b.x - a.x) * i) / n, a.y + ((b.y - a.y) * i) / n);
  }
  return out;
}

/** Exact Euclidean distance (in cells) from every cell to the nearest set cell (Felzenszwalb & Huttenlocher). */
export function distanceTo(mask: Uint8Array, w: number, h: number): Float32Array {
  const INF = 1e20;
  const g = new Float64Array(w * h);
  for (let i = 0; i < g.length; i++) g[i] = mask[i] ? 0 : INF;
  const n = Math.max(w, h);
  const f = new Float64Array(n);
  const d = new Float64Array(n);
  const v = new Int32Array(n);
  const z = new Float64Array(n + 1);
  const pass = (len: number) => {
    let k = 0;
    v[0] = 0;
    z[0] = -INF;
    z[1] = INF;
    for (let q = 1; q < len; q++) {
      let s = (f[q]! + q * q - (f[v[k]!]! + v[k]! * v[k]!)) / (2 * q - 2 * v[k]!);
      while (s <= z[k]!) {
        k--;
        s = (f[q]! + q * q - (f[v[k]!]! + v[k]! * v[k]!)) / (2 * q - 2 * v[k]!);
      }
      k++;
      v[k] = q;
      z[k] = s;
      z[k + 1] = INF;
    }
    k = 0;
    for (let q = 0; q < len; q++) {
      while (z[k + 1]! < q) k++;
      d[q] = (q - v[k]!) ** 2 + f[v[k]!]!;
    }
  };
  for (let x = 0; x < w; x++) {
    for (let y = 0; y < h; y++) f[y] = g[y * w + x]!;
    pass(h);
    for (let y = 0; y < h; y++) g[y * w + x] = d[y]!;
  }
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) f[x] = g[y * w + x]!;
    pass(w);
    for (let x = 0; x < w; x++) g[y * w + x] = d[x]!;
  }
  const out = new Float32Array(w * h);
  for (let i = 0; i < out.length; i++) out[i] = Math.sqrt(g[i]!);
  return out;
}

/** Per cell: 0 paper, 1 ink the robot draws, 2 ink the robot leaves out, 3 robot line where there is no ink. */
export const Cell = { Paper: 0, Matched: 1, Missed: 2, Extra: 3 } as const;

export interface Comparison {
  coverage: number;
  precision: number;
  meanMm: number;
  inkCells: number;
  pathCells: number;
  state: Uint8Array;
}

export function compare(ink: Uint8Array, path: Uint8Array, w: number, h: number, cellMm = CELL_MM, tolMm = TOL_MM): Comparison {
  const toPath = distanceTo(path, w, h);
  const toInk = distanceTo(ink, w, h);
  const tol = tolMm / cellMm;
  const state = new Uint8Array(w * h);
  let inkCells = 0;
  let near = 0;
  let sum = 0;
  let pathCells = 0;
  let onInk = 0;
  for (let i = 0; i < state.length; i++) {
    if (ink[i]) {
      inkCells++;
      sum += Math.min(toPath[i]!, 1e6) * cellMm;
      if (toPath[i]! <= tol) {
        near++;
        state[i] = Cell.Matched;
      } else state[i] = Cell.Missed;
    }
    if (path[i]) {
      pathCells++;
      if (toInk[i]! <= tol) onInk++;
      else state[i] = Cell.Extra;
    }
  }
  return {
    coverage: inkCells ? near / inkCells : 0,
    precision: pathCells ? onInk / pathCells : 0,
    meanMm: inkCells && pathCells ? sum / inkCells : 0,
    inkCells,
    pathCells,
    state,
  };
}
