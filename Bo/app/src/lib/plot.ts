/**
 * The landing hero's pixel plotter: the app's own traced drawings (room, vase: one path, one
 * subpath per stroke, on a 297 × 210 mm sheet) recomposed into one wide frieze, then turned into
 * grid cells in drawing order, so a pen pixel can plot it stroke by stroke.
 */
export const SHEET_MM = [297, 210] as const;

export type Stroke = [number, number][]; // mm

/** Strokes from an SVG path's d ("M x y L x y …"), one per M. */
export function parseStrokes(d: string): Stroke[] {
  const out: Stroke[] = [];
  for (const part of d.split("M").slice(1)) {
    const nums = part.match(/-?\d*\.?\d+(?:e-?\d+)?/gi)?.map(Number) ?? [];
    const s: Stroke = [];
    for (let i = 0; i + 1 < nums.length; i += 2) s.push([nums[i]!, nums[i + 1]!]);
    if (s.length) out.push(s);
  }
  return out;
}

/** All path d attributes of an SVG document's text, joined. */
export function pathData(svg: string): string {
  return [...svg.matchAll(/\sd="([^"]+)"/g)].map((m) => m[1]).join(" ");
}

export interface PlotCell {
  x: number;
  y: number;
  stroke: number; // index of the stroke this cell belongs to
}

/**
 * Grid cells along every stroke, in drawing order, for a cols × rows grid that holds the sheet.
 * Consecutive repeats are dropped; a cell can come back in a later stroke (the pen passes again).
 */
export function plotCells(strokes: readonly Stroke[], cols: number, rows: number, sheet: readonly [number, number] = SHEET_MM): PlotCell[] {
  const s = Math.min(cols / sheet[0], rows / sheet[1]);
  const ox = (cols - sheet[0] * s) / 2;
  const oy = (rows - sheet[1] * s) / 2;
  const cells: PlotCell[] = [];
  strokes.forEach((st, k) => {
    let last = "";
    const put = (mx: number, my: number) => {
      const x = Math.min(cols - 1, Math.max(0, Math.floor(ox + mx * s)));
      const y = Math.min(rows - 1, Math.max(0, Math.floor(oy + my * s)));
      const key = `${x},${y}`;
      if (key === last) return;
      last = key;
      cells.push({ x, y, stroke: k });
    };
    for (let i = 0; i < st.length; i++) {
      const [x1, y1] = st[i]!;
      if (i === 0) {
        put(x1, y1);
        continue;
      }
      const [x0, y0] = st[i - 1]!;
      // step at least once per cell so the line has no holes
      const n = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) * s * 1.5));
      for (let t = 1; t <= n; t++) put(x0 + ((x1 - x0) * t) / n, y0 + ((y1 - y0) * t) / n);
    }
  });
  return cells;
}

/**
 * A wide frieze, `width` mm long and one sheet (210 mm) high, made of the given drawings: pieces
 * picked at random, enlarged so only a horizontal slice of each shows, some mirrored, overlapping,
 * laid left to right and clipped to the band. Seeded, so the same seed gives the same frieze; a new seed, a new one.
 */
export function composeFrieze(drawings: readonly Stroke[][], width: number, seed: number): Stroke[] {
  let a = seed >>> 0 || 1;
  const r = () => {
    a = (a * 16807) % 2147483647;
    return a / 2147483647;
  };
  const [W, H] = SHEET_MM;
  const out: Stroke[] = [];
  let x = -W * (0.15 + r() * 0.35); // start cut off on the left
  let last = -1;
  while (x < width) {
    let d = Math.floor(r() * drawings.length);
    if (d === last && drawings.length > 1) d = (d + 1) % drawings.length; // alternate more often than not
    last = d;
    const mirror = r() < 0.4;
    const scale = 2.6 + r() * 1.0;
    const dy = -(H * scale - H) * r(); // which slice of the drawing shows
    for (const st of drawings[d]!) {
      const pts: Stroke = st.map(([px, py]) => [x + (mirror ? W - px : px) * scale, dy + py * scale]);
      out.push(...clip(pts, width, H));
    }
    x += W * scale * (0.7 + r() * 0.25); // overlap the next piece a little
  }
  return out;
}

/** Keep only the parts of a stroke inside the band: 0 ≤ x ≤ width, 0 ≤ y ≤ height. */
function clip(st: Stroke, width: number, height: number): Stroke[] {
  const parts: Stroke[] = [];
  let cur: Stroke = [];
  for (const p of st) {
    if (p[0] >= 0 && p[0] <= width && p[1] >= 0 && p[1] <= height) cur.push(p);
    else if (cur.length) {
      parts.push(cur);
      cur = [];
    }
  }
  if (cur.length) parts.push(cur);
  return parts.filter((p) => p.length > 1);
}
