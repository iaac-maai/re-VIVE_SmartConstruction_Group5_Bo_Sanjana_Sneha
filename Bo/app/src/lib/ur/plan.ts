import type { RobotRow } from "../robotCsv";
import type { Timeline } from "../timeline";
import { closest, inverse, type Joints } from "./kinematics";
import { cross, fromAxes, mul, normalize, rotZ, translate, type Mat4, type Vec3 } from "./math";
import type { URModel } from "./models";

/**
 * The robot cell: where the drawing board sits relative to the robot base, and how long the pen
 * holder is. All in the robot's DH base frame (z up), metres and radians.
 *
 * Note for later export to URScript: the controller's "base" frame is the DH base frame turned
 * 180° about z. The planner works in DH; a converter must apply that turn.
 */
export interface Cell {
  /** Board origin (the CSV's x = y = 0) in the base frame, m. */
  boardOrigin: Vec3;
  /** Board rotation about the base z axis, rad. */
  boardYaw: number;
  /** Pen tip distance from the tool flange along the flange z axis, m. */
  toolLength: number;
}

/**
 * The default cell, set for the UR10e (the lab's arm): the board 500 mm out and 200 mm to the side.
 * Every example is in reach there with no arm flips, and the shoulder and elbow (120°/s on the UR10e)
 * have to hurry less often than with the board close in.
 */
export const DEFAULT_CELL: Cell = { boardOrigin: [0.5, -0.2, 0], boardYaw: 0, toolLength: 0.15 };

/** Where the board sat when the app defaulted to a UR5e. */
export const UR5E_CELL: Cell = { boardOrigin: [0.3, -0.1, 0], boardYaw: 0, toolLength: 0.15 };

/** A reasonable "ready" pose above the board, the start for choosing IK branches. */
export const HOME: Joints = [0, -Math.PI / 2, Math.PI / 2, -Math.PI / 2, -Math.PI / 2, 0];

export function boardFrame(cell: Cell): Mat4 {
  const [x, y, z] = cell.boardOrigin;
  return mul(translate(x, y, z), rotZ(cell.boardYaw));
}

/** Flange pose that puts the pen tip on a CSV row, pen axis along the row's tool direction. */
export function flangeTarget(cell: Cell, row: RobotRow): Mat4 {
  const B = boardFrame(cell);
  const r = (v: Vec3): Vec3 => [
    B[0]! * v[0] + B[1]! * v[1] + B[2]! * v[2],
    B[4]! * v[0] + B[5]! * v[1] + B[6]! * v[2],
    B[8]! * v[0] + B[9]! * v[1] + B[10]! * v[2],
  ];
  const local = r([row.x / 1000, row.y / 1000, row.z / 1000]);
  const tip: Vec3 = [B[3]! + local[0], B[7]! + local[1], B[11]! + local[2]];
  const z = normalize(r([row.nx, row.ny, row.nz]));
  // keep the flange x axis as close as possible to the board's x axis: no needless wrist spin
  const ref = r([1, 0, 0]);
  const along = ref[0] * z[0] + ref[1] * z[1] + ref[2] * z[2];
  const x = normalize([ref[0] - along * z[0], ref[1] - along * z[1], ref[2] - along * z[2]]);
  const y = cross(z, x);
  const flange: Vec3 = [tip[0] - z[0] * cell.toolLength, tip[1] - z[1] * cell.toolLength, tip[2] - z[2] * cell.toolLength];
  return fromAxes(x, y, z, flange);
}

export type IssueKind = "unreachable" | "wrist-singular" | "elbow-stretched" | "joint-speed" | "flip";

export interface PlanIssue {
  kind: IssueKind;
  /** Row index in the timeline's rows. */
  row: number;
  /** Line in the CSV, for the user. */
  line: number;
  detail: string;
}

export interface JointPlan {
  model: URModel;
  cell: Cell;
  /** Joints at every row; null where the row is out of reach. */
  joints: (Joints | null)[];
  issues: PlanIssue[];
  /** Highest joint speed needed anywhere, as a fraction of that joint's limit. */
  peakSpeedRatio: number;
  ok: boolean;
}

const WRIST_MARGIN = 0.05; // |sin θ5| below this: close to the wrist singularity
const ELBOW_MARGIN = 0.05; // |sin θ3| below this: arm almost straight
const FLIP = Math.PI / 2; // a joint turning more than 90° between two neighbouring targets

export function planJoints(model: URModel, cell: Cell, tl: Timeline, start: Joints = HOME): JointPlan {
  const joints: (Joints | null)[] = [];
  const issues: PlanIssue[] = [];
  let prev = start;
  tl.rows.forEach((row, k) => {
    const sol = closest(inverse(model, flangeTarget(cell, row)), prev);
    if (!sol) {
      joints.push(null);
      issues.push({ kind: "unreachable", row: k, line: row.line, detail: `(${row.x.toFixed(1)}, ${row.y.toFixed(1)}) mm is out of reach` });
      return;
    }
    if (sol.wristMargin < WRIST_MARGIN) {
      issues.push({ kind: "wrist-singular", row: k, line: row.line, detail: "wrist joints 4 and 6 line up" });
    }
    if (sol.elbowMargin < ELBOW_MARGIN) {
      issues.push({ kind: "elbow-stretched", row: k, line: row.line, detail: "arm almost fully stretched" });
    }
    joints.push(sol.q);
    prev = sol.q;
  });

  let peak = 0;
  tl.segments.forEach((seg, k) => {
    const a = joints[k];
    const b = joints[k + 1];
    if (!a || !b) return;
    for (let j = 0; j < 6; j++) {
      const dq = Math.abs(b[j]! - a[j]!);
      if (dq > FLIP) {
        issues.push({ kind: "flip", row: k + 1, line: seg.to.line, detail: `joint ${j + 1} turns ${((dq * 180) / Math.PI).toFixed(0)}° between two targets` });
      }
      if (seg.duration > 0) {
        const ratio = dq / seg.duration / model.maxJointSpeed[j]!;
        peak = Math.max(peak, ratio);
        if (ratio > 1) {
          issues.push({ kind: "joint-speed", row: k + 1, line: seg.to.line, detail: `joint ${j + 1} would need ${(ratio * 100).toFixed(0)}% of its speed limit` });
        }
      }
    }
  });

  return { model, cell, joints, issues, peakSpeedRatio: peak, ok: issues.length === 0 };
}

/** Joints at time t: linear in joint space between the two rows (display only). */
export function jointsAt(plan: JointPlan, segment: number, u: number): Joints | null {
  if (segment < 0) return plan.joints[0] ?? null;
  const a = plan.joints[segment];
  const b = plan.joints[segment + 1];
  if (!a || !b) return a ?? b ?? null;
  return a.map((v, j) => v + (b[j]! - v) * u) as Joints;
}
