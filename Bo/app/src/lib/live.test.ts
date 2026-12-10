import { describe, expect, it } from "vitest";
import { buildExport, exportName } from "./exportCsv";
import { readPen, strokeSeries, strokeSpans, tiltOf } from "./live";
import { parseRobotCsv } from "./robotCsv";
import { buildTimeline } from "./timeline";
import { houseB } from "../test/sample";

describe("tiltOf", () => {
  it("is 0 for a vertical pen", () => {
    expect(tiltOf(0, 0, -1).tilt).toBeCloseTo(0, 6);
  });
  it("leans towards -n: a pen whose tip vector points +x leans towards -x (180°)", () => {
    const s = Math.SQRT1_2;
    const r = tiltOf(s, 0, -s);
    expect(r.tilt).toBeCloseTo(45, 6);
    expect(r.azimuth).toBeCloseTo(180, 6);
  });
});

describe("house sample", () => {
  const rows = parseRobotCsv(houseB()).rows;
  const tl = buildTimeline(rows);
  const spans = strokeSpans(tl);

  it("finds every drawn stroke in order, without overlaps", () => {
    expect(spans.length).toBe(tl.strokes);
    spans.forEach((s, k) => {
      expect(s.order).toBe(k + 1);
      expect(s.end).toBeGreaterThan(s.start);
      if (k) expect(s.start).toBeGreaterThanOrEqual(spans[k - 1]!.end);
    });
    const drawn = spans.reduce((a, s) => a + s.length, 0);
    expect(drawn).toBeCloseTo(tl.drawLength, 6);
  });

  it("reads the file's own values at a row", () => {
    const s = spans[1]!;
    const seg = tl.segments[s.first + 3]!;
    const r = readPen(tl, spans, seg.start + seg.duration * 0.999)!;
    expect(r.drawing).toBe(true);
    expect(r.order).toBe(2);
    expect(r.speed).toBeCloseTo(seg.to.speed, 0);
    expect(r.pressure).toBeCloseTo(-seg.to.z, 1);
    expect(r.tilt).toBeCloseTo(tiltOf(seg.to.nx, seg.to.ny, seg.to.nz).tilt, 0);
  });

  it("has no pressure while the pen is lifted", () => {
    const travel = tl.segments.findIndex((g) => !g.drawing && g.duration > 0);
    const g = tl.segments[travel]!;
    const r = readPen(tl, spans, g.start + g.duration / 2)!;
    expect(r.drawing).toBe(false);
    expect(r.pressure).toBe(0);
  });

  it("builds a profile for every stroke", () => {
    for (const s of spans) {
      const pts = strokeSeries(tl, s);
      expect(pts.length).toBe(s.last - s.first + 2);
      expect(pts[0]!.t).toBeCloseTo(s.start, 9);
      expect(pts[pts.length - 1]!.t).toBeCloseTo(s.end, 9);
    }
  });

  it("exports the same rows, and a dry run only lifts z", () => {
    const same = parseRobotCsv(buildExport(rows, { liftMm: 0 }));
    expect(same.errors).toEqual([]);
    expect(same.rows.length).toBe(rows.length);
    const dry = parseRobotCsv(buildExport(rows, { liftMm: 30 })).rows;
    dry.forEach((r, k) => {
      const o = rows[k]!;
      expect(r.z).toBeCloseTo(o.z + 30, 4);
      expect([r.x, r.y, r.nx, r.speed, r.t]).toEqual([o.x, o.y, o.nx, o.speed, o.t]);
    });
    expect(Math.min(...dry.map((r) => r.z))).toBeGreaterThan(0);
  });

  it("names exports safely", () => {
    expect(exportName("House (sample)", { liftMm: 0 }, "model")).toBe("House_sample_model_robot.csv");
    expect(exportName("  ", { liftMm: 30 }, "path-only")).toBe("drawing_path-only_dryrun30mm_robot.csv");
  });
});
