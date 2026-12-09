import type { RobotRow } from "./robotCsv";

/**
 * One clock for both simulations (the hand drawing and the robot), built from the robot rows.
 *
 * Between two rows the pen moves in a straight line. Inside a stroke the duration comes from the
 * predicted times (t_s); everywhere else (lift, travel, lower) it is distance / target speed,
 * the same rule a robot controller applies to a linear move with a set speed.
 */

export interface Segment {
  from: RobotRow;
  to: RobotRow;
  start: number;
  duration: number;
  /** True when the pen is on the paper for the whole segment. */
  drawing: boolean;
}

export interface Timeline {
  rows: readonly RobotRow[];
  segments: Segment[];
  duration: number;
  drawTime: number;
  travelTime: number;
  /** Drawn line length, mm. */
  drawLength: number;
  strokes: number;
}

export interface PenState {
  x: number;
  y: number;
  z: number;
  nx: number;
  ny: number;
  nz: number;
  drawing: boolean;
  /** Index of the segment the pen is on. */
  segment: number;
  stroke: number;
}

const dist = (a: RobotRow, b: RobotRow) => Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);

export function buildTimeline(rows: readonly RobotRow[]): Timeline {
  const segments: Segment[] = [];
  let clock = 0;
  let drawTime = 0;
  let drawLength = 0;
  for (let k = 0; k + 1 < rows.length; k++) {
    const from = rows[k]!;
    const to = rows[k + 1]!;
    const drawing = from.kind === "draw" && to.kind === "draw" && from.stroke === to.stroke;
    const d = dist(from, to);
    let duration: number;
    if (drawing && from.t !== null && to.t !== null && to.t > from.t) {
      duration = to.t - from.t;
    } else {
      duration = d / to.speed;
    }
    segments.push({ from, to, start: clock, duration, drawing });
    clock += duration;
    if (drawing) {
      drawTime += duration;
      drawLength += Math.hypot(to.x - from.x, to.y - from.y);
    }
  }
  const strokes = new Set(rows.filter((r) => r.kind === "draw").map((r) => r.stroke)).size;
  return { rows, segments, duration: clock, drawTime, travelTime: clock - drawTime, drawLength, strokes };
}

/** Index of the segment active at time t (binary search; clamps to the ends). */
export function segmentAt(tl: Timeline, t: number): number {
  const s = tl.segments;
  if (s.length === 0) return -1;
  let lo = 0;
  let hi = s.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (s[mid]!.start <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

export function penAt(tl: Timeline, t: number): PenState | null {
  const k = segmentAt(tl, t);
  if (k < 0) {
    const r = tl.rows[0];
    return r ? { ...pick(r), drawing: false, segment: -1, stroke: r.stroke } : null;
  }
  const seg = tl.segments[k]!;
  const u = seg.duration > 0 ? Math.min(1, Math.max(0, (t - seg.start) / seg.duration)) : 1;
  const a = seg.from;
  const b = seg.to;
  const lerp = (p: number, q: number) => p + (q - p) * u;
  let nx = lerp(a.nx, b.nx);
  let ny = lerp(a.ny, b.ny);
  let nz = lerp(a.nz, b.nz);
  const n = Math.hypot(nx, ny, nz) || 1;
  nx /= n;
  ny /= n;
  nz /= n;
  return {
    x: lerp(a.x, b.x),
    y: lerp(a.y, b.y),
    z: lerp(a.z, b.z),
    nx,
    ny,
    nz,
    drawing: seg.drawing,
    segment: k,
    stroke: b.stroke,
  };
}

function pick(r: RobotRow) {
  return { x: r.x, y: r.y, z: r.z, nx: r.nx, ny: r.ny, nz: r.nz };
}

/** Bounding box of the drawn rows, mm. */
export function drawExtent(rows: readonly RobotRow[]) {
  const d = rows.filter((r) => r.kind === "draw");
  const xs = d.map((r) => r.x);
  const ys = d.map((r) => r.y);
  return {
    x0: Math.min(...xs),
    x1: Math.max(...xs),
    y0: Math.min(...ys),
    y1: Math.max(...ys),
  };
}
