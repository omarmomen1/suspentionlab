"use client";
import React from "react";

import { refusalNeedsScroll, scrollRefusalIntoView } from "../../lib/apexsimQuota";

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
 *  - it scrolls itself into view when it appears. On a phone this card lands several screens below
 *    the Run button, and a refusal nobody sees is the same as a button that does nothing.
 */
export default function QuotaNotice({ sentence, className = "" }: QuotaNoticeProps) {
  const ref = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    const el = ref.current;
    if (!el || typeof el.getBoundingClientRect !== "function" || typeof window === "undefined") return;
    // Already on screen means leave the page where it is; out of view means go to it.
    if (refusalNeedsScroll(el.getBoundingClientRect(), window.innerHeight)) {
      scrollRefusalIntoView(el);
    }
  }, []);

  return (
    <div
      ref={ref}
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
