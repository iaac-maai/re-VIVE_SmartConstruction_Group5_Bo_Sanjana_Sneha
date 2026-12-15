import { parseRobotCsv } from "../robotCsv";
import { buildTimeline } from "../timeline";
import { forward } from "./kinematics";
import { position } from "./math";
import { UR_MODELS } from "./models";
import { DEFAULT_CELL, UR5E_CELL, flangeTarget, planJoints } from "./plan";
import { houseB } from "../../test/sample";

describe("planJoints on the house drawing", () => {
  const tl = buildTimeline(parseRobotCsv(houseB()).rows);
  const plan = planJoints(UR_MODELS.UR10e, DEFAULT_CELL, tl);

  it("reaches every target in the default cell", () => {
    expect(plan.issues.filter((i) => i.kind === "unreachable")).toEqual([]);
    expect(plan.joints.every((q) => q !== null)).toBe(true);
  });

  it("puts the flange where the pen needs it", () => {
    tl.rows.forEach((row, k) => {
      const want = position(flangeTarget(DEFAULT_CELL, row));
      const got = position(forward(UR_MODELS.UR10e, plan.joints[k]!));
      want.forEach((v, j) => expect(Math.abs(v - got[j]!)).toBeLessThan(1e-6));
    });
  });

  it("does not flip the arm between neighbouring targets", () => {
    expect(plan.issues.filter((i) => i.kind === "flip")).toEqual([]);
  });

  it("flags targets out of reach when the board is too far", () => {
    const far = planJoints(UR_MODELS.UR10e, { ...DEFAULT_CELL, boardOrigin: [2, 0, 0] }, tl);
    expect(far.ok).toBe(false);
    expect(far.issues[0]?.kind).toBe("unreachable");
  });

  it("still fits a UR5e with the board where it used to be", () => {
    const small = planJoints(UR_MODELS.UR5e, UR5E_CELL, tl);
    expect(small.issues.filter((i) => i.kind === "unreachable" || i.kind === "flip")).toEqual([]);
  });
});
