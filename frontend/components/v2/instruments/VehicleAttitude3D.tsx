"use client";

/**
 * components/v2/instruments/VehicleAttitude3D.tsx
 *
 * The 14-DOF vehicle view: a procedurally built formula-style car whose motion comes
 * from the solver, not from an animation.
 *
 * What moves, and from what:
 * - body pitch and roll: the solver's pitch_deg and roll_deg channels
 * - each corner's wheel height: that corner's unsprung travel channel
 * - each wheel's spin: that corner's wheel speed channel
 * - the load column at each corner: that corner's wheel load channel
 *
 * Travel is drawn exaggerated (the same x8 the panel labels) because real wheel hop is
 * a few millimetres and would be invisible at this scale. The true numbers are printed
 * in the readout strip under the canvas, so nothing on screen is a number the solver
 * did not produce.
 *
 * Geometry is schematic: proportions follow a formula car, not a CAD surface. It is
 * built from primitives so it can ship without a mesh asset.
 */

import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { ContactShadows, OrbitControls } from "@react-three/drei";
import * as THREE from "three";

import { bodyRotationRad, hubY, wheelSpinRad } from "../../../lib/v2/vehicleFrame";

export const TRAVEL_EXAGGERATION = 8;

const LIME = "#C8F04B";
const BODY = "#4a5563";
const BODY_DARK = "#37404c";
const TRIM = "#5b6673";

export interface CornerState {
  /** Corner label, used for the accessible description. */
  label: "FL" | "FR" | "RL" | "RR";
  /**
   * Unsprung travel in mm at this instant: the hub height above its static
   * position, positive up. Negative is the hub below static (tyre squashed,
   * corner loaded, suspension compressed); positive is above it (tyre
   * extended, corner unloaded, in droop). The view draws the wheel against the
   * arch, so a negative value tucks the wheel up and a positive one hangs it
   * down. vehicleFrame.ts carries the measurement behind that sign.
   */
  travelMm: number;
  /** Wheel load in N at this instant. */
  loadN: number;
  /** Wheel angular speed in rad/s at this instant. */
  wheelSpeedRads: number;
}

export interface VehicleAttitude3DProps {
  pitchDeg: number;
  rollDeg: number;
  corners: CornerState[];
  /** Optional fixed camera for a screenshot-stable view. */
  className?: string;
}

/** Wheelbase and track for the schematic body, in metres. */
const WHEELBASE = 3.0;
const TRACK = 1.62;
const WHEEL_R = 0.33;
const WHEEL_W = 0.24;

function Wheel({ x, z, travelMm, wheelSpeedRads }: { x: number; z: number; travelMm: number; wheelSpeedRads: number }) {
  const ref = useRef<THREE.Group>(null);
  useFrame((_, delta) => {
    if (ref.current) ref.current.rotation.x += wheelSpinRad(wheelSpeedRads, delta);
  });
  const y = hubY(travelMm, TRAVEL_EXAGGERATION);
  return (
    <group position={[x, y, z]}>
      <group ref={ref}>
        <mesh rotation={[0, 0, Math.PI / 2]} castShadow>
          <cylinderGeometry args={[WHEEL_R, WHEEL_R, WHEEL_W, 40]} />
          <meshStandardMaterial color="#0f1318" roughness={0.85} metalness={0.05} />
        </mesh>
        {/* rim, so the spin is visible */}
        <mesh rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[WHEEL_R * 0.55, WHEEL_R * 0.55, WHEEL_W * 1.02, 24]} />
          <meshStandardMaterial color="#8b96a2" roughness={0.35} metalness={0.7} />
        </mesh>
        {[0, 1, 2].map((i) => (
          <mesh key={i} rotation={[(i * Math.PI) / 3, 0, 0]}>
            <boxGeometry args={[WHEEL_W * 1.03, WHEEL_R * 1.1, 0.03]} />
            <meshStandardMaterial color="#aeb8c2" roughness={0.3} metalness={0.8} />
          </mesh>
        ))}
      </group>
    </group>
  );
}

/** A spring and damper drawn as a rod that shortens as the corner compresses. */
function SpringDamper({ from, to, compression }: { from: [number, number, number]; to: [number, number, number]; compression: number }) {
  const mid: [number, number, number] = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2, (from[2] + to[2]) / 2];
  const len = Math.hypot(to[0] - from[0], to[1] - from[1], to[2] - from[2]) * (1 - Math.min(Math.max(compression, -0.25), 0.25));
  const dir = new THREE.Vector3(to[0] - from[0], to[1] - from[1], to[2] - from[2]).normalize();
  const quat = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
  return (
    <mesh position={mid} quaternion={quat}>
      <cylinderGeometry args={[0.035, 0.035, len, 12]} />
      <meshStandardMaterial color={LIME} roughness={0.35} metalness={0.6} />
    </mesh>
  );
}

function Car({ pitchDeg, rollDeg, corners }: Omit<VehicleAttitude3DProps, "className">) {
  const maxLoad = Math.max(...corners.map((c) => c.loadN), 1);
  const comp = (c: CornerState) => c.travelMm / 120; // rough compression fraction for the spring length

  const cornerPos: Record<string, { x: number; z: number }> = useMemo(
    () => ({
      FL: { x: -TRACK / 2, z: -WHEELBASE / 2 },
      FR: { x: TRACK / 2, z: -WHEELBASE / 2 },
      RL: { x: -TRACK / 2, z: WHEELBASE / 2 },
      RR: { x: TRACK / 2, z: WHEELBASE / 2 },
    }),
    [],
  );

  return (
    <group>
      {/* body: pitch about x, roll about z */}
      <group rotation={bodyRotationRad(pitchDeg, rollDeg)}>
        {/* monocoque */}
        <mesh position={[0, 0.12, 0.1]} castShadow receiveShadow>
          <boxGeometry args={[0.62, 0.34, 2.1]} />
          <meshStandardMaterial color={BODY} roughness={0.45} metalness={0.55} />
        </mesh>
        {/* nose */}
        <mesh position={[0, 0.02, -1.35]} rotation={[0.06, 0, 0]} castShadow>
          <boxGeometry args={[0.34, 0.2, 0.9]} />
          <meshStandardMaterial color={BODY_DARK} roughness={0.5} metalness={0.4} />
        </mesh>
        {/* sidepods */}
        {[-1, 1].map((s) => (
          <mesh key={s} position={[s * 0.5, 0.0, 0.45]} castShadow>
            <boxGeometry args={[0.36, 0.28, 1.15]} />
            <meshStandardMaterial color={BODY_DARK} roughness={0.5} metalness={0.45} />
          </mesh>
        ))}
        {/* engine cover */}
        <mesh position={[0, 0.3, 0.75]} rotation={[-0.08, 0, 0]} castShadow>
          <boxGeometry args={[0.4, 0.3, 0.95]} />
          <meshStandardMaterial color={BODY} roughness={0.45} metalness={0.5} />
        </mesh>
        {/* airbox */}
        <mesh position={[0, 0.46, 0.42]}>
          <boxGeometry args={[0.26, 0.16, 0.3]} />
          <meshStandardMaterial color={BODY_DARK} roughness={0.4} metalness={0.5} />
        </mesh>
        {/* accent stripe along the spine, the studio lime */}
        <mesh position={[0, 0.465, 0.75]} rotation={[-0.08, 0, 0]}>
          <boxGeometry args={[0.08, 0.02, 0.95]} />
          <meshStandardMaterial color={LIME} roughness={0.4} metalness={0.3} emissive={LIME} emissiveIntensity={0.25} />
        </mesh>
        {/* front wing */}
        <mesh position={[0, -0.16, -1.72]} castShadow>
          <boxGeometry args={[1.5, 0.035, 0.34]} />
          <meshStandardMaterial color="#2a323b" roughness={0.4} metalness={0.6} />
        </mesh>
        {[-1, 1].map((s) => (
          <mesh key={`fw${s}`} position={[s * 0.74, -0.1, -1.72]}>
            <boxGeometry args={[0.03, 0.16, 0.38]} />
            <meshStandardMaterial color={TRIM} roughness={0.4} metalness={0.6} />
          </mesh>
        ))}
        {/* rear wing */}
        <mesh position={[0, 0.5, 1.5]} castShadow>
          <boxGeometry args={[1.1, 0.04, 0.3]} />
          <meshStandardMaterial color="#2a323b" roughness={0.4} metalness={0.6} />
        </mesh>
        {[-1, 1].map((s) => (
          <mesh key={`rw${s}`} position={[s * 0.55, 0.42, 1.5]}>
            <boxGeometry args={[0.03, 0.22, 0.34]} />
            <meshStandardMaterial color={TRIM} roughness={0.4} metalness={0.6} />
          </mesh>
        ))}
        {/* rear wing support */}
        <mesh position={[0, 0.34, 1.42]}>
          <boxGeometry args={[0.06, 0.3, 0.12]} />
          <meshStandardMaterial color={TRIM} roughness={0.5} metalness={0.5} />
        </mesh>
        {/* halo, a nod to the real thing without pretending to be a scan */}
        <mesh position={[0, 0.34, -0.35]} rotation={[0.35, 0, 0]}>
          <torusGeometry args={[0.22, 0.022, 8, 24, Math.PI]} />
          <meshStandardMaterial color={TRIM} roughness={0.4} metalness={0.6} />
        </mesh>
      </group>

      {/* corners: wheels, wishbones, springs and the load column */}
      {corners.map((c) => {
        const p = cornerPos[c.label];
        const y = hubY(c.travelMm, TRAVEL_EXAGGERATION);
        const loadFrac = c.loadN / maxLoad;
        return (
          <group key={c.label}>
            <Wheel x={p.x} z={p.z} travelMm={c.travelMm} wheelSpeedRads={c.wheelSpeedRads} />
            {/* wishbones, chassis side to hub */}
            {[-0.12, 0.12].map((dy) => (
              <mesh
                key={dy}
                position={[p.x * 0.55, y + dy + 0.05, p.z]}
                rotation={[0, 0, Math.PI / 2]}
              >
                <cylinderGeometry args={[0.014, 0.014, Math.abs(p.x) * 0.9, 8]} />
                <meshStandardMaterial color="#6b7683" roughness={0.4} metalness={0.7} />
              </mesh>
            ))}
            <SpringDamper from={[p.x * 0.62, 0.12, p.z]} to={[p.x, y + 0.06, p.z]} compression={comp(c)} />
            {/* load column: anchored at the wheel top, grows with corner load */}
            <mesh position={[p.x, y + WHEEL_R + 0.04 + (0.12 + loadFrac * 0.55) / 2, p.z]}>
              <cylinderGeometry args={[0.028, 0.028, 0.12 + loadFrac * 0.55, 12]} />
              <meshStandardMaterial color={LIME} emissive={LIME} emissiveIntensity={0.15 + 0.6 * loadFrac} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

/** Pull the camera back on narrow panels so the whole car stays in frame. */
function FitCamera() {
  const camera = useThree((s) => s.camera);
  const size = useThree((s) => s.size);
  useEffect(() => {
    const aspect = size.width / Math.max(size.height, 1);
    const k = aspect >= 2 ? 1 : 1 + (2 - aspect) * 0.45;
    camera.position.set(3.7 * k, 1.9 * k, 4.3 * k);
    camera.updateProjectionMatrix();
  }, [camera, size.width, size.height]);
  return null;
}

export default function VehicleAttitude3D({ pitchDeg, rollDeg, corners, className = "" }: VehicleAttitude3DProps) {
  const description = corners
    .map((c) => `${c.label} ${c.travelMm.toFixed(2)} mm travel, ${Math.round(c.loadN)} newtons, ${Math.round(c.wheelSpeedRads)} radians per second`)
    .join("; ");
  return (
    <div className={className} role="img" aria-label={`Vehicle attitude and wheel hop. Pitch ${pitchDeg.toFixed(2)} degrees, roll ${rollDeg.toFixed(2)} degrees. ${description}. Wheel travel is drawn exaggerated ${TRAVEL_EXAGGERATION} times.`}>
      <Canvas shadows camera={{ position: [3.7, 1.9, 4.3], fov: 34 }} dpr={[1, 1.75]}>
        <color attach="background" args={["#0D1017"]} />
        <hemisphereLight args={["#aebfcf", "#141a20", 0.95]} />
        <directionalLight position={[5, 8, 4]} intensity={1.7} castShadow shadow-mapSize={[1024, 1024]} />
        <directionalLight position={[-6, 3, -5]} intensity={0.75} color="#9fb4c9" />
        <Car pitchDeg={pitchDeg} rollDeg={rollDeg} corners={corners} />
        <ContactShadows position={[0, -0.44, 0]} opacity={0.55} scale={9} blur={2.4} far={2} />
        <gridHelper args={[16, 32, "#232a31", "#151a1f"]} position={[0, -0.45, 0]} />
        <FitCamera />
        <OrbitControls enablePan={false} minDistance={3} maxDistance={10} maxPolarAngle={Math.PI / 2.2} target={[0, 0.1, 0]} />
      </Canvas>
    </div>
  );
}
