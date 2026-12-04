import { describe, expect, it } from "vitest";
import { handlingReport } from "../lib/report/handling";
import { handlingArbNumberRows, HANDLING_ARB_ROLL_STIFFNESS_UNIT } from "../lib/report/handlingArbUnits";

const input = {
  params: {
    m: 1320, h_cg: 0.42, tw_f: 1.62, tw_r: 1.62,
    K_spring_f: 30000, K_spring_r: 30000, K_arb_f: 20000, K_arb_r: 10000,
    C_l: 1.65, C_d: 0.3, frontal_area: 2.2, tire_coeffs: null,
  },
  rollDist: 0.55,
  request: { maneuver: "step_steer" as const, speedKph: 100, maxAyG: 1.3, steerAmplitudeDeg: 3, durationS: 6, setupId: "TEST" },
  diagram: { kus_linear_deg_per_g: 0.288, ay_peak_g: 1.167, limiting_axle: "FRONT", points: [] },
  scenario: null,
  provenance: { handling_run_id: "TEST", solver_versions: {} },
  validity: { model_validation_status: "PROVISIONAL" as const, checks: [] },
  warnings: [],
  now: new Date("2026-12-03T04:10:00Z"),
};

describe("handling ARB roll-stiffness units", () => {
  it("renders the cockpit ARB number rows as Nm/rad without changing values", () => {
    expect(handlingArbNumberRows(20000, 10000)).toEqual([
      { label: "ARB F", value: "20000", unit: HANDLING_ARB_ROLL_STIFFNESS_UNIT },
      { label: "ARB R", value: "10000", unit: HANDLING_ARB_ROLL_STIFFNESS_UNIT },
    ]);
  });

  it("renders the handling PDF ARB unit and preserves the input values", () => {
    const doc = handlingReport(input);
    const tables = doc.sections.flatMap((section) => section.table ? [section.table] : []);
    const rows = tables.flatMap((table) => table.rows);
    expect(rows).toContainEqual(["ARB rate, front", "20000", "Nm/rad"]);
    expect(rows).toContainEqual(["ARB rate, rear", "10000", "Nm/rad"]);
  });
});
