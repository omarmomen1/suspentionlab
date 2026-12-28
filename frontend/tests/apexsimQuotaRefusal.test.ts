import { describe, expect, it } from "vitest";

import { apexSimQuotaRefusal } from "../lib/apexsimQuota";

const QUOTA_SENTENCE =
  "Monthly simulation quota reached (500/500 on the PRO plan for 2026-12). Upgrade your plan or buy simulation credits to continue.";

function apiError(status: number, body: string): Error {
  const err = new Error(`API ${status}: ${body.slice(0, 60)}`);
  return Object.assign(err, { status, body });
}

describe("apexSimQuotaRefusal", () => {
  it("returns the API's sentence verbatim for a 402", () => {
    const refusal = apexSimQuotaRefusal(apiError(402, JSON.stringify({ detail: QUOTA_SENTENCE })));
    expect(refusal).not.toBeNull();
    // Verbatim, not reworded: the sentence is the only place that names the plan and the month.
    expect(refusal!.sentence).toBe(QUOTA_SENTENCE);
  });

  it("falls back to a true sentence when the 402 body carries no readable detail", () => {
    const refusal = apexSimQuotaRefusal(apiError(402, "<html>proxy error</html>"));
    expect(refusal).not.toBeNull();
    expect(refusal!.sentence).toContain("allowance is spent");
    expect(refusal!.sentence).toContain("nothing was charged");
  });

  it("treats a 402 with a structured detail object as a refusal rather than a crash", () => {
    const refusal = apexSimQuotaRefusal(
      apiError(402, JSON.stringify({ detail: { limit_type: "SIMULATION_LIMIT" } }))
    );
    expect(refusal).not.toBeNull();
    expect(refusal!.sentence).toContain("allowance is spent");
  });

  it("is null for a 429, which is the opposite answer and must not be shown as a cap", () => {
    // The two read alike; the next step is opposite. A 429 clears, a 402 does not.
    expect(apexSimQuotaRefusal(apiError(429, JSON.stringify({ detail: "another run is in flight" })))).toBeNull();
  });

  it("is null for every other status and for anything that is not an API error", () => {
    expect(apexSimQuotaRefusal(apiError(500, "{}"))).toBeNull();
    expect(apexSimQuotaRefusal(apiError(422, "{}"))).toBeNull();
    expect(apexSimQuotaRefusal(new Error("network"))).toBeNull();
    expect(apexSimQuotaRefusal(null)).toBeNull();
    expect(apexSimQuotaRefusal(undefined)).toBeNull();
  });
});
