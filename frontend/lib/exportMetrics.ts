/**
 * Per-studio metric builders for the export path.
 *
 * Each returns the numbers the run actually produced, formatted with units, or
 * undefined when there was no run. They never invent a value: a field the run
 * did not return is simply absent from the block.
 */

type Any = Record<string, any> | null | undefined;

const num = (v: unknown): number | undefined =>
  typeof v === "number" && Number.isFinite(v) ? v : undefined;

function put(
  out: Record<string, string>,
  label: string,
  value: number | undefined,
  unit = "",
  digits = 2
) {
  if (value === undefined) return;
  out[label] = unit ? `${value.toFixed(digits)} ${unit}` : value.toFixed(digits);
}

function done(out: Record<string, string>): Record<string, string> | undefined {
  return Object.keys(out).length > 0 ? out : undefined;
}

/** quarter-car: coupled 2-DOF run */
export function quarterCarExportMetrics(r: Any): Record<string, string> | undefined {
  if (!r || r.error) return undefined;
  const out: Record<string, string> = {};
  put(out, "Heave Natural Frequency", num(r.f_n_s), "Hz", 2);
  put(out, "Damping Ratio", num(r.zeta_s), "", 3);
  put(out, "Wk-Weighted RMS Accel", num(r.rms_body_accel_wk), "m/s²", 4);
  put(out, "Vibration Dose Value (VDV)", num(r.vdv), "", 4);
  put(out, "RMS Suspension Travel", num(r.rms_susp_travel), "m", 4);
  return done(out);
}

/** full-car: 7-DOF run */
export function fullCarExportMetrics(r: Any): Record<string, string> | undefined {
  if (!r || r.error) return undefined;
  const out: Record<string, string> = {};
  put(out, "RMS Heave Accel", num(r.rms_heave_accel), "m/s²", 4);
  put(out, "RMS Pitch Accel", num(r.rms_pitch_accel), "rad/s²", 4);
  put(out, "RMS Roll Accel", num(r.rms_roll_accel), "rad/s²", 4);
  put(out, "Heave Natural Frequency", num(r.f_n_heave), "Hz", 2);
  put(out, "Pitch Natural Frequency", num(r.f_n_pitch), "Hz", 2);
  return done(out);
}

/** half-car: pitch-heave run */
export function halfCarExportMetrics(r: Any): Record<string, string> | undefined {
  if (!r || r.error) return undefined;
  const out: Record<string, string> = {};
  put(out, "Heave Natural Frequency", num(r.f_n_heave), "Hz", 2);
  put(out, "Pitch Natural Frequency", num(r.f_n_pitch), "Hz", 2);
  put(out, "RMS Heave Accel", num(r.rms_heave_accel), "m/s²", 4);
  put(out, "RMS Pitch Accel", num(r.rms_pitch_accel), "rad/s²", 4);
  put(out, "RMS Travel Front", num(r.rms_susp_travel_f), "m", 4);
  put(out, "RMS Travel Rear", num(r.rms_susp_travel_r), "m", 4);
  return done(out);
}

/** handling: steady-state diagram plus the dynamic scenario, both optional */
export function handlingExportMetrics(
  diagram: Any,
  scenario: Any
): Record<string, string> | undefined {
  const out: Record<string, string> = {};
  if (diagram) {
    put(out, "Understeer Gradient Kus", num(diagram.kus_linear_deg_per_g), "deg/g", 3);
    put(out, "Peak Lateral Accel", num(diagram.ay_peak_g), "g", 3);
    const lts = diagram.load_transfer_summary ?? {};
    put(out, "Front Roll Stiffness", num(lts.front_roll_stiffness_pct), "%", 1);
    put(out, "Front Weight Share", num(lts.front_weight_pct), "%", 1);
  }
  const m = scenario?.metrics;
  if (m) {
    put(out, "Yaw Rate Gain", num(m.yaw_rate_gain), "(°/s)/°", 3);
    put(out, "Yaw Time Constant", num(m.yaw_time_constant_ms), "ms", 1);
    put(out, "Peak Sideslip", num(m.peak_sideslip_deg), "deg", 2);
  }
  return done(out);
}
