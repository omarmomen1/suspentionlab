"use client";

import React from "react";
import { refusalCopy, staleResultsSentence, type SolveStatus } from "../../lib/handlingSolveStatus";

/**
 * What the handling page says about the last solve, in one place that cannot be missed.
 *
 * A refusal used to arrive as a 3.5-second toast and nothing else: the numbers from the previous
 * run stayed on screen with no note beside them, so the page looked like it had solved and the
 * person was left reading someone else's results. This strip stays until the next press and says
 * three things: what happened, why, and which run the numbers on screen belong to.
 */
export interface SolveStatusStripProps {
  status: SolveStatus;
  /** Whether the page is still showing numbers from an earlier solve. */
  hasResults: boolean;
}

export default function SolveStatusStrip({ status, hasResults }: SolveStatusStripProps) {
  if (status.state !== "refused") return null;
  const copy = refusalCopy(status.problem);
  return (
    <div
      role="alert"
      data-testid="handling-solve-refused"
      className="mb-3 rounded-xl border border-red-800/50 bg-[#1f0a0a] p-3 text-sm text-red-200"
    >
      <div className="font-semibold text-red-100">{copy.heading}</div>
      <div className="mt-1" data-testid="handling-solve-refused-sentence">
        {copy.sentence}
      </div>
      <div className="mt-1 text-red-300/80" data-testid="handling-solve-refused-stale">
        {staleResultsSentence(hasResults)}
      </div>
    </div>
  );
}
