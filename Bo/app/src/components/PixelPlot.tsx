import { useEffect, useRef } from "react";
import { asset } from "../lib/asset";
import { prefersReducedMotion } from "../lib/pixels";
import { composeFrieze, parseStrokes, pathData, plotCells, SHEET_MM, type PlotCell, type Stroke } from "../lib/plot";

const CELL = 4; // CSS px per plotted pixel
const PLOT_S = 12; // seconds to plot one frieze
const HOLD_S = 2.4;
const FADE_STEPS = 8;
const FADE_MS = 70;

const DRAWINGS = [
  "media/curved-connection-traced.svg",
  "media/circular-pavilion-traced.svg",
  "media/columns-traced.svg",
  "media/ramp-up-traced.svg",
] as const;

/**
 * The landing hero's illustration: a wide frieze recomposed from the app's own traced drawings
 * (the curved connection, circular pavilion, columns and ramp sketches: pieces, some mirrored, overlapping), plotted pixel by pixel in stroke
 * order by a white pen pixel. When done it holds, dissolves in pixels, and a new frieze starts.
 * Click to skip ahead.
 */
export function PixelPlot() {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const skip = useRef(false);

  useEffect(() => {
    const c = canvas.current;
    const w = wrap.current;
    if (!c || !w) return;
    let alive = true;
    let raf = 0;
    let visible = true;
    const drawings: Stroke[][] = [];

    const ink = () => getComputedStyle(w).getPropertyValue("--accent").trim() || "#dfff3c";
    const size = () => {
      const r = w.getBoundingClientRect();
      const cols = Math.max(10, Math.floor(r.width / CELL));
      const rows = Math.max(8, Math.floor(r.height / CELL));
      c.width = cols;
      c.height = rows;
      c.style.width = `${cols * CELL}px`;
      c.style.height = `${rows * CELL}px`;
      return { cols, rows };
    };

    const run = async () => {
      const texts = await Promise.all(DRAWINGS.map((src) => fetch(asset(src)).then((r) => r.text())));
      if (!alive) return;
      texts.forEach((t) => drawings.push(parseStrokes(pathData(t))));
      const g = c.getContext("2d");
      if (!g) return;
      const { cols, rows } = size();
      const sheet: [number, number] = [(SHEET_MM[1] * cols) / rows, SHEET_MM[1]];
      const frieze = () => plotCells(composeFrieze(drawings, sheet[0], 1 + Math.floor(Math.random() * 2147483000)), cols, rows, sheet);

      if (prefersReducedMotion()) {
        g.fillStyle = ink();
        frieze().forEach((p) => g.fillRect(p.x, p.y, 1, 1));
        return;
      }

      while (alive) {
        const cells = frieze();
        g.clearRect(0, 0, cols, rows);
        // plot
        let i = 0;
        let pen: PlotCell | null = null;
        await new Promise<void>((done) => {
          let t0 = performance.now();
          const frame = (now: number) => {
            if (!alive) return done();
            if (!visible) {
              t0 = now - (i / cells.length) * PLOT_S * 1000; // pause while off screen
              raf = requestAnimationFrame(frame);
              return;
            }
            const target = skip.current ? cells.length : Math.min(cells.length, Math.floor(((now - t0) / 1000 / PLOT_S) * cells.length));
            g.fillStyle = ink();
            if (pen) g.fillRect(pen.x, pen.y, 1, 1);
            for (; i < target; i++) g.fillRect(cells[i]!.x, cells[i]!.y, 1, 1);
            pen = cells[Math.max(0, i - 1)] ?? null;
            if (pen && i < cells.length) {
              g.fillStyle = "#ffffff";
              g.fillRect(pen.x, pen.y, 1, 1);
            }
            if (i >= cells.length) return done();
            raf = requestAnimationFrame(frame);
          };
          raf = requestAnimationFrame(frame);
        });
        // hold, then dissolve in stepped batches
        const wasSkip = skip.current;
        skip.current = false;
        if (!wasSkip) await wait(HOLD_S * 1000, () => skip.current);
        skip.current = false;
        const lit = shuffle(cells.slice());
        for (let k = 1; k <= FADE_STEPS && alive; k++) {
          const upto = Math.floor((lit.length * k) / FADE_STEPS);
          for (let j = Math.floor((lit.length * (k - 1)) / FADE_STEPS); j < upto; j++) g.clearRect(lit[j]!.x, lit[j]!.y, 1, 1);
          await wait(FADE_MS);
        }
      }
    };

    const io = new IntersectionObserver(([e]) => (visible = !!e?.isIntersecting));
    io.observe(w);
    void run();
    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      io.disconnect();
    };
  }, []);

  return (
    <div className="pixel-plot">
      <div ref={wrap} className="plot-sheet" onClick={() => (skip.current = true)} title="Click for a new frieze">
        <canvas ref={canvas} role="img" aria-label="A frieze made from four of our architectural sketches, as traced by the app, drawn pixel by pixel in stroke order" />
      </div>
    </div>
  );
}

function wait(ms: number, until?: () => boolean): Promise<void> {
  return new Promise((r) => {
    const t0 = performance.now();
    const tick = () => (performance.now() - t0 >= ms || until?.() ? r() : setTimeout(tick, 50));
    tick();
  });
}

function shuffle<T>(a: T[]): T[] {
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j]!, a[i]!];
  }
  return a;
}
