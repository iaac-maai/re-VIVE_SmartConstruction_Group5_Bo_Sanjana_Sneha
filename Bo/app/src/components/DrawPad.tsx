import { useEffect, useRef, useState } from "react";
import { PAD_HEADER, PAD_SHEET, padStats, rowLine, toCsv, toRows, type PadPoint, type PadRow } from "../lib/drawPad";
import { Confirm } from "./Confirm";
import { prefersReducedMotion } from "../lib/pixels";

const INK = "#192a9c";
const LIVE = 6; // pixel size while the pen is down
const RESOLVE = [12, 8, 5, 3, 0]; // then it sharpens, in steps, when the pen lifts
const STEP_MS = 60;
const TAIL = 6;

/**
 * No-code programming, in one gesture: draw on the sheet and every point becomes a robot target,
 * at the speed the hand moved. The line arrives in pixels and sharpens when the pen lifts.
 */
export function DrawPad() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const off = useRef<HTMLCanvasElement | null>(null);
  const strokes = useRef<PadPoint[][]>([]);
  const live = useRef<PadPoint[] | null>(null);
  const t0 = useRef(0);
  const timer = useRef(0);
  const raf = useRef(0);
  const [rows, setRows] = useState<PadRow[]>([]);
  const [stats, setStats] = useState({ targets: 0, lengthMm: 0, speed: 0 });
  const [started, setStarted] = useState(false);
  const [done, setDone] = useState<number | null>(null);

  const render = (size: number) => {
    const c = canvas.current;
    const g = c?.getContext("2d");
    if (!c || !g) return;
    const W = c.width;
    const H = c.height;
    const dpr = W / Math.max(1, c.clientWidth);
    const draw = (ctx: CanvasRenderingContext2D, sx: number, sy: number, lw: number) => {
      ctx.strokeStyle = INK;
      ctx.fillStyle = INK;
      ctx.lineWidth = lw;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      for (const s of strokes.current) {
        if (s.length === 1) {
          ctx.beginPath();
          ctx.arc(s[0]!.x * sx, s[0]!.y * sy, lw / 2, 0, Math.PI * 2);
          ctx.fill();
          continue;
        }
        ctx.beginPath();
        s.forEach((p, i) => (i ? ctx.lineTo(p.x * sx, p.y * sy) : ctx.moveTo(p.x * sx, p.y * sy)));
        ctx.stroke();
      }
    };
    g.clearRect(0, 0, W, H);
    if (!size) {
      draw(g, W / PAD_SHEET[0], H / PAD_SHEET[1], 2.4 * dpr);
      return;
    }
    const o = (off.current ??= document.createElement("canvas"));
    const cw = Math.max(1, Math.round(W / (size * dpr)));
    const ch = Math.max(1, Math.round(H / (size * dpr)));
    o.width = cw;
    o.height = ch;
    const og = o.getContext("2d", { willReadFrequently: true });
    if (!og) return;
    draw(og, cw / PAD_SHEET[0], ch / PAD_SHEET[1], 1);
    const d = og.getImageData(0, 0, cw, ch);
    for (let i = 0; i < d.data.length; i += 4) {
      const on = d.data[i + 3]! > 20; // any ink in the block: a full ink pixel
      d.data[i] = 0x19;
      d.data[i + 1] = 0x2a;
      d.data[i + 2] = 0x9c;
      d.data[i + 3] = on ? 255 : 0;
    }
    og.putImageData(d, 0, 0);
    g.imageSmoothingEnabled = false;
    g.drawImage(o, 0, 0, W, H);
  };

  const resolve = () => {
    window.clearTimeout(timer.current);
    if (prefersReducedMotion()) return render(0);
    let k = 0;
    const tick = () => {
      render(RESOLVE[k]!);
      if (++k < RESOLVE.length) timer.current = window.setTimeout(tick, STEP_MS);
    };
    tick();
  };

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const fit = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      c.width = Math.round(c.clientWidth * dpr);
      c.height = Math.round(c.clientHeight * dpr);
      render(0);
    };
    const ro = new ResizeObserver(fit);
    ro.observe(c);
    fit();
    return () => {
      ro.disconnect();
      window.clearTimeout(timer.current);
      cancelAnimationFrame(raf.current);
    };
  }, []);

  const toMm = (e: { clientX: number; clientY: number }): PadPoint => {
    const r = canvas.current!.getBoundingClientRect();
    return {
      x: ((e.clientX - r.left) / r.width) * PAD_SHEET[0],
      y: ((e.clientY - r.top) / r.height) * PAD_SHEET[1],
      t: (performance.now() - t0.current) / 1000,
    };
  };

  const onDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    window.clearTimeout(timer.current);
    if (!strokes.current.length) t0.current = performance.now();
    live.current = [toMm(e)];
    strokes.current.push(live.current);
    setStarted(true);
    render(LIVE);
  };

  const onMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const s = live.current;
    if (!s) return;
    const evs = e.nativeEvent.getCoalescedEvents?.() ?? [e.nativeEvent];
    for (const ev of evs) {
      const p = toMm(ev);
      const q = s[s.length - 1]!;
      if (Math.hypot(p.x - q.x, p.y - q.y) >= 0.5) s.push(p);
    }
    if (!raf.current)
      raf.current = requestAnimationFrame(() => {
        raf.current = 0;
        render(LIVE);
      });
  };

  const onUp = () => {
    if (!live.current) return;
    live.current = null;
    setRows(toRows(strokes.current));
    setStats(padStats(strokes.current));
    resolve();
  };

  const clear = () => {
    strokes.current = [];
    live.current = null;
    setRows([]);
    setStats({ targets: 0, lengthMm: 0, speed: 0 });
    setStarted(false);
    render(0);
  };

  const download = () => {
    const url = URL.createObjectURL(new Blob([toCsv(rows)], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "my-line_robot.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setDone(rows.length);
  };

  const tail = rows.slice(-TAIL).map(rowLine);

  return (
    <div className="pad">
      <div className="pad-sheet">
        <canvas
          ref={canvas}
          aria-label="Drawing sheet: draw a line with the mouse, a finger or a pen"
          onPointerDown={onDown}
          onPointerMove={onMove}
          onPointerUp={onUp}
          onPointerCancel={onUp}
        />
        {!started && (
          <p className="pad-hint" aria-hidden="true">
            Draw here <span>✳</span>
          </p>
        )}
      </div>
      <dl className="rules mid pad-stats" aria-live="polite">
        <div>
          <dt>{stats.targets.toLocaleString("en")}</dt>
          <dd>robot targets</dd>
        </div>
        <div>
          <dt>{Math.round(stats.lengthMm)} mm</dt>
          <dd>of line</dd>
        </div>
        <div>
          <dt>{Math.round(stats.speed)} mm/s</dt>
          <dd>your hand's average speed</dd>
        </div>
      </dl>
      <pre className="csv-sample pad-csv" aria-label="The last rows of your robot file">
        {[PAD_HEADER, ...(tail.length ? (rows.length > TAIL ? ["…", ...tail] : tail) : ["… draw a line on the sheet"])].join("\n")}
      </pre>
      <div className="row">
        <button className="pill primary" onClick={download} disabled={!rows.length}>
          Download your robot file <span aria-hidden="true">↓</span>
        </button>
        <button className="pill" onClick={clear} disabled={!started}>
          Clear the sheet
        </button>
      </div>
      {done !== null && (
        <Confirm title="Your robot file is downloaded" onClose={() => setDone(null)}>
          <p>
            my-line_robot.csv · {done} targets. Every point of your line is a robot target, at the speed your hand moved.
          </p>
        </Confirm>
      )}
    </div>
  );
}
