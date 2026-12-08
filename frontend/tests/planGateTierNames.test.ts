import { describe, it, expect } from "vitest";
import { PLAN_DISPLAY_NAMES, PLAN_LEVELS, planDisplayName } from "../lib/planGate";

describe("plan names match what is sold", () => {
  it("names the three tiers the pricing page sells", () => {
    expect(planDisplayName("FREE")).toBe("Starter");
    expect(planDisplayName("PRO")).toBe("Pro Engineer");
    expect(planDisplayName("TEAM")).toBe("Team Pass");
    expect(planDisplayName(null)).toBe("Starter");
  });

  it("never shows a stored key as a plan name", () => {
    for (const [key, name] of Object.entries(PLAN_DISPLAY_NAMES)) {
      expect(name, key).not.toBe(key);
    }
  });

  it("treats the stored top-tier key and its alias as one tier with one name", () => {
    expect(PLAN_LEVELS.TEAM).toBe(PLAN_LEVELS.ENTERPRISE);
    expect(planDisplayName("ENTERPRISE")).toBe(planDisplayName("TEAM"));
    expect(planDisplayName("ENTERPRISE")).toBe("Team Pass");
  });
});
