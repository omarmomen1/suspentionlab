import { describe, expect, it } from "vitest";
import { handlingReport, type HandlingReportInput } from "../lib/report/handling";

/**
 * handling_model.py adds F_aero_l = 0.5 rho C_l A v^2 to the axle loads, so a
 * positive C_l is downforce. The page and its export used to call it "Lift
 * coefficient". An engineer who read that and typed a negative number for a
 * wing car got the opposite car. The value is unchanged; the words now say
 * what the solver does.
 */
function diagram(n = 6) {
  const points = Array.from({ length: n }, (_, i) => {
    const ay = (i / (n - 1)) * 1.2;
    return {
      ay_g: ay, delta_steer_deg: 0.4 + ay * 1.1, delta_ack_deg: ay * 0.9, kus_deg_per_g: 0.3,
      sideslip_deg: -ay * 4, mu_util_f: ay / 1.25, mu_util_r: ay / 1.4,
      Fz_fl: 3000 - ay * 800, Fz_fr: 3000 + ay * 800, Fz_rl: 2500 - ay * 700, Fz_rr: 2500 + ay * 700,
    };
  });
  return {
    kus_linear_deg_per_g: 0.288, ay_peak_g: 1.167, limiting_axle: "FRONT", neutral_steer_ay_g: 0.0,
    critical_speed_kph: null, stability_warning: null, points,
    load_transfer_summary: { front_roll_stiffness_pct: 54.7, front_weight_pct: 53.2 },
    model_assumptions: { tire_model: "PACEJKA_MF52" },
  };
}

function input(cl: number): HandlingReportInput {
  return {
    params: {
      m: 1320, h_cg: 0.42, tw_f: 1.6, tw_r: 1.6,
      K_spring_f: 30000, K_spring_r: 30000, K_arb_f: 20000, K_arb_r: 10000,
      C_l: cl, C_d: 0.3, frontal_area: 2.2, tire_coeffs: null,
    },
    rollDist: 0.55,
    request: { maneuver: "step_steer", speedKph: 100, maxAyG: 1.3, steerAmplitudeDeg: 2, durationS: 5, setupId: "t" },
    diagram: diagram(), scenario: null, provenance: null, validity: null, warnings: [],
  };
}

function allFields(doc: ReturnType<typeof handlingReport>) {
  const rows = doc.sections.flatMap((s) => s.table?.rows ?? []);
  return rows.map((r: any) => (Array.isArray(r) ? { label: String(r[0]), value: String(r[1]) } : { label: String(r.label ?? r.cells?.[0]), value: String(r.value ?? r.cells?.[1]) }));
}

describe("/handling aero coefficient wording", () => {
  it("the export row carrying C_l says downforce and keeps the stored number", () => {
    const rows = allFields(handlingReport(input(1.65))).filter((f) => f.value === "1.65");
    expect(rows).toHaveLength(1);
    expect(rows[0].label.toLowerCase()).toContain("downforce");
    expect(rows[0].label.toLowerCase()).toContain("positive");
    expect(rows[0].label.toLowerCase()).not.toContain("lift");
  });

  it("a negative stored value is not rewritten", () => {
    const rows = allFields(handlingReport(input(-0.4))).filter((f) => f.value === "-0.40");
    expect(rows).toHaveLength(1);
  });
});
