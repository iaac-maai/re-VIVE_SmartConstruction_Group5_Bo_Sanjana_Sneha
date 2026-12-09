import { parseRobotCsv } from "./robotCsv";
import { buildTimeline, penAt, segmentAt } from "./timeline";
import { houseB } from "../test/sample";

const tl = () => buildTimeline(parseRobotCsv(houseB()).rows);

describe("timeline", () => {
  it("covers every row with one segment between neighbours", () => {
    const t = tl();
    expect(t.segments).toHaveLength(t.rows.length - 1);
    expect(t.duration).toBeCloseTo(t.drawTime + t.travelTime, 9);
    expect(t.drawTime).toBeGreaterThan(0);
    expect(t.travelTime).toBeGreaterThan(0);
  });

  it("uses the predicted stroke times inside a stroke", () => {
    const t = tl();
    const first = t.segments[1]!; // row 1 -> row 2: draw -> draw in stroke 0
    expect(first.drawing).toBe(true);
    expect(first.duration).toBeCloseTo(first.to.t! - first.from.t!, 9);
  });

  it("times pen-up moves as distance / speed", () => {
    const t = tl();
    const lower = t.segments[0]!; // hover -> first touch
    expect(lower.drawing).toBe(false);
    const d = Math.hypot(lower.to.x - lower.from.x, lower.to.y - lower.from.y, lower.to.z - lower.from.z);
    expect(lower.duration).toBeCloseTo(d / lower.to.speed, 9);
  });

  it("finds the right segment and interpolates the pen", () => {
    const t = tl();
    const s = t.segments[40]!;
    const mid = s.start + s.duration / 2;
    expect(segmentAt(t, mid)).toBe(40);
    const p = penAt(t, mid)!;
    expect(p.x).toBeCloseTo((s.from.x + s.to.x) / 2, 6);
    expect(Math.hypot(p.nx, p.ny, p.nz)).toBeCloseTo(1, 9);
    expect(segmentAt(t, -1)).toBe(0);
    expect(segmentAt(t, t.duration + 1)).toBe(t.segments.length - 1);
  });

  it("counts the strokes in the file", () => {
    const t = tl();
    expect(t.strokes).toBe(new Set(t.rows.filter((r) => r.kind === "draw").map((r) => r.stroke)).size);
  });
});
