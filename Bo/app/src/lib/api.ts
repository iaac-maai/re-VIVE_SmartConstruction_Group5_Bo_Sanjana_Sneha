/**
 * The pipeline server (Bo/server). It runs the team's own Python code:
 * photo_to_strokes -> predict (A path only, B model) -> export_robot rows.
 */
export interface Health {
  ok: boolean;
  model: string | null;
  pipeline: string | null;
  problems: string[];
  /** Version of the server's tracing; a project traced by another version can be re-analysed. */
  tracer?: string;
}

export interface ProcessResult {
  strokes: number;
  csv_model: string;
  csv_path_only: string;
  note: string;
  /** The sheet the drawing was placed on, mm (turned to the photo's orientation when needed). */
  sheet_mm: [number, number];
  /** "sheet": the photo was the sheet, edge to edge. "fitted": placed on the sheet without stretching. */
  fit: "sheet" | "fitted";
  /** Which tracing made this result. */
  tracer?: string;
  /** Line width measured in the photo, mm, one per CSV row (null for travel rows). */
  widths?: (number | null)[];
  /** How order and direction were chosen. */
  order?: "learned" | "rule";
}

export async function health(signal?: AbortSignal): Promise<Health | null> {
  try {
    const r = await fetch("/api/health", { signal });
    if (!r.ok) return null;
    return (await r.json()) as Health;
  } catch {
    return null;
  }
}

export async function processPhoto(photo: Blob, widthMm: number, heightMm: number): Promise<ProcessResult> {
  const body = new FormData();
  body.append("image", photo, photo instanceof File ? photo.name : "photo");
  body.append("width_mm", String(widthMm));
  body.append("height_mm", String(heightMm));
  const r = await fetch("/api/process", { method: "POST", body });
  if (!r.ok) {
    const detail = await r.json().then((j: { detail?: unknown }) => j.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `The pipeline server answered ${r.status}.`);
  }
  return (await r.json()) as ProcessResult;
}
