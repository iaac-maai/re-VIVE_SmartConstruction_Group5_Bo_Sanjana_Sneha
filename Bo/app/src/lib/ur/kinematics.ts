import { ALPHA, type URModel } from "./models";
import { apply, column, invRigid, mul, position, type Mat4 } from "./math";

export type Joints = [number, number, number, number, number, number];

/** Standard DH link transform A_i(θ) = Rz(θ)·Tz(d)·Tx(a)·Rx(α). */
export function dh(theta: number, d: number, a: number, alpha: number): Mat4 {
  const ct = Math.cos(theta);
  const st = Math.sin(theta);
  const ca = Math.cos(alpha);
  const sa = Math.sin(alpha);
  return [ct, -st * ca, st * sa, a * ct, st, ct * ca, -ct * sa, a * st, 0, sa, ca, d, 0, 0, 0, 1];
}

/** Link transforms: frames[0] = base, frames[k] = frame of joint k's output link (k = 1..6). */
export function linkFrames(model: URModel, q: Joints): Mat4[] {
  // DH table for UR: a_{i} belongs to link i (a2 on link 2, a3 on link 3).
  const d = [model.d1, 0, 0, model.d4, model.d5, model.d6];
  const a = [0, model.a2, model.a3, 0, 0, 0];
  const frames: Mat4[] = [[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]];
  let T = frames[0]!;
  for (let k = 0; k < 6; k++) {
    T = mul(T, dh(q[k]!, d[k]!, a[k]!, ALPHA[k]!));
    frames.push(T);
  }
  return frames;
}

/** Flange pose in the robot base frame. */
export function forward(model: URModel, q: Joints): Mat4 {
  return linkFrames(model, q)[6]!;
}

export interface IKSolution {
  q: Joints;
  /** |sin θ5| — near 0 means the wrist is singular (joints 4 and 6 line up). */
  wristMargin: number;
  /** |sin θ3| — near 0 means the elbow is fully stretched or folded. */
  elbowMargin: number;
}

const wrap = (x: number) => Math.atan2(Math.sin(x), Math.cos(x));

/**
 * Closed-form inverse kinematics for UR arms (the classic 8-solution method for a spherical-offset
 * wrist; see Hawkins, "Analytic Inverse Kinematics for the Universal Robots UR-5/UR-10 Arms", 2013).
 * Returns every valid solution, angles wrapped to (-π, π]. Empty when the pose is out of reach.
 */
export function inverse(model: URModel, T06: Mat4): IKSolution[] {
  const { d1, a2, a3, d4, d5, d6 } = model;
  const out: IKSolution[] = [];
  const eps = 1e-9;

  // θ1 — from the wrist-centre (frame 5 origin) projected on the base plane
  const p05 = apply(T06, [0, 0, -d6]);
  const R = Math.hypot(p05[0], p05[1]);
  if (R < Math.abs(d4)) return out;
  const phi1 = Math.atan2(p05[1], p05[0]);
  const phi2 = Math.acos(d4 / R);
  const p06 = position(T06);

  for (const s1sign of [1, -1]) {
    const t1 = wrap(phi1 + s1sign * phi2 + Math.PI / 2);
    const c1 = Math.cos(t1);
    const s1 = Math.sin(t1);

    // θ5
    const arg5 = (p06[0] * s1 - p06[1] * c1 - d4) / d6;
    if (Math.abs(arg5) > 1 + 1e-9) continue;
    const base5 = Math.acos(Math.max(-1, Math.min(1, arg5)));

    for (const s5sign of [1, -1]) {
      const t5 = s5sign * base5;
      const s5 = Math.sin(t5);

      // θ6 — undefined when the wrist is singular; keep 0 there (the planner then holds the last value)
      const T60 = invRigid(T06);
      const X60 = column(T60, 0);
      const Y60 = column(T60, 1);
      let t6 = 0;
      if (Math.abs(s5) > eps) {
        t6 = Math.atan2((-X60[1] * s1 + Y60[1] * c1) / s5, (X60[0] * s1 - Y60[0] * c1) / s5);
      }

      // θ2, θ3 — planar two-link problem in frame 1
      const T01 = dh(t1, d1, 0, ALPHA[0]);
      const T45 = dh(t5, d5, 0, ALPHA[4]);
      const T56 = dh(t6, d6, 0, ALPHA[5]);
      const T14 = mul(mul(invRigid(T01), T06), invRigid(mul(T45, T56)));
      const P13 = apply(T14, [0, -d4, 0]);
      const L = Math.hypot(P13[0], P13[1], P13[2]);
      const c3 = (L * L - a2 * a2 - a3 * a3) / (2 * a2 * a3);
      if (Math.abs(c3) > 1 + 1e-9) continue;
      const base3 = Math.acos(Math.max(-1, Math.min(1, c3)));

      for (const s3sign of [1, -1]) {
        const t3 = s3sign * base3;
        const t2 = wrap(-Math.atan2(P13[1], -P13[0]) + Math.asin(Math.max(-1, Math.min(1, (a3 * Math.sin(t3)) / L))));

        // θ4
        const T12 = dh(t2, 0, a2, ALPHA[1]);
        const T23 = dh(t3, 0, a3, ALPHA[2]);
        const T34 = mul(invRigid(mul(T12, T23)), T14);
        const t4 = Math.atan2(T34[4]!, T34[0]!);

        out.push({
          q: [t1, t2, wrap(t3), wrap(t4), wrap(t5), wrap(t6)],
          wristMargin: Math.abs(s5),
          elbowMargin: Math.abs(Math.sin(t3)),
        });
      }
    }
  }
  return out;
}

/**
 * Of all solutions, the one closest to the previous joints, with each joint moved by ±2π where
 * that is nearer and still inside ±2π. This is what keeps the simulated arm from flipping.
 */
export function closest(solutions: IKSolution[], prev: Joints, limit = 2 * Math.PI): IKSolution | null {
  let best: IKSolution | null = null;
  let bestCost = Infinity;
  for (const s of solutions) {
    const q = s.q.map((v, k) => {
      const p = prev[k]!;
      let candidate = v;
      for (const shift of [-2 * Math.PI, 2 * Math.PI]) {
        const w = v + shift;
        if (Math.abs(w) <= limit && Math.abs(w - p) < Math.abs(candidate - p)) candidate = w;
      }
      return candidate;
    }) as Joints;
    if (q.some((v) => Math.abs(v) > limit)) continue;
    // weight the big joints more: moving the base costs more than turning the wrist
    const w = [3, 3, 2, 1, 1, 1];
    const cost = q.reduce((acc, v, k) => acc + w[k]! * (v - prev[k]!) ** 2, 0);
    if (cost < bestCost) {
      bestCost = cost;
      best = { ...s, q };
    }
  }
  return best;
}
