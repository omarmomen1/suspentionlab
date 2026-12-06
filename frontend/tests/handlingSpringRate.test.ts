import { describe, expect, it } from "vitest";

import {
  CLASS_TYPICAL_MOTION_RATIO,
  motionRatioNote,
  resolveMotionRatio,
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

  it("falls back to a labelled class-typical motion ratio instead of a blank page", () => {
    const assumed = resolveMotionRatio(undefined);
    expect(assumed).toEqual({ value: CLASS_TYPICAL_MOTION_RATIO, source: "assumed" });
    expect(motionRatioNote(assumed)).toContain("assumed");
    expect(motionRatioNote(assumed)).toContain("no spring or damper geometry");
  });

  it("prefers what the engineer typed, then what the geometry computed", () => {
    expect(resolveMotionRatio(0.62)).toEqual({ value: 0.62, source: "entered" });
    expect(resolveMotionRatio(undefined, 0.58)).toEqual({ value: 0.58, source: "computed" });
    expect(resolveMotionRatio(0.62, 0.58).source).toBe("entered");
    expect(motionRatioNote(resolveMotionRatio(0.62))).toContain("entered");
    expect(motionRatioNote(resolveMotionRatio(undefined, 0.58))).toContain("computed from hardpoints");
  });

  it("treats a zero or negative motion ratio as missing rather than using it", () => {
    expect(resolveMotionRatio(0).source).toBe("assumed");
    expect(resolveMotionRatio(-0.6).source).toBe("assumed");
    expect(resolveMotionRatio(Number.NaN).source).toBe("assumed");
  });

  it("never shows the wheel rate without the motion ratio it came from", () => {
    const reading = springRateReading(30000, 0.6, "front");
    expect(reading).not.toBeNull();
    expect(reading!.label).toContain("at the seat");
    expect(reading!.label).toContain("MR 0.600");
    expect(reading!.label).toContain("at the wheel");
  });
});
