import type { CSSProperties } from "react";
import type { usePlayback } from "../lib/usePlayback";

type Playback = ReturnType<typeof usePlayback>;

/** Speed slider runs on a log scale: 0.1x .. 4x, with 1x in a reachable middle. */
const RATE_MIN = 0.1;
const RATE_MAX = 4;
const toSlider = (r: number) => Math.log(r / RATE_MIN) / Math.log(RATE_MAX / RATE_MIN);
const fromSlider = (v: number) => {
  const r = RATE_MIN * Math.pow(RATE_MAX / RATE_MIN, v);
  // snap near the round values people look for
  for (const s of [0.25, 0.5, 1, 2]) if (Math.abs(r - s) / s < 0.06) return s;
  return Math.round(r * 100) / 100;
};

export function Transport({ pb, duration, ticks = [] }: { pb: Playback; duration: number; ticks?: number[] }) {
  const fill = (v: number, max: number): CSSProperties => ({ ["--fill" as string]: `${(v / (max || 1)) * 100}%` });
  return (
    <div className="transport" role="group" aria-label="Playback">
      <button className="play" onClick={pb.toggle} aria-label={pb.playing ? "Pause" : "Play"}>
        {pb.playing ? (
          <svg width="18" height="20" viewBox="0 0 18 20" aria-hidden="true">
            <rect x="2" y="1" width="5" height="18" rx="1.5" fill="currentColor" />
            <rect x="11" y="1" width="5" height="18" rx="1.5" fill="currentColor" />
          </svg>
        ) : (
          <svg width="18" height="20" viewBox="0 0 18 20" aria-hidden="true">
            <path d="M3 1.5L17 10L3 18.5Z" fill="currentColor" />
          </svg>
        )}
      </button>
      <div className="scrub">
        <div className="ticks" aria-hidden="true">
          {ticks.map((t, k) => (
            <i key={k} style={{ left: `${(t / (duration || 1)) * 100}%` }} />
          ))}
        </div>
        <input
          type="range"
          min={0}
          max={duration}
          step={0.005}
          value={pb.time}
          style={fill(pb.time, duration)}
          onChange={(e) => pb.seek(Number(e.target.value))}
          aria-label="Moment in the drawing"
          aria-valuetext={`${pb.time.toFixed(2)} of ${duration.toFixed(2)} seconds`}
        />
        <div className="times">
          <span className="cap num">{pb.time.toFixed(2)} s</span>
          <span className="cap num">{duration.toFixed(2)} s</span>
        </div>
      </div>
      <label className="rate">
        <span className="row" style={{ justifyContent: "space-between" }}>
          <span className="cap">Speed</span>
          <span className="cap num" style={{ color: "var(--fg)" }}>{pb.rate}×</span>
        </span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.001}
          value={toSlider(pb.rate)}
          style={fill(toSlider(pb.rate), 1)}
          onChange={(e) => pb.setRate(fromSlider(Number(e.target.value)))}
          aria-label="Playback speed"
          aria-valuetext={`${pb.rate} times`}
        />
      </label>
    </div>
  );
}
