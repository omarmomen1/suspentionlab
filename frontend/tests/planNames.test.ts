import { describe, expect, it } from "vitest";
import { PLAN_KEYS, planDisplayName, sameSoldPlan } from "../lib/planNames";

/**
 * A customer read "ENTERPRISE" in the account menu and on every gate badge because the
 * $499-per-seat-per-year Team Pass is stored under that key. These assertions are about
 * what a person sees, not about which key the database uses.
 */
describe("plan display names", () => {
  it("never shows a storage key to a customer", () => {
    for (const key of PLAN_KEYS) {
      const name = planDisplayName(key);
      expect(name, `${key} is a storage key, not a product name`).not.toBe(key);
      expect(name.trim().length).toBeGreaterThan(0);
    }
  });

  it("calls the tier that is sold as Team Pass by its sold name, whichever key carries it", () => {
    expect(planDisplayName("ENTERPRISE")).toBe("Team Pass");
    expect(planDisplayName("TEAM")).toBe("Team Pass");
    expect(planDisplayName("team")).toBe("Team Pass");
  });

  it("names the other two sold tiers", () => {
    expect(planDisplayName("FREE")).toBe("Free");
    expect(planDisplayName("PRO")).toBe("Pro Engineer");
  });

  it("treats TEAM and ENTERPRISE as the same thing sold", () => {
    expect(sameSoldPlan("TEAM", "ENTERPRISE")).toBe(true);
    expect(sameSoldPlan("PRO", "ENTERPRISE")).toBe(false);
    expect(sameSoldPlan("PRO", "PRO")).toBe(true);
  });

  it("does not invent a name for a key it does not know", () => {
    // A key from a newer backend is shown as itself rather than being dressed up as a
    // plan the customer might not be on.
    expect(planDisplayName("SOMETHING_NEW")).toBe("SOMETHING_NEW");
  });

  it("treats a missing plan as Free, which is what the gate already does", () => {
    expect(planDisplayName(null)).toBe("Free");
    expect(planDisplayName(undefined)).toBe("Free");
  });
});
