"use client";

import React from "react";
import { Cpu, AlertCircle, CheckCircle2, HelpCircle, Loader2, XCircle } from "lucide-react";

/**
 * A status card that can only print what it was given.
 *
 * Until 13 Dec this component typed three claims of its own: `status = "COMPLETED"`,
 * `convergence = "Residual < 1e-6 (Tolerances 1e-4 / 1e-7)"` and `executionTimeMs = 38`. It also
 * rendered the word CONVERGED for every status that was not RUNNING or FAILED, so a card with no
 * run at all (status IDLE) still read "PHYSICS SOLVER STATUS / CONVERGED". The landing page passed
 * its own literal 38 ms on top of that. Four of the five lines were invented, and one of them
 * described a run the database did not have.
 *
 * The rule now: a field prints a value it was handed or says the run did not report it. The badge
 * prints the state it was handed or says UNKNOWN. There is no CONVERGED state here on purpose:
 * convergence is a fact about a solve, it arrives (or does not) with the run, and no badge may
 * infer it from "the request finished".
 */

/** The solve states the workspace emits, plus UNKNOWN for "this card was told nothing". */
export const SOLVE_STATES = [
  "IDLE",
  "QUEUED",
  "RUNNING",
  "COMPLETED",
  "FAILED",
  "CANCELLED",
  "UNKNOWN",
] as const;

export type SolverState = (typeof SOLVE_STATES)[number];

export const NOT_REPORTED = "not reported by this run";

interface SimulationStatusProps {
  solverName?: string | null;
  status?: SolverState | string | null;
  /** The residual or tolerance the run reported. Omit when the run reported none. */
  convergence?: string | null;
  /** Wall-clock solve time the run recorded. Omit when it recorded none. */
  executionTimeMs?: number | null;
  progress?: number;
  lastRunLabel?: string | null;
  className?: string;
}

function badgeFor(state: SolverState) {
  switch (state) {
    case "RUNNING":
      return (
        <span className="px-2 py-0.5 rounded bg-black/30 border border-signal/40 text-signal font-bold text-xs flex items-center gap-1">
          <Loader2 size={10} className="animate-spin" /> RUNNING
        </span>
      );
    case "QUEUED":
      return (
        <span className="px-2 py-0.5 rounded bg-black/30 border border-white/20 text-gray-300 font-bold text-xs flex items-center gap-1">
          <Loader2 size={10} /> QUEUED
        </span>
      );
    case "COMPLETED":
      return (
        <span className="px-2 py-0.5 rounded bg-black/30 border border-signal/40 text-signal font-bold text-xs flex items-center gap-1">
          <CheckCircle2 size={10} /> COMPLETED
        </span>
      );
    case "FAILED":
      return (
        <span className="px-2 py-0.5 rounded bg-rose-950/60 border border-rose-500/40 text-rose-400 font-bold text-xs flex items-center gap-1">
          <AlertCircle size={10} /> FAILED
        </span>
      );
    case "CANCELLED":
      return (
        <span className="px-2 py-0.5 rounded bg-black/30 border border-white/20 text-gray-300 font-bold text-xs flex items-center gap-1">
          <XCircle size={10} /> CANCELLED
        </span>
      );
    case "IDLE":
      return (
        <span className="px-2 py-0.5 rounded bg-black/30 border border-white/20 text-gray-300 font-bold text-xs flex items-center gap-1">
          <XCircle size={10} /> IDLE
        </span>
      );
    default:
      return (
        <span className="px-2 py-0.5 rounded bg-black/30 border border-amber-500/40 text-amber-300 font-bold text-xs flex items-center gap-1">
          <HelpCircle size={10} /> UNKNOWN
        </span>
      );
  }
}

export default function SimulationStatus({
  solverName,
  status,
  convergence,
  executionTimeMs,
  progress = 0,
  lastRunLabel,
  className = "",
}: SimulationStatusProps) {
  const given = typeof status === "string" ? status.toUpperCase() : "";
  const state: SolverState = (SOLVE_STATES as readonly string[]).includes(given)
    ? (given as SolverState)
    : "UNKNOWN";
  const isRunning = state === "RUNNING";

  return (
    <div className={`p-4 rounded-2xl bg-[#111116] border border-white/[0.08] font-mono text-xs flex flex-col justify-between ${className}`}>
      <div className="flex items-center justify-between gap-2 mb-2 pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-1.5 text-gray-400 font-bold uppercase text-xs">
          <Cpu size={13} className="text-signal" />
          <span>Physics Solver Status</span>
        </div>
        <div className="flex items-center gap-1.5">{badgeFor(state)}</div>
      </div>

      <div className="space-y-1.5 text-xs">
        <div>
          <span className="text-zinc-400">Solver:</span>{" "}
          <span className="text-white font-semibold">{solverName || NOT_REPORTED}</span>
        </div>
        <div>
          <span className="text-zinc-400">Convergence:</span>{" "}
          <span className={convergence ? "text-signal" : "text-zinc-400"}>{convergence || NOT_REPORTED}</span>
        </div>
        <div className="flex items-center justify-between">
          <span>
            <span className="text-zinc-400">Compute Time:</span>{" "}
            <span className="text-white">
              {typeof executionTimeMs === "number" && Number.isFinite(executionTimeMs)
                ? `${executionTimeMs} ms`
                : NOT_REPORTED}
            </span>
          </span>
          <span>
            <span className="text-zinc-400">Run:</span>{" "}
            <span className="text-signal font-bold">{lastRunLabel || "no run"}</span>
          </span>
        </div>
      </div>

      {isRunning && (
        <div className="mt-2 w-full bg-white/10 h-1 rounded-full overflow-hidden">
          <div className="h-full bg-signal rounded-full transition-all" style={{ width: `${progress}%` }} />
        </div>
      )}
    </div>
  );
}
