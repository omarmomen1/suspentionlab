import { describe, expect, it } from "vitest";

import { allowanceText, displayedAllowance, type AllowanceSummary } from "../lib/evaluationAllowance";

const MONTHLY_CAP = 50;
const TRIAL_CAP = 50;

function summary(overrides: Partial<AllowanceSummary> & Pick<AllowanceSummary, "binding">): AllowanceSummary {
  return {
    remaining: 0,
    limit: MONTHLY_CAP,
    trial: { used: 40, limit: TRIAL_CAP, remaining: 10 },
    monthly: { used: MONTHLY_CAP, limit: MONTHLY_CAP, remaining: 0, month: "2026-12" },
    ...overrides,
  };
}

describe("displayedAllowance", () => {
  it("shows the monthly cap when that is what will refuse, not the trial budget's ten", () => {
    // The measured contradiction: 10 left on the evaluation budget, the solver refusing at 50/50.
    const shown = displayedAllowance({
      simulation_run_count: 40,
      simulation_run_limit: TRIAL_CAP,
      allowance: summary({ binding: "monthly" }),
    });
    expect(shown.remaining).toBe(0);
    expect(shown.limit).toBe(MONTHLY_CAP);
    expect(shown.cap).toBe("monthly");
    expect(shown.capLabel).toBe("monthly limit");
    expect(allowanceText(shown)).toBe("0 / 50 · monthly limit");
  });

  it("shows the evaluation budget when the month has just reset and that is the tighter cap", () => {
    const shown = displayedAllowance({
      simulation_run_count: 48,
      simulation_run_limit: TRIAL_CAP,
      allowance: summary({
        binding: "trial",
        remaining: 2,
        limit: TRIAL_CAP,
        trial: { used: 48, limit: TRIAL_CAP, remaining: 2 },
        monthly: { used: 0, limit: MONTHLY_CAP, remaining: MONTHLY_CAP, month: "2026-12" },
      }),
    });
    expect(shown.remaining).toBe(2);
    expect(shown.cap).toBe("trial");
    // No suffix: the budget is the cap the page is about, and naming it on every row is noise.
    expect(allowanceText(shown)).toBe("2 / 50");
  });

  it("never states more than the smaller of the two caps, whatever the server sends", () => {
    const cases: AllowanceSummary[] = [
      summary({ binding: "monthly", remaining: 0 }),
      summary({
        binding: "trial",
        remaining: 1,
        limit: TRIAL_CAP,
        trial: { used: 49, limit: TRIAL_CAP, remaining: 1 },
        monthly: { used: 20, limit: MONTHLY_CAP, remaining: 30, month: "2026-12" },
      }),
      summary({
        binding: "trial",
        remaining: 30,
        limit: TRIAL_CAP,
        trial: { used: 20, limit: TRIAL_CAP, remaining: 30 },
        monthly: { used: 20, limit: MONTHLY_CAP, remaining: 30, month: "2026-12" },
      }),
    ];
    for (const allowance of cases) {
      const shown = displayedAllowance({ allowance });
      const smaller = Math.min(
        allowance.trial?.remaining ?? Number.POSITIVE_INFINITY,
        allowance.monthly?.remaining ?? Number.POSITIVE_INFINITY
      );
      expect(shown.remaining).toBe(smaller);
    }
  });

  it("falls back to the evaluation budget when the API predates the summary", () => {
    const shown = displayedAllowance({ simulation_run_count: 12, simulation_run_limit: TRIAL_CAP });
    expect(shown.remaining).toBe(38);
    expect(shown.limit).toBe(TRIAL_CAP);
    expect(shown.cap).toBe("trial");
  });

  it("treats a missing trial as an untouched allowance rather than a negative one", () => {
    expect(displayedAllowance(null)).toEqual({
      remaining: 50,
      limit: 50,
      cap: "trial",
      capLabel: "evaluation budget",
    });
    expect(displayedAllowance({ simulation_run_count: 60, simulation_run_limit: 50 }).remaining).toBe(0);
  });

  it("derives the spent count from the binding cap, so Run is disabled exactly when the gate refuses", () => {
    const shown = displayedAllowance({ allowance: summary({ binding: "monthly" }) });
    const spent = shown.limit - shown.remaining;
    expect(spent).toBe(MONTHLY_CAP);
    expect(spent >= shown.limit).toBe(true);
  });
});
