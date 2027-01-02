import { describe, expect, it } from "vitest";
import { quarterCarLedgerRows } from "../lib/v2/ledgers";

// A quarter-car run that succeeded, with the numbers the page renders.
const RESULT = {
  f_n_s: 1.21,
  f_n_u: 11.4,
  zeta_s: 0.32,
  peak_transmissibility: 2.4,
  rms_body_accel: 1.12,
  rms_susp_travel: 0.012,
  peak_susp_travel: 0.024,
  rms_tire_load: 180,
  k_w: 41000,
};
const PARAMS = { k_s: 35000, c: 2500, MR: 0.85 };
const SOLVER_RUN = "solver run 78262cb7";

describe("ledger row status", () => {
  it("does not paint a clean run's rows with the page's model-validity tier", () => {
    // The page verdict is WARNING on every quarter-car solve because the model is unvalidated.
    // That is a statement about the model, not about each number, and copying it onto the rows
    // made a run that worked look like nine warnings.
    const rows = quarterCarLedgerRows(RESULT, PARAMS, "WARNING", SOLVER_RUN);
    const solverRows = rows.filter((r) => r.source === SOLVER_RUN);

    expect(solverRows.length).toBeGreaterThan(0);
    for (const row of solverRows) {
      expect(row.status).toBe("NOT_RUN");
      expect(row.statusLabel).toBe("No baseline");
    }
  });

  it("still carries a failed run down to the rows", () => {
    const rows = quarterCarLedgerRows(RESULT, PARAMS, "FAILED", SOLVER_RUN);
    const solverRows = rows.filter((r) => r.source === SOLVER_RUN);

    expect(solverRows.length).toBeGreaterThan(0);
    for (const row of solverRows) {
      expect(row.status).toBe("FAILED");
    }
  });

  it("keeps input rows marked as user input", () => {
    const rows = quarterCarLedgerRows(RESULT, PARAMS, "WARNING", SOLVER_RUN);
    const inputs = rows.filter((r) => r.source === "user input");

    expect(inputs.length).toBeGreaterThan(0);
    for (const row of inputs) {
      expect(row.status).toBe("NOT_RUN");
    }
  });
});
