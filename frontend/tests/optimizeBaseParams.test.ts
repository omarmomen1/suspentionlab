import { describe, expect, it } from "vitest";
import { BACKEND_DEFAULT_UNSPRUNG_KG, optimizeBaseParams } from "../lib/optimizeBaseParams";

// The /optimize sweep sends its base parameters to a quarter-car batch solver whose
// `m_s` is a corner sprung mass. These tests pin what the page actually sends.

describe("optimizeBaseParams", () => {
  it("sends one corner of the car, not the whole car", () => {
    const params = optimizeBaseParams({ mass_kg: 1320 });
    // 1320 / 4 = 330 kg per corner, less the backend's 45 kg unsprung default.
    expect(params.m_s).toBe(330 - BACKEND_DEFAULT_UNSPRUNG_KG);
    expect(params.m_s).toBe(285);
  });

  it("keeps the corner total at a quarter of the car when the vehicle has its own unsprung mass", () => {
    const params = optimizeBaseParams({ mass_kg: 1320, unsprung_mass_kg: 40 });
    expect(params.m_s).toBe(290);
    expect(params.m_u).toBe(40);
    expect((params.m_s as number) + (params.m_u as number)).toBe(1320 / 4);
  });

  it("keeps the corner total at a quarter of the car when the vehicle has no unsprung mass", () => {
    const params = optimizeBaseParams({ mass_kg: 1320 });
    expect(params.m_u).toBeUndefined();
    expect((params.m_s as number) + BACKEND_DEFAULT_UNSPRUNG_KG).toBe(1320 / 4);
  });

  it("sends no mass at all when the vehicle has none, so the backend fallback is loud", () => {
    const params = optimizeBaseParams({ mass_kg: null });
    expect(params.m_s).toBeUndefined();
  });

  it("sends no mass when a quarter of the car is not heavier than its unsprung mass", () => {
    const params = optimizeBaseParams({ mass_kg: 100 });
    expect(params.m_s).toBeUndefined();
  });

  it("passes the vehicle's own tire rate and motion ratio through unchanged", () => {
    const params = optimizeBaseParams({ mass_kg: 900, tire_rate_n_m: 210000, motion_ratio: 0.62 });
    expect(params.k_t).toBe(210000);
    expect(params.MR).toBe(0.62);
  });

  it("sends nothing for a missing vehicle", () => {
    expect(optimizeBaseParams(null)).toEqual({});
  });
});
