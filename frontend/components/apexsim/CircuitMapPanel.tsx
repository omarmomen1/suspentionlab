"use client";

import React, { useMemo, useState } from "react";
import EmptyState from "../v2/EmptyState";
import { ReferenceCircuitDisclosure } from "../sim/ReferenceCircuitDisclosure";
import type {
  SimulateResponse,
  TrackCornerMarker,
  TrackSummary,
} from "../../lib/apexsimClient";

export type MapColorChannel =
  | "bottleneck"
  | "speed"
  | "lat_g"
  | "az_eff"
  | "clearance";

export interface CircuitMapPanelProps {
  simResult: SimulateResponse | null;
  selectedTrack: TrackSummary | null;
  activeNodeIndex: number;
  onSelectNodeIndex: (index: number) => void;
}

const REGIME_COLORS: Record<string, string> = {
  POWER: "#C8F04B",
  BRAKING: "#FF5C5C",
  CORNER_UNDERSTEER: "#57C8DC",
  CORNER_OVERSTEER: "#FFB84D",
  BUMPSTOP_LIMITED: "#A855F7",
};

function interpolateColor(t: number, lowRgb: [number, number, number], highRgb: [number, number, number]): string {
  const clamped = Math.max(0, Math.min(1, t));
  const r = Math.round(lowRgb[0] + (highRgb[0] - lowRgb[0]) * clamped);
  const g = Math.round(lowRgb[1] + (highRgb[1] - lowRgb[1]) * clamped);
  const b = Math.round(lowRgb[2] + (highRgb[2] - lowRgb[2]) * clamped);
  return `rgb(${r}, ${g}, ${b})`;
}

export default function CircuitMapPanel({
  simResult,
  selectedTrack,
  activeNodeIndex,
  onSelectNodeIndex,
}: CircuitMapPanelProps) {
  const [channel, setChannel] = useState<MapColorChannel>("bottleneck");

  const geometry = useMemo(() => {
    const xArr = simResult?.track.x_m ?? selectedTrack?.profile.x_m ?? [];
    const yArr = simResult?.track.y_m ?? selectedTrack?.profile.y_m ?? [];
    const sArr = simResult?.track.s_m ?? selectedTrack?.profile.s_m ?? [];
    const kvArr = simResult?.track.kappa_vert ?? selectedTrack?.profile.kappa_vert ?? [];
    const labels: TrackCornerMarker[] =
      simResult?.track.corner_labels ?? selectedTrack?.corner_labels ?? [];
    const surveyStatus =
      simResult?.track.survey_status ?? selectedTrack?.survey_status ?? "DERIVED";
    const trackName = simResult?.track.name ?? selectedTrack?.name ?? "No Track Selected";

    if (xArr.length < 3 || yArr.length !== xArr.length) return null;

    const minX = Math.min(...xArr);
    const maxX = Math.max(...xArr);
    const minY = Math.min(...yArr);
    const maxY = Math.max(...yArr);
    const spanX = Math.max(1, maxX - minX);
    const spanY = Math.max(1, maxY - minY);
    const pad = 42;
    const width = 640;
    const height = 400;
    const scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanY);
    const offsetX = (width - spanX * scale) / 2 - minX * scale;
    const offsetY = (height - spanY * scale) / 2 + maxY * scale;

    const toSvg = (x: number, y: number): [number, number] => [
      x * scale + offsetX,
      -y * scale + offsetY,
    ];

    const pts = xArr.map((x, i) => toSvg(x, yArr[i]));
    const markerPts = labels.map((m) => {
      const [mx, my] = toSvg(m.x_m, m.y_m);
      return { ...m, sx: mx, sy: my };
    });

    return {
      width,
      height,
      pts,
      sArr,
      kvArr,
      markerPts,
      surveyStatus,
      trackName,
    };
  }, [simResult, selectedTrack]);

  const segmentColors = useMemo(() => {
    if (!geometry) return [];
    const n = geometry.pts.length;
    const nodes = simResult?.run.nodes ?? null;
    if (!nodes || nodes.speed_ms.length !== n) {
      return new Array<string>(n).fill("#57C8DC");
    }

    const speeds = nodes.speed_ms;
    const minV = Math.min(...speeds);
    const maxV = Math.max(minV + 1, ...speeds);
    const maxLat = Math.max(0.5, ...nodes.lat_g.map((v) => Math.abs(v)));

    const azVals = speeds.map((v, i) => {
      const kv = geometry.kvArr[i] ?? 0;
      return (9.80665 + v * v * kv) / 9.80665;
    });
    const minAz = Math.min(...azVals);
    const maxAz = Math.max(minAz + 0.1, ...azVals);

    const rhMinVals = speeds.map((_, i) =>
      Math.min(
        nodes.ride_heights_m.FL?.[i] ?? 0.05,
        nodes.ride_heights_m.FR?.[i] ?? 0.05,
        nodes.ride_heights_m.RL?.[i] ?? 0.05,
        nodes.ride_heights_m.RR?.[i] ?? 0.05
      ) * 1000
    );
    const maxRh = Math.max(20, ...rhMinVals);

    return geometry.pts.map((_, i) => {
      if (channel === "bottleneck") {
        const reg = nodes.bottleneck_regime?.[i] ?? "POWER";
        return REGIME_COLORS[reg] ?? "#C8F04B";
      }
      if (channel === "speed") {
        const t = (speeds[i] - minV) / (maxV - minV);
        return interpolateColor(t, [255, 92, 92], [200, 240, 75]);
      }
      if (channel === "lat_g") {
        const t = Math.abs(nodes.lat_g[i] ?? 0) / maxLat;
        return interpolateColor(t, [87, 200, 220], [255, 184, 77]);
      }
      if (channel === "az_eff") {
        const t = (azVals[i] - minAz) / (maxAz - minAz);
        return interpolateColor(t, [87, 200, 220], [255, 92, 92]);
      }
      const cl = rhMinVals[i];
      if (cl < 10) return "#FF5C5C";
      const t = Math.min(1, (cl - 10) / Math.max(10, maxRh - 10));
      return interpolateColor(t, [255, 184, 77], [74, 217, 145]);
    });
  }, [geometry, simResult, channel]);

  if (!geometry) {
    return (
      <section className="rounded border border-hairline bg-panel p-4">
        <div className="flex items-center justify-between">
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            Synchronized Circuit Map
          </h2>
          <EmptyState kind="not_run" />
        </div>
      </section>
    );
  }

  const clampedIdx = Math.min(activeNodeIndex, geometry.pts.length - 1);
  const carPt = geometry.pts[clampedIdx] ?? geometry.pts[0];
  const activeRegime = simResult?.run.nodes.bottleneck_regime?.[clampedIdx] ?? null;
  const activeS = simResult?.run.nodes.s_m?.[clampedIdx] ?? geometry.sArr[clampedIdx] ?? 0;

  return (
    <section
      data-testid="circuit-map-panel"
      className="space-y-3 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-[var(--font-display)] text-base font-bold text-white">
              {geometry.trackName}
            </h2>
            <span className="rounded border border-measured/40 bg-measured/10 px-2 py-0.5 text-xs font-mono text-measured">
              {geometry.surveyStatus}
            </span>
          </div>
          <p className="text-xs text-gray-400">
            Click any track segment to scrub telemetry · Active s ={" "}
            <span className="font-mono tabular-nums text-white">{activeS.toFixed(1)} m</span>
            {activeRegime && (
              <>
                {" "}· Regime:{" "}
                <span className="font-mono text-signal">{activeRegime}</span>
              </>
            )}
          </p>
          {/* The panel header is where a reader meets the circuit: its name, its length and the
              DERIVED chip. The sentence saying the shape behind the name is ours belongs here,
              not behind the inputs drawer, where a lap can be run without ever meeting it. */}
          <ReferenceCircuitDisclosure
            testId="apexsim-reference-geometry-disclosure"
            className="mt-1 max-w-2xl"
          />
        </div>

        <div className="flex flex-wrap gap-1 rounded border border-hairline bg-carbon p-1">
          {(
            [
              ["bottleneck", "Regime"],
              ["speed", "Speed"],
              ["lat_g", "Lat G"],
              ["az_eff", "Vert a_z"],
              ["clearance", "Plank"],
            ] as Array<[MapColorChannel, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setChannel(id)}
              className={`rounded px-2.5 py-1 text-xs font-semibold transition-colors ${
                channel === id
                  ? "bg-signal text-carbon"
                  : "text-gray-300 hover:text-white"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded border border-hairline bg-carbon p-2">
        <svg
          viewBox={`0 0 ${geometry.width} ${geometry.height}`}
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label={`Interactive circuit map of ${geometry.trackName}`}
          className="h-72 w-full cursor-crosshair"
        >
          {/* Colored Track Segments */}
          {geometry.pts.map((pt, i) => {
            const nxt = geometry.pts[(i + 1) % geometry.pts.length];
            return (
              <line
                key={i}
                x1={pt[0]}
                y1={pt[1]}
                x2={nxt[0]}
                y2={nxt[1]}
                stroke={segmentColors[i] ?? "#57C8DC"}
                strokeWidth="5"
                strokeLinecap="round"
                onClick={() => onSelectNodeIndex(i)}
              />
            );
          })}

          {/* Corner & Sector Markers */}
          {geometry.markerPts.map((m, idx) => (
            <g key={`${m.label}-${idx}`} className="pointer-events-none">
              <circle cx={m.sx} cy={m.sy} r="3.5" fill="#0C0F12" stroke="#FFFFFF" strokeWidth="1.5" />
              <text
                x={m.sx + 6}
                y={m.sy - 6}
                fill="#E5E7EB"
                fontSize="11"
                fontFamily="monospace"
                fontWeight="bold"
              >
                {m.label}
              </text>
            </g>
          ))}

          {/* Live Synchronized Car Position */}
          <circle
            cx={carPt[0]}
            cy={carPt[1]}
            r="8"
            fill="#C8F04B"
            stroke="#0C0F12"
            strokeWidth="2.5"
          />
        </svg>

        {channel === "bottleneck" && simResult && (
          <div className="mt-2 flex flex-wrap items-center gap-3 border-t border-hairline px-2 pt-2 text-xs font-mono text-gray-300">
            {Object.entries(REGIME_COLORS).map(([reg, hex]) => (
              <span key={reg} className="inline-flex items-center gap-1.5">
                <span style={{ backgroundColor: hex }} className="inline-block h-2.5 w-2.5 rounded-full" />
                <span>{reg}</span>
              </span>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
