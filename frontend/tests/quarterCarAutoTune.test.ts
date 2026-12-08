import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * The quarter-car Auto-Tune is the deterministic optimiser, not the deleted AI
 * engineer.
 *
 * It used to post a free-text goal to /api/v1/ai/chat and read back numbers that
 * the answer had partly invented (fixed ARB deltas, a hardcoded 1.350 g baseline
 * and 53.5% LLTD). It now calls POST /api/v1/optimize/auto-tune, which runs
 * L-BFGS-B on the same quarter-car solver the page solves with, and returns only
 * the optimal spring rate and damper. These tests pin the wiring and the two
 * honesty lines the modal has to carry.
 */

const FRONTEND = join(__dirname, "..");
const REPO = join(FRONTEND, "..");
const page = readFileSync(join(FRONTEND, "app", "quarter-car", "page.tsx"), "utf-8");

describe("quarter-car Auto-Tune", () => {
  it("calls the optimiser endpoint and no longer the AI chat", () => {
    expect(page).toContain("/api/v1/optimize/auto-tune");
    expect(page).not.toContain("/api/v1/ai/chat");
  });

  it("applies the optimiser's spring rate and damper, then re-runs the solve", () => {
    expect(page).toContain('changes.push({ key: "k_s"');
    expect(page).toContain('changes.push({ key: "c"');
    expect(page).toContain('document.getElementById("btn-run")?.click()');
  });

  it("says what it optimises and that it is a result over the model, not a measurement", () => {
    expect(page).toContain("ISO 2631-1");
    expect(page).toContain("suspension-travel penalty");
    expect(page.toLowerCase()).toContain("not a measurement");
  });

  it("is PRO on the server too", () => {
    const route = readFileSync(join(REPO, "src", "suspensionlab", "backend", "api", "routes", "optimize.py"), "utf-8");
    expect(route).toMatch(/APIRouter\(tags=\["optimize"\], dependencies=\[Depends\(require_plan\(PlanTier\.PRO\)\)\]\)/);
    expect(route).toContain('@router.post("/auto-tune")');
  });
});
