import { describe, expect, it } from "vitest";
import { OVERDAMPED, eigenSummaryRows } from "../lib/qcarEigenSummary";

/** The result shape the page receives when the solver reports a lightly damped car. */
const damped = {
  omega_n_s: 5.5123,
  zeta_s: 0.7479,
  f_n_u: 11.1837,
  zeta_u: 0.7313,
  k_w: 18062.5,
};

/** The same car with a damper of 8,818 N s/m: both modes are overdamped, both ratios null. */
const overdamped = {
  omega_n_s: 12.5625,
  zeta_s: null,
  f_n_u: 12.5625,
  zeta_u: null,
  k_w: 18062.5,
};

const row = (rows: ReturnType<typeof eigenSummaryRows>, label: string) =>
  rows.find((r) => r.label === label)!.val;

describe("the state-space summary card", () => {
  it("renders both damping ratios when the solver reports them", () => {
    const rows = eigenSummaryRows(damped);
    expect(row(rows, "Sprung ζ (coupled)")).toBe("0.7479");
    expect(row(rows, "Unsprung ζ (coupled)")).toBe("0.7313");
    expect(row(rows, "Sprung ωd (coupled)")).toBe("3.6591 rad/s");
  });

  it("says the mode is overdamped instead of throwing when the unsprung ratio is null", () => {
    const rows = eigenSummaryRows(overdamped);
    expect(row(rows, "Unsprung ζ (coupled)")).toBe(OVERDAMPED);
    expect(row(rows, "Sprung ζ (coupled)")).toBe(OVERDAMPED);
    expect(row(rows, "Sprung ωd (coupled)")).toBe(OVERDAMPED);
  });

  it("still prints the frequencies that do exist on an overdamped car", () => {
    const rows = eigenSummaryRows(overdamped);
    expect(row(rows, "Sprung ωₙ (coupled)")).toBe("12.5625 rad/s");
    expect(row(rows, "Unsprung ωₙ (coupled)")).toBe("78.9325 rad/s");
    expect(row(rows, "k_w")).toBe("18063 N/m");
  });

  it("treats a non-finite ratio as missing rather than printing NaN", () => {
    const rows = eigenSummaryRows({ ...damped, zeta_u: Number.NaN as unknown as number });
    expect(row(rows, "Unsprung ζ (coupled)")).toBe(OVERDAMPED);
  });
});
