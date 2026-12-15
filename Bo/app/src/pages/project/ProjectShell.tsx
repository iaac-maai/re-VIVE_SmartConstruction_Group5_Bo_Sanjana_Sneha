import { useEffect, useMemo, useState } from "react";
import { Link, Outlet, useLocation, useParams } from "react-router";
import { Stepper } from "../../components/Stepper";
import { health } from "../../lib/api";
import { BROWSER_TRACER } from "../../lib/browserTrace";
import { strokeSpans } from "../../lib/live";
import { getProject, saveProject, type Project, type Step } from "../../lib/projects";
import { canReanalyse, isOutdated, reanalyse } from "../../lib/reanalyse";
import { parseRobotCsv } from "../../lib/robotCsv";
import { buildTimeline } from "../../lib/timeline";
import { usePlayback } from "../../lib/usePlayback";
import { UR_MODELS } from "../../lib/ur/models";
import { planJoints } from "../../lib/ur/plan";
import type { ProjectCtx } from "./context";

export default function ProjectShell() {
  const { id = "" } = useParams();
  const [project, setProject] = useState<Project | null | undefined>(undefined);

  useEffect(() => {
    let live = true;
    getProject(id).then((p) => live && setProject(p ?? null));
    return () => {
      live = false;
    };
  }, [id]);

  if (project === undefined) return <div className="wrap app-page cap">Loading…</div>;
  if (project === null)
    return (
      <section className="wrap app-page stack">
        <h1 className="d-l">This drawing is not here.</h1>
        <p className="body-2">Drawings are kept in the browser they were made in.</p>
        <div className="row">
          <Link className="pill primary" to="/dashboard">
            Back to the dashboard
          </Link>
        </div>
      </section>
    );
  return <Loaded key={project.id} project={project} onChange={setProject} />;
}

function Loaded({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const location = useLocation();
  const step = (location.pathname.split("/")[3] ?? "hand") as Step;
  const parsed = useMemo(() => parseRobotCsv(project.csv), [project.csv]);
  const tl = useMemo(() => buildTimeline(parsed.rows), [parsed]);
  const spans = useMemo(() => strokeSpans(tl), [tl]);
  const plan = useMemo(() => planJoints(UR_MODELS[project.robot], project.cell, tl), [project.robot, project.cell, tl]);
  const pb = usePlayback(tl.duration);
  const [tracer, setTracer] = useState<string | undefined>();
  const [again, setAgain] = useState<{ busy: boolean; error?: string; done?: string }>({ busy: false });

  const offer = canReanalyse(project);
  useEffect(() => {
    if (!offer) return;
    const ac = new AbortController();
    health(ac.signal).then((h) => h?.ok && setTracer(h.tracer));
    return () => ac.abort();
  }, [offer]);

  const analyseAgain = async () => {
    const before = tl.strokes;
    setAgain({ busy: true });
    try {
      const next = await reanalyse(project);
      await saveProject(next);
      onChange(next);
      pb.seek(0);
      const after = buildTimeline(parseRobotCsv(next.csv).rows).strokes;
      setAgain({ busy: false, done: `Analysed again: ${before} → ${after} strokes.` });
    } catch (e) {
      setAgain({ busy: false, error: e instanceof Error ? e.message : "The analysis failed; the drawing was kept as it was." });
    }
  };
  const outdated = isOutdated(project, tracer);
  const issueTimes = useMemo(() => {
    const rows = new Set(plan.issues.map((i) => i.row));
    return [...rows].map((r) => {
      const s = tl.segments[r - 1];
      return s ? s.start + s.duration : 0;
    });
  }, [plan, tl]);

  // mark the step as seen (dashboard progress); only writes when it changes
  useEffect(() => {
    if (project.seen?.[step]) return;
    const next = { ...project, seen: { ...project.seen, [step]: true } };
    onChange(next);
    void saveProject(next);
  }, [step, project, onChange]);

  if (parsed.errors.length) {
    return (
      <section className="wrap app-page stack">
        <h1 className="d-l">{project.name}</h1>
        <p className="note bad">This robot file has {parsed.errors.length} error(s) and cannot be simulated. First: line {parsed.errors[0]!.line}, {parsed.errors[0]!.message}.</p>
      </section>
    );
  }

  const ctx: ProjectCtx = {
    project,
    update: (patch) => {
      const next = { ...project, ...patch };
      onChange(next);
      void saveProject(next);
    },
    rows: parsed.rows,
    tl,
    spans,
    plan,
    pb,
    issueTimes,
  };

  return (
    <div className="app-page" style={{ paddingTop: 0 }}>
      <div className="wrap flow-head">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div className="stack-s" style={{ gap: 6 }}>
            <Link to="/dashboard" className="cap" style={{ textDecoration: "none" }}>
              ← Dashboard
            </Link>
            <h1 className="title">{project.name}</h1>
          </div>
          <div className="row" style={{ gap: 16 }}>
            <span className="cap">
              {tl.strokes} strokes · {(tl.drawLength / 1000).toFixed(2)} m · {tl.duration.toFixed(1)} s
            </span>
            {offer && !outdated && (
              <button className="pill small" onClick={() => void analyseAgain()} disabled={again.busy || !tracer} title={tracer ? "Trace the photo again with the server's current tracing" : "The analysis server is not running"}>
                {again.busy ? "Analysing…" : "Analyse again"}
              </button>
            )}
          </div>
        </div>
        {outdated && (
          <div className="note reanalyse" role="status">
            <div className="stack-s" style={{ gap: 4 }}>
              <span className="heading">A more detailed tracing is available</span>
              <span className="body-2">
                {project.tracer
                  ? "The analysis now uses the line width measured in the photo and the team's learned stroke order."
                  : "This drawing was traced with the first version, which left out short lines and lines where they cross."}{" "}
                Analysing it again replaces the robot file; the photo, name and sheet stay.
              </span>
            </div>
            <button className="pill primary" onClick={() => void analyseAgain()} disabled={again.busy}>
              {again.busy ? "Analysing…" : "Analyse again"} <span className="arrow">→</span>
            </button>
          </div>
        )}
        {project.tracer === BROWSER_TRACER && !outdated && (
          <p className="note" role="status">
            Traced in your browser: the path of every line, at one even speed and with the pen upright. The speed, pressure and tilt our
            model learned from hands are added when the drawing is analysed on the team&rsquo;s analysis server.
          </p>
        )}
        {again.done && (
          <p className="note" role="status">
            {again.done}
          </p>
        )}
        {again.error && (
          <p className="note bad" role="alert">
            {again.error}
          </p>
        )}
        <Stepper id={project.id} current={step} project={project} />
      </div>
      <Outlet context={ctx} />
    </div>
  );
}
