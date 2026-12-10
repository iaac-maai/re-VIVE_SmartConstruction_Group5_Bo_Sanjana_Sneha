import { Link } from "react-router";
import { PenTip } from "../components/pixel/PenTip";
import { PixelImage } from "../components/pixel/PixelImage";
import { PixelScroll } from "../components/pixel/PixelScroll";
import { asset } from "../lib/asset";
import { RECORDED_STROKE } from "../lib/recordedStroke";

/**
 * About: how re:VIVE works, front to back, in one sentence per section and two diagrams.
 * Model numbers: the team repository, stroke_capture/ai/README.md and README.md on the stroke-capture
 * branch (7 Dec 2026). Tracing numbers: this app's Compare view on the two examples (8 Dec 2026).
 */
const TEAM = ["Bo De Roeck", "Sanjana Kiran", "Sneha Sachin Shenoy"];

const BROWSER = ["Upload a photo", "Hand simulation", "Robot simulation", "Compare and export"];
const SERVER: [string, boolean][] = [
  ["Trace the lines", false],
  ["Order", true],
  ["Manner", true],
  ["Write the robot file", false],
];

const DATA = [
  ["1,837", "strokes, drawn by us"],
  ["31", "recording sessions"],
  ["212,000", "pen samples, 90 per second"],
] as const;

const BUILD = [
  ["Record", "a real pen, tracked by Vive 90 times a second"],
  ["Clean", "split into strokes, fix the board's drift"],
  ["Train", "line shape in; speed, pressure and tilt out"],
  ["Test", "only on sessions the model has never seen"],
] as const;

const HONEST = [
  ["+24%", "speed: better than drawing every stroke the average way"],
  ["64%", "direction right on whole strokes; a simple rule gets 42%"],
  ["Not yet", "pressure and tilt: the board's noise is as big as the signal"],
] as const;

const strokeSvg = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${RECORDED_STROKE.width} ${RECORDED_STROKE.height}" width="${RECORDED_STROKE.width * 4}" height="${RECORDED_STROKE.height * 4}"><path d="${RECORDED_STROKE.d}" fill="none" stroke="#DFFF3C" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
)}`;

/** Diagram 1: what runs where. Two lanes of the same pills; the learned steps in neon. */
function SystemDiagram() {
  return (
    <figure className="sys" aria-label="In your browser: upload a photo, hand simulation, robot simulation, compare and export. On our server: trace the lines, order, manner, write the robot file. The photo goes down to the server, the robot file comes back.">
      <div className="sys-lane">
        <span className="sys-where">In your browser</span>
        <ol className="sys-row">
          {BROWSER.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ol>
      </div>
      <div className="sys-links" aria-hidden="true">
        <span>photo ↓</span>
        <span>↑ robot file</span>
      </div>
      <div className="sys-lane">
        <span className="sys-where">On our server</span>
        <ol className="sys-row">
          {SERVER.map(([t, learned]) => (
            <li key={t} className={learned ? "learned" : undefined}>
              {t}
              {learned && <span aria-hidden="true"> ✳</span>}
            </li>
          ))}
        </ol>
      </div>
      <figcaption className="caption">✳ trained on our own recordings. Everything else is designed, and says so.</figcaption>
    </figure>
  );
}

/** Diagram 2: the manner model. A real recorded line in, three values at every point out. */
function ModelDiagram() {
  return (
    <figure className="model-fig" aria-label="A recorded line goes into the manner model, which reads it forwards and backwards and gives speed, pressure and tilt at every point.">
      <div className="model-in">
        <svg viewBox={`0 0 ${RECORDED_STROKE.width} ${RECORDED_STROKE.height}`} aria-hidden="true">
          <path d={RECORDED_STROKE.d} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />
          <PenTip d={RECORDED_STROKE.d} />
        </svg>
        <span>the line, point by point</span>
      </div>
      <span className="model-arrow" aria-hidden="true">
        →
      </span>
      <div className="model-box">
        <b>Manner model</b>
        <span>reads the line forwards and backwards (BiLSTM)</span>
      </div>
      <span className="model-arrow" aria-hidden="true">
        →
      </span>
      <ul className="model-out">
        <li>speed</li>
        <li>pressure</li>
        <li>tilt</li>
      </ul>
    </figure>
  );
}

export default function About() {
  return (
    <div className="about">
      <PixelScroll />

      <section className="tone-neon giant-hero">
        <h1 className="giant">About</h1>
        <div className="wrap giant-foot">
          <ul className="ovals" aria-label="The team">
            {TEAM.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
          <p className="say">Three students at IAAC, teaching a robot to draw the way a hand does.</p>
        </div>
      </section>

      <section className="tone-white sec-pad">
        <div className="wrap sec-stack" style={{ gap: "var(--s7)" }}>
          <h2 className="sec-h">One photo in, one robot file out.</h2>
          <SystemDiagram />
        </div>
      </section>

      <section className="tone-cobalt sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "end" }}>
          <div className="sec-stack">
            <h2 className="sec-h">The model learned from our own hands.</h2>
            <figure>
              <PixelImage src={strokeSvg} ink="#DFFF3C" alt="One stroke recorded with the Vive pen" ratio={RECORDED_STROKE.width / RECORDED_STROKE.height} />
              <figcaption className="caption">One recorded stroke · Vive pen · {RECORDED_STROKE.lengthMm} mm</figcaption>
            </figure>
          </div>
          <dl className="rules big">
            {DATA.map(([k, v]) => (
              <div key={v}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="tone-grey sec-pad">
        <div className="wrap sec-stack" style={{ gap: "var(--s7)" }}>
          <div className="sec-split">
            <h2 className="sec-h">How we built it.</h2>
            <ol className="next-list build-list">
              {BUILD.map(([t, s], k) => (
                <li key={t}>
                  <span className="n">{String(k + 1).padStart(2, "0")}</span>
                  <span>{t}</span>
                  <span className="build-s">{s}</span>
                </li>
              ))}
            </ol>
          </div>
          <ModelDiagram />
        </div>
      </section>

      <section className="tone-black sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "end" }}>
          <h2 className="sec-h">What it learned, and what not yet.</h2>
          <dl className="rules big">
            {HONEST.map(([k, v]) => (
              <div key={v}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </div>
        <p className="wrap caption caption-source">Tested on drawings and sessions the model never saw. Source: the project repository, 7 Dec 2026.</p>
      </section>

      <section className="tone-white sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "center" }}>
          <figure>
            <PixelImage src={asset("media/vase-traced.svg")} ink="#192A9C" alt="The vase drawing as the app traced it: every stroke as a line" ratio={297 / 210} />
            <figcaption className="caption">The vase, traced · 493 strokes</figcaption>
          </figure>
          <div className="sec-stack">
            <h2 className="sec-h">98% of the ink, within 1 mm.</h2>
            <dl className="rules mid">
              <div>
                <dt>0.34 mm</dt>
                <dd>room, average distance</dd>
              </div>
              <div>
                <dt>0.28 mm</dt>
                <dd>vase, average distance</dd>
              </div>
            </dl>
            <p className="caption">Measured with Compare, in the export step. The robot has not drawn on paper yet; that photo is the next test.</p>
            <div className="row">
              <Link className="pill solid-neon" to="/contact">
                Ask us anything <span aria-hidden="true">✳</span>
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
