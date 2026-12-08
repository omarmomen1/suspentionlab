import { describe, expect, it } from "vitest";

import {
  dampingBasisHint,
  dampingBasisTitle,
  wheelDampingNPerM,
} from "../lib/quarterCarBasis";

describe("wheelDampingNPerM", () => {
  it("scales the damper rate to the wheel by MR squared", () => {
    // /quarter-car's own defaults: 2050 Ns/m at the damper, MR 0.85.
    expect(wheelDampingNPerM(2050, 0.85)).toBeCloseTo(1481.125, 6);
    expect(wheelDampingNPerM(2050, 1)).toBe(2050);
    expect(wheelDampingNPerM(2050, 0.5)).toBeCloseTo(512.5, 6);
  });
});

describe("the damping field says where the number is measured", () => {
  it("names the damper and prints the wheel-referenced rate the solver uses", () => {
    const hint = dampingBasisHint(2050, 0.85);

    expect(hint).toContain("At the damper, not at the wheel");
    expect(hint).toContain("c x MR^2 = 1481.1 Ns/m at the wheel");
  });

  it("follows the field when the motion ratio changes", () => {
    expect(dampingBasisHint(2050, 1)).toContain("2050.0 Ns/m at the wheel");
  });

  it("the tooltip explains which way a wheel-referenced rate goes wrong", () => {
    const title = dampingBasisTitle(2050, 0.85);

    expect(title).toContain("2050 x 0.85^2 = 1481.1 Ns/m");
    expect(title).toContain("computed from that wheel-referenced rate");
    expect(title).toContain("low by a factor of MR^2");
  });
});
