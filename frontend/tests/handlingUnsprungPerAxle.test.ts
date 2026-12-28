/**
 * The vehicle record could carry one unsprung mass per corner and nothing else, so a car with a
 * different front and rear unsprung mass could not be entered at all - the page doubled the single
 * figure to both axles and the static front weight fraction moved toward 50/50.
 * A record that carries both axle figures must reach the handling model unchanged.
 */
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const page = readFileSync(join(__dirname, "..", "app", "handling", "page.tsx"), "utf8");
const context = readFileSync(join(__dirname, "..", "contexts", "WorkspaceContext.tsx"), "utf8");

describe("per-axle unsprung mass", () => {
  it("is part of the vehicle record, named per corner so the basis cannot be misread", () => {
    expect(context).toContain("unsprung_mass_front_corner_kg");
    expect(context).toContain("unsprung_mass_rear_corner_kg");
  });

  it("reaches the solver as the two axle figures the model takes", () => {
    expect(page).toContain("unsprung_mass_front_corner_kg");
    expect(page).toContain("unsprung_mass_rear_corner_kg");
    // per corner on the record, per axle in the model
    expect(page).toMatch(/m_uf:\s*2\s*\*\s*unsprungFront/);
    expect(page).toMatch(/m_ur:\s*2\s*\*\s*unsprungRear/);
  });

  it("does not call a per-axle record an equal split", () => {
    // The equal-split notice must be reachable only when the record carries one figure.
    const splitBranch = page.indexOf('setUnsprungSource("vehicle-split")');
    const perAxleBranch = page.indexOf('setUnsprungSource("vehicle")');
    expect(perAxleBranch).toBeGreaterThan(-1);
    expect(splitBranch).toBeGreaterThan(perAxleBranch);
  });
});
