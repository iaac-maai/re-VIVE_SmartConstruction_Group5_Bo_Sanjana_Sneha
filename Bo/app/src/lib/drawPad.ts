/**
 * The landing page's "your line is the program" pad: a line drawn with a mouse, finger or pen,
 * written as the first columns of the robot file. Positions in mm on an A4 sheet (landscape),
 * speed from the visitor's own hand timing. No model runs here; the full app adds the pen's
 * direction and the learned manner.
 */
export const PAD_SHEET = [297, 210] as const;
/** Targets are kept at least this far apart, mm. */
export const PAD_STEP_MM = 2;
/** Pen up between strokes, mm above the paper, and the travel speed, mm/s. */
const TRAVEL_Z = 20;
const TRAVEL_SPEED = 150;
/** Pen depth while drawing, mm (as in the app's robot file). */
const DRAW_Z = -0.5;

export interface PadPoint {
  x: number; // mm
  y: number; // mm
  t: number; // s
}

export interface PadRow {
  stroke: number;
  i: number;
  kind: "travel" | "draw";
  x: number;
  y: number;
  z: number;
  speed: number; // mm/s
  t: number | null; // s from the stroke's start; empty for travel
}

export const PAD_HEADER = "stroke,i,kind,x,y,z,speed_mm_s,t_s";

const dist = (a: PadPoint, b: PadPoint) => Math.hypot(a.x - b.x, a.y - b.y);

/** Keep points at least `step` mm apart, always keeping the last one. */
export function thin(points: readonly PadPoint[], step = PAD_STEP_MM): PadPoint[] {
  if (points.length < 2) return [...points];
  const out = [points[0]!];
  for (let i = 1; i < points.length; i++) if (dist(out[out.length - 1]!, points[i]!) >= step) out.push(points[i]!);
  const last = points[points.length - 1]!;
  if (out[out.length - 1] !== last && dist(out[out.length - 1]!, last) > 0) out.push(last);
  return out;
}

/** Every stroke as one travel row (pen up, to its start) and one draw row per target. */
export function toRows(strokes: readonly (readonly PadPoint[])[]): PadRow[] {
  const rows: PadRow[] = [];
  let k = 0;
  for (const s of strokes) {
    const pts = thin(s);
    if (pts.length < 2) continue;
    const t0 = pts[0]!.t;
    rows.push({ stroke: k, i: -1, kind: "travel", x: pts[0]!.x, y: pts[0]!.y, z: TRAVEL_Z, speed: TRAVEL_SPEED, t: null });
    pts.forEach((p, i) => {
      const a = pts[Math.max(0, i - 1)]!;
      const b = pts[Math.min(pts.length - 1, i + 1)]!;
      const dt = b.t - a.t;
      rows.push({ stroke: k, i, kind: "draw", x: p.x, y: p.y, z: DRAW_Z, speed: dt > 0 ? dist(a, b) / dt : 0, t: p.t - t0 });
    });
    k++;
  }
  return rows;
}

export function rowLine(r: PadRow): string {
  return [r.stroke, r.i, r.kind, r.x.toFixed(2), r.y.toFixed(2), r.z, r.speed.toFixed(1), r.t === null ? "" : r.t.toFixed(3)].join(",");
}

export function toCsv(rows: readonly PadRow[]): string {
  return [PAD_HEADER, ...rows.map(rowLine)].join("\n") + "\n";
}

/** Targets, mm of line and the hand's average drawing speed (mm/s) over all strokes. */
export function padStats(strokes: readonly (readonly PadPoint[])[]): { targets: number; lengthMm: number; speed: number } {
  let targets = 0;
  let lengthMm = 0;
  let time = 0;
  for (const s of strokes) {
    const pts = thin(s);
    if (pts.length < 2) continue;
    targets += pts.length;
    for (let i = 1; i < pts.length; i++) lengthMm += dist(pts[i - 1]!, pts[i]!);
    time += pts[pts.length - 1]!.t - pts[0]!.t;
  }
  return { targets, lengthMm, speed: time > 0 ? lengthMm / time : 0 };
}
