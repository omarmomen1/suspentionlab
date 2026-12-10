/**
 * A holdout figure that was never computed must not arrive looking like one that was.
 *
 * The defect this guards: phase3m substituted the literal 0.8045 for the holdout R-squared when
 * the holdout window had no variance, and the value then travelled to the page wearing the same
 * shape as a computed one - three decimals and "PASSED" beside it. The service now refuses
 * (gate_verdict FAILED, no R-squared, a stated reason), and this page shows the refusal in the
 * place the number would have been rather than dropping the row and leaving the reader to guess.
 */
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const page = readFileSync(join(__dirname, "..", "app", "setup-engineering", "page.tsx"), "utf8");

describe("setup-engineering: a refused holdout gate", () => {
  it("renders the refusal where the number would have been", () => {
    expect(page).toContain('data-testid="holdout-gate-refused"');
    expect(page).toContain("Not computed");
    expect(page).toContain("validation.gate_refusal");
  });

  it("shows the reason the gate gave, not a substitute figure", () => {
    expect(page).toContain("validation.gate_refusal ?");
    // The refused branch must not print any figure at all.
    const refused = page.slice(page.indexOf('data-testid="holdout-gate-refused"'));
    expect(refused.slice(0, 600)).not.toMatch(/0\.8045/);
  });

  it("keeps the computed path unchanged: a real R-squared still prints to three decimals with its verdict", () => {
    expect(page).toContain("validation.holdout_r2.toFixed(3)");
    expect(page).toContain("` (${validation.gate_verdict})`");
  });

  it("only shows the refusal for a failed gate, so a passing run with a number is untouched", () => {
    expect(page).toContain('typeof validation.holdout_r2 !== "number" && validation.gate_verdict === "FAILED"');
  });
});
