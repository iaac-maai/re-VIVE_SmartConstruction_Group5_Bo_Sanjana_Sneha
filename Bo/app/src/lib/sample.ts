import { DEFAULT_CELL } from "./ur/plan";
import { DEFAULT_ROBOT } from "./ur/models";
import { newId, type Project } from "./projects";
import { asset } from "./asset";
import { GENERATED_SAMPLES } from "./samples.generated";

const fetchText = async (url: string) => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`Could not load ${url} (${r.status}).`);
  return r.text();
};

const toDataUrl = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result));
    fr.onerror = () => reject(fr.error ?? new Error("Could not read the file."));
    fr.readAsDataURL(blob);
  });

export { toDataUrl };

/** One example drawing, shown to every visitor. Files: public/samples/<id>/ (drawing.jpg, robot files, meta.json). */
export interface Sample {
  id: string;
  name: string;
  /** The card's call to action, e.g. "Try the vase". */
  label: string;
  strokes: number;
  /** Also offered on the New drawing page ("Or try the …"). */
  featured?: boolean;
}

/**
 * The example drawings. Room and vase were traced by this app's server (tracer detail-2, learned order) on
 * 8 Dec 2026; the others come from Bo/samples_src through Bo/server/scripts/make_samples.py, which writes
 * samples.generated.ts. Add a drawing there and run the script; do not edit the list by hand.
 */
export const SAMPLES: readonly Sample[] = GENERATED_SAMPLES;

export type SampleId = string;

/** One example drawing as a ready project: photo, both robot files and the measured line widths. */
export async function sampleProject(owner: string, id: SampleId = "room"): Promise<Project> {
  const base = asset(`samples/${id}`);
  const [csv, csvPathOnly, photo, meta] = await Promise.all([
    fetchText(`${base}/model_robot.csv`),
    fetchText(`${base}/path_only_robot.csv`),
    fetch(`${base}/drawing.jpg`).then((r) => r.blob()).then(toDataUrl),
    fetchText(`${base}/meta.json`).then((t) => JSON.parse(t) as { widths: (number | null)[]; order: "learned" | "rule"; tracer: string; sheet_mm: [number, number] }),
  ]);
  return {
    id: newId(),
    owner,
    name: SAMPLES.find((x) => x.id === id)?.name ?? id,
    createdAt: new Date().toISOString(),
    source: "sample",
    csv,
    csvPathOnly,
    photo,
    sheetMm: meta.sheet_mm,
    tracer: meta.tracer,
    widths: meta.widths,
    order: meta.order,
    analysedAt: "2026-12-08T00:00:00.000Z",
    robot: DEFAULT_ROBOT,
    cell: DEFAULT_CELL,
  };
}
