import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { SWEEP_MAX_GRID_RES, clampGridRes } from "../lib/sweepLimits";

/**
 * The grid-density control offered 40 while the route refused anything above 25, so
 * 26 to 40 failed after the click. These tests read the two places the server states
 * its limit, so the control and the route cannot drift apart again without one of
 * them failing.
 */
// vitest runs from frontend/, so the repo root is one level up.
const ROOT = path.resolve(process.cwd(), "..");

const read = (rel: string): string => fs.readFileSync(path.join(ROOT, rel), "utf8");

describe("sweep grid resolution limit", () => {
  it("matches the cap the sweep route enforces", () => {
    const route = read("src/suspensionlab/backend/api/routes/simulate/sweep.py");
    const guard = route.match(/payload\.n\s*>\s*(\d+)/) ?? route.match(/grid_res\s*>\s*(\d+)/);
    expect(guard, "the route no longer states a grid_res cap in a form this test can read").not.toBeNull();
    expect(Number(guard![1])).toBe(SWEEP_MAX_GRID_RES);
  });

  it("matches the cap the request model declares", () => {
    const models = read("src/suspensionlab/shared/models.py");
    const field = models.match(/grid_res:\s*int\s*=\s*Field\([^)]*\ble=(\d+)/);
    expect(field, "SweepRequest no longer declares an le= cap on grid_res").not.toBeNull();
    expect(Number(field![1])).toBe(SWEEP_MAX_GRID_RES);
  });

  it("is what the grid-density control offers as its maximum", () => {
    const page = read("frontend/app/sensitivity/page.tsx");
    const slider = page.match(/<input[^>]*aria-label="Grid density"[^>]*>/);
    expect(slider, "the grid density input is gone").not.toBeNull();
    expect(slider![0]).toContain("max={SWEEP_MAX_GRID_RES}");
    expect(slider![0]).not.toMatch(/max="40"/);
  });

  it("clamps a resolution the route would refuse", () => {
    expect(clampGridRes(40)).toBe(SWEEP_MAX_GRID_RES);
    expect(clampGridRes(25)).toBe(25);
    expect(clampGridRes(1)).toBe(2);
    expect(clampGridRes(Number.NaN)).toBe(SWEEP_MAX_GRID_RES);
  });

  it("keeps the page's default resolution inside the cap", () => {
    const page = read("frontend/app/sensitivity/page.tsx");
    const def = page.match(/grid_res:\s*(\d+)/);
    expect(def, "the page no longer sets a default grid_res").not.toBeNull();
    expect(Number(def![1])).toBeLessThanOrEqual(SWEEP_MAX_GRID_RES);
  });
});
