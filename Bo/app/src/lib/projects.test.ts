import { describe, expect, it } from "vitest";
import { upgrade, type Project } from "./projects";
import { DEFAULT_CELL, UR5E_CELL } from "./ur/plan";

const p = (over: Partial<Project>): Project => ({
  id: "p",
  owner: "bo",
  name: "Room",
  createdAt: "2026-12-10T10:00:00.000Z",
  source: "sample",
  csv: "",
  robot: "UR5e",
  cell: UR5E_CELL,
  ...over,
});

describe("upgrade", () => {
  it("moves a drawing saved on the old UR5e default onto the UR10e", () => {
    const u = upgrade(p({}));
    expect(u.robot).toBe("UR10e");
    expect(u.cell).toEqual(DEFAULT_CELL);
  });

  it("keeps the pen length the user set", () => {
    expect(upgrade(p({ cell: { ...UR5E_CELL, toolLength: 0.2 } })).cell.toolLength).toBe(0.2);
  });

  it("leaves a board the user moved, and any other robot, alone", () => {
    const moved = p({ cell: { ...UR5E_CELL, boardOrigin: [0.35, -0.1, 0] } });
    expect(upgrade(moved)).toBe(moved);
    const ur3 = p({ robot: "UR3e" });
    expect(upgrade(ur3)).toBe(ur3);
  });
});
