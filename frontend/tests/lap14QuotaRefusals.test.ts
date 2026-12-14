import { describe, expect, it } from "vitest";
import { classifyLapFailure, refusalAction } from "../lib/v2/lap14";

/**
 * The 14-DOF page now meets two refusals it never met before, and they need opposite handling.
 *
 * 402 is the month's allowance spent: terminal until the plan is upgraded or credits are bought,
 * so offering "try again" would be a lie. 429 is the per-account inline concurrency cap - another
 * run of this account's is still in flight - which is transient and safe to retry once it
 * finishes. A page that cannot tell them apart either retries a terminal refusal forever or gives
 * up on a transient one.
 *
 * The server's own sentence is shown when it sends one, because it names the count and the cap.
 */

const QUOTA_SENTENCE =
  "Monthly simulation quota reached (50/50 on the TRIAL plan for 2026-12). Upgrade your plan or buy simulation credits to continue.";
const CONCURRENCY_SENTENCE =
  "Concurrency limit reached: your TRIAL plan allows 1 concurrent simulation(s). Wait for the current one to finish or upgrade.";

function response(status: number, detail: string | null): Response {
  return new Response(detail === null ? "" : JSON.stringify({ detail }), {
    status,
    headers: detail === null ? {} : { "content-type": "application/json" },
  });
}

describe("a quota refusal is not an input error", () => {
  it("classifies 402 as the allowance being spent, not as a rejected body", async () => {
    const failure = await classifyLapFailure(response(402, QUOTA_SENTENCE), 120);

    expect(failure.kind).toBe("quota_exhausted");
    expect(failure.status).toBe(402);
    expect(failure.message).toBe(QUOTA_SENTENCE);
  });

  it("classifies 429 as another run in flight, not as a rate limit window", async () => {
    const failure = await classifyLapFailure(response(429, CONCURRENCY_SENTENCE), 90);

    expect(failure.kind).toBe("concurrent_run");
    expect(failure.status).toBe(429);
    expect(failure.message).toBe(CONCURRENCY_SENTENCE);
  });

  it("still says something useful when the server sends no sentence", async () => {
    const quota = await classifyLapFailure(response(402, null), 30);
    const concurrent = await classifyLapFailure(response(429, null), 30);

    expect(quota.kind).toBe("quota_exhausted");
    expect(quota.message).toMatch(/allowance is spent/i);
    expect(concurrent.kind).toBe("concurrent_run");
    expect(concurrent.message).toMatch(/already in flight/i);
    // Both say the run never happened, which is the part a user needs before retrying.
    expect(quota.message).toMatch(/nothing was simulated/i);
    expect(concurrent.message).toMatch(/nothing was simulated/i);
  });

  it("leaves every other failure classified as it was", async () => {
    const rejected = await classifyLapFailure(response(400, "Provide either (latitudes + longitudes) or (distances + curvatures)."), 10);

    expect(rejected.kind).toBe("rejected");
    expect(rejected.status).toBe(400);
  });
});

describe("the action offered matches the refusal", () => {
  it("offers the upgrade path for a spent allowance, and it is not a retry", () => {
    const action = refusalAction("quota_exhausted");

    expect(action).not.toBeNull();
    expect(action?.href).toBe("/pricing");
    expect(action?.dismisses).toBe(false);
  });

  it("offers waiting, not upgrading, for a concurrent run", () => {
    const action = refusalAction("concurrent_run");

    expect(action).not.toBeNull();
    expect(action?.href).toBeUndefined();
    expect(action?.label).toMatch(/wait/i);
    expect(action?.dismisses).toBe(true);
  });

  it("offers nothing for failures that are not refusals of the quota", () => {
    expect(refusalAction("rejected")).toBeNull();
    expect(refusalAction("network_error")).toBeNull();
    expect(refusalAction("client_timeout")).toBeNull();
  });
});
