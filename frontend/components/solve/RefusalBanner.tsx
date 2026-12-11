"use client";

import React from "react";
import { refusalCopy, staleResultsSentence } from "../../lib/solveRefusal";
import type { ApiProblem } from "../../lib/apiProblem";

/**
 * One refusal, one banner, on every page that can be refused.
 *
 * A refusal has to say three things where the person is looking: what happened, why in the server's
 * own words, and which run the numbers on screen belong to. It is role="alert" and it stays until the
 * next attempt, because a toast that fades leaves the previous run's numbers unlabelled - which is how
 * a refusal came to read as a dead button.
 */
export interface RefusalBannerProps {
  problem: ApiProblem;
  /** Whether the page is still showing numbers from an earlier solve. */
  hasResults: boolean;
  /** Names the region for the page's tests. */
  testId: string;
}

export default function RefusalBanner({ problem, hasResults, testId }: RefusalBannerProps) {
  const copy = refusalCopy(problem);
  return (
    <div
      role="alert"
      data-testid={testId}
      className="rounded-xl border border-red-800/50 bg-[#1f0a0a] p-3 text-sm text-red-200"
    >
      <div className="font-semibold text-red-100">{copy.heading}</div>
      <div className="mt-1" data-testid={`${testId}-sentence`}>
        {copy.sentence}
      </div>
      <div className="mt-1 text-red-300/80" data-testid={`${testId}-stale`}>
        {staleResultsSentence(hasResults)}
      </div>
    </div>
  );
}
