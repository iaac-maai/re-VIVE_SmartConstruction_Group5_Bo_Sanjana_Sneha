import { DEFAULT_CELL } from "./ur/plan";
import { newId, type Project } from "./projects";
import { asset } from "./asset";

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

/** The two example drawings, traced by this app's server (tracer detail-2, learned order) on 8 Dec 2026. */
export const SAMPLES = [
  { id: "room", name: "Room (example)", strokes: 412 },
  { id: "vase", name: "Vase (example)", strokes: 493 },
] as const;

export type SampleId = (typeof SAMPLES)[number]["id"];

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
    name: SAMPLES.find((x) => x.id === id)!.name,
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
    robot: "UR5e",
    cell: DEFAULT_CELL,
  };
}
