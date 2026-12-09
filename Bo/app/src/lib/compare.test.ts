import { describe, expect, it } from "vitest";
import { compare, distanceTo, inkMask, pathMask, placeOnSheet } from "./compare";
import type { RobotRow } from "./robotCsv";

const row = (stroke: number, x: number, y: number, kind: "draw" | "travel" = "draw") =>
  ({ stroke, i: 0, kind, x, y, z: -0.5, nx: 0, ny: 0, nz: -1, speed: 100, t: null, line: 0 }) as unknown as RobotRow;

describe("compare", () => {
  it("places a photo of the sheet's shape edge to edge, others fitted and centred", () => {
    expect(placeOnSheet(2000, 1414, 297, 210)).toEqual({ x: 0, y: 0, w: 297, h: 210 });
    const r = placeOnSheet(1000, 1000, 297, 210);
    expect(r.h).toBeCloseTo(210);
    expect(r.x).toBeCloseTo((297 - 210) / 2);
  });

  it("measures exact distances", () => {
    const m = new Uint8Array(25);
    m[12] = 1; // centre of 5x5
    const d = distanceTo(m, 5, 5);
    expect(d[12]).toBe(0);
    expect(d[0]).toBeCloseTo(Math.hypot(2, 2));
    expect(d[14]).toBeCloseTo(2);
  });

  it("finds a dark line on uneven paper", () => {
    const w = 80;
    const h = 80;
    const v = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) v[y * w + x] = 0.95 - x * 0.001; // light falls off to the right (8 % over 2 cm)
    for (let x = 5; x < 75; x++) v[40 * w + x] = 0.3;
    const ink = inkMask(v, w, h, 0.25);
    expect(ink[40 * w + 40]).toBe(1);
    expect(ink.reduce((a, b) => a + b, 0)).toBe(70);
  });

  it("scores a path on the ink as full, a path beside it as missing", () => {
    const w = 120;
    const h = 40;
    const cell = 0.25;
    const ink = new Uint8Array(w * h);
    for (let x = 10; x < 110; x++) ink[20 * w + x] = 1; // a line at y = 5 mm from the top
    const sheetH = h * cell;
    const on = pathMask([row(0, 10 * cell, sheetH - 20.5 * cell), row(0, 110 * cell, sheetH - 20.5 * cell)], sheetH, w, h, cell);
    const good = compare(ink, on, w, h, cell, 1);
    expect(good.coverage).toBeGreaterThan(0.95);
    expect(good.precision).toBeGreaterThan(0.95);
    expect(good.meanMm).toBeLessThan(0.3);

    const off = pathMask([row(0, 10 * cell, sheetH - 35.5 * cell), row(0, 110 * cell, sheetH - 35.5 * cell)], sheetH, w, h, cell); // 3.75 mm away
    const bad = compare(ink, off, w, h, cell, 1);
    expect(bad.coverage).toBe(0);
    expect(bad.precision).toBe(0);
    expect(bad.meanMm).toBeCloseTo(3.75, 1);
  });

  it("does not join separate strokes", () => {
    const w = 40;
    const h = 40;
    const m = pathMask([row(0, 1, 9), row(1, 9, 1, "travel"), row(1, 9, 1)], 10, w, h, 0.25);
    expect(m[Math.floor((10 - 5) / 0.25) * w + Math.floor(5 / 0.25)]).toBe(0); // nothing drawn halfway
  });
});
