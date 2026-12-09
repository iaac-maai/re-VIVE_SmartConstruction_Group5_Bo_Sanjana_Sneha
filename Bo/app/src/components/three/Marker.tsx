import { useMemo } from "react";
import * as THREE from "three";

/**
 * A blue marker, built along +z from its tip (z = 0) to its top end (z = 0.15 m), so it fits a
 * 150 mm pen holder on the robot exactly. Place it with the tip position and the tool vector.
 */
const COBALT = "#192a9c";
const WHITE = "#f4f5f8";
const Z_UP = new THREE.Vector3(0, 0, 1);
const Y_TO_Z = new THREE.Euler(Math.PI / 2, 0, 0);

function Part({ r0, r1, h, z, color, rough = 0.35 }: { r0: number; r1: number; h: number; z: number; color: string; rough?: number }) {
  // cylinderGeometry runs along +y: radiusTop (y+) = r1, radiusBottom = r0; turned onto +z
  return (
    <mesh position={[0, 0, z + h / 2]} rotation={Y_TO_Z}>
      <cylinderGeometry args={[r1, r0, h, 40]} />
      <meshStandardMaterial color={color} roughness={rough} metalness={0.05} />
    </mesh>
  );
}

export function MarkerBody() {
  return (
    <group>
      <Part r0={0.0011} r1={0.0042} h={0.012} z={0} color={COBALT} rough={0.6} />
      <Part r0={0.0055} r1={0.0072} h={0.01} z={0.012} color={COBALT} />
      <Part r0={0.0075} r1={0.0075} h={0.1} z={0.022} color={WHITE} rough={0.25} />
      <Part r0={0.0077} r1={0.0077} h={0.008} z={0.05} color={COBALT} />
      <Part r0={0.0079} r1={0.0079} h={0.028} z={0.122} color={COBALT} />
    </group>
  );
}

/** Marker at a tip position (board frame, m) along the tool vector n (pen top -> tip). */
export function Marker({ tip, n, onPaper }: { tip: [number, number, number]; n: [number, number, number]; onPaper: boolean }) {
  const q = useMemo(() => {
    const up = new THREE.Vector3(-n[0], -n[1], -n[2]).normalize();
    return new THREE.Quaternion().setFromUnitVectors(Z_UP, up);
  }, [n]);
  const h = Math.max(0, tip[2]);
  return (
    <group>
      <group position={tip} quaternion={q}>
        <MarkerBody />
      </group>
      {/* contact shadow: sharp when touching, soft and faint when lifted */}
      <mesh position={[tip[0], tip[1], 0.00003]}>
        <circleGeometry args={[0.004 + h * 0.25, 32]} />
        <meshBasicMaterial color="#0b0b0f" transparent opacity={onPaper ? 0.28 : Math.max(0.04, 0.2 - h * 6)} depthWrite={false} />
      </mesh>
    </group>
  );
}
