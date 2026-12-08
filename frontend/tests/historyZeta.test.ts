import { describe, expect, it } from "vitest";
import { historyZetaLabel } from "../lib/v2/historyZeta";

describe("historyZetaLabel", () => {
  it("prints the ratio the solver returned", () => {
    // The quarter-car solver returns 0.7478584692758141 at k_s=25000, c=5000.
    expect(historyZetaLabel(0.7478584692758141)).toBe("0.75");
  });

  it("keeps a real zero as a number", () => {
    // Zero damping is a value, not a missing one.
    expect(historyZetaLabel(0)).toBe("0.00");
  });

  it("says overdamped when the solver reported null", () => {
    // At c=8818 the sprung mode is past zeta=1 and compute_modal_properties
    // reports zeta_s as None.
    expect(historyZetaLabel(null)).toBe("overdamped");
  });

  it("says N/A when the run carried no ratio at all", () => {
    expect(historyZetaLabel(undefined)).toBe("N/A");
    expect(historyZetaLabel(Number.NaN)).toBe("N/A");
  });

  it("never prints the fabricated zero for a null ratio", () => {
    // The defect this replaces: (results.zeta_s as number) ?? 0, which printed 0.00.
    expect(historyZetaLabel(null)).not.toBe("0.00");
  });
});
