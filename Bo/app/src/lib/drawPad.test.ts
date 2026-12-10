import { padStats, thin, toCsv, toRows, type PadPoint } from "./drawPad";

// a straight 20 mm line drawn in 0.2 s: 100 mm/s, a point every 0.5 mm
const line: PadPoint[] = Array.from({ length: 41 }, (_, i) => ({ x: 10 + i * 0.5, y: 50, t: i * 0.005 }));

describe("draw pad → robot rows", () => {
  it("keeps targets 2 mm apart, and the last point", () => {
    const t = thin(line);
    expect(t.length).toBe(11);
    expect(t[t.length - 1]).toBe(line[line.length - 1]);
  });

  it("writes a travel row, then draw rows at the hand's speed", () => {
    const rows = toRows([line]);
    expect(rows[0]).toMatchObject({ kind: "travel", i: -1, z: 20 });
    const draws = rows.filter((r) => r.kind === "draw");
    expect(draws).toHaveLength(11);
    draws.forEach((r) => expect(r.speed).toBeCloseTo(100, 5));
    expect(draws[0]!.t).toBe(0);
  });

  it("skips a tap (one point) and numbers strokes without gaps", () => {
    const rows = toRows([[{ x: 1, y: 1, t: 0 }], line]);
    expect(rows[0]!.stroke).toBe(0);
    expect(toCsv(rows).split("\n")[0]).toBe("stroke,i,kind,x,y,z,speed_mm_s,t_s");
  });

  it("measures length and average speed", () => {
    const s = padStats([line]);
    expect(s.targets).toBe(11);
    expect(s.lengthMm).toBeCloseTo(20, 5);
    expect(s.speed).toBeCloseTo(100, 5);
  });
});
