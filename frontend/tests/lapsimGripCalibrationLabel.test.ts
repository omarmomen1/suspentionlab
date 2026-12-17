/**
 * The grip level the page runs is a calibration, and the page has to say so where a reader of a
 * lap time will meet it. It was on the page as a bare number: 1.38 in the GT3 baseline payload and
 * no statement anywhere in the frontend that it is calibrated rather than measured.
 */
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const page = readFileSync(join(__dirname, "..", "app", "lap-sim", "page.tsx"), "utf8");

describe("the grip calibration label", () => {
  it("sits in the test-conditions card that already states what the numbers rest on", () => {
    expect(page).toContain('data-testid="lapsim-grip-calibration"');
    const card = page.indexOf('testId="lapsim-test-conditions"');
    const label = page.indexOf('data-testid="lapsim-grip-calibration"');
    const vehicle = page.indexOf('data-testid="lapsim-vehicle-provenance"');
    expect(card).toBeGreaterThan(-1);
    expect(label).toBeGreaterThan(card);
    expect(vehicle).toBeGreaterThan(card);
    expect(label - vehicle).toBeLessThan(1200);
  });

  it("names the number from the constant, so it cannot drift from the value in use", () => {
    expect(page).toContain("GT3_BASELINE_PROFILE.tire_mu");
    expect(page).not.toMatch(/Grip level 1\.38/);
  });

  it("says calibrated, not measured, and says what the calibration absorbs", () => {
    const label = page.slice(page.indexOf('data-testid="lapsim-grip-calibration"'));
    const block = label.slice(0, 900);
    expect(block).toContain("calibrated, not measured");
    expect(block).toContain("GT3 lap times");
    for (const omitted of ["transient yaw", "relaxation length", "isothermal", "mu(Fz)", "friction"]) {
      expect(block).toContain(omitted);
    }
  });
});
