import { describe, expect, it } from "vitest";

import {
  springRateReading,
  springRateRefusal,
  wheelRateFromSeatRate,
} from "../lib/handlingSpringRate";

/**
 * K_spring is the rate at the spring seat, and the handling model wants it at the wheel.
 * These tests pin the conversion, the refusal when there is no motion ratio, and the rule
 * that the wheel rate is never shown without the motion ratio it came from.
 */
describe("handling spring rate", () => {
  it("converts a seat rate with the motion ratio squared, as lap_engine does", () => {
    expect(wheelRateFromSeatRate(30000, 0.6)).toBeCloseTo(10800, 9);
    expect(wheelRateFromSeatRate(135000, 0.5902)).toBeCloseTo(47025.4, 0);
  });

  it("has no wheel rate without a motion ratio", () => {
    expect(wheelRateFromSeatRate(30000, undefined)).toBeNull();
    expect(wheelRateFromSeatRate(30000, null)).toBeNull();
    expect(wheelRateFromSeatRate(30000, 0)).toBeNull();
  });

  it("says why it cannot convert rather than substituting a guess", () => {
    const reason = springRateRefusal(30000, undefined, "front");
    expect(reason).toContain("motion ratio is not supplied");
    expect(springRateRefusal(30000, 0.6, "front")).toBeNull();
  });

  it("never shows the wheel rate without the motion ratio it came from", () => {
    const reading = springRateReading(30000, 0.6, "front");
    expect(reading).not.toBeNull();
    expect(reading!.label).toContain("at the seat");
    expect(reading!.label).toContain("MR 0.600");
    expect(reading!.label).toContain("at the wheel");
  });
});
