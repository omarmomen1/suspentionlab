/**
 * The Setup B sweep read its response as `if (res.ok) { ... }` with no else, and both it and the
 * comparison caught into console.error. A refused sweep therefore left the previous comparison on
 * screen with nothing said: the same shape as a refusal that turns into nothing, one layer further
 * from the person pressing the button.
 *
 * A wiring assertion: both paths run from a press through a request, and the harness renders
 * statically. What it pins is that a refusal now lands in a visible alert and the stale overlay is
 * dropped.
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";

const page = fs.readFileSync(path.join(__dirname, "..", "app", "kinematics", "page.tsx"), "utf8");

describe("a refused comparison or Setup B sweep says so", () => {
  it("does not swallow the refusal into the console", () => {
    expect(page).not.toContain('console.error("Failed to solve Setup B sweep:"');
    expect(page).not.toContain('console.error("Comparison failed:"');
  });

  it("puts the reason on the page", () => {
    expect(page).toContain('data-testid="kin-comparison-refused"');
    expect(page).toContain("setComparisonError(formatApiError(err, \"The Setup B sweep was refused\"))");
    expect(page).toContain("setComparisonError(formatApiError(err, \"The comparison was refused\"))");
  });

  it("drops the overlay a refused sweep did not produce", () => {
    expect(page).toContain("setResultB(null);\n      setComparisonError(");
  });
});
