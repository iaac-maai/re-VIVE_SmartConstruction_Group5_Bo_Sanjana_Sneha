import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { DrawingSvg } from "../components/DrawingSvg";
import { STEP_INFO } from "../lib/workflow";
import { useAuth } from "../lib/auth";
import { deleteProject, listProjects, progress, saveProject, STEPS, type Project } from "../lib/projects";
import { parseRobotCsv } from "../lib/robotCsv";
import { SAMPLES, sampleProject, type SampleId } from "../lib/sample";
import { buildTimeline } from "../lib/timeline";
import { asset } from "../lib/asset";

export default function Dashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const owner = user!.email;

  useEffect(() => {
    let live = true;
    listProjects(owner)
      .then((p) => live && setProjects(p))
      .catch(() => live && setError("Could not read drawings from this browser's storage."));
    return () => {
      live = false;
    };
  }, [owner]);

  const openSample = async (id: SampleId) => {
    try {
      const p = await sampleProject(owner, id);
      await saveProject({ ...p, seen: { upload: true } });
      navigate(`/project/${p.id}/hand`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the example.");
    }
  };

  const remove = async (p: Project) => {
    await deleteProject(p.id);
    setProjects((ps) => ps?.filter((x) => x.id !== p.id) ?? null);
  };

  const latest = projects?.[0];
  const next = latest ? STEPS.find((s) => !progress(latest).includes(s)) ?? "export" : null;

  const total = projects?.reduce((m, p) => m + buildTimeline(parseRobotCsv(p.csv).rows).drawLength, 0) ?? 0;

  return (
    <div className="dash">
      <section className="tone-neon giant-hero dash-hero">
        <h1 className="giant">Hello, {user!.name}.</h1>
        <div className="wrap giant-foot">
          <div className="row">
            <Link className="pill primary" to="/new">
              Upload a new drawing <span aria-hidden="true">✳</span>
            </Link>
            <Link className="pill" to="/guide">
              How it works
            </Link>
          </div>
          {projects && projects.length > 0 && (
            <dl className="rules dash-sum">
              <div>
                <dt>{projects.length}</dt>
                <dd>{projects.length === 1 ? "drawing" : "drawings"} in this browser</dd>
              </div>
              <div>
                <dt>{(total / 1000).toFixed(1)} m</dt>
                <dd>of line to draw</dd>
              </div>
            </dl>
          )}
        </div>
      </section>

      <div className="wrap dash-body">
        {error && <p className="note bad">{error}</p>}

        {latest && next && (
          <Link to={`/project/${latest.id}/${next === "upload" ? "hand" : next}`} className="continue tone-cobalt">
            <span className="caption">Continue where you left off</span>
            <span className="continue-name">{latest.name}</span>
            <span className="step-oval">
              <b>{STEP_INFO[next].n}</b>
              {STEP_INFO[next].title}
            </span>
            <span className="continue-go">Open →</span>
          </Link>
        )}

        <div className="dash-row">
          <h2 className="sec-h">Your drawings</h2>
        </div>
        {projects === null ? (
          <p className="caption">Loading…</p>
        ) : (
          <div className="card-grid">
            <Link to="/new" className="new-card">
              <span className="plus" aria-hidden="true">
                +
              </span>
              <span className="new-card-t">New drawing</span>
              <span className="caption">Photo, scan or robot CSV</span>
            </Link>
            {SAMPLES.filter((x) => !projects.some((p) => p.source === "sample" && p.name === x.name)).map((x) => (
              <button key={x.id} className="drawing-card sample-card" onClick={() => void openSample(x.id)}>
                <span className="thumb">
                  <img src={asset(`samples/${x.id}/drawing.jpg`)} alt="" loading="lazy" />
                </span>
                <span className="meta">
                  <span className="drawing-name">
                    {x.label} <span aria-hidden="true">✳</span>
                  </span>
                  <span className="caption">Example drawing · {x.strokes} strokes</span>
                </span>
              </button>
            ))}
            {projects.map((p) => (
              <DrawingCard key={p.id} p={p} onDelete={() => void remove(p)} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function DrawingCard({ p, onDelete }: { p: Project; onDelete: () => void }) {
  const { rows, tl } = useMemo(() => {
    const rows = parseRobotCsv(p.csv).rows;
    return { rows, tl: buildTimeline(rows) };
  }, [p.csv]);
  const done = progress(p);
  // two taps instead of window.confirm, which sandboxed frames (the shared build) refuse
  const [sure, setSure] = useState(false);
  return (
    <div className="drawing-card-wrap" onMouseLeave={() => setSure(false)}>
      <Link className="drawing-card" to={`/project/${p.id}/hand`}>
        <div className="thumb">
          <DrawingSvg rows={rows} strokeWidth={1.8} />
        </div>
        <div className="meta">
          <span className="drawing-name">{p.name}</span>
          <span className="caption">
            {tl.strokes} strokes · {(tl.drawLength / 1000).toFixed(2)} m · {new Date(p.createdAt).toLocaleDateString()}
          </span>
          <span className="step-dots" aria-label={`${done.length} of 4 steps opened`}>
            {STEPS.map((s) => (
              <span key={s} className={done.includes(s) ? "on" : undefined} title={STEP_INFO[s].title} />
            ))}
          </span>
        </div>
      </Link>
      <button className={`pill small delete${sure ? " sure" : ""}`} onClick={() => (sure ? onDelete() : setSure(true))} onBlur={() => setSure(false)} aria-label={sure ? `Delete ${p.name} for good` : `Delete ${p.name}`}>
        {sure ? "Delete for good?" : "Delete"}
      </button>
    </div>
  );
}
