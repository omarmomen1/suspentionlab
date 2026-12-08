import { describe, expect, it } from "vitest";

import {
  GENERIC_CORNER,
  cornerBasisNotice,
  isGenericCorner,
  springRateHint,
  wheelRateNPerM,
} from "../lib/activeBasis";

describe("wheelRateNPerM", () => {
  it("converts the seat rate the page shows into the wheel rate the solver integrates", () => {
    // The page's own defaults: 25000 N/m at MR 0.85.
    expect(wheelRateNPerM(25000, 0.85)).toBeCloseTo(18062.5, 4);
    expect(wheelRateNPerM(25000, 1)).toBe(25000);
    expect(wheelRateNPerM(25000, 0.5)).toBeCloseTo(6250, 6);
  });
});

describe("cornerBasisNotice", () => {
  it("says the generic corner is not the workspace vehicle, and names both masses", () => {
    const text = cornerBasisNotice(GENERIC_CORNER.m_s, GENERIC_CORNER.m_u);

    expect(text).toContain("300");
    expect(text).toContain("35");
    expect(text.toLowerCase()).toContain("generic");
    expect(text.toLowerCase()).toContain("does not read the workspace vehicle");
  });

  it("stops calling the corner generic once the masses are the user's own", () => {
    const text = cornerBasisNotice(320, 42);

    expect(text).toContain("320");
    expect(text).toContain("42");
    expect(text.toLowerCase()).not.toContain("generic");
    expect(text.toLowerCase()).toContain("not read from or written to the workspace vehicle");
  });
});

describe("isGenericCorner", () => {
  it("is true only for the pair the page ships", () => {
    expect(isGenericCorner(GENERIC_CORNER.m_s, GENERIC_CORNER.m_u)).toBe(true);
    expect(isGenericCorner(GENERIC_CORNER.m_s, 36)).toBe(false);
    expect(isGenericCorner(301, GENERIC_CORNER.m_u)).toBe(false);
  });
});

describe("springRateHint", () => {
  it("names the seat basis and the wheel rate the solver uses", () => {
    const hint = springRateHint(25000, 0.85);

    expect(hint).toContain("solver uses");
    expect(hint).toContain("at the wheel");
    expect(hint.toLowerCase()).not.toContain("spring seat");
    expect(hint.replace(/\u00A0/g, " ")).toContain("25000 × 0.85² = 18062.5 N/m");
  });

  it("writes the square as a superscript, not as code", () => {
    const hint = springRateHint(25000, 0.85);

    expect(hint).toContain("0.85²");
    // The value and its unit must not break across lines in the narrow column.
    expect(hint).toContain("18062.5\u00A0N/m");
    expect(hint).not.toContain("^");
    expect(hint).not.toContain("_");
  });
});
