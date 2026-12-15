import { useState } from "react";
import { Link } from "react-router";
import { CompareView } from "../../components/CompareView";
import type { Comparison } from "../../lib/compare";
import { useProject } from "./context";

/**
 * Step 04: before anything goes to the robot, one page that answers "is it good enough?":
 * how close the robot line is to the photo, what the robot checks found, and a verdict.
 * Then go on to the export, or go back and fix it.
 */
export default function ReviewStep() {
  const { project, rows, tl, plan } = useProject();
  const [cmp, setCmp] = useState<Comparison | null>(null);

  const count = (k: string) => plan.issues.filter((i) => i.kind === k).length;
  const out = count("unreachable");
  const flips = count("flip");
  const wrist = count("wrist-singular");
  const fast = count("joint-speed");

  const checks = [
    ["Reach", out ? "Some targets out of reach" : `All ${tl.rows.length.toLocaleString("en")} targets reachable`, out],
    ["Wrist singularity", "Wrist joints 4 and 6 lining up", wrist],
    ["Arm flips", "A joint turning more than 90° between targets", flips],
    ["Joint speed", `Peak ${(plan.peakSpeedRatio * 100).toFixed(0)}% of a joint limit`, fast],
  ] as const;

  // the verdict: blocking problems first, then how much of the drawing the robot actually draws
  const verdict = (() => {
    if (out) return { tone: "bad", head: "Not ready: the robot can't reach all of it.", say: "Go back to the robot step and move the board closer, or pick a bigger robot." };
    if (flips) return { tone: "warn", head: "Check the arm flips first.", say: "The arm swings round between some targets. Look at them in the robot step before a real run." };
    if (!project.photo) return { tone: "ok", head: "Ready for a dry run.", say: "This drawing came from a robot file, so there's no photo to compare with. The robot checks are below." };
    if (!cmp) return { tone: "wait", head: "Measuring…", say: "Laying the robot line over the photo." };
    if (cmp.coverage >= 0.9) return { tone: "ok", head: "Close. Ready for a dry run.", say: `The robot draws ${pct(cmp.coverage)} of the ink, ${cmp.meanMm.toFixed(2)} mm from it on average.` };
    if (cmp.coverage >= 0.75) return { tone: "warn", head: "Mostly there. Check what's left out.", say: `The robot draws ${pct(cmp.coverage)} of the ink. The neon parts of the map below are left out; a sharper photo usually helps.` };
    return { tone: "bad", head: "Not close yet.", say: `The robot draws only ${pct(cmp.coverage)} of the ink. Try a clearer photo: dark ink, even light, taken straight above.` };
  })();

  return (
    <div className="wrap">
      <section className="stage tone-grey review" aria-label="Review">
        <div className="stage-grid" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.15fr)" }}>
          <div className="stack">
            <h2 className="d-l">Is it good enough?</h2>
            <div className={`verdict ${verdict.tone}`} role="status">
              <span className="verdict-mark" aria-hidden="true">
                {verdict.tone === "ok" ? "✓" : verdict.tone === "wait" ? "…" : "!"}
              </span>
              <div className="stack-s" style={{ gap: 4 }}>
                <span className="heading">{verdict.head}</span>
                <span className="body-2">{verdict.say}</span>
              </div>
            </div>
            <dl className="rules mid">
              <div>
                <dt>{tl.rows.length.toLocaleString("en")}</dt>
                <dd>robot targets</dd>
              </div>
              <div>
                <dt>{(tl.duration / 60).toFixed(1)} min</dt>
                <dd>drawing time, as the hand drew it</dd>
              </div>
              <div>
                <dt>{plan.issues.length.toLocaleString("en")}</dt>
                <dd>{plan.issues.length === 1 ? "warning" : "warnings"} from the robot checks</dd>
              </div>
            </dl>
          </div>

          <div className="stack">
            <ol className="nrows" aria-label="Robot checks">
              {checks.map(([t, d, n], k) => (
                <li key={t}>
                  <span className={`n${n ? " bad" : ""}`}>{k + 1}</span>
                  <div className="stack-s" style={{ gap: 2 }}>
                    <span className="heading">{t}</span>
                    <span className="body-2" style={{ fontSize: 14 }}>
                      {d}
                    </span>
                  </div>
                  <span className={`v${n ? " bad" : ""}`}>{n ? n.toLocaleString("en") : "OK"}</span>
                </li>
              ))}
            </ol>
            {fast > 0 && (
              <p className="note">
                Where a joint is too fast the real robot slows down, so its drawing takes longer than predicted. The file still works. The predicted tilt
                changes quickly between close points; smoothing it would reduce these warnings.
              </p>
            )}
          </div>
        </div>
      </section>

      <CompareView photo={project.photo} sheetMm={project.sheetMm} rows={rows} onResult={setCmp} />

      <div className="flow-next">
        <Link className="pill" to={`/project/${project.id}/robot`}>
          ← Robot simulation
        </Link>
        <div className="row" style={{ alignItems: "center" }}>
          <Link className="review-alt" to="/new">
            Not close enough? Upload a clearer photo
          </Link>
          <Link className="pill primary" to={`/project/${project.id}/export`}>
            Looks good: export it <span className="arrow">→</span>
          </Link>
        </div>
      </div>
    </div>
  );
}

const pct = (x: number) => `${Math.round(x * 100)}%`;
