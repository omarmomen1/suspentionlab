/**
 * The MATLAB exports must carry the run the page is showing.
 *
 * /handling used to export 366 bytes: a timestamp, three scalars, and a
 * "Time Series & Arrays" header with nothing under it, because the payload is a
 * list of point objects and the flat writer only knows how to flatten channels.
 * These tests hold the two things that were wrong: a section header with no
 * data, and a model note that described a different car.
 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import { emptySections, genericMatlabScript, QUARTER_CAR_EIGEN_NOTE } from "../lib/export/matlab";
import { handlingMatlabScript, type HandlingMatlabInput } from "../lib/export/handlingMatlab";

const NOW = new Date("2026-12-04T00:00:00Z");

/** A payload shaped like the real /handling response: points, not channels. */
const DIAGRAM = {
  kus_linear_deg_per_g: 2.41,
  ay_peak_g: 0.92,
  limiting_axle: "FRONT",
  neutral_steer_ay_g: 0.41,
  critical_speed_kph: null,
  speed_kph: 120,
  load_transfer_summary: { front_roll_stiffness_pct: 61.2, front_weight_pct: 54.0 },
  model_assumptions: { tire_model: "Pacejka MF 5.2", load_transfer: "steady-state, no lateral load transfer distribution lag" },
  points: [
    { ay_g: 0.1, delta_steer_deg: 0.9, delta_ack_deg: 0.7, kus_deg_per_g: 2.1, mu_util_f: 0.11, mu_util_r: 0.09 },
    { ay_g: 0.5, delta_steer_deg: 4.1, delta_ack_deg: 3.4, kus_deg_per_g: 2.4, mu_util_f: 0.52, mu_util_r: 0.44 },
    { ay_g: 0.9, delta_steer_deg: 7.6, delta_ack_deg: 6.2, kus_deg_per_g: 2.6, mu_util_f: 0.93, mu_util_r: 0.81 },
  ],
};

const SCENARIO = {
  scenario_type: "step_steer",
  v_kph: 120,
  steer_amplitude_deg: 4,
  metrics: { yaw_rate_gain: 1.83, yaw_time_constant_ms: 142.0, overshoot_pct: 4.2 },
  time_series: {
    time: [0, 0.05, 0.1],
    yaw_rate: [0, 4.1, 7.9],
    a_y: [0, 0.21, 0.44],
    v_x: [33.3, 33.3, 33.2],
  },
};

const INPUT: HandlingMatlabInput = {
  diagram: DIAGRAM,
  scenario: SCENARIO,
  provenance: {
    handling_run_id: "hlr-9f2c41",
    solver_versions: { handling_dynamics: "handling-2.4.1", tire_model: "Pacejka MF 5.2" },
  },
  validity: { model_validation_status: "PROVISIONAL" },
  params: {
    m: 1480,
    h_cg: 0.52,
    tw_f: 1.56,
    tw_r: 1.57,
    K_spring_f: 32000,
    K_spring_r: 41000,
    K_arb_f: 900,
    K_arb_r: 350,
    C_l: 0.31,
    C_d: 0.29,
    frontal_area: 2.18,
  },
  rollDist: 0.62,
  request: {
    maneuver: "step_steer",
    speedKph: 120,
    maxAyG: 1.0,
    steerAmplitudeDeg: 4,
    durationS: 6,
    setupId: "HL-SETUP-A",
  },
  vehicleLabel: "Demo GT",
  now: NOW,
};

describe("handling MATLAB export", () => {
  const script = handlingMatlabScript(INPUT);

  it("carries the run: ids, request, diagram vectors and scenario channels", () => {
    expect(script).toContain("% Run id: hlr-9f2c41");
    expect(script).toContain("Document:");
    expect(script).toContain("setup_id = 'HL-SETUP-A';");
    expect(script).toContain("diagram_point_count = 3;");
    expect(script).toContain("ay_g = [0.1, 0.5, 0.9];");
    expect(script).toContain("delta_steer_deg = [0.9, 4.1, 7.6];");
    expect(script).toContain("scenario_sample_count = 3;");
    expect(script).toContain("scenario_yaw_rate = [0, 4.1, 7.9];");
    expect(script).toContain("scenario_yaw_time_constant_ms = 142;");
    expect(script).toContain("tire_model = 'Pacejka MF 5.2';");
    expect(script).toContain("model_assumptions = {");
  });

  it("carries the motion-ratio assumption in the file header when the run assumed one", () => {
    const notice = "motion ratio assumed class-typical (front 0.700, rear 0.700): no spring or damper geometry in this workspace";
    const withNote = handlingMatlabScript({ ...INPUT, assumptionNotes: [notice] });
    expect(withNote).toContain("% Assumption: motion ratio assumed class-typical");
    expect(withNote).toContain("no spring or damper geometry in this workspace");
    expect(handlingMatlabScript(INPUT)).not.toContain("% Assumption:");
  });

  it("is not the 366-byte stub", () => {
    expect(script.length).toBeGreaterThan(2000);
  });

  it("writes a value the run did not return as NaN, never as a number", () => {
    expect(script).toContain("critical_speed_kph = NaN;");
  });

  it("has no section header with nothing under it", () => {
    expect(emptySections(script)).toEqual([]);
  });

  it("survives a diagram with no scenario: still no empty header", () => {
    const diagramOnly = handlingMatlabScript({ ...INPUT, scenario: null, provenance: null });
    expect(emptySections(diagramOnly)).toEqual([]);
    expect(diagramOnly).toContain("% Run id: not returned by the backend for this run");
  });
});

/** The file /handling actually shipped: 366 bytes, three scalars, an empty header. */
const OLD_HANDLING_STUB = [
  "% SuspensionLab Simulation Export",
  "% Generated on: 2026-11-28T09:14:02.113Z",
  "%",
  "% --- Parameters & KPIs ---",
  "kus_linear_deg_per_g = 2.41;",
  "ay_peak_g = 0.92;",
  "speed_kph = 120;",
  "%",
  "% --- Time Series & Arrays ---",
  "",
].join("\n");

describe("emptySections", () => {
  it("catches the header the old /handling export left over nothing", () => {
    expect(emptySections(OLD_HANDLING_STUB)).toEqual(["Time Series & Arrays"]);
  });

  it("catches a header followed by another header", () => {
    const script = "% --- A ---\n% --- B ---\nx = 1;\n";
    expect(emptySections(script)).toEqual(["A"]);
  });

  it("is quiet on every script this repo builds", () => {
    const flat = genericMatlabScript({ time: [0, 1], z_s: [0, 0.1] }, { now: NOW });
    const flatPointBag = genericMatlabScript({ kus_linear_deg_per_g: 2.41, points: DIAGRAM.points }, { now: NOW });
    expect(emptySections(flat)).toEqual([]);
    expect(emptySections(flatPointBag)).toEqual([]);
    expect(emptySections(handlingMatlabScript(INPUT))).toEqual([]);
  });
});

describe("model note", () => {
  const QUARTER_CAR_NOTE = "coupled 4-state ODE eigenvalues";

  it("a quarter-car bag still gets its quarter-car note", () => {
    const script = genericMatlabScript({ f_n_s: 1.4, zeta_s: 0.3, omega_n_s: 8.8 }, { now: NOW });
    expect(script).toContain(QUARTER_CAR_EIGEN_NOTE);
  });

  it("the shipped /handling file is not the old stub shape", () => {
    const script = handlingMatlabScript(INPUT);
    expect(script.length).toBeGreaterThan(OLD_HANDLING_STUB.length * 5);
    expect(emptySections(script)).toEqual([]);
  });

  it("a 7-DOF full-car export carries the full-car note and never the quarter-car wording", () => {
    const script = genericMatlabScript(
      { m_s: 1480, time: [0, 1], z_s: [0, 0.01] },
      {
        now: NOW,
        modelNote:
          "7-DOF full-car model: sprung-mass heave, roll and pitch plus four unsprung masses. Eigenvalues belong to the coupled 7-DOF system.",
      }
    );
    expect(script).toContain("7-DOF full-car model");
    expect(script).not.toContain(QUARTER_CAR_NOTE);
  });

  it("says nothing when the caller has nothing to say", () => {
    const script = genericMatlabScript({ m_s: 1480 }, { now: NOW });
    expect(script).not.toContain("% Model:");
    expect(script).not.toContain(QUARTER_CAR_NOTE);
  });
});

describe("page wiring", () => {
  it("/handling does not hand the flat writer a payload of point objects", () => {
    // The flat writer cannot flatten a list of point objects, so this page must
    // build its own script. If the wiring is lost, the 366-byte stub comes back.
    const page = fs.readFileSync(new URL("../app/handling/page.tsx", import.meta.url), "utf8");
    expect(page).toContain("handlingMatlabScript");
    expect(page).toMatch(/<DataExport[\s\S]*?buildScript=/);
  });

  it("/full-car names its own model", () => {
    const page = fs.readFileSync(new URL("../app/full-car/page.tsx", import.meta.url), "utf8");
    expect(page).toContain("7-DOF full-car model");
  });
});
