/** A small profile along one stroke, with the play head. Values in, no axes: the number beside it is the reading. */
export function Sparkline({ points, now, t0, t1, label }: { points: { t: number; v: number }[]; now: number; t0: number; t1: number; label: string }) {
  if (points.length < 2) return null;
  const W = 200;
  const H = 44;
  const vs = points.map((p) => p.v);
  let lo = Math.min(...vs);
  let hi = Math.max(...vs);
  if (hi - lo < 1e-6) {
    lo -= 1;
    hi += 1;
  }
  const X = (t: number) => ((t - t0) / (t1 - t0 || 1)) * W;
  const Y = (v: number) => H - 3 - ((v - lo) / (hi - lo)) * (H - 6);
  const d = points.map((p, k) => `${k ? "L" : "M"}${X(p.t).toFixed(1)} ${Y(p.v).toFixed(1)}`).join(" ");
  const x = Math.min(W, Math.max(0, X(now)));
  return (
    <svg className="spark" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={label}>
      <path d={d} fill="none" stroke="currentColor" strokeOpacity={0.35} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
      <clipPath id={`c-${label.replace(/\W/g, "")}`}>
        <rect x={0} y={0} width={x} height={H} />
      </clipPath>
      <path d={d} fill="none" stroke="currentColor" strokeWidth={2} vectorEffect="non-scaling-stroke" clipPath={`url(#c-${label.replace(/\W/g, "")})`} />
      <line x1={x} x2={x} y1={0} y2={H} stroke="var(--accent)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
