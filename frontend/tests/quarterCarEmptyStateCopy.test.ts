import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * The quarter-car studio's empty state used to read "Configure parameters and click Run Solver"
 * while every parameter it meant sat behind the "All inputs" button in the Numbers column, closed.
 * On a studio nobody had set up, the first instruction a new visitor read pointed at a panel they
 * could not see.
 *
 * The sentence now names the column it means, which is true whether that panel is open or shut, so
 * the instruction and the screen cannot disagree. This test pins the sentence in the page the
 * visitor actually loads.
 */

const PAGE = readFileSync(join(__dirname, "..", "app", "quarter-car", "page.tsx"), "utf8");

describe("the quarter-car empty state", () => {
  it("names where the parameters are", () => {
    expect(PAGE).toContain("Set the parameters in the Numbers column, then click");
  });

  it("no longer tells a visitor to configure parameters with nothing on screen saying where", () => {
    expect(PAGE).not.toContain("Configure parameters and click");
  });

  it("still points at the control that runs the solve", () => {
    expect(PAGE).toContain('Run Solver</span>');
  });
});
