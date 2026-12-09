import { lazy, Suspense, useMemo } from "react";
import { Link } from "react-router";
import { Sparkline } from "../../components/Sparkline";
import { Transport } from "../../components/Transport";
import { readPen, strokeSeries } from "../../lib/live";
import { useProject } from "./context";

const HandScene = lazy(() => import("../../components/HandScene").then((m) => ({ default: m.HandScene })));

export default function HandStep() {
  const { project, tl, spans, pb } = useProject();
  const r = readPen(tl, spans, pb.time);
  // the stroke the pen is on, or the next one while it travels
  const span = spans.find((s) => s.stroke === r?.stroke) ?? spans.find((s) => s.start >= pb.time) ?? spans[0];
  const series = useMemo(() => (span ? strokeSeries(tl, span) : []), [tl, span]);

  return (
    <div className="wrap">
      <section className="stage tone-cobalt" aria-label="Hand simulation">
        <div className="stage-grid">
          <div className="viewport">
            <Suspense fallback={<div className="cap" style={{ padding: 24 }}>Preparing the paper…</div>}>
              <HandScene tl={tl} time={pb.time} sheetMm={project.sheetMm} widths={project.widths} />
            </Suspense>
          </div>

          <aside className="panel" aria-label="Live values" aria-live="off">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="cap">Live · predicted</span>
              <span className="chip on" style={{ minHeight: 28, fontSize: 12 }}>
                {r?.drawing ? "Pen on paper" : "Pen lifted"}
              </span>
            </div>
            <div className="row" style={{ alignItems: "baseline", gap: 10 }}>
              <span className="num-xl">{String(r?.order ?? 0).padStart(2, "0")}</span>
              <span className="cap">/ {String(spans.length).padStart(2, "0")} strokes</span>
            </div>
            <div className="readout">
              <div>
                <span className="cap">Speed</span>
                <span className="val">
                  {r?.drawing ? r.speed.toFixed(0) : "—"}
                  <small>mm/s</small>
                </span>
              </div>
              <div>
                <span className="cap">Pressure</span>
                <span className="val">
                  {r?.drawing ? r.pressure.toFixed(2) : "0.00"}
                  <small>mm</small>
                </span>
              </div>
              <div>
                <span className="cap">Tilt</span>
                <span className="val">
                  {r ? r.tilt.toFixed(1) : "—"}
                  <small>°</small>
                </span>
              </div>
              <div>
                <span className="cap">Leans to</span>
                <span className="val" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <Compass deg={r?.azimuth ?? 0} />
                  {r ? r.azimuth.toFixed(0) : "—"}
                  <small>°</small>
                </span>
              </div>
              {project.widths ? (
                <div>
                  <span className="cap">Line width · photo</span>
                  <span className="val" style={{ fontSize: 20 }}>
                    {r?.drawing ? (project.widths[r.line - 2] ?? 0).toFixed(2) : "—"}
                    <small>mm</small>
                  </span>
                </div>
              ) : (
                <div>
                  <span className="cap">Point</span>
                  <span className="val" style={{ fontSize: 20 }}>{r && r.point >= 0 ? r.point : "—"}</span>
                </div>
              )}
              <div>
                <span className="cap">Position</span>
                <span className="val" style={{ fontSize: 20 }}>
                  {r ? `${r.x.toFixed(0)}, ${r.y.toFixed(0)}` : "—"}
                  <small>mm</small>
                </span>
              </div>
            </div>
            {span && series.length > 1 && (
              <div className="stack-s" style={{ gap: 10 }}>
                <span className="cap">
                  Stroke {String(span.order).padStart(2, "0")} · {span.length.toFixed(0)} mm · {(span.end - span.start).toFixed(2)} s
                </span>
                {(
                  [
                    ["speed", "Speed"],
                    ["pressure", "Pressure"],
                    ["tilt", "Tilt"],
                  ] as const
                ).map(([k, label]) => (
                  <div key={k} style={{ display: "grid", gridTemplateColumns: "72px 1fr", alignItems: "center", gap: 10 }}>
                    <span className="cap">{label}</span>
                    <Sparkline points={series.map((p) => ({ t: p.t, v: p[k] }))} now={pb.time} t0={span.start} t1={span.end} label={`${label} along stroke ${span.order}`} />
                  </div>
                ))}
              </div>
            )}
          </aside>
        </div>

        <Transport pb={pb} duration={tl.duration} />

        <div className="stack-s" style={{ marginTop: 20 }}>
          <span className="cap">Stroke order · {project.order === "learned" ? "learned model" : project.order === "rule" ? "top-left rule" : "from the file"} · tap to jump</span>
          <div className="stroke-strip">
            {spans.map((s) => (
              <button
                key={s.stroke}
                className={s.order === r?.order && r.drawing ? "now" : s.end <= pb.time ? "done" : ""}
                onClick={() => pb.seek(s.start + 1e-4)}
                aria-label={`Jump to stroke ${s.order}`}
              >
                {String(s.order).padStart(2, "0")}
              </button>
            ))}
          </div>
        </div>
      </section>

      <div className="flow-next">
        <p className="body-2" style={{ color: "rgb(11 11 15 / 0.6)" }}>
          {project.widths ? "Line width as measured in the photo; pressure, speed and tilt are the model's prediction." : "Line width follows the predicted pressure."} Faint blue: the strokes still to come.
        </p>
        <Link className="pill solid" to={`/project/${project.id}/robot`} style={{ ["--fg" as string]: "var(--black)", ["--bg" as string]: "var(--white)" }}>
          Next: the robot draws it <span className="arrow">→</span>
        </Link>
      </div>
    </div>
  );
}

function Compass({ deg }: { deg: number }) {
  return (
    <svg width="28" height="28" viewBox="-14 -14 28 28" aria-hidden="true" style={{ flex: "0 0 auto" }}>
      <circle r="12.5" fill="none" stroke="currentColor" strokeOpacity={0.35} strokeWidth="1.5" />
      <g transform={`rotate(${-deg})`}>
        <line x1="0" y1="0" x2="10" y2="0" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" />
      </g>
      <circle r="2" fill="currentColor" />
    </svg>
  );
}
