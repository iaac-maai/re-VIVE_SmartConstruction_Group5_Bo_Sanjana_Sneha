import { Link } from "react-router";
import { progress, type Project, type Step } from "../lib/projects";
import { STEP_INFO } from "../lib/workflow";

/** The four steps, each in its own colour; the current one is filled. */
export function Stepper({ id, current, project }: { id?: string; current: Step; project?: Project }) {
  const done = new Set(project ? progress(project) : []);
  return (
    <nav aria-label="Workflow">
      <ol className="stepper">
        {(Object.keys(STEP_INFO) as Step[]).map((s) => {
          const info = STEP_INFO[s];
          const isCurrent = s === current;
          const cls = `${isCurrent ? `current ${info.tone}` : ""} ${done.has(s) && !isCurrent ? "done" : ""}`;
          const inner = (
            <>
              <span className="k">{done.has(s) && !isCurrent ? "✓" : info.n}</span>
              <span className="t">{info.title}</span>
              <span className="s">{info.sub}</span>
            </>
          );
          return (
            <li key={s}>
              {s === "upload" || !id ? (
                <span className={`step ${cls}`} aria-current={isCurrent ? "step" : undefined}>
                  {inner}
                </span>
              ) : (
                <Link to={`/project/${id}/${s}`} className={cls} aria-current={isCurrent ? "step" : undefined}>
                  {inner}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
