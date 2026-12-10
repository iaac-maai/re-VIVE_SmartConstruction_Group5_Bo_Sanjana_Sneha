import { writeRobotCsv, type RobotRow } from "./robotCsv";

/**
 * The file the robot computer receives. Same columns as the pipeline's export_robot.py, so the
 * existing Grasshopper reader (gh_read_strokes.py) opens it unchanged.
 */
export interface ExportOptions {
  /** Lift every row by this many mm: the safe first run, the pen never touches the paper. */
  liftMm: number;
}

export function buildExport(rows: readonly RobotRow[], opts: ExportOptions): string {
  const lifted = opts.liftMm === 0 ? rows : rows.map((r) => ({ ...r, z: r.z + opts.liftMm }));
  return writeRobotCsv(lifted);
}

export function exportName(project: string, opts: ExportOptions, variant: "model" | "path-only"): string {
  const base = project.trim().replace(/[^\w-]+/g, "_").replace(/^_+|_+$/g, "") || "drawing";
  return `${base}_${variant}${opts.liftMm ? `_dryrun${opts.liftMm}mm` : ""}_robot.csv`;
}
