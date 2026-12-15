import type { Step } from "./projects";

/** The five workflow steps, each with its own tone everywhere in the app. */
export const STEP_INFO: Record<Step, { n: string; title: string; sub: string; tone: string }> = {
  upload: { n: "01", title: "Upload", sub: "Photo or file", tone: "tone-white" },
  hand: { n: "02", title: "Hand simulation", sub: "Marker on paper", tone: "tone-cobalt" },
  robot: { n: "03", title: "Robot simulation", sub: "UR in 3D", tone: "tone-black" },
  review: { n: "04", title: "Review", sub: "How close, go or not", tone: "tone-grey" },
  export: { n: "05", title: "Export", sub: "CSV for the robot", tone: "tone-neon" },
};

/** Camera shots in the robot simulation. */
export type RobotView = "orbit" | "front" | "side" | "top" | "pen";
export const ROBOT_VIEWS: { id: RobotView; label: string }[] = [
  { id: "orbit", label: "3/4" },
  { id: "front", label: "Front" },
  { id: "side", label: "Side" },
  { id: "top", label: "Top" },
  { id: "pen", label: "Pen close-up" },
];
