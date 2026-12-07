import { describe, expect, it } from "vitest";
import { BACKEND_DEFAULT_UNSPRUNG_KG, describeBaseParamsProvenance, optimizeBaseParams } from "../lib/optimizeBaseParams";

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

describe("describeBaseParamsProvenance", () => {
  // The page states which sprung mass it sent. These tests pin that the note reads the
  // number the request actually carries, so a reader cannot be told 330 when 285 was sent.

  it("states the sprung figure that is sent, and the subtraction behind it", () => {
    const note = describeBaseParamsProvenance({ mass_kg: 1320 }) as string;
    expect(note).toContain("285 kg per corner");
    expect(note).toContain("330 kg");
    expect(note).toContain(`${BACKEND_DEFAULT_UNSPRUNG_KG} kg default`);
    // 330 is named only as the whole corner, never as the figure sent.
    expect(note).not.toContain("330 kg per corner");
    expect(note).toContain("whole corner with the unsprung mass still in it");
  });

  it("names the car's own unsprung mass when the car carries one", () => {
    const note = describeBaseParamsProvenance({ mass_kg: 1320, unsprung_mass_kg: 40 }) as string;
    expect(note).toContain("290 kg per corner");
    expect(note).toContain("40 kg unsprung");
    expect(note).toContain("this car's own unsprung mass");
    expect(note).not.toContain("default");
  });

  it("reports the same figure the request sends, for a different car", () => {
    const sent = optimizeBaseParams({ mass_kg: 900 }).m_s as number;
    const note = describeBaseParamsProvenance({ mass_kg: 900 }) as string;
    expect(sent).toBe(180);
    expect(note).toContain(`${sent} kg per corner`);
  });

  it("says plainly that no mass was sent when the car has none", () => {
    const note = describeBaseParamsProvenance({ mass_kg: null }) as string;
    expect(note).toContain("none was sent");
    expect(note).toContain("fallback");
  });

  it("says nothing at all when there is no vehicle to describe", () => {
    expect(describeBaseParamsProvenance(null)).toBeNull();
    expect(describeBaseParamsProvenance(undefined)).toBeNull();
  });
});

describe("describeBaseParamsProvenance: assumptions the sweep makes", () => {
  // The page explains the 45 kg unsprung assumption and used to stop there. The tire
  // rate and the motion ratio decide every optimum the sweep reports, so a car that
  // carries neither must be told which values the solver used.

  it("names the tire rate and motion ratio the solver assumes when the car carries neither", () => {
    const note = describeBaseParamsProvenance({ mass_kg: 1320 }) as string;
    expect(note).toContain("tire rate k_t 220000 N/m");
    expect(note).toContain("motion ratio MR 0.85");
  });

  it("does not claim an assumption for a quantity the car carries", () => {
    const note = describeBaseParamsProvenance({
      mass_kg: 1320,
      tire_rate_n_m: 210000,
      motion_ratio: 0.62,
    }) as string;
    expect(note).not.toContain("220000");
    expect(note).not.toContain("MR 0.85");
  });

  it("names only the quantity that is actually missing", () => {
    const note = describeBaseParamsProvenance({ mass_kg: 1320, motion_ratio: 0.62 }) as string;
    expect(note).toContain("tire rate k_t 220000 N/m");
    expect(note).not.toContain("motion ratio");
  });
});
