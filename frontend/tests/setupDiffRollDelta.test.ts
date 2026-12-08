import { describe, expect, it } from "vitest";

import { computeLocalSetupDiff } from "../components/sim/SetupDiffViewer";

const BASE = {
  k_spring_front: 35_000,
  k_spring_rear: 45_000,
  k_arb_front: 15_000,
  k_arb_rear: 10_000,
  ride_height_front: 30,
  ride_height_rear: 60,
};

const CANDIDATE = {
  k_spring_front: 32_000,
  k_spring_rear: 38_000,
  k_arb_front: 45_000,
  k_arb_rear: 22_000,
  ride_height_front: 28,
  ride_height_rear: 42,
};

function diff() {
  return computeLocalSetupDiff("BASELINE-SETUP", "ACTIVE-SETUP", BASE, CANDIDATE).diff;
}

describe("front roll distribution delta", () => {
  it("calls the change in a difference of percentages percentage points, not a percentage", () => {
    // 48.6% -> 57.2% is +8.6 points, and +17.7% relative. Printing "+8.6%" read as the second
    // while meaning the first.
    const tile = diff().predicted_consequences["Front Roll Dist Delta"];
    expect(tile.delta_unit).toBe("points");
    expect(tile.unit).toBe("%");
    expect(tile.delta).toBeCloseTo(tile.candidate - tile.baseline, 6);
    expect(tile.delta_pct).toBeCloseTo((tile.delta / tile.baseline) * 100, 1);
  });

  it("says points in the causal chain sentence too", () => {
    const chain = diff().predicted_consequences;
    expect(Object.keys(chain)).toContain("Front Roll Dist Delta");
    const sentences = computeLocalSetupDiff("A", "B", BASE, CANDIDATE).whatChanged;
    const text = JSON.stringify(sentences);
    expect(text).toContain("points)");
    expect(text).not.toMatch(/distribution shifted [\d.]+% -> [\d.]+% \(\+?[-\d.]+%\)/);
  });
});
