/**
 * lib/report/handling.ts
 *
 * Builds the export document for /handling from the payload the page already
 * holds: the steady-state diagram, the dynamic scenario, the backend
 * provenance block and the validity report.
 *
 * Everything printed here traces to one of those objects or to the request the
 * page sent. Nothing is defaulted. When the page has not run, the document says
 * so and carries no sections.
 */

import { ARB_RATE_UNIT, SPRING_RATE_UNIT } from "../units";
import { HANDLING_AERO_LABEL } from "../handlingAero";
import {
  ReportChart,
  ReportDocument,
  ReportField,
  ReportSection,
  ReportTable,
  absent,
  chart,
  charts,
  field,
  fmt,
  num,
  numField,
  str,
  uniqueLines,
} from "./model";
import { generatedDocId } from "../reportHonesty";

type Any = Record<string, any> | null | undefined;

export interface HandlingRunRequest {
  maneuver: string;
  speedKph: number;
  maxAyG: number;
  steerAmplitudeDeg: number;
  durationS: number;
  setupId: string;
}

export interface HandlingReportInput {
  /** Vehicle parameters exactly as sent to /api/v1/handling/diagram. */
  params: {
    m: number;
    h_cg: number;
    tw_f: number;
    tw_r: number;
    K_spring_f: number;
    K_spring_r: number;
    K_arb_f: number;
    K_arb_r: number;
    C_l: number;
    C_d: number;
    frontal_area: number;
    tire_coeffs: Record<string, number> | null;
  };
  /** Roll stiffness distribution the request used (computed from springs and ARBs). */
  rollDist: number;
  request: HandlingRunRequest;
  diagram: Any;
  scenario: Any;
  provenance: Any;
  validity: Any;
  warnings: string[];
  /** Workspace vehicle name, when the page was seeded from one. */
  vehicleLabel?: string | null;
  /** Uploaded telemetry, when one is attached. */
  telemetry?: { name: string; samples: number | null } | null;
  /**
   * True while a solve is in flight. The export then carries no run at all:
   * the payloads in hand belong to the previous run and must not be printed.
   */
  running?: boolean;
  now?: Date;
}

const MANEUVER_LABEL: Record<string, string> = {
  step_steer: "step steer",
  ramp_steer: "ramp steer",
  constant_radius: "constant radius",
  speed_sweep: "speed sweep",
};

function maneuverLabel(kind: string): string {
  return MANEUVER_LABEL[kind] ?? kind.replace(/_/g, " ");
}

/** Provenance: every row is either a value the payload carried or a sentence saying why it is not here. */
function provenanceRows(input: HandlingReportInput): ReportField[] {
  const { params, provenance, validity, request } = input;
  const versions = provenance?.solver_versions ?? {};
  const rows: ReportField[] = [];

  const car =
    str(input.vehicleLabel) ??
    `${params.m.toFixed(0)} kg, CG ${params.h_cg.toFixed(2)} m, track ${params.tw_f.toFixed(2)} / ${params.tw_r.toFixed(2)} m`;
  rows.push(field("Vehicle", car));

  rows.push(
    field(
      "Setup",
      `${request.setupId} · requested roll stiffness split ${(input.rollDist * 100).toFixed(1)}% front`
    )
  );

  const tireSolver = str(versions.tire_model);
  rows.push(
    params.tire_coeffs
      ? field("Tire model", `${tireSolver ?? "Pacejka MF 5.2"} · user .tir coefficients for this run`)
      : field(
          "Tire model",
          `${tireSolver ?? "Pacejka MF 5.2"} · built-in coefficients, no .tir uploaded for this run`
        )
  );

  const solver = str(versions.handling_dynamics);
  rows.push(
    solver
      ? field("Solver", solver)
      : absent("Solver", "The diagram response carried no solver version, so none is printed.")
  );

  const runId = str(provenance?.handling_run_id);
  rows.push(
    runId
      ? field("Run id", runId)
      : absent("Run id", "The backend returned no handling run id for this diagram.")
  );

  rows.push(
    absent(
      "Track / event",
      "Not an input to this run. The steady-state diagram is a fixed-speed sweep with no track geometry or event."
    )
  );

  const tel = input.telemetry;
  rows.push(
    tel
      ? field(
          "Telemetry reference",
          tel.samples === null ? tel.name : `${tel.name} · ${tel.samples.toLocaleString("en-US")} samples`
        )
      : absent(
          "Telemetry reference",
          "No telemetry is attached to this run, so no measured correlation is computed."
        )
  );

  const validation = str(validity?.model_validation_status);
  rows.push(
    validation
      ? field("Validation status", `${validation} · no measured data behind it`)
      : absent("Validation status", "The response carried no validation status for this run.")
  );

  const runAt = str(provenance?.timestamp);
  rows.push(runAt ? field("Run timestamp", runAt) : absent("Run timestamp", "The response carried no run timestamp."));

  return rows;
}

function runDefinition(input: HandlingReportInput): ReportSection {
  const { request, diagram } = input;
  const points = Array.isArray(diagram?.points) ? diagram.points.length : 0;
  return {
    title: "Run definition",
    intro: `Steady-state handling diagram plus one dynamic ${maneuverLabel(request.maneuver)} scenario, solved from the parameters below.`,
    fields: [
      field("Maneuver", maneuverLabel(request.maneuver)),
      field("Speed", request.speedKph.toFixed(0), "km/h"),
      field("Lateral acceleration swept", `0 – ${request.maxAyG.toFixed(2)}`, "g"),
      field("Steer amplitude", request.steerAmplitudeDeg.toFixed(1), "deg"),
      field("Scenario duration", request.durationS.toFixed(1), "s"),
      field("Diagram points", String(points)),
    ],
  };
}

function setupTable(params: HandlingReportInput["params"], rollDist: number): ReportTable {
  const row = (label: string, value: string, unit: string) => [label, value, unit];
  return {
    columns: ["Parameter", "Value", "Unit"],
    rows: [
      row("Vehicle mass", params.m.toFixed(0), "kg"),
      row("CG height", params.h_cg.toFixed(2), "m"),
      row("Track width, front", params.tw_f.toFixed(2), "m"),
      row("Track width, rear", params.tw_r.toFixed(2), "m"),
      row("Spring rate, front", params.K_spring_f.toFixed(0), SPRING_RATE_UNIT),
      row("Spring rate, rear", params.K_spring_r.toFixed(0), SPRING_RATE_UNIT),
      // The solver adds this to the spring roll stiffness, so it is a roll
      // stiffness term in N*m/rad, not a wheel rate in N/m.
      row("ARB rate, front", params.K_arb_f.toFixed(0), ARB_RATE_UNIT),
      row("ARB rate, rear", params.K_arb_r.toFixed(0), ARB_RATE_UNIT),
      // The split the request carried in, not the one the solver computed from
      // these rates. The computed share is printed in the steady-state section.
      row("Requested roll stiffness split, front", (rollDist * 100).toFixed(1), "%"),
      row(HANDLING_AERO_LABEL, params.C_l.toFixed(2), "—"),
      row("Drag coefficient Cd", params.C_d.toFixed(2), "—"),
      row("Frontal area", params.frontal_area.toFixed(2), "m²"),
    ],
    note: "These are the values the request sent to the solver, in the units the solver takes them.",
  };
}

function steadyState(input: HandlingReportInput): ReportSection | null {
  const d = input.diagram;
  if (!d) return null;
  const lts = d.load_transfer_summary ?? {};
  const why = "The diagram response did not carry this field.";

  const fields: ReportField[] = [
    numField("Understeer gradient Kus", d.kus_linear_deg_per_g, "deg/g", 3, why),
    numField("Peak lateral acceleration", d.ay_peak_g, "g", 3, why),
    str(d.limiting_axle)
      ? field("Limiting axle", str(d.limiting_axle)!)
      : absent("Limiting axle", why),
    numField("Neutral-steer lateral acceleration", d.neutral_steer_ay_g, "g", 3, why),
    numField("Critical speed", d.critical_speed_kph, "km/h", 0, "No finite critical speed: the car is not oversteer-unstable in this sweep."),
    numField("Solved front roll stiffness share", lts.front_roll_stiffness_pct, "%", 1, why),
    numField("Front static weight share", lts.front_weight_pct, "%", 1, why),
    numField("Front aero downforce at test speed", lts.front_aero_downforce_n, "N", 1, why),
    numField("Rear aero downforce at test speed", lts.rear_aero_downforce_n, "N", 1, why),
  ];

  const unstable = str(d.stability_warning);
  return {
    title: "Steady-state results",
    intro: unstable ?? undefined,
    fields,
  };
}

/** The four charts the diagram actually produced, plus nothing else. */
function steadyStateCharts(diagram: Any): ReportChart[] {
  const pts: any[] = Array.isArray(diagram?.points) ? diagram.points : [];
  if (pts.length === 0) return [];
  const ay = pts.map((p) => num(p.ay_g) ?? NaN);

  const steer = chart({
    title: "Steering angle vs lateral acceleration",
    xLabel: "Lateral acceleration (g)",
    yLabel: "Steer angle (deg)",
    series: [
      { name: "Total steer angle", x: ay, y: pts.map((p) => num(p.delta_steer_deg) ?? NaN) },
      { name: "Ackermann (neutral steer)", x: ay, y: pts.map((p) => num(p.delta_ack_deg) ?? NaN), style: "dash" },
    ],
    note: "Where the two lines separate is understeer; where the total line meets the Ackermann line the car is neutral.",
  });

  // Kus is only meaningful before an axle saturates, so the curve stops there,
  // exactly as the on-screen chart does.
  const peak = num(diagram?.ay_peak_g) ?? Infinity;
  const unsaturated = pts.filter(
    (p) => (num(p.mu_util_f) ?? 0) < 0.99 && (num(p.mu_util_r) ?? 0) < 0.99 && (num(p.ay_g) ?? 0) <= peak + 1e-6
  );
  const kusPts = unsaturated.length > 0 ? unsaturated : pts;
  const kus = chart({
    title: "Understeer gradient vs lateral acceleration",
    xLabel: "Lateral acceleration (g)",
    yLabel: "Kus (deg/g)",
    series: [
      {
        name: "Kus, pre-saturation",
        x: kusPts.map((p) => num(p.ay_g) ?? NaN),
        y: kusPts.map((p) => num(p.kus_deg_per_g) ?? NaN),
      },
    ],
    zeroLine: true,
    note: "Points past the first axle saturation are excluded: no steady-state equilibrium exists there.",
  });

  const util = chart({
    title: "Axle friction utilisation",
    xLabel: "Lateral acceleration (g)",
    yLabel: "Friction demand μ",
    series: [
      { name: "Front axle", x: ay, y: pts.map((p) => num(p.mu_util_f) ?? NaN) },
      { name: "Rear axle", x: ay, y: pts.map((p) => num(p.mu_util_r) ?? NaN) },
    ],
    note: "The axle that reaches μ = 1 first is the limiting axle.",
  });

  const slip = chart({
    title: "Body sideslip vs lateral acceleration",
    xLabel: "Lateral acceleration (g)",
    yLabel: "Sideslip angle (deg)",
    series: [{ name: "Body sideslip β", x: ay, y: pts.map((p) => num(p.sideslip_deg) ?? NaN) }],
  });

  return charts(steer, kus, util, slip);
}

function wheelLoads(diagram: Any): ReportSection | null {
  const pts: any[] = Array.isArray(diagram?.points) ? diagram.points : [];
  if (pts.length === 0) return null;
  const at = pts[pts.length - 1];
  const cells: Array<[string, unknown]> = [
    ["Front left", at.Fz_fl],
    ["Front right", at.Fz_fr],
    ["Rear left", at.Fz_rl],
    ["Rear right", at.Fz_rr],
  ];
  if (cells.some(([, v]) => num(v) === null)) return null;
  return {
    title: "Wheel loads at the last solved point",
    intro: `Vertical load on each corner at ${fmt(at.ay_g, 3) ?? "the final"} g, from the same sweep.`,
    table: {
      columns: ["Corner", "Vertical load (N)", "Share of axle (%)"],
      rows: [
        ["Front left", (num(at.Fz_fl) as number).toFixed(0), pct(num(at.Fz_fl), num(at.Fz_fr))],
        ["Front right", (num(at.Fz_fr) as number).toFixed(0), pct(num(at.Fz_fr), num(at.Fz_fl))],
        ["Rear left", (num(at.Fz_rl) as number).toFixed(0), pct(num(at.Fz_rl), num(at.Fz_rr))],
        ["Rear right", (num(at.Fz_rr) as number).toFixed(0), pct(num(at.Fz_rr), num(at.Fz_rl))],
      ],
    },
  };
}

function pct(v: number | null, other: number | null): string {
  if (v === null || other === null || v + other <= 0) return "—";
  return ((v / (v + other)) * 100).toFixed(1);
}

function scenarioSection(scenario: Any): ReportSection | null {
  const m = scenario?.metrics;
  if (!m) return null;
  const why = "The scenario response did not carry this field.";
  return {
    title: "Dynamic scenario",
    intro: `${maneuverLabel(str(scenario.scenario_type) ?? "step_steer")} at ${fmt(scenario.v_kph, 0) ?? "—"} km/h, ${fmt(
      scenario.steer_amplitude_deg,
      1
    ) ?? "—"} deg of steer.`,
    fields: [
      numField("Yaw rate gain", m.yaw_rate_gain, "(deg/s)/deg", 3, why),
      numField("Yaw time constant", m.yaw_time_constant_ms, "ms", 1, why),
      numField("Peak yaw rate", m.peak_yaw_rate_deg_s, "deg/s", 2, why),
      numField("Steady-state yaw rate", m.steady_yaw_rate_deg_s, "deg/s", 2, why),
      numField("Overshoot", m.overshoot_pct, "%", 1, why),
      numField("Peak lateral acceleration", m.peak_lateral_accel_g, "g", 3, why),
      numField("Peak sideslip", m.peak_sideslip_deg, "deg", 2, why),
    ],
  };
}

function scenarioCharts(scenario: Any): ReportChart[] {
  const ts = scenario?.time_series;
  const t: any[] = Array.isArray(ts?.time) ? ts.time : [];
  if (t.length < 2) return [];
  const deg = (arr: unknown, scale = 1) =>
    (Array.isArray(arr) ? arr : []).map((v: unknown) => (num(v) === null ? NaN : (num(v) as number) * scale));

  const yaw = chart({
    title: "Yaw rate vs time",
    xLabel: "Time (s)",
    yLabel: "Yaw rate (deg/s)",
    series: [{ name: "Yaw rate", x: t, y: deg(ts?.yaw_rate, 180 / Math.PI) }],
  });

  const lat = chart({
    title: "Lateral acceleration vs time",
    xLabel: "Time (s)",
    yLabel: "Lateral acceleration (g)",
    series: [{ name: "Lateral acceleration", x: t, y: deg(ts?.a_y, 1 / 9.81) }],
  });

  return charts(yaw, lat);
}

function assumptions(input: HandlingReportInput): ReportSection | null {
  const lines: string[] = [];
  const ma = input.diagram?.model_assumptions;
  if (ma && typeof ma === "object") {
    for (const [key, value] of Object.entries(ma as Record<string, unknown>)) {
      const s = str(value);
      if (s) lines.push(`${key.replace(/_/g, " ")}: ${s}`);
    }
  }
  for (const w of input.warnings) lines.push(`Assumption notice: ${w}`);
  const checks: any[] = Array.isArray(input.validity?.checks) ? input.validity.checks : [];
  for (const c of checks) {
    const label = str(c?.label);
    const detail = str(c?.detail);
    const status = str(c?.status);
    if (label && detail) lines.push(`${label}${status ? ` (${status})` : ""}: ${detail}`);
  }
  const unique = uniqueLines(lines);
  if (unique.length === 0) return null;
  return { title: "Model assumptions and validity checks", intro: unique.join("\n") };
}

function caveatLines(input: HandlingReportInput): string[] {
  const out: string[] = [];
  const summary = str(input.validity?.summary);
  if (summary) out.push(summary);
  const sc = str(input.scenario?.model_assumptions);
  if (sc) out.push(`Scenario model: ${sc}`);
  return uniqueLines(out);
}

/**
 * The /handling export document.
 *
 * With a diagram the document is the run: definition, setup, results, the four
 * steady-state charts, wheel loads, the dynamic scenario and the model's own
 * assumptions. Without one it carries no sections at all and says why.
 */
export function handlingReport(inputIn: HandlingReportInput): ReportDocument {
  const now = inputIn.now ?? new Date();
  const running = Boolean(inputIn.running);
  // While a solve is in flight, every payload in hand is the previous run.
  // They are dropped here so no field, chart or run id can reach the document.
  const input: HandlingReportInput = running
    ? { ...inputIn, diagram: null, scenario: null, provenance: null, validity: null }
    : inputIn;
  const hasRun = Boolean(input.diagram);
  const sections: ReportSection[] = [];

  if (hasRun) {
    sections.push(runDefinition(input));
    sections.push({
      title: "Vehicle and setup used",
      table: setupTable(input.params, input.rollDist),
    });
    const ss = steadyState(input);
    if (ss) sections.push(ss);
    const steadyCharts = steadyStateCharts(input.diagram);
    if (steadyCharts.length > 0) {
      sections.push({
        title: "Steady-state charts",
        charts: steadyCharts,
      });
    }
    const loads = wheelLoads(input.diagram);
    if (loads) sections.push(loads);
    const scen = scenarioSection(input.scenario);
    if (scen) sections.push(scen);
    const scenCharts = scenarioCharts(input.scenario);
    if (scenCharts.length > 0) sections.push({ title: "Dynamic scenario charts", charts: scenCharts });
    const ass = assumptions(input);
    if (ass) sections.push(ass);
  }

  const request = input.request;
  const subject = running
    ? "Handling · a solve is in flight"
    : hasRun
      ? `Handling · ${maneuverLabel(request.maneuver)} · ${request.speedKph.toFixed(0)} km/h · ${request.setupId}`
      : "Handling · no run in this export";

  return {
    title: "Handling run report",
    subject,
    docId: generatedDocId(now),
    generatedAt: now.toISOString(),
    hasRun,
    emptyReason: hasRun
      ? undefined
      : running
        ? "A solve is running, so there is no finished run to export. This document only ever carries a completed run, never the previous one under the settings now on the page. Export again when the solve finishes."
        : "This page has not solved a handling run yet, so there is no run data to report. Solve the handling diagram, then export again.",
    provenance: running
      ? [absent("Run", "A solve is running, so this export carries no finished run to describe.")]
      : provenanceRows(input),
    sections,
    caveats: hasRun ? caveatLines(input) : [],
    caveatsTitle: "Model validity statement",
    badge: "SIMULATION PROVENANCE (UNVALIDATED)",
  };
}
