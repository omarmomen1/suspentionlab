import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { CORNER_MASS_LABEL, cornerSprungMass } from "../lib/optimizeInputs";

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

  it("the page no longer sends vehicle.mass_kg as m_s", () => {
    const src = readFileSync(path.join(__dirname, "../app/optimize/page.tsx"), "utf8");
    expect(src).not.toMatch(/m_s:\s*vehicle\.mass_kg/);
    expect(src).toMatch(/cornerSprungMass\(vehicle\.mass_kg\)/);
  });
});
