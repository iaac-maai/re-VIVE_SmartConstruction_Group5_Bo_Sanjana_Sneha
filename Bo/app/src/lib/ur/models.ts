/**
 * Universal Robots e-Series, standard Denavit–Hartenberg parameters as published by
 * Universal Robots ("DH parameters for calculations of kinematics and dynamics").
 * Lengths in metres. alpha is the same for every UR arm.
 *
 * Joint speed limits from the e-Series technical specifications (deg/s).
 * Check the exact arm in the lab before trusting a "within limits" result.
 */
export interface URModel {
  id: "UR3e" | "UR5e" | "UR10e";
  label: string;
  d1: number;
  a2: number;
  a3: number;
  d4: number;
  d5: number;
  d6: number;
  /** Nominal reach, m (spec sheet). */
  reach: number;
  /** Max joint speed per joint, rad/s. */
  maxJointSpeed: [number, number, number, number, number, number];
}

const deg = (d: number) => (d * Math.PI) / 180;

export const ALPHA = [Math.PI / 2, 0, 0, Math.PI / 2, -Math.PI / 2, 0] as const;

export const UR_MODELS: Record<URModel["id"], URModel> = {
  UR3e: {
    id: "UR3e",
    label: "UR3e",
    d1: 0.15185,
    a2: -0.24355,
    a3: -0.2132,
    d4: 0.13105,
    d5: 0.08535,
    d6: 0.0921,
    reach: 0.5,
    maxJointSpeed: [deg(180), deg(180), deg(180), deg(360), deg(360), deg(360)],
  },
  UR5e: {
    id: "UR5e",
    label: "UR5e",
    d1: 0.1625,
    a2: -0.425,
    a3: -0.3922,
    d4: 0.1333,
    d5: 0.0997,
    d6: 0.0996,
    reach: 0.85,
    maxJointSpeed: [deg(180), deg(180), deg(180), deg(180), deg(180), deg(180)],
  },
  UR10e: {
    id: "UR10e",
    label: "UR10e",
    d1: 0.1807,
    a2: -0.6127,
    a3: -0.57155,
    d4: 0.17415,
    d5: 0.11985,
    d6: 0.11655,
    reach: 1.3,
    maxJointSpeed: [deg(120), deg(120), deg(180), deg(180), deg(180), deg(180)],
  },
};

/** The arm in the lab: every new drawing and example opens on it. */
export const DEFAULT_ROBOT: URModel["id"] = "UR10e";

/** UR joints turn ±360°. */
export const JOINT_LIMIT = 2 * Math.PI;
