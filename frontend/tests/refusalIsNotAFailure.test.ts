/**
 * A run that never started must not render as a failed analysis.
 *
 * Measured on the live app on 2 January: the plan's concurrency limit refused a run before it
 * began, and /durability went WORKING, then FAILED, with "Analysis failed" as the alert, while
 * nothing had been analysed. /full-car and /sensitivity did the same thing in one step. The
 * server's sentence was right in every case; the verdict pill was not.
 */
import { describe, expect, it } from "vitest";
import { runWasNotStarted, verdictStatusFor } from "../lib/runRefusal";

const refusal = {
  status: 429,
  message: JSON.stringify({
    status: 429,
    detail:
      "Concurrency limit reached: A run from an earlier request is still finishing, so this one was not started. Wait for it to finish and run this again. Your plan allows 1 run at a time.",
  }),
};

describe("a concurrency refusal", () => {
  it("is recognised as a run that never started", () => {
    expect(runWasNotStarted(refusal)).toBe(true);
  });

  it("leaves the verdict alone instead of failing it", () => {
    expect(verdictStatusFor(refusal)).toBe("NOT_RUN");
  });
});

describe("everything else still fails", () => {
  it("a real solver failure", () => {
    const failure = { status: 500, message: JSON.stringify({ detail: "Solver diverged at node 41." }) };
    expect(runWasNotStarted(failure)).toBe(false);
    expect(verdictStatusFor(failure)).toBe("FAILED");
  });

  it("a quota refusal is not a concurrency refusal", () => {
    const quota = {
      status: 402,
      message: JSON.stringify({ detail: "Monthly simulation quota reached (500/500 on the PRO plan)." }),
    };
    expect(runWasNotStarted(quota)).toBe(false);
  });

  it("a 429 that is not about a run being refused is not swallowed", () => {
    const rate = { status: 429, message: JSON.stringify({ detail: "Too many requests. Slow down." }) };
    expect(runWasNotStarted(rate)).toBe(false);
    expect(verdictStatusFor(rate)).toBe("FAILED");
  });

  it("no error at all", () => {
    expect(runWasNotStarted(null)).toBe(false);
    expect(verdictStatusFor(undefined)).toBe("FAILED");
  });
});
