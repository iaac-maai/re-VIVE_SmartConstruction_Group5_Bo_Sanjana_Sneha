import { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { rowWidthMm } from "../../lib/inkWidth";
import { penAt, type Timeline } from "../../lib/timeline";

/**
 * The marker line on the paper, in the board frame (metres, z up), as one flat ribbon mesh.
 * Width: measured in the photo when the project has it, else from the predicted pressure (press depth).
 * The full ribbon is built once; playback only moves the draw range, plus one partial quad.
 */
const INK = "#192a9c";
const LIFT = 0.00006; // just above the paper, no z-fighting



function quad(out: Float32Array, o: number, x1: number, y1: number, w1: number, x2: number, y2: number, w2: number) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1e-9;
  const ux = dx / len;
  const uy = dy / len;
  // extend each end by half its width so joints close without caps
  const ax = x1 - ux * w1 * 0.5;
  const ay = y1 - uy * w1 * 0.5;
  const bx = x2 + ux * w2 * 0.5;
  const by = y2 + uy * w2 * 0.5;
  const nx = -uy;
  const ny = ux;
  const v = [
    [ax + nx * w1 * 0.5, ay + ny * w1 * 0.5],
    [ax - nx * w1 * 0.5, ay - ny * w1 * 0.5],
    [bx + nx * w2 * 0.5, by + ny * w2 * 0.5],
    [bx - nx * w2 * 0.5, by - ny * w2 * 0.5],
  ] as const;
  const tri = [0, 1, 2, 2, 1, 3];
  tri.forEach((i, k) => {
    out[o + k * 3] = v[i]![0];
    out[o + k * 3 + 1] = v[i]![1];
    out[o + k * 3 + 2] = LIFT;
  });
}

export function Ink({ tl, time, ghost = true, widths }: { tl: Timeline; time: number; ghost?: boolean; widths?: readonly (number | null)[] }) {
  const { full, before } = useMemo(() => {
    const draw = tl.segments.filter((s) => s.drawing);
    const pos = new Float32Array(draw.length * 18);
    const before: number[] = [];
    let q = 0;
    tl.segments.forEach((s) => {
      before.push(q);
      if (!s.drawing) return;
      quad(pos, q * 18, s.from.x / 1000, s.from.y / 1000, rowWidthMm(s.from, widths) / 1000, s.to.x / 1000, s.to.y / 1000, rowWidthMm(s.to, widths) / 1000);
      q++;
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    return { full: g, before };
  }, [tl, widths]);

  // the strokes still to come: thin lines (overlapping transparent quads would bead)
  const ghostGeom = useMemo(() => {
    const pts: number[] = [];
    for (const s of tl.segments) if (s.drawing) pts.push(s.from.x / 1000, s.from.y / 1000, LIFT / 2, s.to.x / 1000, s.to.y / 1000, LIFT / 2);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    return g;
  }, [tl]);
  const partial = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(18), 3));
    return g;
  }, []);
  const partialMesh = useRef<THREE.Mesh>(null);

  useLayoutEffect(() => {
    const pen = penAt(tl, time);
    const k = pen?.segment ?? -1;
    full.setDrawRange(0, k < 0 ? 0 : before[k]! * 6);
    const seg = k >= 0 ? tl.segments[k] : undefined;
    const show = !!(pen && seg && seg.drawing);
    if (partialMesh.current) partialMesh.current.visible = show;
    if (show) {
      const arr = partial.getAttribute("position") as THREE.BufferAttribute;
      const w1 = rowWidthMm(seg.from, widths);
      const w2 = rowWidthMm(seg.to, widths);
      const all = Math.hypot(seg.to.x - seg.from.x, seg.to.y - seg.from.y);
      const u = all > 0 ? Math.min(1, Math.hypot(pen.x - seg.from.x, pen.y - seg.from.y) / all) : 1;
      quad(arr.array as Float32Array, 0, seg.from.x / 1000, seg.from.y / 1000, w1 / 1000, pen.x / 1000, pen.y / 1000, (w1 + (w2 - w1) * u) / 1000);
      arr.needsUpdate = true;
      partial.computeBoundingSphere();
    }
  }, [tl, time, full, before, partial, widths]);

  useLayoutEffect(
    () => () => {
      full.dispose();
      ghostGeom.dispose();
      partial.dispose();
    },
    [full, ghostGeom, partial],
  );

  return (
    <group>
      {ghost && (
        <lineSegments geometry={ghostGeom} renderOrder={1}>
          <lineBasicMaterial color={INK} transparent opacity={0.28} depthWrite={false} />
        </lineSegments>
      )}
      <mesh geometry={full} renderOrder={2}>
        <meshBasicMaterial color={INK} side={THREE.DoubleSide} />
      </mesh>
      <mesh ref={partialMesh} geometry={partial} renderOrder={2}>
        <meshBasicMaterial color={INK} side={THREE.DoubleSide} />
      </mesh>
    </group>
  );
}
