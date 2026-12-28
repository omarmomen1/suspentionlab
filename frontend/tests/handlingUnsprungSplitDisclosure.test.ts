/**
 * A supplied unsprung mass is one per-corner figure, and the handling model takes it per axle.
 * The page duplicates it to both axles, which is an equal front/rear split - an assumption the
 * page did not state, while it did state the assumption when the mass was missing entirely.
 * The audit against measured data found the cost: front weight fraction 0.5895 against 0.604.
 */
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const page = readFileSync(join(__dirname, "..", "app", "handling", "page.tsx"), "utf8");

describe("the unsprung-mass notice", () => {
  it("says so when a vehicle's single figure is applied to both axles", () => {
    expect(page).toContain("split equally between the axles");
  });

  it("keeps the equal split distinguishable from a genuinely assumed mass", () => {
    // The three states must be distinct: assumed, vehicle per axle, vehicle split equally.
    expect(page).toContain('"vehicle-split"');
  });

  it("names what would settle it rather than only admitting the assumption", () => {
    expect(page).toMatch(/front and rear axle weights/i);
  });
});
