import { inkWidthMm, rowWidthMm } from "./inkWidth";
import { parseRobotCsv } from "./robotCsv";
import { houseB } from "../test/sample";

describe("rowWidthMm", () => {
  it("uses the photo's width for the row, by its line in the file", () => {
    const rows = parseRobotCsv(houseB()).rows;
    const widths = rows.map((r) => (r.kind === "draw" ? 0.5 + r.line / 10000 : null));
    for (const r of rows.filter((r) => r.kind === "draw").slice(0, 20)) expect(rowWidthMm(r, widths)).toBeCloseTo(0.5 + r.line / 10000);
  });

  it("falls back to the pressure without a photo width", () => {
    expect(rowWidthMm({ line: 5, z: -2 })).toBeCloseTo(inkWidthMm(2));
    expect(rowWidthMm({ line: 5, z: -2 }, [null, null, null, null])).toBeCloseTo(inkWidthMm(2));
    expect(inkWidthMm(0)).toBeCloseTo(0.7);
    expect(inkWidthMm(10)).toBeCloseTo(0.7 + 0.45 * 4); // capped
  });
});
