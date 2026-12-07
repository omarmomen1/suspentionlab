import { describe, expect, it } from "vitest";
import { TIRE_STATE_AY_G, tireStateAtAy, tireStateRow } from "../lib/tireStates";

const row = (ay: number, fz: number) => ({ ay_g: ay, Fz_fl: fz, Fz_fr: fz, Fz_rl: fz, Fz_rr: fz });

describe("tireStateAtAy", () => {
  it("uses the row solved at the labelled ay", () => {
    const state = tireStateAtAy([row(0.5, 3000), row(0.7, 2711.1), row(0.9, 2400)]);
    expect(state?.kind).toBe("row");
    expect(tireStateRow(state)?.Fz_fl).toBe(2711.1);
  });

  it("does not fall back to a fraction of the sweep", () => {
    // 37 rows, 60% of the way through is index 22, which is not the row at 0.7 g.
    const points = Array.from({ length: 37 }, (_, i) => row(Number((0.1 + i * 0.02).toFixed(4)), 5000 - i * 60));
    expect(points[Math.floor(points.length * 0.6)].ay_g).not.toBeCloseTo(0.7, 2);
    const state = tireStateAtAy(points);
    expect(state?.kind).toBe("row");
    expect((tireStateRow(state) as { ay_g: number }).ay_g).toBe(0.7);
  });

  it("interpolates between the bracketing rows and says so", () => {
    const state = tireStateAtAy([row(0.6, 2800), row(0.8, 2600)]);
    expect(state?.kind).toBe("interpolated");
    if (state?.kind !== "interpolated") throw new Error("expected interpolation");
    expect(state.row.Fz_fl).toBeCloseTo(2700, 6);
    expect(state.below_g).toBe(0.6);
    expect(state.above_g).toBe(0.8);
  });

  it("shows nothing when the sweep does not reach the labelled ay", () => {
    const state = tireStateAtAy([row(0.2, 4000), row(0.5, 3200)]);
    expect(state?.kind).toBe("unreachable");
    expect(tireStateRow(state)).toBeNull();
  });

  it("keeps the label and the lookup on one constant", () => {
    const state = tireStateAtAy([row(TIRE_STATE_AY_G, 2654.2)]);
    expect(state?.kind).toBe("row");
    expect(tireStateRow(state)?.Fz_fl).toBe(2654.2);
  });

  it("returns null for an empty sweep", () => {
    expect(tireStateAtAy([])).toBeNull();
    expect(tireStateAtAy(null)).toBeNull();
  });
});
