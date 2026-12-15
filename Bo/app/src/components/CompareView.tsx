import { useEffect, useRef, useState } from "react";
import { CELL_MM, Cell, compare, inkMask, pathMask, placeOnSheet, TOL_MM, type Comparison } from "../lib/compare";
import type { RobotRow } from "../lib/robotCsv";

const PAINT: Record<number, [number, number, number] | null> = {
  [Cell.Paper]: null,
  [Cell.Matched]: [255, 255, 255],
  [Cell.Missed]: [0xdf, 0xff, 0x3c],
  [Cell.Extra]: [11, 11, 15],
};

/**
 * The original photo against the robot's path, on the same sheet: one map, three numbers.
 * White: ink the robot draws. Neon: ink it leaves out. Black: robot line where the photo has no ink.
 */
export function CompareView({ photo, sheetMm, rows, onResult }: { photo?: string; sheetMm?: [number, number]; rows: readonly RobotRow[]; onResult?: (r: Comparison) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [result, setResult] = useState<Comparison | null>(null);
  const report = useRef(onResult);
  useEffect(() => {
    report.current = onResult;
  }, [onResult]);
  const [error, setError] = useState<string | null>(null);
  const [sw, sh] = sheetMm ?? [297, 210];
  const w = Math.round(sw / CELL_MM);
  const h = Math.round(sh / CELL_MM);

  useEffect(() => {
    if (!photo) return;
    let live = true;
    const img = new Image();
    img.onload = () => {
      // let the page paint "Measuring…" first; the measuring itself takes a moment on a phone
      window.setTimeout(() => {
        if (!live) return;
        const work = document.createElement("canvas");
        work.width = w;
        work.height = h;
        const g = work.getContext("2d", { willReadFrequently: true });
        if (!g) return setError("This browser cannot read the photo.");
        g.fillStyle = "#fff";
        g.fillRect(0, 0, w, h);
        const r = placeOnSheet(img.naturalWidth, img.naturalHeight, sw, sh);
        g.drawImage(img, r.x / CELL_MM, r.y / CELL_MM, r.w / CELL_MM, r.h / CELL_MM);
        const px = g.getImageData(0, 0, w, h).data;
        const v = new Float32Array(w * h);
        for (let i = 0; i < v.length; i++) v[i] = Math.min(px[i * 4]!, px[i * 4 + 1]!, px[i * 4 + 2]!) / 255;
        const res = compare(inkMask(v, w, h), pathMask(rows, sh, w, h), w, h);
        setResult(res);
        report.current?.(res);
      }, 30);
    };
    img.onerror = () => setError("The photo could not be loaded.");
    img.src = photo;
    return () => {
      live = false;
    };
  }, [photo, rows, w, h, sw, sh]);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !result) return;
    c.width = w;
    c.height = h;
    const g = c.getContext("2d");
    if (!g) return;
    const im = g.createImageData(w, h);
    for (let i = 0; i < result.state.length; i++) {
      const col = PAINT[result.state[i]!];
      if (!col) continue;
      im.data[i * 4] = col[0];
      im.data[i * 4 + 1] = col[1];
      im.data[i * 4 + 2] = col[2];
      im.data[i * 4 + 3] = 255;
    }
    g.putImageData(im, 0, 0);
  }, [result, w, h]);

  const pct = (x: number) => `${Math.round(x * 100)}%`;

  return (
    <section className="stage tone-cobalt compare" aria-label="Compare with the original">
      <div className="compare-grid">
        <div className="sec-stack">
          <h2 className="sec-h">How close is it?</h2>
          {!photo ? (
            <p className="say">Compare needs the photo the drawing came from. This drawing was opened from a robot file.</p>
          ) : error ? (
            <p className="say">{error}</p>
          ) : !result ? (
            <p className="say">Measuring…</p>
          ) : (
            <>
              <dl className="rules big">
                <div>
                  <dt>{pct(result.coverage)}</dt>
                  <dd>of the ink is drawn by the robot</dd>
                </div>
                <div>
                  <dt>{pct(result.precision)}</dt>
                  <dd>of the robot line lies on ink</dd>
                </div>
                <div>
                  <dt>{result.meanMm.toFixed(2)} mm</dt>
                  <dd>from ink to robot line, on average</dd>
                </div>
              </dl>
              <p className="caption">
                The robot file against the photo, on the same {sw} × {sh} mm sheet; within {TOL_MM} mm counts as the same line. This checks the tracing. Once the robot has drawn it, a photo of its drawing checks the real result.
              </p>
            </>
          )}
        </div>
        {photo && (
          <figure className="compare-fig">
            <canvas ref={canvas} role="img" aria-label="Map of the sheet: ink the robot draws, ink it leaves out, and robot line without ink" style={{ aspectRatio: `${sw} / ${sh}` }} />
            <ul className="compare-key">
              <li>
                <i className="k-matched" /> drawn by the robot
              </li>
              <li>
                <i className="k-missed" /> left out
              </li>
              <li>
                <i className="k-extra" /> robot line, no ink
              </li>
            </ul>
          </figure>
        )}
      </div>
    </section>
  );
}
