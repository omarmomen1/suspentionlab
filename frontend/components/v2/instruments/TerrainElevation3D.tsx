"use client";
import React, { useMemo } from "react";
import { Canvas } from "@react-three/fiber";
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
  if (!hasElevationData(trace) || !r || !r.z) return <EmptyState kind="unavailable" reason="No elevation data for this run. Only Spa has an elevation profile: turn on Include Elevation (Spa) and run again." />;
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

/** Track ribbon lifted by z(s), drawn x5 vertically (labelled). One canvas, hidden below 640 px. */
export default function TerrainElevation3D({ trace }: { trace: TerrainTrace | null | undefined }) {
  const wide = useWideViewport();
  const { pts, basePts, radius } = useMemo(() => {
    // The ribbon is the track's plan view; elevation is a lift applied to it. A circuit with no
    // elevation profile still has a plan view, so the scene is built whenever x and y exist and the
    // lift is zero when z is missing or constant. Rendering nothing in that case left a panel with
    // no picture and no reason.
    if (!trace || !fin(trace.x_m) || !fin(trace.y_m)) return { pts: null, basePts: null, radius: 0 };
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
    // The camera is fitted to the track, not to a fixed frame: a track that fills a sixth of the
    // panel reads as an empty grid with a scratch in it, whatever the note underneath says.
    let radius = 0;
    for (let i = 0; i < out.length; i += 3) {
      radius = Math.max(radius, Math.hypot(out[i], out[i + 2]));
    }
    return { pts: new Float32Array(out), basePts: new Float32Array(base), radius };
  }, [trace]);
  const readout = <TerrainReadout trace={trace} />;
  if (!pts || !basePts) return readout;
  const lifted = hasElevationData(trace);
  const r = radius > 0 ? radius : 1;
  // Fit the camera to the track's own radius at a steep angle, so the plan view lies across the
  // frame instead of shrinking into a corner: d = r / tan(fov/2) leaves about a tenth as margin.
  // The fit is against the vertical fov and the aspect is left alone on purpose. Filling a wide panel
  // with a roughly square circuit means either distorting the track or cropping it, and both are
  // worse than ground either side. Do not "improve" this into a crop.
  const cam: [number, number, number] = [r * 1.28, r * 2.56, r * 1.28];
  // The one sentence a reader needs when there is no profile, in the words that name the switch.
  const noElevation = (
    <p data-testid="terrain-no-elevation" className="m-0 text-xs text-zinc-400">
      No elevation data for this run. Only Spa has an elevation profile: turn on Include Elevation (Spa)
      and run again.
    </p>
  );
  return (
    <div data-testid="terrain-3d">
      {wide ? (
        <div className="h-[360px] lg:h-[420px] border border-white/15 bg-[#0C0F12]">
          <Canvas camera={{ position: cam, fov: 35 }} dpr={[1, 1.75]}>
            <color attach="background" args={["#0C0F12"]} />
            <gridHelper args={[r * 2.2, 16, "#36414f", "#1e252e"]} />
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
