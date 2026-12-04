import { describe, expect, it } from "vitest";

import { CORNER_MASS_LABEL, cornerSprungMass, optimizeBaseParams } from "../lib/optimizeInputs";

/**
 * /optimize drives a quarter-car solver, but sent the whole vehicle mass as m_s.
 * GT3 Spec Baseline (1320 kg) was swept as a 1320 kg corner: body accel at the
 * best compromise came out 0.173 m/s^2 instead of 0.685, a 4x error.
 */
describe("optimize corner sprung mass", () => {
  it("sends a quarter of the vehicle mass, not the whole car", () => {
    expect(cornerSprungMass(1320).m_s).toBe(330);
  });

  it("states the convention and its uncertainty on the page text", () => {
    const { note } = cornerSprungMass(1320);
    expect(note).toContain("330 kg per corner");
    expect(note).toContain(CORNER_MASS_LABEL);
    expect(note).toContain("slightly high as a sprung figure");
  });

  it("sends nothing for a vehicle with no usable mass, so the backend reports the fallback", () => {
    for (const bad of [undefined, null, 0, -5, Number.NaN]) {
      expect(cornerSprungMass(bad as number | undefined).m_s).toBeUndefined();
    }
  });

  it("builds the request exactly as the page sends it: corner mass for GT3 Spec Baseline, nothing invented for the rest", () => {
    const gt3 = { mass_kg: 1320, wheelbase_m: 2.65, track_width_m: 1.62, cg_height_m: 0.42 };
    expect(optimizeBaseParams(gt3)).toEqual({ m_s: 330, m_u: undefined, k_t: undefined, MR: undefined });
  });

  it("passes real unsprung mass, tyre rate and motion ratio through untouched when a vehicle has them", () => {
    const v = { mass_kg: 1000, unsprung_mass_kg: 35, tire_rate_n_m: 300000, motion_ratio: 0.9 };
    expect(optimizeBaseParams(v)).toEqual({ m_s: 250, m_u: 35, k_t: 300000, MR: 0.9 });
  });
});
