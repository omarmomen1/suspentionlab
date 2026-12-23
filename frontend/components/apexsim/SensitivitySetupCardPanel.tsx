"use client";

import React, { useState } from "react";
import PlanGate from "../PlanGate";
import EmptyState from "../v2/EmptyState";
import ErrorCard from "../v2/ErrorCard";
import type {
  ConstraintsIn,
  SensitivityResponse,
} from "../../lib/apexsimClient";

export interface SensitivitySetupCardPanelProps {
  sensitivityResult: SensitivityResponse | null;
  loading: boolean;
  error: unknown;
  onRunSensitivity: (constraints: ConstraintsIn, candidate: Record<string, number>) => void;
}

export default function SensitivitySetupCardPanel({
  sensitivityResult,
  loading,
  error,
  onRunSensitivity,
}: SensitivitySetupCardPanelProps) {
  const [minClearanceMm, setMinClearanceMm] = useState("10.0");
  const [minBumpstopMm, setMinBumpstopMm] = useState("0.0");
  const [minUndersteerDegG, setMinUndersteerDegG] = useState("-3.0");
  const [candidateRhFrontMm, setCandidateRhFrontMm] = useState("");

  const handleAnalyze = (e: React.FormEvent) => {
    e.preventDefault();
    const constraints: ConstraintsIn = {
      min_ground_clearance_m: (parseFloat(minClearanceMm) || 10) / 1000,
      min_bumpstop_headroom_m: (parseFloat(minBumpstopMm) || 0) / 1000,
      min_understeer_deg_per_g: parseFloat(minUndersteerDegG) || -3.0,
    };
    const candidate: Record<string, number> = {};
    const rhVal = parseFloat(candidateRhFrontMm);
    if (Number.isFinite(rhVal) && rhVal > 0) {
      candidate.ride_height_front_m = rhVal / 1000;
    }
    onRunSensitivity(constraints, candidate);
  };

  const handlePrintCard = () => {
    if (typeof window !== "undefined") window.print();
  };

  const handleDownloadJson = () => {
    if (!sensitivityResult) return;
    const blob = new Blob([JSON.stringify(sensitivityResult, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `trackside-setup-card-${sensitivityResult.baseline_run_hash.slice(0, 8)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <PlanGate required="PRO" feature="Trackside Setup Card">
      <section
        data-testid="sensitivity-setup-card-panel"
        className="space-y-4 rounded border border-hairline bg-panel p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-[var(--font-display)] text-base font-bold text-white">
              Constraint-Safe Sensitivity &amp; Trackside Setup Card
            </h2>
            <p className="text-xs text-gray-400">
              Finite-difference Jacobian with central truncation error bands and plank-clearance / bumpstop envelope gates.
            </p>
          </div>

          {sensitivityResult && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handlePrintCard}
                className="rounded border border-hairline bg-carbon px-3 py-1.5 text-xs font-semibold text-gray-200 hover:border-signal hover:text-signal"
              >
                Print Card
              </button>
              <button
                type="button"
                onClick={handleDownloadJson}
                className="rounded border border-hairline bg-carbon px-3 py-1.5 text-xs font-semibold text-gray-200 hover:border-signal hover:text-signal"
              >
                Export JSON
              </button>
            </div>
          )}
        </div>

        <form onSubmit={handleAnalyze} className="grid grid-cols-2 gap-3 rounded border border-hairline bg-carbon p-3 lg:grid-cols-5">
          <div>
            <label htmlFor="sens-min-gc" className="block text-xs text-gray-400">
              Min Plank Clearance (mm)
            </label>
            <input
              id="sens-min-gc"
              type="number"
              step="1"
              value={minClearanceMm}
              onChange={(e) => setMinClearanceMm(e.target.value)}
              className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
            />
          </div>
          <div>
            <label htmlFor="sens-min-bs" className="block text-xs text-gray-400">
              Min Bumpstop Margin (mm)
            </label>
            <input
              id="sens-min-bs"
              type="number"
              step="1"
              value={minBumpstopMm}
              onChange={(e) => setMinBumpstopMm(e.target.value)}
              className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
            />
          </div>
          <div>
            <label htmlFor="sens-min-us" className="block text-xs text-gray-400">
              Min Understeer (deg/g)
            </label>
            <input
              id="sens-min-us"
              type="number"
              step="0.5"
              value={minUndersteerDegG}
              onChange={(e) => setMinUndersteerDegG(e.target.value)}
              className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
            />
          </div>
          <div>
            <label htmlFor="sens-cand-rh" className="block text-xs text-gray-400">
              Test Front Ride Drop (mm, opt.)
            </label>
            <input
              id="sens-cand-rh"
              type="number"
              step="1"
              placeholder="e.g. 10"
              value={candidateRhFrontMm}
              onChange={(e) => setCandidateRhFrontMm(e.target.value)}
              className="mt-1 w-full rounded border border-hairline bg-panel px-2 py-1.5 text-xs font-mono text-white"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              data-testid="run-sensitivity-btn"
              disabled={loading}
              className="w-full rounded border border-signal bg-signal px-3 py-1.5 text-xs font-bold text-carbon hover:brightness-110 disabled:opacity-40"
            >
              {loading ? "Computing Jacobian..." : "Compute Setup Card"}
            </button>
          </div>
        </form>

        {error ? <ErrorCard error={error} context="Sensitivity Analysis" /> : null}

        {!sensitivityResult ? (
          <div className="flex items-center justify-between rounded border border-hairline bg-carbon p-4">
            <span className="text-xs text-gray-400">
              Run sensitivity analysis to generate the constraint-checked Jacobian and ranked Trackside Setup Change Card.
            </span>
            <EmptyState kind="not_run" />
          </div>
        ) : (
          <div className="space-y-4">
            {/* Candidate Verdict Banner */}
            {sensitivityResult.candidate && (
              <div
                data-testid="candidate-verdict-banner"
                className={`rounded border p-3 text-xs ${
                  sensitivityResult.candidate.allowed
                    ? "border-verified/40 bg-verified/10 text-verified"
                    : "border-fault/50 bg-fault/10 text-fault"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 font-mono font-bold">
                  <span>
                    CANDIDATE VERDICT: {sensitivityResult.candidate.allowed ? "ALLOWED" : "BLOCKED BY ENVELOPE"}
                  </span>
                  {sensitivityResult.candidate.delta_lap_s !== null && (
                    <span>
                      Δ Lap: {sensitivityResult.candidate.delta_lap_s >= 0 ? "+" : ""}
                      {sensitivityResult.candidate.delta_lap_s.toFixed(4)} s
                    </span>
                  )}
                </div>
                {sensitivityResult.candidate.constraint_report.violations.length > 0 && (
                  <p className="mt-1 font-mono text-gray-200">
                    Violations: {sensitivityResult.candidate.constraint_report.violations.join(", ")}
                  </p>
                )}
              </div>
            )}

            {/* Trackside Setup Change Card */}
            <div className="overflow-x-auto rounded border border-hairline bg-carbon">
              <div className="border-b border-hairline px-3 py-2 text-xs font-semibold uppercase tracking-wider text-signal">
                Trackside Setup Change Card (Ranked by Allowed Lap Gain)
              </div>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-hairline text-xs text-gray-400">
                    <th className="px-3 py-2">Parameter</th>
                    <th className="px-3 py-2">Direction</th>
                    <th className="px-3 py-2">Current → Proposed</th>
                    <th className="px-3 py-2">Predicted Δ Lap</th>
                    <th className="px-3 py-2">Gate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline font-mono">
                  {sensitivityResult.setup_card.map((entry, idx) => (
                    <tr key={`${entry.parameter}-${idx}`}>
                      <td className="px-3 py-2 font-sans font-medium text-white">
                        {entry.note || entry.parameter}
                      </td>
                      <td className="px-3 py-2 text-gray-300">{entry.direction}</td>
                      <td className="px-3 py-2 text-gray-200">
                        {entry.current_value.toPrecision(4)} → {entry.proposed_value.toPrecision(4)}
                      </td>
                      <td
                        className={`px-3 py-2 ${
                          entry.predicted_delta_lap_s <= 0 ? "text-verified" : "text-warning"
                        }`}
                      >
                        {entry.predicted_delta_lap_s >= 0 ? "+" : ""}
                        {entry.predicted_delta_lap_s.toFixed(4)} ± {entry.uncertainty_band_s.toFixed(4)} s
                      </td>
                      <td className="px-3 py-2">
                        {entry.allowed ? (
                          <span className="rounded border border-verified/40 bg-verified/10 px-2 py-0.5 text-verified">
                            ALLOWED
                          </span>
                        ) : (
                          <span
                            title={entry.blocked_by.join(", ")}
                            className="rounded border border-fault/50 bg-fault/10 px-2 py-0.5 text-fault"
                          >
                            BLOCKED ({entry.blocked_by.join(", ")})
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Jacobian Matrix Table */}
            <div className="overflow-x-auto rounded border border-hairline bg-carbon">
              <div className="border-b border-hairline px-3 py-2 text-xs font-semibold uppercase tracking-wider text-gray-300">
                Finite-Difference Jacobian
              </div>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-hairline text-xs text-gray-400">
                    <th className="px-3 py-2">Parameter</th>
                    <th className="px-3 py-2">Step</th>
                    <th className="px-3 py-2">∂t / ∂p (s)</th>
                    <th className="px-3 py-2">∂US / ∂p (deg/g)</th>
                    <th className="px-3 py-2">∂h_min / ∂p (mm)</th>
                    <th className="px-3 py-2">Truncation Band</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline font-mono text-gray-200">
                  {sensitivityResult.jacobian.map((col) => (
                    <tr key={col.parameter}>
                      <td className="px-3 py-2 font-sans text-white">{col.parameter}</td>
                      <td className="px-3 py-2">{col.step.toPrecision(3)}</td>
                      <td className="px-3 py-2">{col.d_lap_s.toFixed(4)}</td>
                      <td className="px-3 py-2">{col.d_understeer_deg_per_g.toFixed(4)}</td>
                      <td className="px-3 py-2">{(col.d_min_clearance_m * 1000).toFixed(2)}</td>
                      <td className="px-3 py-2 text-gray-400">{col.truncation_band_s.toFixed(4)} s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </PlanGate>
  );
}
