"use client";

import React, { useMemo, useState } from "react";
import EmptyState from "../v2/EmptyState";
import type { CornerKey, SimulateResponse } from "../../lib/apexsimClient";

export interface DamperScopePanelProps {
  simResult: SimulateResponse | null;
}

const CORNERS: CornerKey[] = ["FL", "FR", "RL", "RR"];

function DamperRateBasis() {
  return (
    <span
      data-testid="damper-rate-basis-pill"
      title="The workspace damper rate is passed through unconverted: whether the number is wheel-referenced or damper-rod-referenced is not stated, and no motion ratio is applied. It feeds damper-work accounting only, not the lap solution. A damper dyno curve at the rod plus a measured motion ratio would settle it."
      className="inline-flex items-center rounded border border-warning/40 bg-warning/10 px-2 py-0.5 text-xs font-mono uppercase tracking-wider text-warning"
    >
      Damper rate: reference axis unresolved
    </span>
  );
}

export default function DamperScopePanel({ simResult }: DamperScopePanelProps) {
  const [corner, setCorner] = useState<CornerKey>("FL");

  const conservation = simResult?.conservation ?? null;
  const workLoop = simResult?.damper_work_loop ?? null;

  const loopData = useMemo(() => {
    if (!conservation?.hysteresis?.[corner]) return null;
    const h = conservation.hysteresis[corner];
    const vArr = h.velocity_m_per_s;
    const fArr = h.force_n;
    if (!vArr.length || vArr.length !== fArr.length) return null;

    // Downsample smoothly for crisp SVG rendering. 1000 points keeps the
    // hysteresis loop smooth (240 rendered it as a coarse polygon).
    const stride = Math.max(1, Math.floor(vArr.length / 1000));
    const pts: Array<{ v: number; f: number }> = [];
    for (let i = 0; i < vArr.length; i += stride) {
      pts.push({ v: vArr[i], f: fArr[i] });
    }
    const maxV = Math.max(0.05, ...pts.map((p) => Math.abs(p.v)));
    const maxF = Math.max(10, ...pts.map((p) => Math.abs(p.f)));
    const d = pts
      .map((p, idx) => {
        const x = 180 + (p.v / maxV) * 150;
        const y = 110 - (p.f / maxF) * 88;
        return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

    return {
      path: d,
      maxV,
      maxF,
      cornerStats: conservation.per_corner?.[corner] ?? null,
    };
  }, [conservation, corner]);

  if (!simResult || !conservation || !loopData) {
    return (
      <section className="rounded border border-hairline bg-panel p-4">
        <div className="flex items-center justify-between">
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            DamperScope Work-Loop &amp; Conservation Analyzer
          </h2>
          <div className="flex items-center gap-2">
            <DamperRateBasis />
            <EmptyState kind="not_run" />
          </div>
        </div>
        <p className="mt-2 text-xs text-gray-400">
          Run a simulation to inspect the time-domain heave/damper impulse hysteresis loop and bump/rebound energy closure.
        </p>
      </section>
    );
  }

  const totalBumpJ = conservation.damper_work_bump_j;
  const totalReboundJ = conservation.damper_work_rebound_j;
  const totalAbs = Math.max(1e-9, Math.abs(totalBumpJ) + Math.abs(totalReboundJ));
  const bumpPct = (Math.abs(totalBumpJ) / totalAbs) * 100;
  const reboundPct = (Math.abs(totalReboundJ) / totalAbs) * 100;

  return (
    <section
      data-testid="damperscope-panel"
      className="space-y-4 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            DamperScope Force–Velocity Work Loop
          </h2>
          <p className="text-xs text-gray-400">
            Scope: <span className="font-mono text-measured">{conservation.scope}</span> ·{" "}
            {simResult.conservation_note}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <DamperRateBasis />
        <div className="flex items-center gap-1 rounded border border-hairline bg-carbon p-1">
          {CORNERS.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCorner(c)}
              className={`rounded px-2.5 py-1 text-xs font-mono font-semibold transition-colors ${
                corner === c
                  ? "bg-signal text-carbon"
                  : "text-gray-300 hover:text-white"
              }`}
            >
              {c}
            </button>
          ))}
        </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Force-Velocity Hysteresis SVG */}
        <div className="rounded border border-hairline bg-carbon p-3 lg:col-span-7">
          <div className="mb-1 flex items-center justify-between text-xs font-mono text-gray-400">
            <span>{corner} DAMPER HYSTERESIS (F vs v)</span>
            <span>
              ±{loopData.maxV.toFixed(3)} m/s · ±{loopData.maxF.toFixed(0)} N
            </span>
          </div>
          <svg
            viewBox="0 0 360 220"
            role="img"
            aria-label={`${corner} damper force versus velocity hysteresis loop`}
            className="h-56 w-full"
          >
            <line x1="20" y1="110" x2="340" y2="110" stroke="#374151" strokeWidth="1" />
            <line x1="180" y1="15" x2="180" y2="205" stroke="#374151" strokeWidth="1" />
            <path d={loopData.path} fill="none" stroke="#C8F04B" strokeWidth="2" />
            <text x="24" y="28" fill="#9CA3AF" fontSize="11" fontFamily="monospace">
              REBOUND (v &lt; 0, F &gt; 0)
            </text>
            <text x="210" y="200" fill="#9CA3AF" fontSize="11" fontFamily="monospace">
              BUMP (v &gt; 0, F &lt; 0)
            </text>
          </svg>
        </div>

        {/* Energy Split & Conservation Budget */}
        <div className="flex flex-col justify-between gap-3 rounded border border-hairline bg-carbon p-3 lg:col-span-5">
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold uppercase tracking-wider text-gray-300">
                Conservation Verdict
              </span>
              <span
                className={`font-mono font-bold ${
                  conservation.verdict === "CONSERVED" ? "text-verified" : "text-fault"
                }`}
              >
                {conservation.verdict}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs font-mono">
              <div className="rounded border border-hairline bg-panel p-2">
                <div className="text-gray-400">RESIDUAL</div>
                <div className="text-white">{conservation.residual_j.toExponential(2)} J</div>
              </div>
              <div className="rounded border border-hairline bg-panel p-2">
                <div className="text-gray-400">EPSILON (tol {conservation.tolerance})</div>
                <div className="text-white">{conservation.epsilon.toExponential(2)}</div>
              </div>
            </div>
          </div>

          <div className="space-y-2 border-t border-hairline pt-3">
            <div className="text-xs font-semibold uppercase tracking-wider text-gray-300">
              Bump / Rebound Dissipation Split
            </div>
            <div className="flex h-3 w-full overflow-hidden rounded border border-hairline bg-panel">
              <div style={{ width: `${bumpPct}%` }} className="bg-signal" />
              <div style={{ width: `${reboundPct}%` }} className="bg-measured" />
            </div>
            <div className="flex justify-between text-xs font-mono">
              <span className="text-signal">
                Bump: {totalBumpJ.toFixed(2)} J ({bumpPct.toFixed(1)}%)
              </span>
              <span className="text-measured">
                Rebound: {totalReboundJ.toFixed(2)} J ({reboundPct.toFixed(1)}%)
              </span>
            </div>
          </div>

          {loopData.cornerStats && (
            <div className="grid grid-cols-2 gap-2 border-t border-hairline pt-3 text-xs font-mono">
              <div>
                <span className="text-gray-400">{corner} Peak Velocity</span>
                <div className="text-white">
                  {loopData.cornerStats.peak_damper_velocity_m_per_s.toFixed(3)} m/s
                </div>
              </div>
              <div>
                <span className="text-gray-400">{corner} Peak Force</span>
                <div className="text-white">
                  {loopData.cornerStats.peak_damper_force_n.toFixed(1)} N
                </div>
              </div>
            </div>
          )}

          {workLoop?.available && workLoop.corners?.[corner] && (
            <div className="border-t border-hairline pt-2 text-xs font-mono text-gray-400">
              Quasi-steady lap work ({corner}):{" "}
              <span className="text-white">{workLoop.corners[corner].work_j.toFixed(1)} J</span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
