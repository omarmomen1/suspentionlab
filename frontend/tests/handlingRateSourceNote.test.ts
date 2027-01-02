import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { HANDLING_RATE_SOURCE_NOTE } from "../app/handling/page";

/** The handling page seeds mass, CG height, track widths and unsprung mass from the workspace
 *  vehicle. The spring and bar rates are page defaults, and before this test nothing on the page
 *  said so: the four rows sat beside vehicle-seeded rows with no mark of their own. The setup
 *  carries spring rates at the seat and the page takes them at the wheel, and no workspace vehicle
 *  carries the motion ratio that converts one to the other, so the rates cannot be seeded today and
 *  the page has to say that rather than let the row read as the selected car's. */

const SOURCE = readFileSync(join(__dirname, "..", "app", "handling", "page.tsx"), "utf8");

describe("the handling page says its spring and bar rates are page defaults", () => {
  it("says the value is a page default and not the selected vehicle's", () => {
    expect(HANDLING_RATE_SOURCE_NOTE).toContain("Page defaults");
    expect(HANDLING_RATE_SOURCE_NOTE).toContain("not taken from the selected vehicle");
  });

  it("says why the setup's spring rate cannot be used as it stands", () => {
    expect(HANDLING_RATE_SOURCE_NOTE).toContain("at the seat");
    expect(HANDLING_RATE_SOURCE_NOTE).toContain("at the wheel");
    expect(HANDLING_RATE_SOURCE_NOTE).toContain("motion ratio");
  });

  it("is rendered above the four rate inputs, inside the roll stiffness section", () => {
    const section = SOURCE.indexOf('title="Roll Stiffness & ARB"');
    const note = SOURCE.indexOf("{HANDLING_RATE_SOURCE_NOTE}");
    const firstInput = SOURCE.indexOf('label="Front Spring Rate (at the wheel)"');
    expect(section).toBeGreaterThan(-1);
    expect(note).toBeGreaterThan(section);
    expect(firstInput).toBeGreaterThan(note);
  });
});
