/** 4×4 homogeneous transforms, row-major: m[r * 4 + c]. Units: metres and radians. */
export type Mat4 = number[];
export type Vec3 = [number, number, number];

export const identity = (): Mat4 => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

export function mul(a: Mat4, b: Mat4): Mat4 {
  const out = new Array<number>(16).fill(0);
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 4; c++) {
      let s = 0;
      for (let k = 0; k < 4; k++) s += a[r * 4 + k]! * b[k * 4 + c]!;
      out[r * 4 + c] = s;
    }
  }
  return out;
}

/** Inverse of a rigid transform (rotation + translation). */
export function invRigid(m: Mat4): Mat4 {
  const r = (i: number, j: number) => m[i * 4 + j]!;
  const tx = m[3]!;
  const ty = m[7]!;
  const tz = m[11]!;
  return [
    r(0, 0), r(1, 0), r(2, 0), -(r(0, 0) * tx + r(1, 0) * ty + r(2, 0) * tz),
    r(0, 1), r(1, 1), r(2, 1), -(r(0, 1) * tx + r(1, 1) * ty + r(2, 1) * tz),
    r(0, 2), r(1, 2), r(2, 2), -(r(0, 2) * tx + r(1, 2) * ty + r(2, 2) * tz),
    0, 0, 0, 1,
  ];
}

export function apply(m: Mat4, p: Vec3): Vec3 {
  return [
    m[0]! * p[0] + m[1]! * p[1] + m[2]! * p[2] + m[3]!,
    m[4]! * p[0] + m[5]! * p[1] + m[6]! * p[2] + m[7]!,
    m[8]! * p[0] + m[9]! * p[1] + m[10]! * p[2] + m[11]!,
  ];
}

export const position = (m: Mat4): Vec3 => [m[3]!, m[7]!, m[11]!];
export const column = (m: Mat4, c: number): Vec3 => [m[c]!, m[4 + c]!, m[8 + c]!];

export function fromAxes(x: Vec3, y: Vec3, z: Vec3, p: Vec3): Mat4 {
  return [x[0], y[0], z[0], p[0], x[1], y[1], z[1], p[1], x[2], y[2], z[2], p[2], 0, 0, 0, 1];
}

export const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a: Vec3, b: Vec3): Vec3 => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
export function normalize(v: Vec3): Vec3 {
  const n = Math.hypot(v[0], v[1], v[2]);
  if (n === 0) throw new Error("cannot normalize a zero vector");
  return [v[0] / n, v[1] / n, v[2] / n];
}

export const rotZ = (a: number): Mat4 => {
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [c, -s, 0, 0, s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
};
export const translate = (x: number, y: number, z: number): Mat4 => [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z, 0, 0, 0, 1];

/** Largest absolute difference between two transforms (rotation entries + translation in m). */
export function maxDiff(a: Mat4, b: Mat4): number {
  let d = 0;
  for (let k = 0; k < 12; k++) d = Math.max(d, Math.abs(a[k]! - b[k]!));
  return d;
}
