import { describe, it, expect } from "vitest";
import { aeroExtrapolation, AERO_FLOOR_MM } from "../lib/aeroExtrapolation";

describe("aero floor disclosure", () => {
  it("says nothing on a lap that stays above the floor", () => {
    const out = aeroExtrapolation([27.19, 30.0, 28.4]);
    expect(out.belowFloor).toBe(false);
    expect(out.sentence).toBeNull();
  });

  it("counts the front samples under the floor and names the lowest", () => {
    const out = aeroExtrapolation([13.47, 25.0, 30.0, 19.9]);
    expect(out.belowFloor).toBe(true);
    expect(out.belowCount).toBe(2);
    expect(out.totalCount).toBe(4);
    expect(out.lowestMm).toBeCloseTo(13.47);
    expect(out.sentence).toContain("2 of 4 front ride-height samples below the 20.0 mm floor");
    expect(out.sentence).toContain("13.47 mm");
    expect(out.sentence).toContain("The floor belongs to the ground-effect aero map");
    expect(out.sentence).toContain("the lap figures here are not affected by them");
  });

  /**
   * The defect this replaces was a borrowed consequence: the banner said downforce and drag
   * below the floor were extrapolated, which is true of the ride-height-coupled map and false
   * of this page, where the aero is one constant CL/CD pair with cl_rh_sens at zero. Asserting
   * the absence rather than the old wording means the test fails if someone puts a borrowed
   * consequence back, and does not fail if someone improves the wording.
   */
  it("makes no claim about a mechanism this page does not have", () => {
    const sentence = aeroExtrapolation([13.47, 25.0, 30.0, 19.9]).sentence ?? "";
    expect(sentence).not.toMatch(/extrapolat/i);
    expect(sentence).not.toMatch(/downforce/i);
    expect(sentence).not.toMatch(/drag/i);
    expect(sentence).not.toMatch(/coefficient|CL|CD/);
  });

  it("uses the same floor the 14-DOF disclosure uses", () => {
    expect(AERO_FLOOR_MM).toBe(20);
    const atFloor = aeroExtrapolation([20.0]);
    expect(atFloor.belowFloor).toBe(false);
    const justUnder = aeroExtrapolation([19.99]);
    expect(justUnder.belowFloor).toBe(true);
  });

  it("reports nothing, rather than a clean bill, when the trace is missing", () => {
    expect(aeroExtrapolation(undefined).belowFloor).toBe(false);
    expect(aeroExtrapolation(undefined).sentence).toBeNull();
    expect(aeroExtrapolation([]).sentence).toBeNull();
  });
});
