import { useMemo, useState } from "react";
import { Link } from "react-router";
import { CompareView } from "../../components/CompareView";
import { Confirm } from "../../components/Confirm";
import { buildExport, exportName } from "../../lib/exportCsv";
import { HEADER, parseRobotCsv } from "../../lib/robotCsv";
import { useProject } from "./context";

const DRY_RUN_MM = 30;

export default function ExportStep() {
  const { project, rows, tl, plan } = useProject();
  const [variant, setVariant] = useState<"model" | "path-only">("model");
  const [dry, setDry] = useState(true);
  const [saved, setSaved] = useState<string | null>(null);

  const sourceRows = useMemo(() => {
    if (variant === "path-only" && project.csvPathOnly) return parseRobotCsv(project.csvPathOnly).rows;
    return rows;
  }, [variant, project.csvPathOnly, rows]);
  const liftMm = dry ? DRY_RUN_MM : 0;
  const csv = useMemo(() => buildExport(sourceRows, { liftMm }), [sourceRows, liftMm]);
  const name = exportName(project.name, { liftMm }, variant);
  const preview = csv.split("\n").slice(1, 9).map((l) => l.split(","));
  const warnings = plan.issues.length;
  const outOfReach = plan.issues.filter((i) => i.kind === "unreachable").length;

  const download = () => {
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
    setSaved(name);
  };

  // the same button at the top and at the end of the page: red, and saying so, when the robot check found something
  const downloadButton = (
    <button className={`pill primary block${warnings ? " warn" : ""}`} style={{ minHeight: 60 }} onClick={download}>
      Download {dry ? "dry-run " : ""}CSV{warnings ? ` with ${warnings.toLocaleString("en")} warning${warnings === 1 ? "" : "s"}` : ""} <span className="arrow">↓</span>
    </button>
  );
  const warnLine = warnings ? (
    <p className="note bad" style={{ margin: 0 }}>
      {outOfReach
        ? `${outOfReach} targets are out of the robot's reach: those rows will fail on the real robot. You can still download it to look at.`
        : "The file is complete. Where a joint is too fast the robot slows down there, so drawing takes longer. Run the dry run first."}
    </p>
  ) : null;

  const checks = [
    ["Reach", plan.issues.some((i) => i.kind === "unreachable") ? "Some targets out of reach" : `All ${tl.rows.length} targets reachable`, plan.issues.filter((i) => i.kind === "unreachable").length],
    ["Wrist singularity", "Wrist joints 4 and 6 lining up", plan.issues.filter((i) => i.kind === "wrist-singular").length],
    ["Arm flips", "A joint turning more than 90° between targets", plan.issues.filter((i) => i.kind === "flip").length],
    ["Joint speed", `Peak ${(plan.peakSpeedRatio * 100).toFixed(0)}% of a joint limit`, plan.issues.filter((i) => i.kind === "joint-speed").length],
  ] as const;

  return (
    <div className="wrap">
      <section className="stage tone-neon" aria-label="Export">
        <div className="stage-grid" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.15fr)" }}>
          <div className="stack">
            <h2 className="d-l">One file for the robot.</h2>
            <p className="lead">Send it to the computer that drives the robot. It opens in Grasshopper with gh_read_strokes.py, the team's own reader.</p>

            <div className="stack-s" style={{ gap: 0 }}>
              {project.csvPathOnly && (
                <div className="toggle" role="radiogroup" aria-label="Which file" style={{ cursor: "default", flexWrap: "wrap" }}>
                  <span className="cap" style={{ width: "100%" }}>File</span>
                  <button className="chip" aria-pressed={variant === "model"} onClick={() => setVariant("model")}>
                    Model · speed, pressure, tilt
                  </button>
                  <button className="chip" aria-pressed={variant === "path-only"} onClick={() => setVariant("path-only")}>
                    Path only · for comparison
                  </button>
                </div>
              )}
              <label className="toggle">
                <input type="checkbox" checked={dry} onChange={(e) => setDry(e.target.checked)} />
                <span className="stack-s" style={{ gap: 2 }}>
                  <span className="heading">Dry run, {DRY_RUN_MM} mm above the paper</span>
                  <span className="body-2" style={{ fontSize: 14 }}>
                    Every row lifted by {DRY_RUN_MM} mm: the pen never touches the paper. Do this first, at reduced speed.
                  </span>
                </span>
              </label>
            </div>

            <div className="stack-s">
              {downloadButton}
              {warnLine}
              <span className="filename">
                {name} · {sourceRows.length} rows · {(new Blob([csv]).size / 1024).toFixed(1)} kB
              </span>
            </div>
          </div>

          <div className="stack">
            <ol className="nrows" aria-label="Robot checks">
              {checks.map(([t, d, n], k) => (
                <li key={t}>
                  <span className={`n${n ? " bad" : ""}`}>{k + 1}</span>
                  <div className="stack-s" style={{ gap: 2 }}>
                    <span className="heading">{t}</span>
                    <span className="body-2" style={{ fontSize: 14 }}>{d}</span>
                  </div>
                  <span className={`v${n ? " bad" : ""}`}>{n ? `${n}` : "OK"}</span>
                </li>
              ))}
            </ol>
            {!plan.ok && (
              <p className="note" style={{ background: "rgb(11 11 15 / 0.08)" }}>
                Where a joint is too fast the real robot slows down, so its drawing takes longer than predicted. The predicted tilt changes
                quickly between close points; smoothing it before export would reduce these warnings.
              </p>
            )}
            <div className="table-wrap" style={{ background: "rgb(255 255 255 / 0.55)" }}>
              <table className="csv">
                <thead>
                  <tr>
                    {HEADER.map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.map((cells, i) => (
                    <tr key={i}>
                      {cells.map((c, j) => (
                        <td key={j}>{c}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <span className="cap">First 8 of {sourceRows.length} rows · mm, unit tool vector, mm/s, s</span>
          </div>
        </div>
      </section>

      <CompareView photo={project.photo} sheetMm={project.sheetMm} rows={rows} />

      <section className="export-end stack-s" aria-label="Download">
        <h2 style={{ margin: 0 }}>Happy with it? Take it to the robot.</h2>
        <div className="export-end-row">
          {downloadButton}
          <span className="filename">{name}</span>
        </div>
        {warnLine}
      </section>

      <div className="flow-next">
        <Link className="pill" to={`/project/${project.id}/robot`}>
          ← Robot simulation
        </Link>
        <Link className="pill" to="/dashboard">
          Back to the dashboard
        </Link>
      </div>

      {saved && (
        <Confirm title={`${project.name} downloaded`} onClose={() => setSaved(null)}>
          <p>
            {saved} · {sourceRows.length.toLocaleString("en")} targets{dry ? `, lifted ${DRY_RUN_MM} mm for the dry run` : ""}.
          </p>
          <p>Copy it to the robot computer, open it in Grasshopper and run the dry run first, at reduced speed.</p>
        </Confirm>
      )}
    </div>
  );
}
