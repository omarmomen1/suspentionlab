import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { stateSpaceRows } from "../lib/v2/stateSpaceRows";

/**
 * The payloads are the fields the solver returned for a quarter car, recorded in
 * tests/fixtures/quarterCarSolverRuns.json and re-checked on every CI run by
 * tests/test_quarter_car_solver_runs_fixture.py, which re-runs the model with the params
 * recorded beside each case and fails if any field moves. At 8 818 N s/m the sprung mode is
 * past zeta=1 and the solver reports both coupled damping ratios as null, which is the state
 * the card crashed on.
 */
const RUNS = JSON.parse(
  readFileSync(join(__dirname, "fixtures", "quarterCarSolverRuns.json"), "utf8"),
) as Record<string, Record<string, number | null>>;

const AT_5000_KS_25000 = RUNS.c5000_ks25000;
const AT_8818_KS_25000 = RUNS.overdamped_8818_ks25000;
const AT_8818_KS_35000 = RUNS.overdamped_8818_ks35000;

const row = (rows: ReturnType<typeof stateSpaceRows>, label: string) => {
  const found = rows.find((r) => r.label === label);
  if (!found) throw new Error(`no row labelled ${label}`);
  return found;
};

describe("stateSpaceRows", () => {
  it("renders the overdamped sprung ratio at 8 818 N s/m instead of throwing", () => {
    const rows = stateSpaceRows(AT_8818_KS_25000);
    expect(row(rows, "Sprung ζ (coupled)").val).toBe("Not available (overdamped)");
    expect(row(rows, "Sprung ωd (coupled)").val).toBe("Not available (overdamped)");
    // The frequencies are still real numbers at this damper and must still print.
    expect(row(rows, "Sprung ωₙ (coupled)").val).toBe("7.7594 rad/s");
    expect(row(rows, "Unsprung ωₙ (coupled)").val).toBe("78.9326 rad/s");
  });

  it("renders the overdamped unsprung ratio at 8 818 N s/m instead of throwing", () => {
    // This is the row that took the page down: it formatted zeta_u unconditionally.
    const rows = stateSpaceRows(AT_8818_KS_25000);
    expect(row(rows, "Unsprung ζ (coupled)").val).toBe("Not available (overdamped)");
  });

  it("renders both ratios at the second spring rate at 8 818 N s/m", () => {
    const rows = stateSpaceRows(AT_8818_KS_35000);
    expect(row(rows, "Sprung ζ (coupled)").val).toBe("Not available (overdamped)");
    expect(row(rows, "Unsprung ζ (coupled)").val).toBe("Not available (overdamped)");
    expect(row(rows, "Sprung ωₙ (coupled)").val).toBe("9.1810 rad/s");
  });

  it("still prints the ratios the solver returned at 5 000 N s/m", () => {
    const rows = stateSpaceRows(AT_5000_KS_25000);
    expect(row(rows, "Sprung ζ (coupled)").val).toBe("0.7479");
    expect(row(rows, "Unsprung ζ (coupled)").val).toBe("0.7313");
    // ωd = ωn * sqrt(1 - zeta^2) = 8.347247411526038 * sqrt(1 - 0.7478584692758141^2) = 5.5414
    expect(row(rows, "Sprung ωd (coupled)").val).toBe("5.5414 rad/s");
    expect(row(rows, "k_w").val).toBe("18062 N/m");
  });

  it("keeps the payload that broke the page shaped the way it broke it", () => {
    // If the solver ever stops reporting null here, the fixture no longer
    // reproduces the crash and this test has to be re-derived, not deleted.
    expect(() => (AT_8818_KS_25000.zeta_u as number).toFixed(4)).toThrow(TypeError);
    expect(() => (AT_8818_KS_35000.zeta_s as number).toFixed(4)).toThrow(TypeError);
  });
});
