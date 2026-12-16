"use client";

import React from "react";
import RefusalBanner from "../solve/RefusalBanner";
import type { SolveStatus } from "../../lib/solveRefusal";

/**
 * What the handling page says about the last solve, in one place that cannot be missed.
 *
 * Two defects met here. A refusal arrived as a 3.5-second toast and nothing else: the numbers from
 * the previous run stayed on screen with no note beside them, so the page looked like it had solved.
 * And a refusal that came back in 211 ms never showed a solving state at all, so the press read as a
 * dead control. One region, three states, and it stays until the next press: solving, solved, or
 * refused with the reason and the run the numbers belong to.
 */
export interface SolveStatusStripProps {
  status: SolveStatus;
  /** Whether the page is still showing numbers from an earlier solve. */
  hasResults: boolean;
  /** The run the charts and exports still refer to while a solve is in flight. */
  runId?: string | null;
}

export default function SolveStatusStrip({ status, hasResults, runId }: SolveStatusStripProps) {
  if (status.state === "idle") return null;

  if (status.state === "solving") {
    return (
      <div
        role="status"
        data-testid="handling-solve-status"
        className="mb-3 rounded-xl border border-white/10 bg-white/5 p-3 text-sm text-zinc-300"
      >
        Solving. The cockpit numbers stay blank until this finishes. The charts below and both exports
        still refer to the previous run{runId ? ` (${runId})` : ""}, and the exports are closed until
        this solve finishes.
      </div>
    );
  }

  if (status.state === "solved") {
    return (
      <div
        role="status"
        data-testid="handling-solve-status"
        className="mb-3 rounded-xl border border-white/10 bg-white/5 p-3 text-sm text-zinc-300"
      >
        Solved. The numbers below are from this run.
      </div>
    );
  }

  return (
    <div className="mb-3">
      <RefusalBanner problem={status.problem} hasResults={hasResults} testId="handling-solve-refused" />
    </div>
  );
}
