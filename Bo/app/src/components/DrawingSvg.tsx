import { useMemo } from "react";
import type { RobotRow } from "../lib/robotCsv";
import { drawExtent } from "../lib/timeline";

/** The drawing itself, from the robot rows: one path per stroke, in currentColor. */
export function DrawingSvg({ rows, strokeWidth = 1.6, title }: { rows: readonly RobotRow[]; strokeWidth?: number; title?: string }) {
  const { paths, view } = useMemo(() => {
    const draw = rows.filter((r) => r.kind === "draw");
    if (!draw.length) return { paths: [] as string[], view: "0 0 1 1" };
    const e = drawExtent(rows);
    const pad = Math.max(e.x1 - e.x0, e.y1 - e.y0) * 0.06;
    const by = new Map<number, RobotRow[]>();
    for (const r of draw) by.set(r.stroke, [...(by.get(r.stroke) ?? []), r]);
    // board y points up, SVG y points down
    const paths = [...by.values()].map((pts) => pts.map((p, k) => `${k ? "L" : "M"}${(p.x - e.x0 + pad).toFixed(1)} ${(e.y1 - p.y + pad).toFixed(1)}`).join(" "));
    return { paths, view: `0 0 ${(e.x1 - e.x0 + 2 * pad).toFixed(1)} ${(e.y1 - e.y0 + 2 * pad).toFixed(1)}` };
  }, [rows]);
  return (
    <svg viewBox={view} role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : true} preserveAspectRatio="xMidYMid meet">
      {paths.map((d, k) => (
        <path key={k} d={d} fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      ))}
    </svg>
  );
}
