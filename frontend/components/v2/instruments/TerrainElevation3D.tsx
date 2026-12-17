"use client";
import React, { useLayoutEffect, useMemo } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import EmptyState from "../EmptyState";
import { useWideViewport } from "./AttitudeModel3D";

export interface TerrainTrace {
  s_m?: number[];
  x_m?: number[];
  y_m?: number[];
  z_m?: number[];
  vertical_g?: number[];
  compression_mm?: number[];
  [k: string]: unknown;
}

export const TERRAIN_Z_EXAGGERATION = 5;
export const TERRAIN_DISCLAIMER =
  "Elevation: 19 altitude stations from the official Spa circuit map (7004 m lap), spline-interpolated between stations. Too coarse to resolve the local Eau Rouge compression.";

const fin = (a: unknown): a is number[] => Array.isArray(a) && a.length > 1 && a.every((v) => typeof v === "number" && Number.isFinite(v));
export const range = (a: number[]) => ({ min: Math.min(...a), max: Math.max(...a) });

/** Channel ranges, always rendered as numbers. Returns null for a missing channel. */
export function terrainReadout(t: TerrainTrace | null | undefined) {
  if (!t) return null;
  return {
    z: fin(t.z_m) ? range(t.z_m) : null,
    vg: fin(t.vertical_g) ? range(t.vertical_g) : null,
    comp: fin(t.compression_mm) ? range(t.compression_mm) : null,
  };
}

/** True only when the trace carries a real, non-constant elevation profile. A constant z (all 0) is "no data", not a flat road. */
export function hasElevationData(t: TerrainTrace | null | undefined): boolean {
  const r = terrainReadout(t);
  return !!r && !!r.z && r.z.max !== r.z.min;
}

export function TerrainReadout({ trace }: { trace: TerrainTrace | null | undefined }) {
  const r = terrainReadout(trace);
  if (!hasElevationData(trace) || !r || !r.z) return <EmptyState kind="unavailable" reason="No elevation data for this run. Only Spa has an elevation profile: turn on Include Elevation and run again." />;
  const f = (x: { min: number; max: number } | null, u: string, d = 2) => (x ? `${x.min.toFixed(d)} to ${x.max.toFixed(d)} ${u}` : "not available");
  return (
    <dl data-testid="terrain-readout" className="v2-num text-xs text-zinc-200 m-0 grid grid-cols-3 gap-2">
      <div><dt className="text-[#8a909a]">z</dt><dd className="m-0" data-zmin={r.z.min} data-zmax={r.z.max}>{f(r.z, "m", 1)}</dd></div>
      <div><dt className="text-[#8a909a]">Vertical g</dt><dd className="m-0">{f(r.vg, "g", 3)}</dd></div>
      <div><dt className="text-[#8a909a]">Compression</dt><dd className="m-0">{f(r.comp, "mm", 1)}</dd></div>
      <div className="col-span-3 text-[#8a909a]" data-testid="terrain-disclaimer">{TERRAIN_DISCLAIMER}</div>
    </dl>
  );
}

/** Narrow-screen replacement for the canvas: z(s) as a 2D profile, real samples only. */
export function ElevationProfile2D({ trace }: { trace: TerrainTrace | null | undefined }) {
  if (!trace || !fin(trace.s_m) || !fin(trace.z_m) || !hasElevationData(trace)) return null;
  const n = Math.min(trace.s_m.length, trace.z_m.length);
  const step = Math.max(1, Math.floor(n / 300));
  const zr = range(trace.z_m), sr = range(trace.s_m);
  const W = 320, H = 90, M = 6;
  const pts: string[] = [];
  for (let i = 0; i < n; i += step) {
    const x = M + ((trace.s_m[i] - sr.min) / Math.max(sr.max - sr.min, 1e-9)) * (W - 2 * M);
    const y = H - M - ((trace.z_m[i] - zr.min) / Math.max(zr.max - zr.min, 1e-9)) * (H - 2 * M);
    pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
  }
  return (
    <svg data-testid="terrain-2d-profile" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Elevation versus distance" className="w-full">
      <polyline points={pts.join(" ")} fill="none" stroke="#C8F04B" strokeWidth="1" />
    </svg>
  );
}

/**
 * The camera is fitted to the track rather than to a fixed frame.
 *
 * At 1440 the panel's canvas is 889 x 418 px and the track was drawn 320 x 280 inside it: 36% of the
 * width, with 31% empty either side, because the camera sat at a fixed distance and a fixed 45-degree
 * azimuth whatever the track's shape. Filling a 2.1:1 frame with a plan view needs the long axis
 * across the frame and a distance solved from the track's own projected box, which is what this does.
 * Nothing is cropped: the box is fitted inside the frame, not through it.
 */

/** Vertical field of view of the terrain camera. */
export const TERRAIN_FOV = 35;
/** The one choice in the framing: how much of the binding axis the track fills. */
export const TERRAIN_FILL = 0.86;

/** The plan view's long axis in the x-z plane, as an angle from +x. */
export function principalAngle(pts: Float32Array): number {
  let n = 0, mx = 0, mz = 0;
  for (let i = 0; i < pts.length; i += 3) { mx += pts[i]; mz += pts[i + 2]; n++; }
  if (!n) return 0;
  mx /= n; mz /= n;
  let cxx = 0, czz = 0, cxz = 0;
  for (let i = 0; i < pts.length; i += 3) {
    const dx = pts[i] - mx, dz = pts[i + 2] - mz;
    cxx += dx * dx; czz += dz * dz; cxz += dx * dz;
  }
  return 0.5 * Math.atan2(2 * cxz, cxx - czz);
}

export interface TerrainFit {
  position: [number, number, number];
  /** The point the camera aims at: the middle of the projected box, not the origin. */
  target: [number, number, number];
  /** Fractions of the frame the track's projected box covers, 1 being the full width or height. */
  fillX: number;
  fillY: number;
  /** A ground plane big enough to reach the frame's edges at this distance. */
  gridSize: number;
}

/**
 * Place the camera so the track's projected box fills `fill` of whichever axis binds first.
 *
 * The azimuth puts the plan view's long axis across the frame, and the distance is bisected against
 * the projected box rather than guessed from a radius: a radius fits the circumscribed circle, which
 * is why a flat track filled two thirds of the height and a third of the width.
 */
export function fitCamera(pts: Float32Array, aspect: number, fovDeg = TERRAIN_FOV, fill = TERRAIN_FILL): TerrainFit {
  const tanHalf = Math.tan((fovDeg * Math.PI) / 360);
  const A = Math.max(aspect, 0.2);
  const alpha = -principalAngle(pts);
  const phi = Math.atan(Math.SQRT2); // the elevation the panel has always used
  const u: [number, number, number] = [
    Math.cos(phi) * Math.sin(alpha),
    Math.sin(phi),
    Math.cos(phi) * Math.cos(alpha),
  ];
  // Camera basis: forward is -u, right is horizontal, up is the third axis.
  const fx = -u[0], fy = -u[1], fz = -u[2];
  let rx = -fz, rz = fx;
  const rl = Math.hypot(rx, rz) || 1;
  rx /= rl; rz /= rl;
  const ux = -rz * fy;
  const uy = rz * fx - rx * fz;
  const uz = rx * fy;

  const measure = (d: number) => {
    const cx = u[0] * d, cy = u[1] * d, cz = u[2] * d;
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (let i = 0; i < pts.length; i += 3) {
      const vx = pts[i] - cx, vy = pts[i + 1] - cy, vz = pts[i + 2] - cz;
      const z = vx * fx + vy * fy + vz * fz;
      if (z <= 1e-6) continue;
      const sx = (vx * rx + vz * rz) / (z * tanHalf * A);
      const sy = (vx * ux + vy * uy + vz * uz) / (z * tanHalf);
      if (sx < minX) minX = sx;
      if (sx > maxX) maxX = sx;
      if (sy < minY) minY = sy;
      if (sy > maxY) maxY = sy;
    }
    return { fillX: (maxX - minX) / 2, fillY: (maxY - minY) / 2, cx: (maxX + minX) / 2, cy: (maxY + minY) / 2 };
  };

  let r = 0;
  for (let i = 0; i < pts.length; i += 3) r = Math.max(r, Math.hypot(pts[i], pts[i + 2]));
  r = r || 1;
  // The projected size falls monotonically with distance, so bisection is the whole solver.
  let lo = 0.05 * r, hi = 200 * r;
  for (let k = 0; k < 44; k++) {
    const mid = (lo + hi) / 2;
    const m = measure(mid);
    if (Math.max(m.fillX, m.fillY) > fill) lo = mid;
    else hi = mid;
  }
  const d = (lo + hi) / 2;
  const m = measure(d);
  // Aim at the middle of the projected box. Without this the box sits off-centre, because a track's
  // centroid is not its bounding box's centre and the projection is not symmetric about the origin.
  const shiftX = m.cx * tanHalf * A * d;
  const shiftY = m.cy * tanHalf * d;
  const target: [number, number, number] = [rx * shiftX + ux * shiftY, uy * shiftY, rz * shiftX + uz * shiftY];
  const viewHalfH = d * tanHalf;
  const groundDepth = (2 * viewHalfH) / Math.sin(phi);
  return {
    position: [target[0] + u[0] * d, target[1] + u[1] * d, target[2] + u[2] * d],
    target,
    fillX: m.fillX,
    fillY: m.fillY,
    gridSize: Math.max(2 * viewHalfH * A, groundDepth) * 1.2,
  };
}

/** The camera and the ground it looks at, fitted once per size change. */
function TerrainScene({ pts, basePts }: { pts: Float32Array; basePts: Float32Array }) {
  const { camera, size } = useThree();
  const aspect = Math.max(size.width / Math.max(size.height, 1), 0.2);
  const fit = useMemo(() => fitCamera(pts, aspect), [pts, aspect]);
  useLayoutEffect(() => {
    camera.position.set(fit.position[0], fit.position[1], fit.position[2]);
    camera.lookAt(fit.target[0], fit.target[1], fit.target[2]);
    camera.updateProjectionMatrix();
  }, [camera, fit]);
  return (
    <>
      <gridHelper args={[fit.gridSize, 16, "#36414f", "#1e252e"]} />
      <line>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[basePts, 3]} />
        </bufferGeometry>
        <lineBasicMaterial color="#4e5d2a" />
      </line>
      <line>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[pts, 3]} />
        </bufferGeometry>
        <lineBasicMaterial color="#C8F04B" />
      </line>
    </>
  );
}

/** Track ribbon lifted by z(s), drawn x5 vertically (labelled). One canvas, mounted at lg and up:
 *  useWideViewport() below reads LG_MIN_PX = 1024 px, and under that the 2D profile renders in
 *  its place. This comment used to say 640, which was never the number the code used. */
export default function TerrainElevation3D({ trace }: { trace: TerrainTrace | null | undefined }) {
  const wide = useWideViewport();
  const { pts, basePts } = useMemo(() => {
    // The ribbon is the track's plan view; elevation is a lift applied to it. A circuit with no
    // elevation profile still has a plan view, so the scene is built whenever x and y exist and the
    // lift is zero when z is missing or constant. Rendering nothing in that case left a panel with
    // no picture and no reason.
    if (!trace || !fin(trace.x_m) || !fin(trace.y_m)) return { pts: null, basePts: null };
    const lifted = fin(trace.z_m) && hasElevationData(trace);
    const n = Math.min(trace.x_m.length, trace.y_m.length, lifted ? (trace.z_m as number[]).length : Infinity);
    const step = Math.max(1, Math.floor(n / 800));
    const cx = (range(trace.x_m).min + range(trace.x_m).max) / 2;
    const cy = (range(trace.y_m).min + range(trace.y_m).max) / 2;
    const z0 = lifted ? range(trace.z_m as number[]).min : 0;
    const span = Math.max(range(trace.x_m).max - range(trace.x_m).min, range(trace.y_m).max - range(trace.y_m).min, 1);
    const out: number[] = [];
    const base: number[] = [];
    for (let i = 0; i < n; i += step) {
      const px = (trace.x_m[i] - cx) / span * 6;
      const pz = (trace.y_m[i] - cy) / span * 6;
      const z = lifted ? ((trace.z_m as number[])[i] - z0) * TERRAIN_Z_EXAGGERATION : 0;
      out.push(px, (z / span) * 6, pz);
      base.push(px, 0, pz);
    }
    return { pts: new Float32Array(out), basePts: new Float32Array(base) };
  }, [trace]);
  const readout = <TerrainReadout trace={trace} />;
  if (!pts || !basePts) return readout;
  const lifted = hasElevationData(trace);
  // The one sentence a reader needs when there is no profile, in the words that name the switch.
  const noElevation = (
    <p data-testid="terrain-no-elevation" className="m-0 text-xs text-zinc-400">
      No elevation data for this run. Only Spa sends an elevation profile today: turn on Include
      Elevation and run again.
    </p>
  );
  return (
    <div data-testid="terrain-3d">
      {wide ? (
        <div className="h-[360px] lg:h-[420px] border border-white/15 bg-[#0C0F12]">
          <Canvas camera={{ position: [0, 0, 1], fov: TERRAIN_FOV }} dpr={[1, 1.75]}>
            <color attach="background" args={["#0C0F12"]} />
            <TerrainScene pts={pts} basePts={basePts} />
          </Canvas>
        </div>
      ) : (
        <div data-testid="terrain-2d-fallback">{lifted ? <ElevationProfile2D trace={trace} /> : null}</div>
      )}
      {/* Under the view, where the eye lands after the picture. A flat ribbon has no vertical scale
          to state, so the exaggeration line only appears when there is a real lift. */}
      {lifted ? (
        <>
          <p className="text-xs text-[#C8F04B] m-0" data-testid="terrain-exaggeration">Height drawn ×{TERRAIN_Z_EXAGGERATION}.</p>
          {readout}
        </>
      ) : (
        noElevation
      )}
    </div>
  );
}
