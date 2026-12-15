import { useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Stepper } from "../components/Stepper";
import { health, processPhoto, type Health } from "../lib/api";
import { useAuth } from "../lib/auth";
import { BROWSER_TRACER, tracePhoto } from "../lib/browserTrace";
import { newId, saveProject, type Project } from "../lib/projects";
import { parseRobotCsv, type ParseIssue } from "../lib/robotCsv";
import { SAMPLES, sampleProject, toDataUrl, type SampleId } from "../lib/sample";
import { DEFAULT_CELL } from "../lib/ur/plan";
import { DEFAULT_ROBOT } from "../lib/ur/models";

const SHEETS = { A4: [210, 297], A3: [297, 420], custom: null } as const;
type Sheet = keyof typeof SHEETS;

/** What the analysis does, in order. The server does it in one request, so these are shown as one sequence. */
const PHOTO_STAGES = ["Finding the sheet and tracing the strokes", "Predicting order, direction, speed, pressure and tilt", "Writing the robot file and checking every row"];
const CSV_STAGES = ["Reading the robot file", "Checking every row"];
/** Without the server (as on the shared link) the photo is traced here, in the browser: path only. */
const BROWSER_STAGES = ["Finding the lines in the photo", "Following them into strokes", "Writing the robot file and checking every row"];

const isCsv = (f: File) => /\.csv$/i.test(f.name) || f.type === "text/csv";

export default function NewProject() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const [name, setName] = useState("");
  const [sheet, setSheet] = useState<Sheet>("A4");
  const [orientation, setOrientation] = useState<"portrait" | "landscape">("portrait");
  const [custom, setCustom] = useState({ w: 210, h: 297 });
  const [server, setServer] = useState<Health | null | "checking">("checking");
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<ParseIssue[]>([]);

  useEffect(() => {
    const ac = new AbortController();
    health(ac.signal).then(setServer);
    return () => ac.abort();
  }, []);

  const kind = file ? (isCsv(file) ? "csv" : "image") : null;
  const preview = useMemo(() => (file && kind === "image" ? URL.createObjectURL(file) : null), [file, kind]);
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  const serverOk = server !== "checking" && server?.ok === true;
  const inBrowser = kind === "image" && server !== "checking" && !serverOk;
  const stages = kind === "csv" ? CSV_STAGES : inBrowser ? BROWSER_STAGES : PHOTO_STAGES;
  const busy = stage >= 0 && stage < stages.length;

  const size = (): [number, number] => {
    const [a, b] = SHEETS[sheet] ?? [custom.w, custom.h];
    return orientation === "portrait" ? [Math.min(a, b), Math.max(a, b)] : [Math.max(a, b), Math.min(a, b)];
  };

  const pick = (f: File | undefined | null) => {
    if (!f) return;
    setError(null);
    setIssues([]);
    setFile(f);
    if (!name) setName(f.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    pick(e.dataTransfer.files?.[0]);
  };

  const create = async (partial: Pick<Project, "source" | "csv"> & Partial<Project>) => {
    const p: Project = {
      id: newId(),
      owner: user!.email,
      name: name.trim() || `Drawing ${new Date().toLocaleDateString()}`,
      createdAt: new Date().toISOString(),
      robot: DEFAULT_ROBOT,
      cell: DEFAULT_CELL,
      seen: { upload: true },
      ...partial,
    };
    await saveProject(p);
    navigate(`/project/${p.id}/hand`);
  };

  const analyse = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setIssues([]);
    setStage(0);
    // advance the shown stage while the request runs; it never claims a stage is done before the answer
    const timer = window.setInterval(() => setStage((s) => Math.min(s + 1, stages.length - 1)), 1400);
    try {
      if (kind === "csv") {
        const text = await file.text();
        const parsed = parseRobotCsv(text);
        if (parsed.errors.length) {
          setIssues(parsed.errors);
          throw new Error(`The file has ${parsed.errors.length} problem(s), so nothing was saved.`);
        }
        setStage(stages.length);
        await create({ source: "csv", csv: text });
      } else if (inBrowser) {
        const [w, h] = size();
        const res = await tracePhoto(file, w, h);
        const check = parseRobotCsv(res.csv);
        if (check.errors.length) {
          setIssues(check.errors);
          throw new Error("The tracing made a robot file the app cannot read.");
        }
        setStage(stages.length);
        await create({ source: "photo", csv: res.csv, csvPathOnly: res.csv, photo: await toDataUrl(file), sheetMm: res.sheet_mm, tracer: BROWSER_TRACER, order: "rule", analysedAt: new Date().toISOString() });
      } else {
        const [w, h] = size();
        const res = await processPhoto(file, w, h);
        const check = parseRobotCsv(res.csv_model);
        if (check.errors.length) {
          setIssues(check.errors);
          throw new Error("The pipeline returned a robot file the app cannot read.");
        }
        setStage(stages.length);
        await create({ source: "photo", csv: res.csv_model, csvPathOnly: res.csv_path_only, photo: await toDataUrl(file), sheetMm: res.sheet_mm ?? [w, h], tracer: res.tracer, widths: res.widths, order: res.order, analysedAt: new Date().toISOString() });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setStage(-1);
    } finally {
      window.clearInterval(timer);
    }
  };

  const openSample = async (id: SampleId) => {
    try {
      const p = await sampleProject(user!.email, id);
      await saveProject({ ...p, seen: { upload: true } });
      navigate(`/project/${p.id}/hand`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the example.");
    }
  };

  return (
    <div className="app-page" style={{ paddingTop: 0 }}>
      <div className="wrap flow-head">
        <div className="stack-s" style={{ gap: 6 }}>
          <span className="cap">New drawing</span>
          <h1 className="title">Upload a drawing</h1>
        </div>
        <Stepper current="upload" />
      </div>
      <div className="wrap">
        <form className="stage tone-white" style={{ border: "1.5px solid var(--line)" }} onSubmit={analyse}>
          <div className="stage-grid" style={{ gridTemplateColumns: "minmax(0, 1.3fr) minmax(300px, 1fr)" }}>
            <div
              className={`drop${over ? " over" : ""}`}
              role="button"
              tabIndex={0}
              aria-label="Choose a photo, a scan or a robot CSV"
              onClick={() => input.current?.click()}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), input.current?.click())}
              onDragOver={(e) => {
                e.preventDefault();
                setOver(true);
              }}
              onDragLeave={() => setOver(false)}
              onDrop={onDrop}
            >
              <input
                ref={input}
                type="file"
                accept="image/*,.csv,text/csv"
                hidden
                onChange={(e) => pick(e.target.files?.[0])}
              />
              {file ? (
                <div className="stack" style={{ justifyItems: "center" }}>
                  {preview ? (
                    <img src={preview} alt="The drawing you chose" onError={(e) => (e.currentTarget.style.display = "none")} />
                  ) : (
                    <span className="num-xl" aria-hidden="true">
                      CSV
                    </span>
                  )}
                  <span className="label">{file.name}</span>
                  <span className="cap">{kind === "csv" ? "Robot file · goes straight to the simulations" : "Photo · will be traced and analysed"} · click to change</span>
                </div>
              ) : (
                <div className="stack" style={{ justifyItems: "center" }}>
                  <span className="d-l">Drop a drawing here</span>
                  <span className="body-2">or click to choose a photo, a scan, or a robot CSV from the pipeline</span>
                  <span className="cap">JPG · PNG · HEIC · WebP · TIFF · any size · or CSV</span>
                </div>
              )}
            </div>

            <div className="stack">
              <label className="field">
                <span>Name</span>
                <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Cornice study 01" />
              </label>

              {kind !== "csv" && (
                <>
                  <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
                    <legend className="label" style={{ marginBottom: 8 }}>
                      Sheet
                    </legend>
                    <div className="row" style={{ gap: 8 }}>
                      {(["A4", "A3", "custom"] as const).map((s) => (
                        <button key={s} type="button" className="chip" aria-pressed={sheet === s} onClick={() => setSheet(s)}>
                          {s === "custom" ? "Custom" : s}
                        </button>
                      ))}
                      <span style={{ width: 12 }} />
                      {(["portrait", "landscape"] as const).map((o) => (
                        <button key={o} type="button" className="chip" aria-pressed={orientation === o} onClick={() => setOrientation(o)}>
                          {o === "portrait" ? "Portrait" : "Landscape"}
                        </button>
                      ))}
                    </div>
                  </fieldset>
                  {sheet === "custom" && (
                    <div className="row" style={{ flexWrap: "nowrap" }}>
                      <label className="field" style={{ flex: 1 }}>
                        <span>Width (mm)</span>
                        <input className="input" type="number" min={20} max={2000} value={custom.w} onChange={(e) => setCustom({ ...custom, w: Number(e.target.value) })} />
                      </label>
                      <label className="field" style={{ flex: 1 }}>
                        <span>Height (mm)</span>
                        <input className="input" type="number" min={20} max={2000} value={custom.h} onChange={(e) => setCustom({ ...custom, h: Number(e.target.value) })} />
                      </label>
                    </div>
                  )}
                  <span className="cap num">
                    {size()[0]} × {size()[1]} mm · any photo size: it is placed on the sheet without stretching
                  </span>
                  {kind === "image" && !serverOk && (
                    <p className="note">
                      {server === "checking"
                        ? "Checking the analysis server…"
                        : "The photo is traced here, in your browser: every line, in a plotter's order, at one even speed. The speed, pressure and tilt our model learned from hands come from the team's analysis server, which this page cannot reach."}
                    </p>
                  )}
                </>
              )}

              {stage >= 0 && (
                <ol className="analyse" aria-live="polite">
                  {stages.map((s, k) => (
                    <li key={s} className={k < stage ? "ok" : k === stage ? "active" : ""}>
                      <span className="mark" aria-hidden="true" />
                      <span>{s}</span>
                      <span className="cap">{k < stage ? "done" : k === stage ? "working" : ""}</span>
                    </li>
                  ))}
                </ol>
              )}

              {error && (
                <div className="note bad" role="alert">
                  <p>{error}</p>
                  {issues.length > 0 && (
                    <ul className="mono" style={{ fontSize: 13, margin: "8px 0 0", paddingLeft: 18 }}>
                      {issues.slice(0, 8).map((i) => (
                        <li key={`${i.line}-${i.message}`}>
                          line {i.line}: {i.message}
                        </li>
                      ))}
                      {issues.length > 8 && <li>and {issues.length - 8} more</li>}
                    </ul>
                  )}
                </div>
              )}

              <button className="pill primary block" type="submit" disabled={!file || busy || (kind === "image" && server === "checking")} style={{ minHeight: 60 }}>
                {busy ? "Analysing…" : kind === "csv" ? "Open the simulations" : "Analyse the drawing"} <span className="arrow">→</span>
              </button>
              <div className="row">
                {SAMPLES.filter((x) => x.featured).map((x) => (
                  <button key={x.id} type="button" className="pill" onClick={() => void openSample(x.id)} disabled={busy}>
                    Or try the {x.id}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
