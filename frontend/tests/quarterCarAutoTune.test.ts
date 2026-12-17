import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { AUTO_TUNE_ENDPOINT } from "../lib/optimizerEndpoints";

/**
 * The quarter-car Auto-Tune is the deterministic optimiser, not the deleted AI
 * engineer.
 *
 * It used to post a free-text goal to /api/v1/ai/chat and read back numbers that
 * the answer had partly invented (fixed ARB deltas, a hardcoded 1.350 g baseline
 * and 53.5% LLTD). It now calls POST /api/v1/auto-tune, which runs
 * L-BFGS-B on the same quarter-car solver the page solves with, and returns only
 * the optimal spring rate and damper. These tests pin the wiring and the two
 * honesty lines the modal has to carry.
 */

const FRONTEND = join(__dirname, "..");
const REPO = join(FRONTEND, "..");
const page = readFileSync(join(FRONTEND, "app", "quarter-car", "page.tsx"), "utf-8");

describe("quarter-car Auto-Tune", () => {
  it("calls the optimiser through the shared endpoint constant, and no longer the AI chat", () => {
    expect(page).toContain("fetchWithAuth(AUTO_TUNE_ENDPOINT");
    expect(page).not.toContain("/api/v1/ai/chat");
  });

  it("keeps that path equal to the backend's own mount plus route", () => {
    // The path is not ours to choose: it is main.py's prefix joined to the route the
    // endpoint declares. A pinned literal let a wrong URL ship green once already.
    const mainPy = readFileSync(join(REPO, "src", "suspensionlab", "backend", "api", "main.py"), "utf-8");
    const mounted = mainPy.match(/app\.include_router\(\s*optimize\.router,\s*prefix="([^"]+)"/);
    expect(mounted, "optimize.router must be mounted with a prefix in main.py").not.toBeNull();

    const optimizePy = readFileSync(join(REPO, "src", "suspensionlab", "backend", "api", "routes", "optimize.py"), "utf-8");
    const declared = optimizePy.match(/@router\.post\("(\/auto-tune)"\)\s*\n\s*async def auto_tune_suspension/);
    expect(declared, "routes/optimize.py must declare POST /auto-tune").not.toBeNull();

    expect(AUTO_TUNE_ENDPOINT).toBe(`${mounted![1]}${declared![1]}`);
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

  it("reports the run's status beside the numbers, not in a toast", () => {
    // Ruling two: a toast disappears, so the point and the failure have to sit on the page.
    expect(page).toContain('data-testid="autotune-report-panel"');
    expect(page).toContain('data-testid="autotune-report-note"');
    expect(page).toContain("showToast(");
    expect(page).toContain("best_evaluated_ks");
    expect(page).toContain("best_evaluated_c");
  });

  it("labels a constrained or partial point as not an optimum, and never as an optimum", () => {
    expect(page).toContain("Constraint-limited point, not an optimum");
    expect(page).toContain("Best evaluated point, not an optimum");
    expect(page).toContain("Constraint-limited:");
    expect(page).toContain("constraint_limited_by");
  });

  it("prints the assumption statements from the payload rather than writing them into the page", () => {
    expect(page).toContain("assumptions?.damping_floor?.statement");
    expect(page).toContain("assumptions?.sag_band?.statement");
    expect(page).toContain("identification?.damping_ratio?.statement");
    // The damper is reported as under-identified, so it cannot read as a recommendation.
    expect(page).toContain('data-testid="autotune-damper-note"');
  });

  it("keeps a failed run to the error alone", () => {
    // A server error evaluated nothing, so there is no point to show.
    expect(page).toContain('status === "failed"');
    expect(page).toContain("Failed: no point was evaluated");
  });

  it("is PRO on the server too", () => {
    const route = readFileSync(join(REPO, "src", "suspensionlab", "backend", "api", "routes", "optimize.py"), "utf-8");
    expect(route).toMatch(/APIRouter\(tags=\["optimize"\], dependencies=\[Depends\(require_plan\(PlanTier\.PRO\)\)\]\)/);
    expect(route).toContain('@router.post("/auto-tune")');
  });
});
