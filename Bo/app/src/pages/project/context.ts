import { useOutletContext } from "react-router";
import type { StrokeSpan } from "../../lib/live";
import type { Project } from "../../lib/projects";
import type { RobotRow } from "../../lib/robotCsv";
import type { Timeline } from "../../lib/timeline";
import type { usePlayback } from "../../lib/usePlayback";
import type { JointPlan } from "../../lib/ur/plan";

/** Everything the three workflow steps share. One play head: hand and robot show the same moment. */
export interface ProjectCtx {
  project: Project;
  update: (patch: Partial<Project>) => void;
  rows: readonly RobotRow[];
  tl: Timeline;
  spans: StrokeSpan[];
  plan: JointPlan;
  pb: ReturnType<typeof usePlayback>;
  /** Times (s) where a robot check fails, for the timeline ticks. */
  issueTimes: number[];
}

export const useProject = () => useOutletContext<ProjectCtx>();
