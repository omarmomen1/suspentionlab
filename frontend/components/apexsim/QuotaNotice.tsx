"use client";
import React from "react";

export interface QuotaNoticeProps {
  /** The API's own sentence. Shown verbatim - it names the count, the cap, the plan and the month. */
  sentence: string;
  className?: string;
}

/**
 * The monthly allowance is spent. Not an error card, on purpose:
 *
 *  - no Retry button. The refusal is permanent for the month, so a retry is a button that cannot
 *    work, and a page that offers one teaches the user to press it.
 *  - the sentence is the API's, unedited, because it is the only place that names the plan and the
 *    month the allowance resets.
 *  - the only action offered is the one that can change the answer: the pricing page.
 */
export default function QuotaNotice({ sentence, className = "" }: QuotaNoticeProps) {
  return (
    <div
      role="alert"
      data-testid="apexsim-quota-notice"
      className={`rounded border border-amber-500/50 bg-amber-500/10 p-3 text-sm ${className}`}
    >
      <p className="font-semibold text-amber-300">This month&apos;s simulation allowance is spent</p>
      <p className="mt-1 text-gray-200" data-testid="apexsim-quota-sentence">
        {sentence}
      </p>
      <div className="mt-2 flex items-center gap-3 text-xs">
        <a
          href="/pricing"
          className="rounded border border-amber-400/40 px-2 py-1 text-amber-200 hover:bg-amber-400/10"
          data-testid="apexsim-quota-upgrade"
        >
          Upgrade or buy credits
        </a>
        <span className="text-gray-400">
          Nothing was charged for this attempt, and this allowance resets on the 1st.
        </span>
      </div>
    </div>
  );
}
