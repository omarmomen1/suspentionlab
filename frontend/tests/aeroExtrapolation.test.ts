import { describe, it, expect } from "vitest";
import { aeroExtrapolation, AERO_EXTRAPOLATED_CHIP, AERO_FLOOR_MM } from "../lib/aeroExtrapolation";

describe("aero extrapolation disclosure", () => {
  it("says nothing on a lap that stays above the floor", () => {
    const out = aeroExtrapolation([27.19, 30.0, 28.4]);
    expect(out.extrapolated).toBe(false);
    expect(out.sentence).toBeNull();
  });

  it("counts the samples under the floor and names the lowest", () => {
    const out = aeroExtrapolation([13.47, 25.0, 30.0, 19.9]);
    expect(out.extrapolated).toBe(true);
    expect(out.belowCount).toBe(2);
    expect(out.totalCount).toBe(4);
    expect(out.lowestMm).toBeCloseTo(13.47);
    expect(out.sentence).toContain("2 of 4 samples below the 20.0 mm floor");
    expect(out.sentence).toContain("13.47 mm");
    expect(out.sentence).toContain("extrapolated, not measured");
  });

  it("uses the same floor the 14-DOF disclosure uses", () => {
    expect(AERO_FLOOR_MM).toBe(20);
    const atFloor = aeroExtrapolation([20.0]);
    expect(atFloor.extrapolated).toBe(false);
    const justUnder = aeroExtrapolation([19.99]);
    expect(justUnder.extrapolated).toBe(true);
  });

  it("reports nothing, rather than a clean bill, when the trace is missing", () => {
    expect(aeroExtrapolation(undefined).extrapolated).toBe(false);
    expect(aeroExtrapolation(undefined).sentence).toBeNull();
    expect(aeroExtrapolation([]).sentence).toBeNull();
  });

  it("has a chip that says what happened", () => {
    expect(AERO_EXTRAPOLATED_CHIP).toBe("AERO EXTRAPOLATED");
  });
});
