import { Link } from "react-router";
import { PixelScroll } from "../components/pixel/PixelScroll";
import { useAuth } from "../lib/auth";

/** The five steps, each in its own colour; a few words per row, nothing more. */
const STEPS = [
  {
    id: "upload",
    tone: "tone-white",
    n: "01",
    title: "Upload",
    rows: [
      ["Dark ink, white paper", "pen, marker or fineliner"],
      ["Any photo size", "never stretched"],
      ["Straight above", "phone flat, even light"],
      ["Sheet size", "A4, A3 or custom mm"],
    ],
  },
  {
    id: "hand",
    tone: "tone-cobalt",
    n: "02",
    title: "Hand simulation",
    rows: [
      ["Order", "stroke by stroke, learned"],
      ["Speed", "mm/s along the line"],
      ["Pressure", "mm into the board"],
      ["Tilt", "angle and lean of the pen"],
      ["Line width", "measured in the photo"],
    ],
  },
  {
    id: "robot",
    tone: "tone-black",
    n: "03",
    title: "Robot simulation",
    rows: [
      ["Turn the view", "drag, or pick a camera"],
      ["Speed and moment", "0.1× to 4×, stop anywhere"],
      ["Checks", "reach, wrist, flips, joint speed"],
      ["Red ticks", "look there before a run"],
    ],
  },
  {
    id: "review",
    tone: "tone-grey",
    n: "04",
    title: "Review",
    rows: [
      ["How close", "ink drawn, extra line, distance"],
      ["Robot checks", "reach, wrist, flips, joint speed"],
      ["Go or not", "export, or fix and try again"],
    ],
  },
  {
    id: "export",
    tone: "tone-neon",
    n: "05",
    title: "Export",
    rows: [
      ["One CSV", "opens in Grasshopper"],
      ["Dry run first", "pen 30 mm above the paper"],
      ["Then the real run", "check board and pen length"],
    ],
  },
] as const;

const LIMITS = [
  ["Speed", "learned"],
  ["Pressure and tilt", "not yet better than rules"],
  ["Direction from a photo", "about half right"],
] as const;

export default function Guide() {
  const { user } = useAuth();
  return (
    <>
      <PixelScroll />
      <section className="tone-white giant-hero guide-hero">
        <h1 className="giant">Guideline</h1>
        <div className="wrap giant-foot">
          <nav className="row" aria-label="Steps">
            {STEPS.map((s) => (
              <a key={s.id} className="pill" href={`#${s.id}`}>
                {s.n} {s.title}
              </a>
            ))}
          </nav>
          <p className="say">From a drawing to a robot, in four steps.</p>
        </div>
      </section>

      {STEPS.map((s) => (
        <section key={s.id} id={s.id} className={`sec-pad ${s.tone}`}>
          <div className="wrap sec-split">
            <div className="sec-stack guide-side">
              <span className="step-oval">
                <b>{s.n}</b>
                Step
              </span>
              <h2 className="sec-h">{s.title}</h2>
            </div>
            <dl className="rules mid">
              {s.rows.map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>
      ))}

      <section className="sec-pad tone-grey">
        <div className="wrap sec-split">
          <div className="sec-stack">
            <h2 className="sec-h">Honest about the limits.</h2>
            <Link className="pill primary" to={user ? "/new" : "/login"} state={user ? undefined : { from: "/new" }} data-no-pixel={user ? undefined : ""}>
              Upload a new drawing <span aria-hidden="true">✳</span>
            </Link>
          </div>
          <dl className="rules mid">
            {LIMITS.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </>
  );
}
