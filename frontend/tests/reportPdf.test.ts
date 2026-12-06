import { describe, expect, it } from "vitest";
import fs from "fs";
import { handlingReport, type HandlingReportInput } from "../lib/report/handling";
import { lap14Report } from "../lib/report/lap14";
import { legacyReport } from "../lib/report/legacy";
import { REPORT_PALETTE, niceRange, ticks } from "../lib/report/render";
import type { ReportDocument } from "../lib/report/model";

/** A small but complete handling payload, shaped like /api/v1/handling/diagram. */
function diagram(n = 6) {
  const points = Array.from({ length: n }, (_, i) => {
    const ay = (i / (n - 1)) * 1.2;
    return {
      ay_g: ay,
      delta_steer_deg: 0.4 + ay * 1.1,
      delta_ack_deg: ay * 0.9,
      kus_deg_per_g: 0.3,
      sideslip_deg: -ay * 4,
      mu_util_f: ay / 1.25,
      mu_util_r: ay / 1.4,
      Fz_fl: 3000 - ay * 800,
      Fz_fr: 3000 + ay * 800,
      Fz_rl: 2500 - ay * 700,
      Fz_rr: 2500 + ay * 700,
    };
  });
  return {
    kus_linear_deg_per_g: 0.288,
    ay_peak_g: 1.167,
    limiting_axle: "FRONT",
    neutral_steer_ay_g: 0.0,
    critical_speed_kph: null,
    stability_warning: null,
    points,
    load_transfer_summary: { front_roll_stiffness_pct: 54.7, front_weight_pct: 53.2 },
    model_assumptions: { tire_model: "PACEJKA_MF52" },
  };
}

const input = (over: Partial<HandlingReportInput> = {}): HandlingReportInput => ({
  params: {
    m: 1320,
    h_cg: 0.4,
    tw_f: 1.6,
    tw_r: 1.6,
    K_spring_f: 30000,
    K_spring_r: 30000,
    K_arb_f: 20000,
    K_arb_r: 10000,
    C_l: 1.65,
    C_d: 0.3,
    frontal_area: 2.2,
    tire_coeffs: null,
  },
  rollDist: 0.55,
  request: { maneuver: "step_steer", speedKph: 100, maxAyG: 1.3, steerAmplitudeDeg: 3, durationS: 6, setupId: "SETUP-ACTIVE-01" },
  diagram: diagram(),
  scenario: null,
  provenance: { handling_run_id: "HRUN-ABC12345", solver_versions: { handling_dynamics: "2.4.0-BDF", tire_model: "Pacejka-MF5.2-Canonical" } },
  validity: { model_validation_status: "PROVISIONAL", checks: [] },
  warnings: [],
  now: new Date("2026-12-03T04:10:00Z"),
  ...over,
});

function allText(doc: ReportDocument): string {
  return JSON.stringify(doc);
}

describe("an assumed motion ratio reaches the PDF", () => {
  it("prints the assumption as a notice in the assumptions section", () => {
    const notice =
      "motion ratio assumed class-typical (front 0.700, rear 0.700): this workspace carries no spring or damper geometry";
    const doc = handlingReport(input({ warnings: [notice] }));
    const text = allText(doc);
    expect(text).toContain("Assumption notice:");
    expect(text).toContain("no spring or damper geometry");
  });
});

describe("the handling export is the run", () => {
  it("prints the car and setup the run used, not a quarter-car template", () => {
    const doc = handlingReport(input());
    const table = doc.sections.find((s) => s.table?.columns[0] === "Parameter")?.table;
    expect(table).toBeDefined();
    const rows = Object.fromEntries((table?.rows ?? []).map((r) => [r[0], r[1]]));
    expect(rows["Vehicle mass"]).toBe("1320");
    expect(rows["Spring rate, front"]).toBe("30000");
    expect(rows["ARB rate, front"]).toBe("20000");
    // The old template's quarter-car numbers must not survive anywhere.
    const cells = (table?.rows ?? []).flat().join(" ");
    for (const templateValue of ["33250", "200000", "35000", "2200", "294.0", "300.0"]) {
      expect(cells, `template value ${templateValue} leaked into the setup table`).not.toContain(templateValue);
    }
    expect(cells).not.toContain("Motion Ratio");
  });

  it("carries the run's own four charts and no chart it did not produce", () => {
    const doc = handlingReport(input());
    const charts = doc.sections.flatMap((s) => s.charts ?? []);
    expect(charts.map((c) => c.title)).toEqual([
      "Steering angle vs lateral acceleration",
      "Understeer gradient vs lateral acceleration",
      "Axle friction utilisation",
      "Body sideslip vs lateral acceleration",
    ]);
    const titles = charts.map((c) => c.title).join(" ");
    expect(titles).not.toContain("ISO 2631");
    expect(titles).not.toContain("Aerodynamic Force");
    expect(titles).not.toContain("G-G");
    expect(titles).not.toContain("Camber");
  });

  it("drops a chart the payload has no series for", () => {
    const d = diagram();
    const noSideslip = { ...d, points: d.points.map(({ sideslip_deg, ...rest }) => rest) };
    const doc = handlingReport(input({ diagram: noSideslip }));
    const charts = doc.sections.flatMap((s) => s.charts ?? []);
    expect(charts.map((c) => c.title)).not.toContain("Body sideslip vs lateral acceleration");
    expect(charts).toHaveLength(3);
  });

  it("says what is missing and why, and never prints NOT SET or undefined", () => {
    const doc = handlingReport(input());
    const text = allText(doc);
    expect(text).not.toContain("NOT SET");
    expect(text).not.toContain("undefined");
    const track = doc.provenance.find((f) => f.label === "Track / event");
    expect(track?.missing).toBe(true);
    expect(track?.value).toMatch(/not an input to this run/i);
    const telemetry = doc.provenance.find((f) => f.label === "Telemetry reference");
    expect(telemetry?.missing).toBe(true);
    expect(telemetry?.value).toMatch(/no telemetry/i);
  });

  it("carries no sections at all when the page has not run", () => {
    const doc = handlingReport(input({ diagram: null, scenario: null, provenance: null, validity: null }));
    expect(doc.hasRun).toBe(false);
    expect(doc.sections).toHaveLength(0);
    expect(doc.emptyReason).toMatch(/has not solved/i);
    expect(doc.docId).toMatch(/^SL-EXP-\d{8}-\d{6}$/);
  });

  it("prints the dynamic scenario only when the scenario payload exists", () => {
    const withScenario = handlingReport(
      input({
        scenario: {
          scenario_type: "step_steer",
          v_kph: 100,
          steer_amplitude_deg: 3,
          metrics: { yaw_rate_gain: 7.105, yaw_time_constant_ms: 120.4 },
          time_series: { time: [0, 1, 2], yaw_rate: [0, 0.2, 0.3], a_y: [0, 5, 6] },
        },
      })
    );
    expect(withScenario.sections.some((s) => s.title === "Dynamic scenario")).toBe(true);
    expect(withScenario.sections.some((s) => s.title === "Dynamic scenario charts")).toBe(true);
    const without = handlingReport(input());
    expect(without.sections.some((s) => s.title === "Dynamic scenario")).toBe(false);
  });
});

describe("the 14-DOF export is the lap", () => {
  const payload = {
    total_time_s: 9.628,
    max_speed_kmh: 141.65,
    min_speed_kmh: 99.65,
    avg_speed_kmh: 112.17,
    lap_completed: true,
    model_version: "dynamic-transient-14dof-v3.2",
    telemetry: {
      channel_times_s: [0, 1, 2, 3],
      distances: [0, 100, 220, 300],
      curvatures: [0, 0.0125, 0.0125, 0],
      channels_thinning: { source_hz: 100, kept_hz: 20, factor: 5, alignment: "", peaks: "" },
      unsprung_travel_fl_mm: [-1, -2, -3],
      unsprung_travel_fl_mm_min: [-1, -4, -3],
      unsprung_travel_fl_mm_max: [0.5, 0.6, 0.7],
      wheel_load_fl_n: [3000, 3200, 3100],
      wheel_load_fl_n_max: [3000, 3400, 3100],
    },
  };

  it("prints the lap numbers the payload returned", () => {
    const doc = lap14Report({ result: payload as never, knownLimits: ["A limit."] });
    const run = doc.sections.find((s) => s.title === "Run definition");
    const lap = run?.fields?.find((f) => f.label === "Lap time");
    expect(lap?.value).toBe("9.63");
    expect(doc.caveats).toContain("A limit.");
    // The track comes from the run's own channels, not from the page's form.
    expect(doc.subject).toContain("300 m test track");
    expect(doc.subject).toContain("80 m corner");
    expect(run?.fields?.find((f) => f.label === "Track length")?.value).toBe("300");
    expect(run?.fields?.find((f) => f.label === "Corner radius")?.value).toBe("80");
  });

  it("takes corner extremes from the exact buckets, not the thinned line", () => {
    const doc = lap14Report({ result: payload as never, knownLimits: [] });
    const table = doc.sections.find((s) => s.table?.columns[0] === "Corner")?.table;
    expect(table?.rows[0]).toEqual(["FL", "-4.00", "0.70", "3400"]);
  });
});

describe("the legacy export names what it was not given", () => {
  it("replaces a NOT SET document id and explains every empty field", () => {
    const doc = legacyReport({ title: "Report", docId: "NOT SET", now: new Date("2026-12-03T04:10:00Z") });
    expect(doc.docId).toMatch(/^SL-EXP-\d{8}-\d{6}$/);
    expect(allText(doc)).not.toContain("NOT SET");
    for (const f of doc.provenance) expect(f.missing ? f.value.length > 10 : true).toBe(true);
  });

  it("never prints an approval that is not on record", () => {
    const doc = legacyReport({ title: "Report", approval: { status: "PROPOSED" } });
    expect(allText(doc)).not.toContain("APPROVED");
    expect(doc.badge).toBe("SIMULATION PROVENANCE (UNVALIDATED)");
  });

  it("marks a signed run as signed", () => {
    const doc = legacyReport({ title: "Report", approval: { status: "APPROVED", signature: "abc123", name: "A", role: "R" } });
    expect(doc.badge).toBe("SIGNED PROVENANCE");
  });
});

describe("the page follows the product's visual rules", () => {
  it("has a single lime accent and no orange anywhere", () => {
    const values = Object.values(REPORT_PALETTE).map((v) => v.toUpperCase());
    expect(values).toContain("#C8F04B");
    for (const v of values) {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(v.slice(i, i + 2), 16));
      const orange = r > 180 && g > 60 && g < 180 && b < 90;
      expect(orange, `${v} is an orange`).toBe(false);
    }
    expect(values).toContain("#0C0F12");
  });
});

describe("axis ranges come from the data", () => {
  it("covers the series and lands on round steps", () => {
    const r = niceRange(0, 1.167);
    expect(r.min).toBe(0);
    expect(r.max).toBeGreaterThanOrEqual(1.167);
    expect(ticks(r)[0]).toBe(0);
  });
});

describe("setup units", () => {
  const table = () => handlingReport(input()).sections.find((s) => s.table?.columns[0] === "Parameter")?.table;

  it("quotes the ARB rate in the unit the solver takes it in", () => {
    const units = Object.fromEntries((table()?.rows ?? []).map((r) => [r[0], r[2]]));
    // K_arb is added to 0.5 * K_spring * track^2 to form roll stiffness, so it is
    // a roll stiffness term in N*m/rad. N/m would be a wheel rate, a different bar.
    expect(units["ARB rate, front"]).toBe("Nm/rad");
    expect(units["ARB rate, rear"]).toBe("Nm/rad");
    expect(units["Spring rate, front"]).toBe("N/m");
    expect(units["Spring rate, rear"]).toBe("N/m");
  });

  it("prints the values unchanged", () => {
    const values = Object.fromEntries((table()?.rows ?? []).map((r) => [r[0], r[1]]));
    expect(values["ARB rate, front"]).toBe("20000");
    expect(values["ARB rate, rear"]).toBe("10000");
    expect(values["Requested roll stiffness split, front"]).toBe("55.0");
  });

  it("takes the label from one place, not a copy in each file", () => {
    const page = fs.readFileSync(new URL("../app/handling/page.tsx", import.meta.url), "utf8");
    const report = fs.readFileSync(new URL("../lib/report/handling.ts", import.meta.url), "utf8");
    for (const source of [page, report]) expect(source).toContain("ARB_RATE_UNIT");
    // No ARB row may carry a unit string of its own.
    expect(page).not.toMatch(/ARB [FR]".*unit: "/);
    expect(report).not.toMatch(/row\("ARB rate[^)]*"(N\/m|Nm\/rad)"/);
  });
});

describe("the two roll stiffness numbers say which is which", () => {
  const doc = () => handlingReport(input());

  it("names the split the request carried, and keeps its value", () => {
    const table = doc().sections.find((s) => s.table?.columns[0] === "Parameter")?.table;
    const rows = Object.fromEntries((table?.rows ?? []).map((r) => [r[0], r[1]]));
    expect(rows["Requested roll stiffness split, front"]).toBe("55.0");
    expect(rows["Roll stiffness split, front"]).toBeUndefined();
  });

  it("names the share the solver computed, and keeps its value", () => {
    const fields = doc().sections.flatMap((s) => s.fields ?? []);
    const solved = fields.find((f) => f.label === "Solved front roll stiffness share");
    expect(solved?.value).toBe("54.7");
    expect(fields.find((f) => f.label === "Front roll stiffness share")).toBeUndefined();
  });
});
