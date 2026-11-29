"use client";

import React, { useMemo, useState } from "react";
import EmptyState from "../v2/EmptyState";
import type {
  CornerKey,
  SimulateResponse,
  TrackSummary,
} from "../../lib/apexsimClient";

export interface BlueprintScrubberProps {
  simResult: SimulateResponse | null;
  selectedTrack: TrackSummary | null;
}

const CORNERS: CornerKey[] = ["FL", "FR", "RL", "RR"];

export default function BlueprintScrubber({
  simResult,
  selectedTrack,
}: BlueprintScrubberProps) {
  const [nodeCursor, setNodeCursor] = useState(0);

  const nodes = simResult?.run.nodes ?? null;
  const nodeCount = nodes ? nodes.speed_ms.length : 0;
  const clampedIdx = nodeCount > 0 ? Math.min(nodeCursor, nodeCount - 1) : 0;

  const currentTelemetry = useMemo(() => {
    if (!nodes || nodeCount === 0 || !simResult) return null;
    const speedMs = nodes.speed_ms[clampedIdx] ?? 0;
    const latG = nodes.lat_g[clampedIdx] ?? 0;
    const longG = nodes.long_g[clampedIdx] ?? 0;
    const trackLen = simResult.run.track_length_m || 1;
    const totalTrackNodes = Math.max(1, nodes.index[nodes.index.length - 1] ?? 1);
    const sMeters = ((nodes.index[clampedIdx] ?? 0) / totalTrackNodes) * trackLen;

    // Sample vertical curvature from selectedTrack profile at closest s_m
    let kappaVert = 0;
    if (selectedTrack && selectedTrack.profile.s_m.length > 0) {
      const sArr = selectedTrack.profile.s_m;
      let best = 0;
      let bestDiff = Infinity;
      for (let i = 0; i < sArr.length; i++) {
        const d = Math.abs(sArr[i] - sMeters);
        if (d < bestDiff) {
          bestDiff = d;
          best = i;
        }
      }
      kappaVert = selectedTrack.profile.kappa_vert[best] ?? 0;
    }
    const azEffMs2 = 9.80665 + speedMs * speedMs * kappaVert;
    const azEffG = azEffMs2 / 9.80665;

    const corners = CORNERS.map((c) => {
      const loadN = nodes.corner_loads_n[c]?.[clampedIdx] ?? 0;
      const clearanceM = nodes.ride_heights_m[c]?.[clampedIdx] ?? 0;
      const bumpMarginM = nodes.bumpstop_margin_m[c]?.[clampedIdx] ?? 0;
      return { corner: c, loadN, clearanceM, bumpMarginM };
    });

    const minClearanceM = Math.min(...corners.map((c) => c.clearanceM));
    const minBumpMarginM = Math.min(...corners.map((c) => c.bumpMarginM));

    return {
      sMeters,
      speedMs,
      latG,
      longG,
      kappaVert,
      azEffG,
      corners,
      minClearanceM,
      minBumpMarginM,
    };
  }, [nodes, nodeCount, clampedIdx, simResult, selectedTrack]);

  // Speed trace sparkline path
  const speedPath = useMemo(() => {
    if (!nodes || nodes.speed_ms.length < 2) return "";
    const vals = nodes.speed_ms;
    const maxV = Math.max(...vals, 1);
    const minV = Math.min(...vals, 0);
    const span = Math.max(1, maxV - minV);
    return vals
      .map((v, i) => {
        const x = (i / (vals.length - 1)) * 600;
        const y = 70 - ((v - minV) / span) * 58;
        return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  }, [nodes]);

  if (!simResult || !currentTelemetry) {
    return (
      <div className="rounded border border-hairline bg-panel p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            BlueprintSVG Live Travel Scrubber
          </h2>
          <EmptyState kind="not_run" />
        </div>
        <p className="mt-2 text-xs text-gray-400">
          Run a simulation to inspect per-node wheel travel, bumpstop clearance, vertical curvature load (a_z,eff), and plank ground clearance.
        </p>
      </div>
    );
  }

  const frontLeft = currentTelemetry.corners[0];
  const frontRight = currentTelemetry.corners[1];
  const rearLeft = currentTelemetry.corners[2];
  const rearRight = currentTelemetry.corners[3];

  const plankMm = currentTelemetry.minClearanceM * 1000;
  const plankAlert = plankMm < 10.0;
  const bumpAlert = currentTelemetry.minBumpMarginM < 0.0;

  // Map ride height to SVG chassis y-offset (clamped nicely for visual clarity)
  const frontAvgMm = ((frontLeft.clearanceM + frontRight.clearanceM) / 2) * 1000;
  const rearAvgMm = ((rearLeft.clearanceM + rearRight.clearanceM) / 2) * 1000;
  const chassisYFront = 132 - Math.max(4, Math.min(60, frontAvgMm * 0.55));
  const chassisYRear = 132 - Math.max(4, Math.min(60, rearAvgMm * 0.55));
  const cursorX = nodeCount > 1 ? (clampedIdx / (nodeCount - 1)) * 600 : 0;

  return (
    <section
      data-testid="blueprint-scrubber"
      className="space-y-4 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            BlueprintSVG Live Travel &amp; Clearance Scrubber
          </h2>
          <p className="text-xs text-gray-400">
            Track: {simResult.track.name} · Distance s ={" "}
            <span className="font-mono text-white">
              {currentTelemetry.sMeters.toFixed(1)} m
            </span>{" "}
            / {simResult.run.track_length_m.toFixed(1)} m
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
          <span
            className={`rounded border px-2 py-1 ${
              plankAlert
                ? "border-fault/50 bg-fault/10 text-fault"
                : "border-verified/40 bg-verified/10 text-verified"
            }`}
          >
            PLANK MIN: {plankMm.toFixed(1)} mm
          </span>
          <span
            className={`rounded border px-2 py-1 ${
              bumpAlert
                ? "border-warning/50 bg-warning/10 text-warning"
                : "border-measured/40 bg-measured/10 text-measured"
            }`}
          >
            BUMPSTOP MARGIN: {(currentTelemetry.minBumpMarginM * 1000).toFixed(1)} mm
          </span>
        </div>
      </div>

      {/* Interactive SVG Chassis Cross-Section + Speed Trace */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="rounded border border-hairline bg-carbon p-3 xl:col-span-7">
          <svg
            viewBox="0 0 600 180"
            role="img"
            aria-label="Chassis pitch, wheel travel, and plank ground clearance blueprint"
            className="h-48 w-full"
          >
            {/* Reference ground plane and 10 mm plank line */}
            <line x1="20" y1="145" x2="580" y2="145" stroke="#4AD991" strokeWidth="1" strokeDasharray="4 4" />
            <text x="24" y="160" fill="#9CA3AF" fontSize="11" fontFamily="monospace">
              GROUND PLANE (0 mm) · DASHED 10 mm PLANK ENVELOPE
            </text>
            <line x1="20" y1="138" x2="580" y2="138" stroke="#FFB84D" strokeWidth="1" strokeDasharray="2 3" />

            {/* Wheels (Rear Left/Right & Front Left/Right stylized side profile) */}
            <circle cx="150" cy="118" r="27" fill="#0C0F12" stroke="#57C8DC" strokeWidth="2" />
            <circle cx="150" cy="118" r="10" fill="none" stroke="#374151" strokeWidth="1.5" />
            <circle cx="450" cy="118" r="27" fill="#0C0F12" stroke="#57C8DC" strokeWidth="2" />
            <circle cx="450" cy="118" r="10" fill="none" stroke="#374151" strokeWidth="1.5" />

            {/* Spring/Damper struts */}
            <line x1="150" y1="118" x2="150" y2={chassisYRear} stroke="#C8F04B" strokeWidth="3" />
            <line x1="450" y1="118" x2="450" y2={chassisYFront} stroke="#C8F04B" strokeWidth="3" />

            {/* Sprung chassis floor/plank line */}
            <polygon
              points={`95,${chassisYRear} 505,${chassisYFront} 480,${chassisYFront - 34} 210,${chassisYRear - 42} 110,${chassisYRear - 28}`}
              fill="#13181D"
              stroke={plankAlert ? "#FF5C5C" : "#C8F04B"}
              strokeWidth="2"
            />
            <line
              x1="110"
              y1={chassisYRear}
              x2="495"
              y2={chassisYFront}
              stroke={plankAlert ? "#FF5C5C" : "#4AD991"}
              strokeWidth="2.5"
            />

            {/* Telemetry annotations */}
            <text x="115" y="28" fill="#E5E7EB" fontSize="12" fontFamily="monospace">
              REAR CLEARANCE: {rearAvgMm.toFixed(1)} mm
            </text>
            <text x="355" y="28" fill="#E5E7EB" fontSize="12" fontFamily="monospace">
              FRONT CLEARANCE: {frontAvgMm.toFixed(1)} mm
            </text>
            <text x="235" y="52" fill="#57C8DC" fontSize="12" fontFamily="monospace">
              a_z,eff: {currentTelemetry.azEffG.toFixed(2)} g
            </text>
          </svg>
        </div>

        {/* Speed & Scrubber Readout */}
        <div className="flex flex-col justify-between gap-3 rounded border border-hairline bg-carbon p-3 xl:col-span-5">
          <div>
            <div className="mb-1 flex items-center justify-between text-xs font-mono text-gray-400">
              <span>SPEED PROFILE (m/s)</span>
              <span className="text-white">
                {currentTelemetry.speedMs.toFixed(2)} m/s (
                {(currentTelemetry.speedMs * 3.6).toFixed(1)} km/h)
              </span>
            </div>
            <svg viewBox="0 0 600 80" className="h-20 w-full rounded border border-hairline bg-panel">
              {speedPath && <path d={speedPath} fill="none" stroke="#C8F04B" strokeWidth="2" />}
              <line x1={cursorX} y1="0" x2={cursorX} y2="80" stroke="#57C8DC" strokeWidth="2" />
            </svg>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="track-scrubber" className="flex justify-between text-xs text-gray-300">
              <span>Track Distance Scrubber</span>
              <span className="font-mono text-signal">
                Node {clampedIdx + 1} / {nodeCount}
              </span>
            </label>
            <input
              id="track-scrubber"
              type="range"
              min={0}
              max={Math.max(0, nodeCount - 1)}
              value={clampedIdx}
              onChange={(e) => setNodeCursor(Number(e.target.value))}
              className="w-full accent-[#C8F04B]"
            />
          </div>

          <div className="grid grid-cols-3 gap-2 text-xs font-mono">
            <div className="rounded border border-hairline bg-panel p-2">
              <div className="text-gray-400">LAT G</div>
              <div className="text-sm font-semibold text-white">
                {currentTelemetry.latG.toFixed(2)} g
              </div>
            </div>
            <div className="rounded border border-hairline bg-panel p-2">
              <div className="text-gray-400">LONG G</div>
              <div className="text-sm font-semibold text-white">
                {currentTelemetry.longG.toFixed(2)} g
              </div>
            </div>
            <div className="rounded border border-hairline bg-panel p-2">
              <div className="text-gray-400">VERT LOAD</div>
              <div className="text-sm font-semibold text-measured">
                {currentTelemetry.azEffG.toFixed(2)} g
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 4-Corner Telemetry Table */}
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {currentTelemetry.corners.map((c) => (
          <div
            key={c.corner}
            className="rounded border border-hairline bg-carbon p-2.5 text-xs font-mono"
          >
            <div className="flex items-center justify-between text-gray-400">
              <span className="font-bold text-white">{c.corner}</span>
              <span>{c.loadN.toFixed(0)} N</span>
            </div>
            <div className="mt-1 flex justify-between">
              <span className="text-gray-400">Clearance</span>
              <span className={c.clearanceM < 0.01 ? "text-fault" : "text-verified"}>
                {(c.clearanceM * 1000).toFixed(1)} mm
              </span>
            </div>
            <div className="mt-0.5 flex justify-between">
              <span className="text-gray-400">Bump Margin</span>
              <span className={c.bumpMarginM < 0 ? "text-warning" : "text-gray-200"}>
                {(c.bumpMarginM * 1000).toFixed(1)} mm
              </span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
