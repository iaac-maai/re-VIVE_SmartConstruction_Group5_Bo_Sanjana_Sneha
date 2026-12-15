import { del, get, keys, set } from "idb-keyval";
import { DEFAULT_ROBOT, type URModel } from "./ur/models";
import { DEFAULT_CELL, UR5E_CELL, type Cell } from "./ur/plan";

/**
 * A project = one drawing taken through the app. Stored in this browser (IndexedDB) for now;
 * the same shape can move to a server table later.
 */
export interface Project {
  id: string;
  owner: string;
  name: string;
  createdAt: string;
  source: "sample" | "csv" | "photo";
  /** The robot file, in the pipeline's exact CSV format. */
  csv: string;
  /** Path-only (A) version for comparison, when the pipeline made one. */
  csvPathOnly?: string;
  /** The input photo as a data URL, when there is one. */
  photo?: string;
  robot: URModel["id"];
  cell: Cell;
  /** Sheet size in mm (width, height), when the photo told us. */
  sheetMm?: [number, number];
  /** Which server tracing made the robot file (photo projects). Missing = the first, less detailed one. */
  tracer?: string;
  /** Line width measured in the photo, mm, one per CSV data row (null for travel). */
  widths?: (number | null)[];
  /** How order and direction were chosen: the team's learned model or the top-left rule. */
  order?: "learned" | "rule";
  /** When the photo was last analysed, ISO time. */
  analysedAt?: string;
  /** Workflow steps already opened, for the dashboard's progress. */
  seen?: Partial<Record<Step, boolean>>;
}

/** The workflow, in order. Upload is done once a project exists. */
export const STEPS = ["upload", "hand", "robot", "review", "export"] as const;
export type Step = (typeof STEPS)[number];

export function progress(p: Project): Step[] {
  return STEPS.filter((s) => s === "upload" || p.seen?.[s]);
}

const PREFIX = "project:";

export const newId = () => crypto.randomUUID();

export async function saveProject(p: Project): Promise<void> {
  await set(PREFIX + p.id, p);
}

/**
 * Drawings saved when the app defaulted to a UR5e, still on that robot and its board place,
 * open on the lab's UR10e. A robot or board the user chose stays as it is.
 */
export function upgrade(p: Project): Project {
  const [x, y, z] = p.cell.boardOrigin;
  const oldDefault = x === UR5E_CELL.boardOrigin[0] && y === UR5E_CELL.boardOrigin[1] && z === UR5E_CELL.boardOrigin[2] && p.cell.boardYaw === 0;
  if (p.robot !== "UR5e" || !oldDefault) return p;
  return { ...p, robot: DEFAULT_ROBOT, cell: { ...DEFAULT_CELL, toolLength: p.cell.toolLength } };
}

export async function getProject(id: string): Promise<Project | undefined> {
  const p = await get<Project>(PREFIX + id);
  return p && upgrade(p);
}

export async function listProjects(owner: string): Promise<Project[]> {
  const ids = (await keys()).filter((k): k is string => typeof k === "string" && k.startsWith(PREFIX));
  const all = await Promise.all(ids.map((k) => get<Project>(k)));
  return all
    .filter((p): p is Project => !!p && p.owner === owner)
    .map(upgrade)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export async function deleteProject(id: string): Promise<void> {
  await del(PREFIX + id);
}
