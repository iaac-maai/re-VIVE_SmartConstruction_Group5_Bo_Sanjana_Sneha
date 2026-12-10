import { maskToStrokes, orderStrokes, pathOnlyCsv, resample, thin, traceSkeleton, type Pt } from "./browserTrace";
import { parseRobotCsv } from "./robotCsv";

/** A w × h mask with thick ink where `ink(x, y)` is true. */
const mask = (w: number, h: number, ink: (x: number, y: number) => boolean) => {
  const m = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (ink(x, y)) m[y * w + x] = 1;
  return m;
};

describe("browser tracing", () => {
  it("thins a thick bar to a one-pixel line and follows it end to end", () => {
    const m = mask(60, 20, (x, y) => x >= 5 && x < 55 && y >= 8 && y < 13);
    const lines = traceSkeleton(thin(m, 60, 20), 60, 20);
    expect(lines).toHaveLength(1);
    const xs = lines[0]!.map((p) => p[0]);
    expect(Math.min(...xs)).toBeLessThan(10);
    expect(Math.max(...xs)).toBeGreaterThan(50);
  });

  it("turns two separate marks into two strokes in sheet mm, y up", () => {
    // 0.5 mm cells on a 30 × 10 mm sheet: a line across the top and one across the bottom
    const m = mask(60, 20, (x, y) => x >= 4 && x < 56 && ((y >= 2 && y < 5) || (y >= 15 && y < 18)));
    const strokes = maskToStrokes(m, 60, 20, 10);
    expect(strokes).toHaveLength(2);
    // the top line (high y on a y-up sheet) is drawn first
    expect(strokes[0]![0]![1]).toBeGreaterThan(strokes[1]![0]![1]);
  });

  it("keeps robot targets at most 2 mm apart", () => {
    const pts = resample([[0, 0], [10, 0], [10, 7]]);
    for (let k = 1; k < pts.length; k++) expect(Math.hypot(pts[k]![0] - pts[k - 1]![0], pts[k]![1] - pts[k - 1]![1])).toBeLessThanOrEqual(2.0001);
    expect(pts[pts.length - 1]).toEqual([10, 7]);
  });

  it("starts with the nearest end each time", () => {
    const a: Pt[] = [[0, 100], [10, 100]];
    const b: Pt[] = [[30, 100], [12, 100]]; // drawn backwards: its near end is last
    const order = orderStrokes([b, a]);
    expect(order[0]).toEqual(a);
    expect(order[1]![0]).toEqual([12, 100]);
  });

  it("writes a robot file the app's strict parser accepts", () => {
    const csv = pathOnlyCsv([
      [[0, 0], [2, 0], [4, 0]],
      [[10, 10], [10, 12]],
    ]);
    const res = parseRobotCsv(csv);
    expect(res.errors).toEqual([]);
    expect(res.rows.filter((r) => r.kind === "travel")).toHaveLength(4); // 2 per stroke, as the pipeline
    expect(res.rows.filter((r) => r.kind === "draw")).toHaveLength(5);
  });
});
