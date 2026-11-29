"use client";

import React from "react";
import EmptyState from "../v2/EmptyState";
import type { SimulateResponse } from "../../lib/apexsimClient";

export interface GgvEnvelopePanelProps {
  simResult: SimulateResponse | null;
  activeNodeIndex: number;
}

export default function GgvEnvelopePanel({
  simResult,
  activeNodeIndex,
}: GgvEnvelopePanelProps) {
  const ggv = simResult?.ggv_envelope ?? null;
  const run = simResult?.run ?? null;

  if (!simResult || !run || !ggv || ggv.speed_ms.length < 2) {
    return (
      <section className="rounded border border-hairline bg-panel p-4">
        <div className="flex items-center justify-between">
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            Coupled GGV Performance Envelope &amp; Balance
          </h2>
          <EmptyState kind="not_run" />
        </div>
      </section>
    );
  }

  const maxV = Math.max(...ggv.speed_ms, 1);
  const minV = Math.min(...ggv.speed_ms, 0);
  const maxG = Math.max(2.5, ...ggv.max_lat_g, ...ggv.max_brake_g, ...ggv.max_accel_g);
  const nNodes = run.nodes.lat_g.length;
  const clampedIdx = Math.min(activeNodeIndex, Math.max(0, nNodes - 1));
  const activeLat = run.nodes.lat_g[clampedIdx] ?? 0;
  const activeLong = run.nodes.long_g[clampedIdx] ?? 0;

  const mapLine = (vals: number[]) =>
    vals
      .map((gVal, i) => {
        const x = 30 + ((ggv.speed_ms[i] - minV) / Math.max(1, maxV - minV)) * 280;
        const y = 165 - (gVal / maxG) * 140;
        return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  const gLimit = Math.max(2.5, maxG);
  const ggToSvg = (lat: number, lon: number): [number, number] => [
    160 + (lat / gLimit) * 125,
    105 - (lon / gLimit) * 85,
  ];

  return (
    <section
      data-testid="ggv-envelope-panel"
      className="space-y-4 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            Coupled GGV Performance Envelope &amp; Handling Balance
          </h2>
          <p className="text-xs text-gray-400">
            Speed-indexed aero/tire GGV limits alongside simulated lap G-G operating points.
          </p>
        </div>
      </div>

      {/* Balance KPI Bar */}
      <div className="grid grid-cols-2 gap-2 text-xs font-mono tabular-nums lg:grid-cols-4">
        <div className="rounded border border-hairline bg-carbon p-2.5">
          <div className="text-gray-400">UNDERSTEER GRADIENT</div>
          <div className="mt-0.5 text-sm font-bold text-white">
            {run.understeer_gradient_deg_per_g.toFixed(2)} deg/g
          </div>
        </div>
        <div className="rounded border border-hairline bg-carbon p-2.5">
          <div className="text-gray-400">LLTD (FRONT)</div>
          <div className="mt-0.5 text-sm font-bold text-measured">
            {(run.lltd_used * 100).toFixed(1)}%
          </div>
        </div>
        <div className="rounded border border-hairline bg-carbon p-2.5">
          <div className="text-gray-400">AERO BALANCE (FRONT)</div>
          <div className="mt-0.5 text-sm font-bold text-signal">
            {(run.aero_balance_front * 100).toFixed(1)}%
          </div>
        </div>
        <div className="rounded border border-hairline bg-carbon p-2.5">
          <div className="text-gray-400">GGV LAT GRIP GAIN</div>
          <div className="mt-0.5 text-sm font-bold text-verified">
            {ggv.max_lat_g[0].toFixed(2)} → {ggv.max_lat_g[ggv.max_lat_g.length - 1].toFixed(2)} g
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Speed-Indexed GGV Curves */}
        <div className="rounded border border-hairline bg-carbon p-3">
          <div className="mb-1 flex items-center justify-between text-xs font-mono text-gray-400">
            <span>MAX ACCEL / BRAKE / LAT vs SPEED</span>
            <span>{(minV * 3.6).toFixed(0)}–{(maxV * 3.6).toFixed(0)} km/h</span>
          </div>
          <svg viewBox="0 0 330 190" className="h-48 w-full rounded border border-hairline bg-panel">
            <path d={mapLine(ggv.max_lat_g)} fill="none" stroke="#C8F04B" strokeWidth="2.2" />
            <path d={mapLine(ggv.max_brake_g)} fill="none" stroke="#FF5C5C" strokeWidth="2" />
            <path d={mapLine(ggv.max_accel_g)} fill="none" stroke="#57C8DC" strokeWidth="2" />
            <text x="32" y="20" fill="#C8F04B" fontSize="11" fontFamily="monospace">Lat</text>
            <text x="72" y="20" fill="#FF5C5C" fontSize="11" fontFamily="monospace">Brake</text>
            <text x="126" y="20" fill="#57C8DC" fontSize="11" fontFamily="monospace">Accel</text>
          </svg>
        </div>

        {/* Simulated Lap G-G Scatter */}
        <div className="rounded border border-hairline bg-carbon p-3">
          <div className="mb-1 flex items-center justify-between text-xs font-mono text-gray-400">
            <span>LAP G-G OPERATING SCATTER</span>
            <span className="text-white">
              Active: {activeLat.toFixed(2)}g lat / {activeLong.toFixed(2)}g long
            </span>
          </div>
          <svg viewBox="0 0 320 210" className="h-48 w-full rounded border border-hairline bg-panel">
            <line x1="20" y1="105" x2="300" y2="105" stroke="#374151" strokeWidth="1" />
            <line x1="160" y1="15" x2="160" y2="195" stroke="#374151" strokeWidth="1" />
            {run.nodes.lat_g.map((lat, i) => {
              const [cx, cy] = ggToSvg(lat, run.nodes.long_g[i] ?? 0);
              return (
                <circle
                  key={i}
                  cx={cx}
                  cy={cy}
                  r="2.2"
                  fill="#57C8DC"
                  opacity="0.65"
                />
              );
            })}
            {(() => {
              const [ax, ay] = ggToSvg(activeLat, activeLong);
              return <circle cx={ax} cy={ay} r="5.5" fill="#C8F04B" stroke="#0C0F12" strokeWidth="1.5" />;
            })()}
          </svg>
        </div>
      </div>
    </section>
  );
}
