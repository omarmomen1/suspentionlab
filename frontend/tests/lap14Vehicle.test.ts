import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { LAP14_DEFAULT_MASS_KG, LAP14_VEHICLE } from "../lib/v2/lap14Vehicle";

/**
 * The 14-DOF page runs the solver's built-in car, so its label has to match the
 * solver's own default. This reads the frozen physics source rather than a copy.
 */
describe("14-DOF page vehicle label", () => {
  const source = readFileSync(
    path.resolve(process.cwd(), "../src/suspensionlab/physics/dynamic_lap_sim.py"),
    "utf8",
  );

  it("matches the mass the solver declares as its default", () => {
    const m = source.match(/^\s*mass_kg:\s*float\s*=\s*([0-9.]+)/m);
    expect(m, "mass_kg default not found in dynamic_lap_sim.py").not.toBeNull();
    expect(Number(m![1])).toBe(LAP14_DEFAULT_MASS_KG);
  });

  it("states that mass in the label the header shows", () => {
    expect(LAP14_VEHICLE.version).toBe(`${LAP14_DEFAULT_MASS_KG} kg`);
  });

  it("says plainly that it is not the workspace vehicle", () => {
    expect(LAP14_VEHICLE.note).toMatch(/not the workspace vehicle/);
  });
});
