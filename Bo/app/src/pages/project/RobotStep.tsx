import { lazy, Suspense, useState } from "react";
import { Link } from "react-router";
import { ROBOT_VIEWS, type RobotView } from "../../lib/workflow";
import { Transport } from "../../components/Transport";
import { readPen } from "../../lib/live";
import { penAt } from "../../lib/timeline";
import { UR_MODELS, type URModel } from "../../lib/ur/models";
import { jointsAt, type IssueKind } from "../../lib/ur/plan";
import { useProject } from "./context";

const RobotScene = lazy(() => import("../../components/RobotScene").then((m) => ({ default: m.RobotScene })));

const ISSUE_TEXT: Record<IssueKind, string> = {
  unreachable: "Out of reach",
  "wrist-singular": "Wrist singularity",
  "elbow-stretched": "Arm fully stretched",
  flip: "Arm flips between targets",
  "joint-speed": "Joint faster than its limit",
};
const DEG = 180 / Math.PI;

export default function RobotStep() {
  const { project, update, tl, spans, plan, pb, issueTimes } = useProject();
  const [view, setView] = useState<RobotView>("orbit");
  const [spin, setSpin] = useState(false);
  const model = plan.model;

  const pen = penAt(tl, pb.time);
  const k = pen?.segment ?? -1;
  const seg = k >= 0 ? tl.segments[k] : undefined;
  const u = seg && seg.duration > 0 ? Math.min(1, Math.max(0, (pb.time - seg.start) / seg.duration)) : 1;
  const q = jointsAt(plan, k, u);
  const r = readPen(tl, spans, pb.time);

  // joint speed needed on this segment, as a fraction of each joint's limit
  const a = k >= 0 ? plan.joints[k] : null;
  const b = k >= 0 ? plan.joints[k + 1] : null;
  const ratio = (j: number) => (a && b && seg && seg.duration > 0 ? Math.abs(b[j]! - a[j]!) / seg.duration / model.maxJointSpeed[j]! : 0);
  const nowIssues = plan.issues.filter((i) => i.row === k + 1 || i.row === k);
  const nextIssue = issueTimes.filter((t) => t > pb.time + 1e-3).sort((x, y) => x - y)[0];

  const counts = plan.issues.reduce<Partial<Record<IssueKind, number>>>((acc, i) => {
    acc[i.kind] = (acc[i.kind] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <div className="wrap">
      <section className="stage tone-black" aria-label="Robot simulation">
        <div className="stage-grid">
          <div className="viewport" style={{ aspectRatio: "4 / 3.2" }}>
            <Suspense fallback={<div className="cap" style={{ padding: 24 }}>Loading the robot…</div>}>
              <RobotScene tl={tl} model={model} cell={project.cell} q={q} time={pb.time} view={view} spin={spin} sheetMm={project.sheetMm} widths={project.widths} />
            </Suspense>
            <div className="hud">
              <div className="view-switch" role="group" aria-label="Camera">
                {ROBOT_VIEWS.map((v) => (
                  <button key={v.id} className="chip" aria-pressed={view === v.id} onClick={() => setView(v.id)}>
                    {v.label}
                  </button>
                ))}
              </div>
              <div className="view-switch">
                <button className="chip" aria-pressed={spin} onClick={() => setSpin((s) => !s)} disabled={view === "pen"}>
                  Spin
                </button>
              </div>
            </div>
            <span className="cap" style={{ position: "absolute", left: 18, bottom: 14, color: "rgb(255 255 255 / 0.5)" }}>
              Drag to turn · scroll to zoom
            </span>
          </div>

          <aside className="panel" aria-label="Robot, live">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <label className="row" style={{ gap: 8 }}>
                <span className="cap">Robot</span>
                <select className="input" style={{ minHeight: 38, padding: "0 40px 0 16px", width: "auto", fontSize: 14 }} value={project.robot} onChange={(e) => update({ robot: e.target.value as URModel["id"] })}>
                  {Object.values(UR_MODELS).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label} · {m.reach} m reach
                    </option>
                  ))}
                </select>
              </label>
              <span className="chip on" style={{ minHeight: 28, fontSize: 12 }}>
                {r?.drawing ? `Drawing stroke ${String(r.order).padStart(2, "0")}` : "Moving, pen up"}
              </span>
            </div>

            <div className="stack-s" style={{ gap: 10 }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="cap">Joints</span>
                <span className="cap">angle · speed vs limit</span>
              </div>
              {q
                ? q.map((v, j) => {
                    const deg = v * DEG;
                    const sp = ratio(j);
                    return (
                      <div key={j} className="gauge" style={{ gridTemplateColumns: "28px 1fr 64px 52px" }}>
                        <span className="cap">J{j + 1}</span>
                        <span className="bar" aria-hidden="true">
                          <i style={deg >= 0 ? { left: "50%", width: `${Math.min(50, (deg / 360) * 50)}%` } : { left: `${50 - Math.min(50, (-deg / 360) * 50)}%`, width: `${Math.min(50, (-deg / 360) * 50)}%` }} />
                        </span>
                        <span className="num">{`${deg >= 0 ? "+" : "−"}${Math.abs(deg).toFixed(1)}°`}</span>
                        <span className="num" style={{ textAlign: "right", fontSize: 12, color: sp > 1 ? "var(--bad)" : "var(--fg-2)" }}>
                          {(sp * 100).toFixed(0)}%
                        </span>
                      </div>
                    );
                  })
                : <p className="note bad">This target is out of the robot's reach.</p>}
            </div>

            <div className="readout">
              <div>
                <span className="cap">Pen tip x, y</span>
                <span className="val" style={{ fontSize: 20 }}>
                  {r ? `${r.x.toFixed(1)}, ${r.y.toFixed(1)}` : "—"}
                  <small>mm</small>
                </span>
              </div>
              <div>
                <span className="cap">Tip height</span>
                <span className="val" style={{ fontSize: 20 }}>
                  {r ? r.z.toFixed(2) : "—"}
                  <small>mm</small>
                </span>
              </div>
              <div>
                <span className="cap">Speed</span>
                <span className="val" style={{ fontSize: 20 }}>
                  {r ? r.speed.toFixed(0) : "—"}
                  <small>mm/s</small>
                </span>
              </div>
              <div>
                <span className="cap">CSV line</span>
                <span className="val" style={{ fontSize: 20 }}>{r?.line ?? "—"}</span>
              </div>
            </div>

            <div className="stack-s" style={{ gap: 8 }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="cap">Checks</span>
                <span className="cap" style={{ color: plan.ok ? "var(--neon)" : "var(--bad)" }}>
                  {plan.ok ? "All clear" : `${plan.issues.length} warnings · peak ${(plan.peakSpeedRatio * 100).toFixed(0)}%`}
                </span>
              </div>
              {nowIssues.length > 0 ? (
                <p className="note bad" role="status">
                  Here: {ISSUE_TEXT[nowIssues[0]!.kind].toLowerCase()} · {nowIssues[0]!.detail} · CSV line {nowIssues[0]!.line}
                </p>
              ) : (
                <span className="body-2" style={{ fontSize: 14 }}>
                  {Object.keys(counts).length ? (Object.keys(counts) as IssueKind[]).map((c) => `${ISSUE_TEXT[c]}: ${counts[c]}`).join(" · ") : "Reach, wrist, flips and joint speed are fine on every target."}
                </span>
              )}
              {nextIssue !== undefined && (
                <button className="pill small" onClick={() => pb.seek(nextIssue - 0.001)}>
                  Jump to the next warning
                </button>
              )}
            </div>
          </aside>
        </div>

        <Transport pb={pb} duration={tl.duration} ticks={issueTimes} />

        <details style={{ marginTop: 20 }}>
          <summary className="cap" style={{ cursor: "pointer" }}>
            Robot cell · board {Math.round(project.cell.boardOrigin[0] * 1000)}, {Math.round(project.cell.boardOrigin[1] * 1000)} mm · pen {Math.round(project.cell.toolLength * 1000)} mm
          </summary>
          <div className="row" style={{ marginTop: 16, alignItems: "end" }}>
            {(
              [
                ["Board x (mm)", Math.round(project.cell.boardOrigin[0] * 1000), (v: number) => update({ cell: { ...project.cell, boardOrigin: [v / 1000, project.cell.boardOrigin[1], project.cell.boardOrigin[2]] } })],
                ["Board y (mm)", Math.round(project.cell.boardOrigin[1] * 1000), (v: number) => update({ cell: { ...project.cell, boardOrigin: [project.cell.boardOrigin[0], v / 1000, project.cell.boardOrigin[2]] } })],
                ["Pen length (mm)", Math.round(project.cell.toolLength * 1000), (v: number) => update({ cell: { ...project.cell, toolLength: Math.max(0, v) / 1000 } })],
              ] as const
            ).map(([label, value, set]) => (
              <label key={label} className="field" style={{ width: 180 }}>
                <span>{label}</span>
                <input className="input" type="number" step={5} value={value} onChange={(e) => set(Number(e.target.value))} />
              </label>
            ))}
          </div>
          <p className="cap" style={{ marginTop: 12 }}>Robot base frame (DH). The controller's base frame is turned 180° about z.</p>
        </details>
      </section>

      <div className="flow-next">
        <Link className="pill" to={`/project/${project.id}/hand`}>
          ← Hand simulation
        </Link>
        <Link className="pill primary" to={`/project/${project.id}/export`}>
          Next: export for the robot <span className="arrow">→</span>
        </Link>
      </div>
    </div>
  );
}
