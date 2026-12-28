"use client";

import React, { useState } from "react";
import Link from "next/link";
import StatusPill from "../v2/StatusPill";
import type {
  ManifestValidation,
  SimulateResponse,
} from "../../lib/apexsimClient";

export interface ApexSimHeaderProps {
  simResult: SimulateResponse | null;
  activeValidation: ManifestValidation | null;
  isRunning: boolean;
  /** When the page owns the provenance disclosure, it passes the open state and the setter. */
  warningsOpen?: boolean;
  onWarningsOpenChange?: (open: boolean) => void;
  /** The page puts the labelled trigger in its footer instead of the hero. */
  hideWarningsTrigger?: boolean;
}

function mapApexSimStatus(simResult: SimulateResponse | null, isRunning: boolean): {
  status: string;
  label: string;
  detail: string;
} {
  if (isRunning) {
    return { status: "RUNNING", label: "Solving", detail: "Coupled multi-pass solver running" };
  }
  if (!simResult) {
    return { status: "NOT_RUN", label: "Not run", detail: "Select a preset and run simulation" };
  }
  const run = simResult.run;
  if (run.seam_closed === false) {
    return {
      status: "FAILED",
      label: "Seam not closed",
      detail: `Start/finish speeds differ by ${run.seam_gap_ms.toFixed(2)} m/s (${run.seam_gap_pct.toFixed(1)}% of entry speed); the lap is not cyclic`,
    };
  }
  if (!run.lap_completed || !run.solver_converged) {
    return {
      status: "FAILED",
      label: "Unconverged",
      detail: `Seam speed still moving ${run.seam_speed_change_ms.toFixed(4)} m/s per pass after ${run.passes_used} passes`,
    };
  }
  if (run.epistemic_warnings.length > 0 || run.confidence_tier === "MIXED_ASSUMED") {
    return {
      status: "WARNING",
      label: "Converged · Assumed",
      detail: `${run.confidence_tier} (${run.epistemic_warnings.length} epistemic warnings)`,
    };
  }
  return {
    status: "VERIFIED",
    label: "Converged",
    detail: `${run.confidence_tier} · ${run.passes_used} passes`,
  };
}

export default function ApexSimHeader({
  simResult,
  activeValidation,
  isRunning,
  warningsOpen: warningsOpenProp,
  onWarningsOpenChange,
  hideWarningsTrigger = false,
}: ApexSimHeaderProps) {
  const [warningsOpenInternal, setWarningsOpenInternal] = useState(false);
  const warningsOpen = warningsOpenProp ?? warningsOpenInternal;
  const setWarningsOpen = (value: boolean | ((prev: boolean) => boolean)) => {
    const next = typeof value === "function" ? value(warningsOpen) : value;
    if (onWarningsOpenChange) onWarningsOpenChange(next);
    else setWarningsOpenInternal(next);
  };

  const validation = simResult?.truth_manifest.validation ?? activeValidation;
  const run = simResult?.run ?? null;
  const conservation = simResult?.conservation ?? null;
  const pill = mapApexSimStatus(simResult, isRunning);

  const runHash = run?.run_hash ?? validation?.run_hash ?? null;
  const tier = run?.confidence_tier ?? validation?.confidence_tier ?? null;
  const assumedDefaults = validation?.assumed_defaults ?? [];
  const epistemicWarnings = run?.epistemic_warnings ?? validation?.epistemic_warnings ?? [];
  const solverWarnings = run?.solver_warnings ?? [];
  const aeroBasis = validation?.aero_basis ?? null;
  // The aero chip is part of rule 4: it must never be absent on an ApexSim surface, so a
  // run that reports no basis gets the unmeasured label rather than no label at all.
  const aeroBadge = aeroBasis?.badge ?? "UNMEASURED_REFERENCE_ESTIMATE";
  const aeroLabel =
    aeroBadge === "UNMEASURED_REFERENCE_ESTIMATE"
      ? "Aero: unmeasured reference estimate"
      : aeroBadge === "MEASURED_MAP"
        ? "Aero: measured map"
        : "Aero: supplied, not verified";
  const aeroNote =
    aeroBasis?.note ??
    "This run reported no aerodynamics basis. ApexSim ships no measured aero map, so the aerodynamics are an unmeasured estimate.";

  return (
    <header className="rounded border border-hairline bg-panel p-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="text-xs font-semibold uppercase tracking-[0.18em] text-signal">
              ApexSim 2.0
            </span>
            <StatusPill status={pill.status} label={pill.label} detail={pill.detail} />
            {tier && (
              <span
                data-testid="confidence-tier-pill"
                className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-mono uppercase tracking-wider ${
                  tier === "CERTIFIED_MEASURED"
                    ? "border-verified/40 bg-verified/10 text-verified"
                    : tier === "PUBLISHED_REFERENCE"
                      ? "border-measured/40 bg-measured/10 text-measured"
                      : "border-warning/40 bg-warning/10 text-warning"
                }`}
              >
                {tier}
              </span>
            )}
            <span
              data-testid="aero-basis-pill"
              title={aeroNote}
              aria-label={`Aerodynamics basis: ${aeroBadge.replace(/_/g, " ").toLowerCase()}. ${aeroNote}`}
              className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-mono uppercase tracking-wider ${
                aeroBadge === "MEASURED_MAP"
                  ? "border-verified/40 bg-verified/10 text-verified"
                  : aeroBadge === "SUPPLIED_NOT_VERIFIED"
                    ? "border-measured/40 bg-measured/10 text-measured"
                    : "border-warning/40 bg-warning/10 text-warning"
              }`}
            >
              {aeroLabel}
            </span>
          </div>
          <h2 className="font-[var(--font-display)] text-2xl font-bold tracking-tight text-white">
            Coupled 3D Lap, Kinematics &amp; Conservation Studio
          </h2>
          <p className="text-xs text-gray-400">
            Quasi-steady 4-corner load transfer, Pacejka Magic Formula, rack kinematics, and time-domain conservation audit.
          </p>
          <p className="text-xs max-w-3xl">
            <Link href="/docs/aero-model" className="text-signal hover:underline">
              What the aero numbers are built on -&gt;
            </Link>
            <span className="text-zinc-500">
              {" "}
              The aerodynamics on this run come from a model whose sensitivities are assumed and whose
              declared domain the running code does not enforce. That page is the disclosure.
            </span>
          </p>
        </div>

        {/* Truth & Solver Telemetry Strip */}
        <div className="flex flex-wrap items-center gap-2">
          {runHash && (
            <div
              data-testid="run-hash-pill"
              title={`Run SHA-256: ${runHash}`}
              aria-label={`Run SHA-256 ${runHash}`}
              className="rounded border border-hairline bg-carbon px-2.5 py-1.5 text-xs font-mono text-gray-300"
            >
              <span className="text-gray-400">HASH </span>
              <span className="text-white">{runHash.slice(0, 12)}</span>
            </div>
          )}

          {run && (
            <div
              data-testid="convergence-pill"
              // seam_excess_ms2 is a real computation (lap_engine.py: max(0, |a_needed| - cap)), but no
              // configuration the engine ships moves it off zero: on Spa with the GT3 preset the seam
              // needs 9.23 m/s2 against a cap of 15.70, and raising it would take node spacing under
              // 9.3 m or a seam gap over 14.8 m/s, while the reference tracks run near 23 m spacing and
              // the largest seam gap across the eight shipped preset and track combinations is 6.66
              // m/s. So the tooltip says the check did not evaluate rather than reporting "inside" a
              // limit nothing tested.
              //
              // The same pill carries the closure gate: a lap whose start and finish speeds do not
              // agree is not cyclic, and it reads SEAM NOT CLOSED rather than CONVERGED however the
              // solver finished. The hover states both facts, and they are separate ones: closure is
              // measured on this run, the longitudinal check is not evaluated at all.
              title={`Start/finish speeds differ by ${run.seam_gap_ms.toFixed(2)} m/s (${run.seam_gap_pct.toFixed(1)}% of entry speed). ${
                run.seam_closed === false
                  ? "The lap is not cyclic, so it does not report converged."
                  : "The lap is cyclic within the closure limit."
              } ${
                run.seam_excess_ms2 <= 1e-9
                  ? "The seam's longitudinal consistency is not evaluated at this node spacing."
                  : "The start/finish segment is outside the car's longitudinal limit."
              }`}
              className={`rounded border px-2.5 py-1.5 text-xs font-mono ${
                run.solver_converged
                  ? "border-verified/40 bg-verified/10 text-verified"
                  : "border-fault/40 bg-fault/10 text-fault"
              }`}
            >
              {run.seam_closed === false
                ? "SEAM NOT CLOSED"
                : run.solver_converged
                  ? "CONVERGED"
                  : "UNCONVERGED"}{" "}
              {/* The gap is the number that makes the lap non-cyclic, so it is the number beside
                  the words. The per-pass delta stays, after it: on a run that never iterated that
                  delta is zero, and a zero beside a warning reads as nothing to see. */}
              · gap {run.seam_gap_ms.toFixed(2)} m/s ({run.seam_gap_pct.toFixed(1)}%) ·{" "}
              {run.passes_used}p · seam Δ {run.seam_speed_change_ms.toFixed(4)} m/s/pass
            </div>
          )}

          {conservation && (
            <div
              data-testid="conservation-pill"
              title={simResult?.conservation_note}
              className={`rounded border px-2.5 py-1.5 text-xs font-mono ${
                conservation.verdict === "CONSERVED"
                  ? "border-verified/40 bg-verified/10 text-verified"
                  : "border-fault/40 bg-fault/10 text-fault"
              }`}
            >
              {conservation.verdict} · ε={conservation.epsilon.toExponential(2)} ·{" "}
              <span className="text-gray-300">{conservation.scope}</span>
            </div>
          )}

          <button
            type="button"
            hidden={hideWarningsTrigger}
            data-testid="epistemic-drawer-toggle"
            onClick={() => setWarningsOpen((v) => !v)}
            className="rounded border border-hairline bg-carbon px-3 py-1.5 text-xs font-semibold text-gray-200 transition-colors hover:border-signal/60 hover:text-signal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal"
          >
            {warningsOpen ? "Hide" : "Show"} Provenance &amp; Warnings (
            {epistemicWarnings.length + solverWarnings.length})
          </button>
        </div>
      </div>

      {/* Expandable Epistemic Warnings & ASSUMED_DEFAULT Drawer */}
      {warningsOpen && (
        <div
          data-testid="epistemic-warnings-drawer"
          className="mt-4 space-y-3 border-t border-hairline pt-4"
        >
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded border border-hairline bg-carbon p-3">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-warning">
                  ASSUMED_DEFAULT Quantities ({assumedDefaults.length})
                </h2>
                {validation && (
                  <span className="text-xs font-mono text-gray-400">
                    {validation.checked_quantities} checked
                  </span>
                )}
              </div>
              {assumedDefaults.length === 0 ? (
                <p className="mt-2 text-xs text-gray-400">No ASSUMED_DEFAULT quantities.</p>
              ) : (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {assumedDefaults.map((name) => (
                    <span
                      key={name}
                      className="rounded border border-warning/30 bg-warning/10 px-2 py-0.5 text-xs font-mono text-warning"
                    >
                      {name}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded border border-hairline bg-carbon p-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-300">
                Epistemic &amp; Solver Warnings
              </h2>
              {epistemicWarnings.length === 0 && solverWarnings.length === 0 ? (
                <p className="mt-2 text-xs text-gray-400">No warnings emitted.</p>
              ) : (
                <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto pr-1 text-xs font-mono text-gray-300">
                  {solverWarnings.map((w, i) => (
                    <li key={`s-${i}`} className="text-fault">
                      [SOLVER] {w}
                    </li>
                  ))}
                  {epistemicWarnings.map((w, i) => (
                    <li key={`e-${i}`} className="text-gray-300">
                      {w}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
