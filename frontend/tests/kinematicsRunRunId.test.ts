import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { adoptRunId, newKinematicsRun, runHeaders } from "../lib/kinematicsRun";
import { solveOnMount } from "../lib/solveSchedule";

/**
 * One kinematics action, one charge.
 *
 * A press of Recompute Sweep is two requests: the travel sweep and the motion-ratio field
 * drawn from it. Comparison mode is two as well: the A/B comparison and the Setup B sweep
 * behind the overlay. The first call opens the run and the server names it in the
 * X-Run-Id response header; the second must carry that id back or the server opens a run
 * of its own and the trial pays twice for one press.
 */
describe("one action, one run", () => {
  it("a new run has no id until the first call answers", () => {
    expect(newKinematicsRun().id).toBeNull();
  });

  it("the id the first call came back with is adopted once and then kept", () => {
    const run = newKinematicsRun();
    adoptRunId(run, "run-first");
    expect(run.id).toBe("run-first");
    adoptRunId(run, "run-second");
    expect(run.id).toBe("run-first");
  });

  it("an action with no run yet sends no run header", () => {
    expect(runHeaders(newKinematicsRun())).toEqual({});
    expect(runHeaders(undefined)).toEqual({});
    expect(runHeaders({ id: "run-abc" })).toEqual({ "X-Run-Id": "run-abc" });
  });
});

describe("the page wires the run id through every call of one action", () => {
  const page = readFileSync(new URL("../app/kinematics/page.tsx", import.meta.url), "utf8");

  it("the sweep opens the run and the motion-ratio field joins it", () => {
    expect(page).toMatch(/const solve = useCallback\(async \(run\?: KinematicsRun\)/);
    expect(page).toMatch(/const computeMrField = useCallback\(async \(run\?: KinematicsRun\)/);
    expect(page).toMatch(/computeMrField\(run\)/);
    // Both requests carry the header, and both adopt the id the server names.
    expect((page.match(/runHeaders\(run\)/g) ?? []).length).toBeGreaterThanOrEqual(3);
    expect((page.match(/adoptRunId\(run,/g) ?? []).length).toBeGreaterThanOrEqual(3);
  });

  it("comparison mode and the Setup B sweep share the run the comparison opened", () => {
    expect(page).toMatch(/const runComparison = useCallback\(async \(run\?: KinematicsRun\)/);
    expect(page).toMatch(/run\?\.id \?\? null/);
    expect(page).toMatch(/await solveSetupB\(run\)/);
    expect(page).toMatch(/const solveSetupB = useCallback\(async \(run\?: KinematicsRun\)/);
  });

  it("every entry point of an action starts a fresh run", () => {
    // The cockpit button, the preset change, the comparison toggle, the panel's own
    // Compare button and the optimizer's "set as Setup B" are five separate presses.
    expect((page.match(/newKinematicsRun\(\)/g) ?? []).length).toBeGreaterThanOrEqual(5);
  });
});

describe("an edit does not spend a run", () => {
  const page = readFileSync(new URL("../app/kinematics/page.tsx", import.meta.url), "utf8");

  it("the kinematics page does not schedule a solve on an input change", () => {
    expect(page).not.toContain("solveDebounceMs");
    expect(page).not.toContain("setTimeout(() => {\n      solve(");
  });

  it("the page does not solve on mount", () => {
    expect(solveOnMount("kinematics")).toBe(false);
    expect(page).toContain('solveOnMount("kinematics")');
  });

  it("an edit and an empty page say so instead of solving", () => {
    expect(page).toContain('data-testid="kinematics-stale-note"');
    expect(page).toContain('data-testid="kinematics-unsolved-note"');
  });
});
