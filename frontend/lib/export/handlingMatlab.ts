/**
 * lib/export/handlingMatlab.ts
 *
 * The MATLAB export for /handling.
 *
 * The generic writer in lib/export/matlab.ts flattens a bag of channels, which
 * is why this page exported 366 bytes: its payload is a list of point objects,
 * so the writer found three scalars and no arrays and printed the "Time Series &
 * Arrays" header over nothing. This module shapes the run into the file an
 * engineer expects: the vehicle and setup, the request, the steady-state KPIs,
 * every diagram channel as a vector, the dynamic scenario's own channels, the
 * model's assumptions, and plots of the data it just wrote.
 *
 * Everything here comes from the payload or from the request the page sent. A
 * value the run did not return is written as NaN with a comment, never as a
 * plausible number.
 */

import { composeScript, matlabString, numVector, type MatlabSection } from "./matlab";
import { generatedDocId } from "../reportHonesty";

export interface HandlingMatlabParams {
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
}

export interface HandlingMatlabRequest {
  maneuver: string;
  speedKph: number;
  maxAyG: number;
  steerAmplitudeDeg: number;
  durationS: number;
  setupId: string;
}

export interface HandlingMatlabInput {
  diagram: Record<string, unknown> | null;
  scenario: Record<string, unknown> | null;
  provenance: Record<string, unknown> | null;
  validity: Record<string, unknown> | null;
  params: HandlingMatlabParams;
  rollDist: number;
  request: HandlingMatlabRequest;
  vehicleLabel?: string | null;
  /** Assumptions the run rests on, printed in the file header so the number cannot travel without them. */
  assumptionNotes?: string[];
  now?: Date;
}

/** Diagram point fields written as vectors, in the order the page plots them. */
const DIAGRAM_CHANNELS = [
  "ay_g",
  "ay_ms2",
  "radius_m",
  "delta_steer_deg",
  "delta_ack_deg",
  "understeer_angle_deg",
  "kus_deg_per_g",
  "yaw_rate_deg_s",
  "sideslip_deg",
  "alpha_f_deg",
  "alpha_r_deg",
  "mu_util_f",
  "mu_util_r",
  "Fz_fl",
  "Fz_fr",
  "Fz_rl",
  "Fz_rr",
  "delta_fz_geom_f",
  "delta_fz_elast_f",
  "delta_fz_unsprung_f",
  "delta_fz_geom_r",
  "delta_fz_elast_r",
  "delta_fz_unsprung_r",
  "aero_downforce_f",
  "aero_downforce_r",
] as const;

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function str(value: unknown): string | null {
  return typeof value === "string" && value.trim().length > 0 ? value.trim() : null;
}

/** A scalar assignment, or NaN with the reason beside it. */
function scalar(name: string, value: unknown, why: string): string {
  const n = num(value);
  return n == null ? `${name} = NaN; % ${why}` : `${name} = ${n};`;
}

function stringScalar(name: string, value: unknown): string | null {
  const s = str(value);
  return s ? `${name} = ${matlabString(s)};` : null;
}

function seriesOf(value: unknown): number[] {
  if (!Array.isArray(value)) return [];
  return value.map((v) => (typeof v === "number" && Number.isFinite(v) ? v : NaN));
}

export function handlingMatlabScript(input: HandlingMatlabInput): string {
  const now = input.now ?? new Date();
  const { diagram, scenario, provenance, validity, params, request } = input;
  const versions = (provenance?.solver_versions ?? {}) as Record<string, unknown>;

  const runId = str(provenance?.handling_run_id);
  const docId = generatedDocId(now);
  const vehicle =
    str(input.vehicleLabel) ??
    `${params.m.toFixed(0)} kg, CG ${params.h_cg.toFixed(2)} m, track ${params.tw_f.toFixed(2)} / ${params.tw_r.toFixed(2)} m`;
  const validation = str(validity?.model_validation_status);

  const headerAssumptionLines = (input.assumptionNotes ?? [])
    .map((n) => n.trim())
    .filter((n) => n.length > 0)
    .map((n) => `% Assumption: ${n}`);

  const header = [
    "% SuspensionLab handling export",
    `% Generated on: ${now.toISOString()}`,
    `% Document: ${docId}`,
    runId ? `% Run id: ${runId}` : "% Run id: not returned by the backend for this run",
    `% Vehicle: ${vehicle}`,
    `% Setup: ${request.setupId} - roll stiffness split ${(input.rollDist * 100).toFixed(1)}% front`,
    `% Solver: ${str(versions.handling_dynamics) ?? "handling solver version not returned"} - tire ${str(versions.tire_model) ?? "Pacejka MF 5.2"}`,
    `% Validation: ${validation ?? "not returned"} - simulation only, no measured data behind it`,
    "% This file carries the run the page is showing: the steady-state handling diagram and, when it",
    "% was solved, the open-loop dynamic scenario. Nothing is filled in.",
    ...headerAssumptionLines,
  ];

  const vehicleLines: string[] = [
    `mass_kg = ${params.m};`,
    `cg_height_m = ${params.h_cg};`,
    `track_front_m = ${params.tw_f};`,
    `track_rear_m = ${params.tw_r};`,
    `k_spring_front_nm = ${params.K_spring_f};`,
    `k_spring_rear_nm = ${params.K_spring_r};`,
    `k_arb_front_nm = ${params.K_arb_f};`,
    `k_arb_rear_nm = ${params.K_arb_r};`,
    `lift_coefficient_cl = ${params.C_l};`,
    `drag_coefficient_cd = ${params.C_d};`,
    `frontal_area_m2 = ${params.frontal_area};`,
    `roll_stiffness_split_front = ${input.rollDist};`,
  ];

  const requestLines: string[] = [
    stringScalar("maneuver", request.maneuver) ?? "maneuver = 'not recorded';",
    `speed_kph = ${request.speedKph};`,
    `max_ay_g = ${request.maxAyG};`,
    `steer_amplitude_deg = ${request.steerAmplitudeDeg};`,
    `duration_s = ${request.durationS};`,
    `setup_id = ${matlabString(request.setupId)};`,
  ];

  const kpiLines: string[] = [
    scalar("kus_linear_deg_per_g", diagram?.kus_linear_deg_per_g, "the diagram returned no linear understeer gradient"),
    scalar("ay_peak_g", diagram?.ay_peak_g, "the diagram returned no peak lateral acceleration"),
    stringScalar("limiting_axle", diagram?.limiting_axle) ?? "% limiting_axle: not returned by the diagram",
    scalar("neutral_steer_ay_g", diagram?.neutral_steer_ay_g, "the diagram returned no neutral-steer lateral acceleration"),
    scalar("critical_speed_kph", diagram?.critical_speed_kph, "no critical speed exists for this configuration"),
    scalar("speed_kph_solved", diagram?.speed_kph, "the diagram returned no solve speed"),
  ].filter((l): l is string => typeof l === "string");
  const loadSummary = (diagram?.load_transfer_summary ?? {}) as Record<string, unknown>;
  if (num(loadSummary.front_roll_stiffness_pct) != null) {
    kpiLines.push(`front_roll_stiffness_pct = ${num(loadSummary.front_roll_stiffness_pct)};`);
  }
  if (num(loadSummary.front_weight_pct) != null) {
    kpiLines.push(`front_weight_pct = ${num(loadSummary.front_weight_pct)};`);
  }
  const tireModel = str((diagram?.model_assumptions as Record<string, unknown> | undefined)?.tire_model);
  if (tireModel) kpiLines.push(`tire_model = ${matlabString(tireModel)};`);

  // Steady-state diagram: one vector per channel, all the same length.
  const points = Array.isArray(diagram?.points) ? (diagram!.points as Record<string, unknown>[]) : [];
  const diagramLines: string[] = [];
  const diagramWritten = new Set<string>();
  if (points.length > 0) {
    diagramLines.push(`diagram_point_count = ${points.length};`);
    for (const name of DIAGRAM_CHANNELS) {
      const values = points.map((p) => num(p[name]) ?? NaN);
      if (values.every((v) => Number.isNaN(v))) continue;
      diagramLines.push(`${name} = ${numVector(values)};`);
      diagramWritten.add(name);
    }
  }

  // Dynamic scenario: scalars, metrics, then the channels the solver produced.
  const scenarioLines: string[] = [];
  const scenarioWritten = new Set<string>();
  if (scenario) {
    const s = scenario as Record<string, unknown>;
    const scenScalars = [
      stringScalar("scenario_type", s.scenario_type),
      scalar("scenario_speed_kph", s.v_kph, "the scenario returned no speed"),
      scalar("scenario_steer_amplitude_deg", s.steer_amplitude_deg, "the scenario returned no steer amplitude"),
    ].filter((l): l is string => typeof l === "string");
    scenarioLines.push(...scenScalars);
    const metrics = (s.metrics ?? {}) as Record<string, unknown>;
    for (const [key, value] of Object.entries(metrics)) {
      const n = num(value);
      if (n != null) scenarioLines.push(`scenario_${key} = ${n};`);
    }
    const series = (s.time_series ?? {}) as Record<string, unknown>;
    const time = seriesOf(series.time);
    if (time.length > 0) {
      scenarioLines.push(`scenario_sample_count = ${time.length};`);
      for (const [key, value] of Object.entries(series)) {
        const values = seriesOf(value);
        if (values.length !== time.length) continue;
        scenarioLines.push(`scenario_${key} = ${numVector(values)};`);
        scenarioWritten.add(key);
      }
    }
  }

  // The model's own assumptions, verbatim from the payload.
  const assumptionLines: string[] = [];
  const assumptionSources: Array<[string, unknown]> = [
    ["diagram", diagram?.model_assumptions],
    ["scenario", (scenario as Record<string, unknown> | null)?.model_assumptions],
  ];
  const assumptions: string[] = [];
  for (const [source, bag] of assumptionSources) {
    if (!bag || typeof bag !== "object") continue;
    for (const [key, value] of Object.entries(bag as Record<string, unknown>)) {
      const s = str(value);
      if (s) assumptions.push(`${source}.${key}: ${s}`);
    }
  }
  if (assumptions.length > 0) {
    assumptionLines.push("model_assumptions = {");
    assumptions.forEach((a, i) => {
      const comma = i === assumptions.length - 1 ? "" : ",";
      assumptionLines.push(`  ${matlabString(a)}${comma}`);
    });
    assumptionLines.push("};");
  }

  const sections: MatlabSection[] = [
    { title: "Vehicle and setup", lines: vehicleLines },
    { title: "Run request", lines: requestLines },
    { title: "Steady-state KPIs", lines: kpiLines },
    { title: "Steady-state diagram", lines: diagramLines },
    { title: "Dynamic scenario", lines: scenarioLines },
    { title: "Model assumptions", lines: assumptionLines },
  ];

  // Plots for the data that was written, and only for that data.
  const plots: string[] = [];
  if (diagramLines.length > 0) {
    plots.push("figure('Name', 'Handling diagram', 'Color', 'w');");
    const diagramPlots: Array<[string, string, string]> = [
      ["ay_g", "delta_steer_deg", "Steer angle (deg)"],
      ["ay_g", "kus_deg_per_g", "Understeer gradient (deg/g)"],
      ["ay_g", "mu_util_f", "Front friction demand"],
      ["ay_g", "mu_util_r", "Rear friction demand"],
    ];
    const plottable = diagramPlots.filter(([x, y]) => diagramWritten.has(x) && diagramWritten.has(y));
    plottable.forEach(([x, y, label], i) => {
      plots.push(`subplot(${plottable.length}, 1, ${i + 1});`);
      plots.push(`plot(${x}, ${y}, 'LineWidth', 1.5); grid on;`);
      plots.push(`ylabel('${label}');`);
      if (i === plottable.length - 1) plots.push("xlabel('Lateral acceleration (g)');");
    });
  }
  // Only plot channels this file actually wrote, in the same pass that writes them.
  const scenarioPlots: Array<[string, string]> = [
    ["yaw_rate", "Yaw rate (deg/s)"],
    ["a_y", "Lateral acceleration (g)"],
  ].filter(([channel]) => scenarioWritten.has("time") && scenarioWritten.has(channel)) as Array<[string, string]>;
  if (scenarioPlots.length > 0) {
    plots.push("figure('Name', 'Dynamic scenario', 'Color', 'w');");
    scenarioPlots.forEach(([channel, label], i) => {
      plots.push(`subplot(${scenarioPlots.length}, 1, ${i + 1}); plot(scenario_time, scenario_${channel}, 'LineWidth', 1.5); grid on; ylabel('${label}');`);
      if (i === scenarioPlots.length - 1) plots.push("xlabel('Time (s)');");
    });
  }

  return composeScript(header, sections, plots);
}
