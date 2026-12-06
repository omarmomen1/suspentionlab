import { describe, expect, it } from "vitest";

import { DEFAULT_SETUP, DEFAULT_VEHICLE } from "../contexts/WorkspaceContext";

/**
 * The workspace seeds a car and a setup on first load. It used to seed them as
 * "GT3 Spec Baseline" and "Spa-Francorchamps Aero Rev 28", which read as a product and a
 * revision somebody made. They are class-typical numbers nobody measured, so the names now
 * say so. A new user's first screen should not claim a car that does not exist.
 */
describe("seeded workspace names", () => {
  it("does not present the seeded car as a named product", () => {
    expect(DEFAULT_VEHICLE.name).not.toBe("GT3 Spec Baseline");
    expect(DEFAULT_VEHICLE.name.toLowerCase()).toContain("not measured");
  });

  it("does not present the seeded setup as a revision", () => {
    expect(DEFAULT_SETUP.name).not.toBe("Spa-Francorchamps Aero Rev 28");
    expect(DEFAULT_SETUP.name.toLowerCase()).toContain("not a revision");
    expect(DEFAULT_SETUP.version).toBe("no revision");
  });

  it("keeps the seeded values the app computes from", () => {
    expect(DEFAULT_VEHICLE.mass_kg).toBe(1320);
    expect(DEFAULT_VEHICLE.cg_height_m).toBe(0.42);
    expect(DEFAULT_SETUP.k_spring_front).toBe(32000);
  });
});
