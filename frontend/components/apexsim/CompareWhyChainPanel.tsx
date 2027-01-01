"use client";

import React, { useState } from "react";
import EmptyState from "../v2/EmptyState";
import ErrorCard from "../v2/ErrorCard";
import type { CompareResponse, VehicleTruthManifest } from "../../lib/apexsimClient";

export interface CompareWhyChainPanelProps {
  activeManifest: VehicleTruthManifest | null;
  compareResult: CompareResponse | null;
  compareLoading: boolean;
  compareError: unknown;
  canRunSolver: boolean;
  onRunCompare: (setupA: Record<string, number>, setupB: Record<string, number>) => void;
}

const CHANNEL_LABELS: Record<string, string> = {
  aero_and_ride_height: "Aero & Ride Height",
  load_transfer_lltd: "Load Transfer & LLTD",
  camber_kinematics: "Camber Kinematics",
  tire_grip_margin: "Tire Grip Margin",
  bumpstop_contact: "Bumpstop Contact",
};

export default function CompareWhyChainPanel({
  activeManifest,
  compareResult,
  compareLoading,
  compareError,
  canRunSolver,
  onRunCompare,
}: CompareWhyChainPanelProps) {
  const baseRhFront = activeManifest?.quantities.ride_height_front_m?.value ?? 0.043;
  const baseKFront = activeManifest?.quantities.spring_rate_front_n_per_m?.value ?? 135000;
  const baseRollFront = activeManifest?.quantities.roll_stiffness_front_nm_per_rad?.value ?? 450;
  const baseCamberFront = activeManifest?.quantities.camber_front_rad?.value ?? -0.035;

  const [bRhFront, setBRhFront] = useState<string>(String(Number((baseRhFront - 0.004).toFixed(4))));
  const [bKFront, setBKFront] = useState<string>(String(Math.round(baseKFront * 1.1)));
  const [bRollFront, setBRollFront] = useState<string>(String(Math.round(baseRollFront * 1.15)));
  const [bCamberFront, setBCamberFront] = useState<string>(String(Number((baseCamberFront - 0.005).toFixed(4))));
  const [expandedChannel, setExpandedChannel] = useState<string | null>(null);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const setupB: Record<string, number> = {};
    const rh = parseFloat(bRhFront);
    const kf = parseFloat(bKFront);
    const rf = parseFloat(bRollFront);
    const cf = parseFloat(bCamberFront);
    if (Number.isFinite(rh)) setupB.ride_height_front_m = rh;
    if (Number.isFinite(kf)) setupB.spring_rate_front_n_per_m = kf;
    if (Number.isFinite(rf)) setupB.roll_stiffness_front_nm_per_rad = rf;
    if (Number.isFinite(cf)) setupB.camber_front_rad = cf;
    onRunCompare({}, setupB);
  };

  const maxAbsDelta = compareResult
    ? Math.max(1e-4, ...compareResult.chain.map((n) => Math.abs(n.delta_lap_s)))
    : 1;

  return (
    <section
      data-testid="compare-why-chain-panel"
      className="space-y-4 rounded border border-hairline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-[var(--font-display)] text-base font-bold text-white">
            Compare Mode — Difference Ribbon &amp; Deterministic Why Chain
          </h2>
          <p className="text-xs text-gray-400">
            Compares Baseline (Setup A) vs. Candidate (Setup B) across ordered causal channels summing to total lap delta.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="grid grid-cols-2 gap-3 rounded border border-hairline bg-carbon p-3 lg:grid-cols-5">
        <div>
          <label htmlFor="cmp-rh-f" className="block text-xs text-gray-400">
            Setup B Front Ride (m)
          </label>
          <input
            id="cmp-rh-f"
            type="number"
            step="0.001"
            value={bRhFront}
            onChange={(e) => setBRhFront(e.target.value)}
            className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
          />
        </div>
        <div>
          <label htmlFor="cmp-k-f" className="block text-xs text-gray-400">
            Setup B Front Spring (N/m)
          </label>
          <input
            id="cmp-k-f"
            type="number"
            step="1000"
            value={bKFront}
            onChange={(e) => setBKFront(e.target.value)}
            className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
          />
        </div>
        <div>
          <label htmlFor="cmp-roll-f" className="block text-xs text-gray-400">
            Setup B Front Roll (Nm/rad)
          </label>
          <input
            id="cmp-roll-f"
            type="number"
            step="25"
            value={bRollFront}
            onChange={(e) => setBRollFront(e.target.value)}
            className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
          />
        </div>
        <div>
          <label htmlFor="cmp-camber-f" className="block text-xs text-gray-400">
            Setup B Front Camber (rad)
          </label>
          <input
            id="cmp-camber-f"
            type="number"
            step="0.002"
            value={bCamberFront}
            onChange={(e) => setBCamberFront(e.target.value)}
            className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
          />
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={compareLoading || !canRunSolver || !activeManifest}
            className="w-full rounded border border-signal bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal disabled:cursor-not-allowed disabled:border-zinc-700 disabled:bg-zinc-800/90 disabled:text-zinc-400"
          >
            {compareLoading ? "Comparing..." : "Run A vs B"}
          </button>
        </div>
      </form>

      {compareError ? <ErrorCard error={compareError} context="Setup Comparison" /> : null}

      {!compareResult ? (
        <div className="flex items-center justify-between rounded border border-hairline bg-carbon p-4">
          <span className="text-xs text-gray-400">
            Run A vs B comparison to inspect sector Difference Ribbon and causal attribution closure.
          </span>
          <EmptyState kind="not_run" />
        </div>
      ) : (
        <div className="space-y-4">
          {/* Difference Ribbon */}
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-6">
            <div className="rounded border border-hairline bg-carbon p-2.5 text-xs font-mono">
              <div className="text-gray-400">TOTAL DELTA</div>
              <div
                className={`mt-0.5 text-sm font-bold ${
                  (compareResult.total_delta_s ?? 0) <= 0 ? "text-verified" : "text-fault"
                }`}
              >
                {compareResult.total_delta_s !== null
                  ? `${compareResult.total_delta_s >= 0 ? "+" : ""}${compareResult.total_delta_s.toFixed(4)} s`
                  : "Not available"}
              </div>
            </div>
            {compareResult.sector_deltas_s.map((sd, idx) => (
              <div key={idx} className="rounded border border-hairline bg-carbon p-2.5 text-xs font-mono">
                <div className="text-gray-400">SECTOR {idx + 1}</div>
                <div
                  className={`mt-0.5 text-sm font-semibold ${
                    (sd ?? 0) <= 0 ? "text-verified" : "text-warning"
                  }`}
                >
                  {sd !== null ? `${sd >= 0 ? "+" : ""}${sd.toFixed(4)} s` : "N/A"}
                </div>
              </div>
            ))}
            <div className="rounded border border-hairline bg-carbon p-2.5 text-xs font-mono">
              <div className="text-gray-400">CLOSURE</div>
              <div className={compareResult.attribution_closed ? "mt-0.5 text-verified" : "mt-0.5 text-fault"}>
                {compareResult.attribution_closed ? "CLOSED" : "OPEN"} (
                {compareResult.closure_residual_s !== null
                  ? `${compareResult.closure_residual_s.toExponential(1)} s`
                  : "N/A"}
                )
              </div>
            </div>
          </div>

          {/* Interactive Causal Waterfall */}
          <div className="space-y-2 rounded border border-hairline bg-carbon p-3">
            <div className="text-xs font-semibold uppercase tracking-wider text-gray-300">
              Deterministic Why Chain Waterfall (Click channel for changed quantities)
            </div>
            {compareResult.chain.length === 0 ? (
              <p className="text-xs text-gray-400">Identical setups: zero attribution delta.</p>
            ) : (
              <div className="space-y-2">
                {compareResult.chain.map((node) => {
                  const pct = Math.min(100, (Math.abs(node.delta_lap_s) / maxAbsDelta) * 100);
                  const isOpen = expandedChannel === node.channel;
                  const faster = node.delta_lap_s <= 0;
                  return (
                    <div key={node.channel} className="rounded border border-hairline bg-panel p-2.5">
                      <button
                        type="button"
                        onClick={() => setExpandedChannel(isOpen ? null : node.channel)}
                        className="flex w-full items-center justify-between gap-3 text-left text-xs"
                      >
                        <span className="font-semibold text-white">
                          {CHANNEL_LABELS[node.channel] ?? node.channel}
                        </span>
                        <div className="flex flex-1 items-center gap-3">
                          <div className="h-2 flex-1 overflow-hidden rounded bg-carbon">
                            <div
                              style={{ width: `${pct}%` }}
                              className={faster ? "h-full bg-verified" : "h-full bg-fault"}
                            />
                          </div>
                          <span className={`w-24 text-right font-mono ${faster ? "text-verified" : "text-fault"}`}>
                            {node.delta_lap_s >= 0 ? "+" : ""}
                            {node.delta_lap_s.toFixed(4)} s
                          </span>
                          <span className="w-24 text-right font-mono text-gray-400">
                            Σ {node.cumulative_delta_s >= 0 ? "+" : ""}
                            {node.cumulative_delta_s.toFixed(4)} s
                          </span>
                        </div>
                      </button>

                      {isOpen && (
                        <div className="mt-2 border-t border-hairline pt-2 text-xs font-mono text-gray-300">
                          {node.note && <p className="mb-1 text-gray-400">{node.note}</p>}
                          <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                            {Object.entries(node.changed_quantities).map(([q, pair]) => (
                              <div key={q} className="flex justify-between rounded bg-carbon px-2 py-1">
                                <span className="text-gray-400">{q}</span>
                                <span>
                                  {pair.from} → <span className="text-signal">{pair.to}</span>
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
