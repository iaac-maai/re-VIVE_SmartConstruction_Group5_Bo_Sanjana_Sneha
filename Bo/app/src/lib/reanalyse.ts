import { processPhoto, type ProcessResult } from "./api";
import type { Project } from "./projects";
import { parseRobotCsv } from "./robotCsv";

/** A project can be re-analysed when it came from a photo and the photo and sheet were kept. */
export const canReanalyse = (p: Project): boolean => p.source === "photo" && !!p.photo && !!p.sheetMm;

/** True when the server traces differently from how this project was traced. */
export const isOutdated = (p: Project, serverTracer: string | undefined): boolean =>
  canReanalyse(p) && !!serverTracer && p.tracer !== serverTracer;

type Process = (photo: Blob, w: number, h: number) => Promise<ProcessResult>;

/**
 * Run the stored photo through the server again, on the same sheet. Returns the updated project;
 * nothing is saved here, and nothing changes when the new robot file does not parse.
 */
export async function reanalyse(p: Project, process: Process = processPhoto): Promise<Project> {
  if (!canReanalyse(p)) throw new Error("Only drawings made from a photo can be analysed again.");
  const photo = await (await fetch(p.photo!)).blob();
  const [w, h] = p.sheetMm!;
  const res = await process(photo, w, h);
  const check = parseRobotCsv(res.csv_model);
  if (check.errors.length) throw new Error("The pipeline returned a robot file the app cannot read, so the drawing was kept as it was.");
  return {
    ...p,
    csv: res.csv_model,
    csvPathOnly: res.csv_path_only,
    sheetMm: res.sheet_mm ?? p.sheetMm,
    tracer: res.tracer,
    widths: res.widths,
    order: res.order,
    analysedAt: new Date().toISOString(),
  };
}
