import { penAt, segmentAt, type Timeline } from "./timeline";

/**
 * What the model predicts, read at one moment of the play head. These are the quantities the
 * model was trained on (from the Vive recordings): speed, pressure (how deep the tip presses into
 * the board), tilt and its direction, plus stroke order.
 */
export interface PenReading {
  time: number;
  /** Pen on the paper. */
  drawing: boolean;
  /** Stroke number in the file (0-based) and its position in drawing order (1-based). */
  stroke: number;
  order: number;
  strokes: number;
  /** Point index inside the stroke (the "to" row), -1 while travelling. */
  point: number;
  /** Predicted speed, mm/s (the file's speed_mm_s, interpolated). */
  speed: number;
  /** Press depth into the board, mm (0 when lifted). */
  pressure: number;
  /** Tip height above the board, mm (negative = pressed in). */
  z: number;
  /** Angle between the pen and the vertical, degrees. */
  tilt: number;
  /** Direction the pen leans towards, degrees: 0 = +x (right), 90 = +y (away from you). */
  azimuth: number;
  /** Position on the sheet, mm. */
  x: number;
  y: number;
  /** CSV line of the row the pen is heading to. */
  line: number;
  /** 0..1 progress through the current stroke (by time). */
  strokeProgress: number;
}

const DEG = 180 / Math.PI;

/** Tilt and lean direction from the tool vector (pen top -> tip). */
export function tiltOf(nx: number, ny: number, nz: number) {
  const n = Math.hypot(nx, ny, nz) || 1;
  const tilt = Math.acos(Math.min(1, Math.max(-1, -nz / n))) * DEG;
  // the pen's top sits at -n from the tip: that is the direction it leans towards
  const az = Math.atan2(-ny, -nx) * DEG;
  return { tilt, azimuth: (az + 360) % 360 };
}

export interface StrokeSpan {
  stroke: number;
  order: number;
  start: number;
  end: number;
  /** Drawn length, mm. */
  length: number;
  /** First and last timeline segment of the stroke. */
  first: number;
  last: number;
}

/** Every stroke with its time window, in drawing order. */
export function strokeSpans(tl: Timeline): StrokeSpan[] {
  const out: StrokeSpan[] = [];
  tl.segments.forEach((s, k) => {
    if (!s.drawing) return;
    let cur = out[out.length - 1];
    if (!cur || cur.stroke !== s.to.stroke) {
      cur = { stroke: s.to.stroke, order: out.length + 1, start: s.start, end: s.start, length: 0, first: k, last: k };
      out.push(cur);
    }
    cur.end = s.start + s.duration;
    cur.last = k;
    cur.length += Math.hypot(s.to.x - s.from.x, s.to.y - s.from.y);
  });
  return out;
}

export function readPen(tl: Timeline, spans: readonly StrokeSpan[], t: number): PenReading | null {
  const pen = penAt(tl, t);
  if (!pen) return null;
  const k = Math.max(0, segmentAt(tl, t));
  const seg = tl.segments[k];
  const u = seg && seg.duration > 0 ? Math.min(1, Math.max(0, (t - seg.start) / seg.duration)) : 1;
  const speed = seg ? seg.from.speed + (seg.to.speed - seg.from.speed) * u : 0;
  const span = spans.find((s) => s.stroke === pen.stroke) ?? null;
  const { tilt, azimuth } = tiltOf(pen.nx, pen.ny, pen.nz);
  return {
    time: t,
    drawing: pen.drawing,
    stroke: pen.stroke,
    order: span?.order ?? 0,
    strokes: spans.length,
    point: pen.drawing && seg ? seg.to.i : -1,
    speed,
    pressure: pen.drawing ? Math.max(0, -pen.z) : 0,
    z: pen.z,
    tilt,
    azimuth,
    x: pen.x,
    y: pen.y,
    line: seg?.to.line ?? 1,
    strokeProgress: span && span.end > span.start ? Math.min(1, Math.max(0, (t - span.start) / (span.end - span.start))) : 0,
  };
}

export interface SeriesPoint {
  t: number;
  speed: number;
  pressure: number;
  tilt: number;
}

/** The predicted profile along one stroke, for the small graphs. */
export function strokeSeries(tl: Timeline, span: StrokeSpan): SeriesPoint[] {
  const pts: SeriesPoint[] = [];
  for (let k = span.first; k <= span.last; k++) {
    const s = tl.segments[k]!;
    const r = k === span.first ? s.from : s.to;
    const time = k === span.first ? s.start : s.start + s.duration;
    pts.push({ t: time, speed: r.speed, pressure: Math.max(0, -r.z), tilt: tiltOf(r.nx, r.ny, r.nz).tilt });
    if (k === span.first) {
      const r2 = s.to;
      pts.push({ t: s.start + s.duration, speed: r2.speed, pressure: Math.max(0, -r2.z), tilt: tiltOf(r2.nx, r2.ny, r2.nz).tilt });
    }
  }
  return pts;
}
