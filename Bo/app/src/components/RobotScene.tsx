import { Grid, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useCallback, useLayoutEffect, useMemo, useRef, type ReactNode } from "react";
import * as THREE from "three";
import { drawExtent, penAt, type Timeline } from "../lib/timeline";
import { linkFrames, type Joints } from "../lib/ur/kinematics";
import { column, position, type Mat4 } from "../lib/ur/math";
import type { URModel } from "../lib/ur/models";
import { boardFrame, type Cell } from "../lib/ur/plan";
import { CameraRig, type Shot } from "./three/CameraRig";
import type { RobotView } from "../lib/workflow";
import { Ink } from "./three/Ink";
import { MarkerBody } from "./three/Marker";

/**
 * 03 Robot simulation: a Universal Robots arm driven by the planned joints (closed-form IK on the
 * robot file), holding the same blue marker, drawing on the same sheet.
 *
 * The arm is drawn link by link in its Denavit–Hartenberg frames, so the shapes always follow the
 * maths. Shapes are a clean stand-in for the UR (true link lengths and joint axes, simplified
 * housings), matching the Blender render on the landing page.
 * Inside the scene group: robot base frame (z up, metres). The group turns it y-up for three.js.
 */


const ALU = "#e6e8ee";
const CAP = "#192a9c";
const DARK = "#1c1c22";
const W = (p: readonly [number, number, number] | number[]): [number, number, number] => [p[0]!, p[2]!, -p[1]!];
const Z = new THREE.Vector3(0, 1, 0);

/** cylinder between two local points (frame-local, metres) */
function Seg({ a, b, r, color, rough = 0.32 }: { a: [number, number, number]; b: [number, number, number]; r: number; color: string; rough?: number }) {
  const { pos, q, len } = useMemo(() => {
    const va = new THREE.Vector3(...a);
    const vb = new THREE.Vector3(...b);
    const d = vb.clone().sub(va);
    return { pos: va.clone().add(vb).multiplyScalar(0.5), q: new THREE.Quaternion().setFromUnitVectors(Z, d.clone().normalize()), len: d.length() };
  }, [a, b]);
  return (
    <mesh position={pos} quaternion={q}>
      <cylinderGeometry args={[r, r, len, 40]} />
      <meshStandardMaterial color={color} roughness={rough} metalness={0.08} />
    </mesh>
  );
}

/** One DH frame: a group whose matrix is set from the kinematics every render. */
function Frame({ m, children }: { m: Mat4 | undefined; children: ReactNode }) {
  const ref = useRef<THREE.Group>(null);
  useLayoutEffect(() => {
    const g = ref.current;
    if (!g || !m) return;
    g.matrix.set(...(m as [number, number, number, number, number, number, number, number, number, number, number, number, number, number, number, number]));
    g.matrixWorldNeedsUpdate = true;
  });
  return (
    <group ref={ref} matrixAutoUpdate={false} visible={!!m}>
      {children}
    </group>
  );
}

function Arm({ model, q, toolLength }: { model: URModel; q: Joints | null; toolLength: number }) {
  const F = q ? linkFrames(model, q) : [];
  const s = Math.abs(model.a2) / 0.425; // shapes scale with the arm
  const SH = 0.138 * s; // upper arm offset along the shared shoulder/elbow/wrist-1 axis
  const EL = Math.max(0.004, SH - 0.131 * s); // forearm offset
  const r = (v: number) => v * s;
  return (
    <group>
      {/* frame 0: base and pan housing */}
      <Seg a={[0, 0, 0]} b={[0, 0, r(0.09)]} r={r(0.075)} color={ALU} />
      <Seg a={[0, 0, r(0.088)]} b={[0, 0, r(0.1)]} r={r(0.077)} color={CAP} />
      <Seg a={[0, 0, r(0.1)]} b={[0, 0, model.d1 + r(0.035)]} r={r(0.062)} color={ALU} />
      <Frame m={F[1]}>
        <Seg a={[0, 0, -r(0.02)]} b={[0, 0, SH + r(0.05)]} r={r(0.062)} color={ALU} />
        <Seg a={[0, 0, SH + r(0.05)]} b={[0, 0, SH + r(0.062)]} r={r(0.063)} color={CAP} />
      </Frame>
      <Frame m={F[2]}>
        <Seg a={[-model.a2, 0, SH]} b={[0, 0, SH]} r={r(0.045)} color={ALU} />
        <Seg a={[0, 0, EL - r(0.03)]} b={[0, 0, SH + r(0.04)]} r={r(0.05)} color={ALU} />
        <Seg a={[0, 0, SH + r(0.04)]} b={[0, 0, SH + r(0.052)]} r={r(0.051)} color={CAP} />
      </Frame>
      <Frame m={F[3]}>
        <Seg a={[-model.a3, 0, EL]} b={[0, 0, EL]} r={r(0.036)} color={ALU} />
        <Seg a={[0, 0, EL - r(0.03)]} b={[0, 0, model.d4 + r(0.04)]} r={r(0.042)} color={ALU} />
        <Seg a={[0, 0, EL - r(0.042)]} b={[0, 0, EL - r(0.03)]} r={r(0.043)} color={CAP} />
      </Frame>
      <Frame m={F[4]}>
        <Seg a={[0, 0, -r(0.04)]} b={[0, 0, model.d5 + r(0.03)]} r={r(0.042)} color={ALU} />
        <Seg a={[0, 0, model.d5 + r(0.03)]} b={[0, 0, model.d5 + r(0.042)]} r={r(0.043)} color={CAP} />
      </Frame>
      <Frame m={F[5]}>
        <Seg a={[0, 0, -r(0.01)]} b={[0, 0, model.d6 - r(0.005)]} r={r(0.04)} color={ALU} />
      </Frame>
      <Frame m={F[6]}>
        <Seg a={[0, 0, -0.004]} b={[0, 0, 0.006]} r={0.032} color={DARK} rough={0.6} />
        <Seg a={[0, 0, 0.006]} b={[0, 0, 0.04]} r={0.02} color={DARK} rough={0.6} />
        {/* the marker: tip at +toolLength on the flange z axis */}
        <group position={[0, 0, toolLength]} rotation={[Math.PI, 0, 0]} scale={[1, 1, toolLength / 0.15]}>
          <MarkerBody />
        </group>
      </Frame>
    </group>
  );
}

interface Props {
  tl: Timeline;
  model: URModel;
  cell: Cell;
  q: Joints | null;
  time: number;
  view: RobotView;
  spin: boolean;
  sheetMm?: [number, number];
  /** Line width measured in the photo, per CSV row. */
  widths?: readonly (number | null)[];
}

export function RobotScene({ tl, model, cell, q, time, view, spin, sheetMm, widths }: Props) {
  const B = useMemo(() => boardFrame(cell), [cell]);
  const Bm = useMemo(() => new THREE.Matrix4().set(...(B as [number, number, number, number, number, number, number, number, number, number, number, number, number, number, number, number])), [B]);
  const sheet = useMemo(() => {
    if (sheetMm) return { x0: 0, y0: 0, x1: sheetMm[0], y1: sheetMm[1] };
    const e = drawExtent(tl.rows);
    const m = Math.max(20, 0.12 * Math.max(e.x1 - e.x0, e.y1 - e.y0));
    return { x0: e.x0 - m, y0: e.y0 - m, x1: e.x1 + m, y1: e.y1 + m };
  }, [tl, sheetMm]);
  const paperCentre = useMemo(() => new THREE.Vector3((sheet.x0 + sheet.x1) / 2000, (sheet.y0 + sheet.y1) / 2000, 0).applyMatrix4(Bm), [sheet, Bm]);

  const reach = model.reach;
  const shot = useMemo<Shot>(() => {
    const c: [number, number, number] = [paperCentre.x * 0.55, paperCentre.y * 0.55, 0.22 * reach / 0.85];
    const d = reach * 1.55;
    switch (view) {
      case "front":
        return { position: W([c[0] + d, c[1], c[2] + 0.1]), target: W(c) };
      case "side":
        return { position: W([c[0], c[1] - d, c[2] + 0.1]), target: W(c) };
      case "top":
        return { position: W([c[0], c[1] - 0.001, d * 1.1]), target: W([c[0], c[1], 0]) };
      default:
        return { position: W([c[0] + d * 0.75, c[1] - d * 0.85, c[2] + d * 0.45]), target: W(c) };
    }
  }, [view, paperCentre.x, paperCentre.y, reach]);

  const tip = useMemo(() => {
    if (!q) return null;
    const f = linkFrames(model, q)[6]!;
    const p = position(f);
    const z = column(f, 2);
    return [p[0] + z[0] * cell.toolLength, p[1] + z[1] * cell.toolLength, p[2] + z[2] * cell.toolLength] as [number, number, number];
  }, [q, model, cell.toolLength]);

  const follow = useCallback((): Shot => {
    const t = tip ?? [paperCentre.x, paperCentre.y, 0];
    return { position: W([t[0] + 0.12, t[1] - 0.2, Math.max(0.06, t[2]) + 0.09]), target: W([t[0], t[1], t[2] + 0.03]) };
  }, [tip, paperCentre.x, paperCentre.y]);

  const pen = penAt(tl, time);

  return (
    <Canvas camera={{ position: shot.position, fov: 35, near: 0.005, far: 30 }} dpr={[1, 2]} aria-label={`Robot simulation: a ${model.label} drawing with a blue marker`}>
      <color attach="background" args={["#0b0b0f"]} />
      <hemisphereLight args={["#ffffff", "#1c1c22", 0.9]} />
      <directionalLight position={[2.5, 4, 2]} intensity={2.2} />
      <directionalLight position={[-2, 1.5, -1.5]} intensity={0.6} color="#9aa3ff" />
      <OrbitControls makeDefault enableDamping dampingFactor={0.1} autoRotate={spin && view !== "pen"} autoRotateSpeed={1.2} minDistance={0.08} maxDistance={6} maxPolarAngle={Math.PI * 0.495} />
      <CameraRig shot={shot} follow={view === "pen" ? follow : undefined} />
      <Grid args={[6, 6]} position={[0, -0.0015, 0]} cellSize={0.05} sectionSize={0.25} cellColor="#22222b" sectionColor="#33334a" fadeDistance={5} fadeStrength={1.5} infiniteGrid />
      <group rotation={[-Math.PI / 2, 0, 0]}>
        <Arm model={model} q={q} toolLength={cell.toolLength} />
        <group matrixAutoUpdate={false} matrix={Bm}>
          <mesh position={[(sheet.x0 + sheet.x1) / 2000, (sheet.y0 + sheet.y1) / 2000, -0.0004]}>
            <boxGeometry args={[(sheet.x1 - sheet.x0) / 1000, (sheet.y1 - sheet.y0) / 1000, 0.0008]} />
            <meshStandardMaterial color="#ffffff" roughness={0.9} />
          </mesh>
          <Ink tl={tl} time={time} ghost={false} widths={widths} />
          {tip && pen?.drawing && (
            <mesh position={[pen.x / 1000, pen.y / 1000, 0.0002]}>
              <ringGeometry args={[0.004, 0.0055, 32]} />
              <meshBasicMaterial color="#dfff3c" />
            </mesh>
          )}
        </group>
      </group>
    </Canvas>
  );
}
