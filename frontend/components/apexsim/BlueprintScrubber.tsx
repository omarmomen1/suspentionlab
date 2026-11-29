"use client";

import React, { useMemo } from "react";
import EmptyState from "../v2/EmptyState";
import type {
  CornerKey,
  SimulateResponse,
  TrackSummary,
} from "../../lib/apexsimClient";

export interface BlueprintScrubberProps {
  simResult: SimulateResponse | null;
  selectedTrack: TrackSummary | null;
  activeNodeIndex: number;
  onSelectNodeIndex: (index: number) => void;
}

const CORNERS: CornerKey[] = ["FL", "FR", "RL", "RR"];

export default function BlueprintScrubber({
  simResult,
  selectedTrack,
  activeNodeIndex,
  onSelectNodeIndex,
}: BlueprintScrubberProps) {
  const nodes = simResult?.run.nodes ?? null;
  const nodeCount = nodes ? nodes.speed_ms.length : 0;
  const clampedIdx = nodeCount > 0 ? Math.min(activeNodeIndex, nodeCount - 1) : 0;

  const currentTelemetry = useMemo(() => {
    if (!nodes || nodeCount === 0 || !simResult) return null;
    const speedMs = nodes.speed_ms[clampedIdx] ?? 0;
    const latG = nodes.lat_g[clampedIdx] ?? 0;
    const longG = nodes.long_g[clampedIdx] ?? 0;
    const trackLen = simResult.run.track_length_m || 1;
    const totalTrackNodes = Math.max(1, nodes.index[nodes.index.length - 1] ?? 1);
    const sMeters =
      nodes.s_m?.[clampedIdx] ??
      ((nodes.index[clampedIdx] ?? 0) / totalTrackNodes) * trackLen;

    const kvArr = simResult.track.kappa_vert ?? selectedTrack?.profile.kappa_vert ?? [];
    let kappaVert = kvArr[clampedIdx] ?? 0;
    if (!simResult.track.kappa_vert && selectedTrack && selectedTrack.profile.s_m.length > 0) {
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
      const travelM = nodes.wheel_travel_m?.[c]?.[clampedIdx] ?? 0;
      const camberDeg = nodes.camber_deg?.[c]?.[clampedIdx] ?? 0;
      const slipUtilPct = nodes.slip_utilization_pct?.[c]?.[clampedIdx] ?? 0;
      return {
        corner: c,
        loadN,
        clearanceM,
        bumpMarginM,
        travelM,
        camberDeg,
        slipUtilPct,
      };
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

  if (!simResult || !currentTelemetry) {
    return (
      <div className="rounded border border-hairline bg-panel p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            BlueprintSVG Live Travel &amp; 4-Corner Pit-Wall Readout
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

  const frontAvgMm = ((frontLeft.clearanceM + frontRight.clearanceM) / 2) * 1000;
  const rearAvgMm = ((rearLeft.clearanceM + rearRight.clearanceM) / 2) * 1000;
  const chassisYFront = 132 - Math.max(4, Math.min(60, frontAvgMm * 0.55));
  const chassisYRear = 132 - Math.max(4, Math.min(60, rearAvgMm * 0.55));

  return (
    <section
      data-testid="blueprint-scrubber"
      className="space-y-4 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            BlueprintSVG Live Travel &amp; 4-Corner Pit-Wall Readout
          </h2>
          <p className="text-xs text-gray-400">
            Track: {simResult.track.name} · Distance s ={" "}
            <span className="font-mono tabular-nums text-white">
              {currentTelemetry.sMeters.toFixed(1)} m
            </span>{" "}
            / {simResult.run.track_length_m.toFixed(1)} m
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs font-mono tabular-nums">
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

      {/* Synchronized Scrubber Slider */}
      <div className="rounded border border-hairline bg-carbon p-3">
        <label htmlFor="track-scrubber" className="flex justify-between text-xs text-gray-300">
          <span>Synchronized Lap Scrubber (Circuit Map + Telemetry Strip + Blueprint)</span>
          <span className="font-mono tabular-nums text-signal">
            Node {clampedIdx + 1} / {nodeCount} · {currentTelemetry.speedMs.toFixed(2)} m/s (
            {(currentTelemetry.speedMs * 3.6).toFixed(1)} km/h)
          </span>
        </label>
        <input
          id="track-scrubber"
          type="range"
          min={0}
          max={Math.max(0, nodeCount - 1)}
          value={clampedIdx}
          onChange={(e) => onSelectNodeIndex(Number(e.target.value))}
          className="mt-2 w-full accent-[#C8F04B]"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Interactive SVG Chassis Cross-Section */}
        <div className="rounded border border-hairline bg-carbon p-3 xl:col-span-6">
          <svg
            viewBox="0 0 600 180"
            role="img"
            aria-label="Chassis pitch, wheel travel, and plank ground clearance blueprint"
            className="h-48 w-full"
          >
            <line x1="20" y1="145" x2="580" y2="145" stroke="#4AD991" strokeWidth="1" strokeDasharray="4 4" />
            <text x="24" y="162" fill="#9CA3AF" fontSize="12" fontFamily="monospace">
              GROUND PLANE (0 mm) · DASHED 10 mm PLANK ENVELOPE
            </text>
            <line x1="20" y1="138" x2="580" y2="138" stroke="#FFB84D" strokeWidth="1" strokeDasharray="2 3" />

            <circle cx="150" cy="118" r="27" fill="#0C0F12" stroke="#57C8DC" strokeWidth="2" />
            <circle cx="150" cy="118" r="10" fill="none" stroke="#374151" strokeWidth="1.5" />
            <circle cx="450" cy="118" r="27" fill="#0C0F12" stroke="#57C8DC" strokeWidth="2" />
            <circle cx="450" cy="118" r="10" fill="none" stroke="#374151" strokeWidth="1.5" />

            <line x1="150" y1="118" x2="150" y2={chassisYRear} stroke="#C8F04B" strokeWidth="3" />
            <line x1="450" y1="118" x2="450" y2={chassisYFront} stroke="#C8F04B" strokeWidth="3" />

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

            <text x="115" y="28" fill="#E5E7EB" fontSize="12" fontFamily="monospace">
              REAR: {rearAvgMm.toFixed(1)} mm
            </text>
            <text x="375" y="28" fill="#E5E7EB" fontSize="12" fontFamily="monospace">
              FRONT: {frontAvgMm.toFixed(1)} mm
            </text>
            <text x="235" y="52" fill="#57C8DC" fontSize="12" fontFamily="monospace">
              a_z,eff: {currentTelemetry.azEffG.toFixed(2)} g
            </text>
          </svg>
        </div>

        {/* 4-Corner Pit-Wall Readout Table */}
        <div className="overflow-x-auto rounded border border-hairline bg-carbon xl:col-span-6">
          <div className="border-b border-hairline px-3 py-2 text-xs font-semibold uppercase tracking-wider text-gray-300">
            4-Corner Pit-Wall Telemetry
          </div>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-hairline text-xs text-gray-400">
                <th className="px-3 py-2">Corner</th>
                <th className="px-3 py-2">Fz (N)</th>
                <th className="px-3 py-2">Travel (mm)</th>
                <th className="px-3 py-2">Bumpstop (mm)</th>
                <th className="px-3 py-2">Camber (deg)</th>
                <th className="px-3 py-2">Slip Util (%)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline font-mono tabular-nums text-gray-200">
              {currentTelemetry.corners.map((c) => (
                <tr key={c.corner}>
                  <td className="px-3 py-2 font-bold text-white">{c.corner}</td>
                  <td className="px-3 py-2">{c.loadN.toFixed(0)}</td>
                  <td className="px-3 py-2">{(c.travelM * 1000).toFixed(1)}</td>
                  <td className={`px-3 py-2 ${c.bumpMarginM < 0 ? "text-warning" : "text-verified"}`}>
                    {(c.bumpMarginM * 1000).toFixed(1)}
                  </td>
                  <td className="px-3 py-2">{c.camberDeg.toFixed(2)}</td>
                  <td className={`px-3 py-2 ${c.slipUtilPct > 95 ? "text-signal" : "text-gray-200"}`}>
                    {c.slipUtilPct.toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
