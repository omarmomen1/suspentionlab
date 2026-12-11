"use client";

/**
 * components/sim/StaleRunNotice.tsx
 *
 * The marker for numbers that belong to an earlier run. Two shapes of the same fact:
 *  - StaleRunNotice: the full sentence, once, at the top of the results.
 *  - StaleRunChip: the two-word version for a surface that is far from that sentence.
 *
 * It says what is true and nothing more: the numbers are from a run, and they describe the car
 * as it was set up for that run. It does not call them wrong, and it does not name a cause the
 * page cannot know.
 */

import React from "react";
import { STALE_RUN_TEXT, type StaleReason } from "../../lib/runStaleness";

export function StaleRunChip({ className = "" }: { className?: string }) {
  return (
    <span
      data-testid="stale-run-chip"
      title="These numbers are from an earlier run."
      className={`inline-flex shrink-0 items-center gap-1 rounded border border-hairline bg-carbon px-1.5 py-0.5 text-xs font-medium text-zinc-400 ${className}`}
    >
      <svg aria-hidden viewBox="0 0 16 16" className="h-2.5 w-2.5" fill="currentColor">
        <path d="M8 1.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13Zm0 3a.9.9 0 0 1 .9.9v3.4a.9.9 0 0 1-1.8 0V5.4a.9.9 0 0 1 .9-.9Zm0 7.4a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z" />
      </svg>
      Previous run
    </span>
  );
}

export default function StaleRunNotice({ reason }: { reason: StaleReason }) {
  if (!reason) return null;
  return (
    <div
      data-testid="stale-run-notice"
      data-stale-reason={reason}
      role="status"
      className="flex shrink-0 items-start gap-2 rounded-lg border border-hairline bg-carbon px-3 py-2 text-xs leading-relaxed text-zinc-300"
    >
      <span className="mt-px shrink-0">
        <StaleRunChip />
      </span>
      <p className="min-w-0">{STALE_RUN_TEXT[reason]}</p>
    </div>
  );
}
