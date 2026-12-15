import { canReanalyse, isOutdated, reanalyse } from "./reanalyse";
import type { ProcessResult } from "./api";
import type { Project } from "./projects";
import { DEFAULT_CELL } from "./ur/plan";
import { houseA, houseB } from "../test/sample";

const photoProject = (over: Partial<Project> = {}): Project => ({
  id: "p1",
  owner: "bo",
  name: "IMG 2880",
  createdAt: "2026-12-08T10:00:00.000Z",
  source: "photo",
  csv: "old",
  csvPathOnly: "old-a",
  photo: "data:image/png;base64,iVBORw0KGgo=",
  robot: "UR10e",
  cell: DEFAULT_CELL,
  sheetMm: [297, 210],
  seen: { upload: true, hand: true },
  ...over,
});

const result = (over: Partial<ProcessResult> = {}): ProcessResult => ({
  strokes: 11,
  csv_model: houseB(),
  csv_path_only: houseA(),
  note: "",
  sheet_mm: [297, 210],
  fit: "sheet",
  tracer: "detail-2",
  widths: [null, 0.8, 0.9],
  order: "learned",
  ...over,
});

describe("reanalyse", () => {
  it("is offered only for photo projects that kept their photo and sheet", () => {
    expect(canReanalyse(photoProject())).toBe(true);
    expect(canReanalyse(photoProject({ source: "csv" }))).toBe(false);
    expect(canReanalyse(photoProject({ source: "sample" }))).toBe(false);
    expect(canReanalyse(photoProject({ photo: undefined }))).toBe(false);
    expect(canReanalyse(photoProject({ sheetMm: undefined }))).toBe(false);
  });

  it("calls a project outdated when the server traces with another version", () => {
    expect(isOutdated(photoProject({ tracer: "detail-1" }), "detail-2")).toBe(true); // traced by the previous version
    expect(isOutdated(photoProject({ tracer: "detail-2" }), "detail-2")).toBe(false);
    expect(isOutdated(photoProject(), undefined)).toBe(false); // server unknown: say nothing
  });

  it("sends the stored photo on the same sheet and replaces both robot files", async () => {
    const calls: [number, number, string][] = [];
    const next = await reanalyse(photoProject(), async (blob, w, h) => {
      calls.push([w, h, blob.type]);
      return result();
    });
    expect(calls).toEqual([[297, 210, "image/png"]]);
    expect(next.csv).toBe(houseB());
    expect(next.csvPathOnly).toBe(houseA());
    expect(next.tracer).toBe("detail-2");
    expect(next.order).toBe("learned");
    expect(next.widths).toHaveLength(3);
    expect(next.analysedAt).toBeTruthy();
    expect(next).toMatchObject({ id: "p1", name: "IMG 2880", seen: { upload: true, hand: true } }); // the rest is kept
  });

  it("keeps the drawing as it was when the new robot file is broken", async () => {
    const p = photoProject();
    await expect(reanalyse(p, async () => result({ csv_model: "nonsense" }))).rejects.toThrow(/kept as it was/);
    expect(p.csv).toBe("old");
  });

  it("refuses projects without a photo", async () => {
    await expect(reanalyse(photoProject({ source: "csv" }), async () => result())).rejects.toThrow(/from a photo/);
  });
});
