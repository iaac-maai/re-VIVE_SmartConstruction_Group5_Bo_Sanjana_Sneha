import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";

export interface Shot {
  position: [number, number, number];
  target: [number, number, number];
}

/**
 * Glides the camera to a shot, or keeps following one (e.g. the pen). Dragging takes over at
 * any time: a preset shot stops gliding as soon as the user orbits.
 */
export function CameraRig({ shot, follow }: { shot: Shot; follow?: () => Shot }) {
  const camera = useThree((s) => s.camera);
  const controls = useThree((s) => s.controls) as OrbitControlsImpl | null;
  const gliding = useRef(true);
  const goalPos = useRef(new THREE.Vector3());
  const goalTarget = useRef(new THREE.Vector3());

  useEffect(() => {
    gliding.current = true;
    goalPos.current.set(...shot.position);
    goalTarget.current.set(...shot.target);
  }, [shot]);

  useEffect(() => {
    if (!controls) return;
    const stop = () => {
      if (!follow) gliding.current = false;
    };
    controls.addEventListener("start", stop);
    return () => controls.removeEventListener("start", stop);
  }, [controls, follow]);

  useFrame((_, dt) => {
    if (!controls) return;
    if (follow) {
      const s = follow();
      goalPos.current.set(...s.position);
      goalTarget.current.set(...s.target);
    } else if (!gliding.current) return;
    const k = 1 - Math.exp(-dt * (follow ? 8 : 4));
    camera.position.lerp(goalPos.current, k);
    controls.target.lerp(goalTarget.current, k);
    controls.update();
    if (!follow && camera.position.distanceTo(goalPos.current) < 1e-4 && controls.target.distanceTo(goalTarget.current) < 1e-4) gliding.current = false;
  });
  return null;
}
