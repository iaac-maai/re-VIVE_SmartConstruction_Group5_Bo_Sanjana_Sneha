import { composeFrieze, parseStrokes, pathData, plotCells } from "./plot";

describe("pixel plotter", () => {
  it("reads one stroke per M from the traced SVG's path", () => {
    const svg = '<svg><path d="M10 10 L20 10 L20 20 M100 100 L110 100" stroke="#fff"/></svg>';
    const strokes = parseStrokes(pathData(svg));
    expect(strokes).toHaveLength(2);
    expect(strokes[0]).toEqual([
      [10, 10],
      [20, 10],
      [20, 20],
    ]);
  });

  it("turns strokes into gap-free cells, in order, inside the grid", () => {
    const cells = plotCells([[[0, 105], [297, 105]]], 99, 70); // across the middle of the sheet
    const xs = cells.map((c) => c.x);
    expect(xs[0]).toBe(0);
    expect(xs[xs.length - 1]).toBe(98);
    for (let i = 1; i < xs.length; i++) expect(xs[i]! - xs[i - 1]!).toBeLessThanOrEqual(1);
    cells.forEach((c) => expect(c.stroke).toBe(0));
  });

  it("composes a frieze inside its width, the same for the same seed", () => {
    // dense strokes, as the traced drawings are: a point every 1 mm
    const a: [number, number][][] = [Array.from({ length: 280 }, (_, i) => [10 + i, 10 + i * 0.7] as [number, number])];
    const b: [number, number][][] = [Array.from({ length: 210 }, (_, i) => [150, i] as [number, number])];
    const f = composeFrieze([a, b], 900, 7);
    expect(f.length).toBeGreaterThan(0);
    f.flat().forEach(([x, y]) => {
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThanOrEqual(900);
      expect(y).toBeGreaterThanOrEqual(0);
      expect(y).toBeLessThanOrEqual(210);
    });
    expect(composeFrieze([a, b], 900, 7)).toEqual(f);
  });
});
