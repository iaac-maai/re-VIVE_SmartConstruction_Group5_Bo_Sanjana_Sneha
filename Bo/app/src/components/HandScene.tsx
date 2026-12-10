import { OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useCallback, useMemo, useState } from "react";
import { drawExtent, penAt, type Timeline } from "../lib/timeline";
import { CameraRig, type Shot } from "./three/CameraRig";
import { Ink } from "./three/Ink";
import { Marker } from "./three/Marker";

/**
 * 02 Hand simulation: a blue marker drawing on a sheet of paper, driven by the model's prediction.
 * Board frame inside (metres, z up, sheet origin = the CSV's 0,0); the group turns it y-up for three.js.
 */
type View = "angle" | "top" | "side" | "close";
const VIEWS: { id: View; label: string }[] = [
  { id: "angle", label: "Angle" },
  { id: "top", label: "Top" },
  { id: "side", label: "Side" },
  { id: "close", label: "Pen close-up" },
];

/** board (x, y, z) in metres -> three.js world (y up) */
const W = (x: number, y: number, z: number): [number, number, number] => [x, z, -y];

export function HandScene({ tl, time, sheetMm, widths }: { tl: Timeline; time: number; sheetMm?: [number, number]; widths?: readonly (number | null)[] }) {
  const [view, setView] = useState<View>("angle");
  const sheet = useMemo(() => {
    if (sheetMm) return { x0: 0, y0: 0, x1: sheetMm[0], y1: sheetMm[1] };
    const e = drawExtent(tl.rows);
    const m = Math.max(20, 0.12 * Math.max(e.x1 - e.x0, e.y1 - e.y0));
    return { x0: e.x0 - m, y0: e.y0 - m, x1: e.x1 + m, y1: e.y1 + m };
  }, [tl, sheetMm]);

  const cx = (sheet.x0 + sheet.x1) / 2000;
  const cy = (sheet.y0 + sheet.y1) / 2000;
  const size = Math.max(sheet.x1 - sheet.x0, sheet.y1 - sheet.y0) / 1000;

  const shot = useMemo<Shot>(() => {
    const t = W(cx, cy, 0);
    switch (view) {
      case "top":
        return { position: W(cx, cy - 0.0001, size * 1.45), target: t };
      case "side":
        return { position: W(cx, cy - size * 1.35, size * 0.28), target: W(cx, cy, size * 0.06) };
      default:
        return { position: W(cx + size * 0.7, cy - size * 1.25, size * 1.15), target: W(cx, cy, size * 0.05) };
    }
  }, [view, cx, cy, size]);

  const pen = penAt(tl, time);
  const tip: [number, number, number] = pen ? [pen.x / 1000, pen.y / 1000, Math.max(0, pen.z) / 1000] : [cx, cy, 0.02];
  const n: [number, number, number] = pen ? [pen.nx, pen.ny, pen.nz] : [0, 0, -1];

  const follow = useCallback((): Shot => {
    const p = penAt(tl, time);
    const x = (p?.x ?? cx * 1000) / 1000;
    const y = (p?.y ?? cy * 1000) / 1000;
    return { position: W(x + 0.07, y - 0.12, 0.09), target: W(x, y, 0.025) };
  }, [tl, time, cx, cy]);

  return (
    <>
      <Canvas camera={{ position: shot.position, fov: 35, near: 0.002, far: 20 }} dpr={[1, 2]} shadows={false} aria-label="Hand simulation: a blue marker drawing on paper">
        <color attach="background" args={["#192a9c"]} />
        <ambientLight intensity={0.85} />
        <directionalLight position={[0.6, 1.4, 0.8]} intensity={1.8} />
        <directionalLight position={[-0.8, 0.6, -0.4]} intensity={0.5} />
        <OrbitControls makeDefault enableDamping dampingFactor={0.12} minDistance={0.05} maxDistance={2} maxPolarAngle={Math.PI * 0.49} />
        <CameraRig shot={shot} follow={view === "close" ? follow : undefined} />
        <group rotation={[-Math.PI / 2, 0, 0]}>
          {/* desk */}
          <mesh position={[cx, cy, -0.0012]}>
            <planeGeometry args={[size * 6, size * 6]} />
            <meshStandardMaterial color="#1f2fa8" roughness={0.95} />
          </mesh>
          {/* paper */}
          <mesh position={[cx, cy, -0.0002]}>
            <boxGeometry args={[(sheet.x1 - sheet.x0) / 1000, (sheet.y1 - sheet.y0) / 1000, 0.0004]} />
            <meshStandardMaterial color="#ffffff" emissive="#ffffff" emissiveIntensity={0.28} roughness={0.9} />
          </mesh>
          <Ink tl={tl} time={time} widths={widths} />
          <Marker tip={tip} n={n} onPaper={!!pen?.drawing} />
        </group>
      </Canvas>
      <div className="hud">
        <div className="view-switch" role="group" aria-label="Camera">
          {VIEWS.map((v) => (
            <button key={v.id} className="chip" aria-pressed={view === v.id} onClick={() => setView(v.id)}>
              {v.label}
            </button>
          ))}
        </div>
      </div>
    </>
  );
}
