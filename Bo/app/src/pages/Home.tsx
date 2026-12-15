import { Link } from "react-router";
import { DrawPad } from "../components/DrawPad";
import { PixelPlot } from "../components/PixelPlot";
import { PixelImage } from "../components/pixel/PixelImage";
import { TraceSlider } from "../components/TraceSlider";
import { PixelScroll } from "../components/pixel/PixelScroll";
import { useAuth } from "../lib/auth";
import { asset } from "../lib/asset";

/**
 * Landing page: no-code robot programming. The hero says it, the pad lets you try it (your line is
 * the program), then one drawing (the room example) is carried through the four steps, in each step's
 * colour: 01 Upload (grey) -> 02 Hand (cobalt) -> 03 Robot (black) -> 04 Export (neon), then your turn.
 * Every number comes from the room example (public/samples/room), run through this app's simulator.
 */
const UPLOAD = [
  ["A4", "photo or scan"],
  ["412", "strokes found"],
] as const;

const HAND = [
  ["290 mm/s", "speed"],
  ["0.88 mm", "pressure"],
  ["21°", "tilt"],
] as const;

const ROBOT = [
  ["5,063", "targets, all in reach"],
  ["7.55 m", "of line, 412 strokes"],
  ["1,042", "places a joint is too fast"],
] as const;

function Step({ n, label }: { n: string; label: string }) {
  return (
    <span className="step-oval">
      <b>{n}</b>
      {label}
    </span>
  );
}

export default function Home() {
  const { user } = useAuth();
  const start = user ? "/new" : "/login";
  const startState = user ? undefined : { from: "/new" };
  const noPixel = user ? undefined : "";

  return (
    <>
      <PixelScroll />

      <section className="tone-cobalt giant-hero home-hero">
        <h1 className="giant">No code.</h1>
        <div className="wrap">
          <PixelPlot />
        </div>
        <div className="wrap giant-foot">
          <ul className="ovals" aria-label="What it does">
            <li>Draw it.</li>
            <li>Redraw it.</li>
          </ul>
          <div className="home-foot">
            <p className="say">
              <b>No-code robot programming.</b> A photo of a drawing in; a robot that draws it the way a hand did.
            </p>
            <div className="row">
              <Link className="pill primary" to={start} state={startState} data-no-pixel={noPixel}>
                Upload a new drawing <span aria-hidden="true">✳</span>
              </Link>
              <a className="pill" href="#try">
                Draw it yourself
              </a>
            </div>
          </div>
        </div>
      </section>

      <section id="workflow" className="tone-grey sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "center" }}>
          <div className="sec-stack">
            <Step n="01" label="Upload" />
            <h2 className="sec-h">A photo is enough.</h2>
            <dl className="rules mid">
              {UPLOAD.map(([k, v]) => (
                <div key={v}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            <Link className="pill primary" to={start} state={startState} data-no-pixel={noPixel}>
              Upload a new drawing <span aria-hidden="true">✳</span>
            </Link>
          </div>
          <div>
            <TraceSlider
              photo={asset("samples/room/drawing.jpg")}
              traced={asset("media/room-traced.svg")}
              alt="The room example: a blue pen drawing of a room with a tiled floor, stairs, a doorway with mountains and a framed picture"
            />
            <p className="caption">The room · drag across: the photo, and the 412 strokes the server traced from it</p>
          </div>
        </div>
      </section>

      <section className="tone-cobalt sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "center" }}>
          <div className="sec-stack">
            <Step n="02" label="Hand simulation" />
            <h2 className="sec-h">See how the hand drew it.</h2>
            <dl className="rules big">
              {HAND.map(([k, v]) => (
                <div key={v}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </div>
          <figure>
            <PixelImage src={asset("media/room-traced.svg")} ink="#FFFFFF" alt="The room drawing as the app traced it: every stroke as a line" ratio={297 / 210} />
            <figcaption className="caption">The room, traced into 412 strokes · stroke 01 as the model predicts it</figcaption>
          </figure>
        </div>
      </section>

      <section className="tone-black sec-pad">
        <div className="wrap sec-stack" style={{ gap: "var(--s7)" }}>
          <div className="sec-split" style={{ alignItems: "end" }}>
            <div className="sec-stack">
              <Step n="03" label="Robot simulation" />
              <h2 className="sec-h">Then the robot draws it.</h2>
            </div>
            <dl className="rules big">
              {ROBOT.map(([k, v]) => (
                <div key={v}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </div>
          <figure className="film">
            <video src={asset("media/robot-draws.mp4")} poster={asset("media/robot-poster.webp")} autoPlay muted loop playsInline aria-label="Rendered simulation: a UR10e robot arm drawing the room example with a blue marker, sped up" />
            <figcaption className="caption">Rendered in Blender · UR10e · the room, 446 s played at 18.6×</figcaption>
          </figure>
        </div>
      </section>

      <section className="tone-neon sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "center" }}>
          <div className="sec-stack">
            <Step n="04" label="Export" />
            <h2 className="sec-h">One file for the robot.</h2>
          </div>
          <figure>
            <pre className="csv-sample" aria-label="The first rows of the room example's robot file">
              {`stroke,i,kind,x,y,z,nx,ny,nz,speed_mm_s,t_s
0,-1,travel,47.7833,209.15,20.0,0.0,0.0,-1.0,150.0,
0,0,draw,47.7833,209.15,-0.5,-0.1166,0.481,-0.869,169.0872,0.0
0,1,draw,47.9167,207.1749,-0.5,-0.1167,0.471,-0.8744,186.2384,0.0111
0,2,draw,48.0602,205.1988,-0.5,-0.1112,0.4611,-0.8804,198.8421,0.0214
…`}
            </pre>
            <figcaption className="caption">model_robot.csv · 5,063 rows, one per target</figcaption>
          </figure>
        </div>
      </section>

      <section id="try" className="tone-white sec-pad">
        <div className="wrap sec-split" style={{ alignItems: "start" }}>
          <div className="sec-stack">
            <Step n="✳" label="Try it · no code" />
            <h2 className="sec-h">Your line is the program.</h2>
            <p className="lede">
              Draw on the sheet. Every point becomes a robot target, at the speed your hand moved. No robot language, no code: the drawing is the program.
            </p>
            <p className="caption">
              Here only your line and its timing are written down. The full app starts from a photo and adds the order, the pen&rsquo;s lean and the
              manner the model learned from our hands.
            </p>
            <a className="pill" href="#workflow">
              How the full app does it <span aria-hidden="true">↑</span>
            </a>
          </div>
          <DrawPad />
        </div>
      </section>

      <section className="tone-white giant-hero home-end">
        <h2 className="giant">Your turn.</h2>
        <div className="wrap giant-foot">
          <div className="row">
            <Link className="pill primary" to={start} state={startState} data-no-pixel={noPixel}>
              Upload a new drawing <span aria-hidden="true">✳</span>
            </Link>
            <Link className="pill" to="/guide">
              Guideline
            </Link>
            <Link className="pill" to="/about">
              About
            </Link>
          </div>
          <p className="say">Three students, one pen, one robot.</p>
        </div>
      </section>
    </>
  );
}
