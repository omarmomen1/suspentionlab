/**
 * lib/correlationModelParams.ts
 *
 * What /correlation tells the model-comparison endpoint about the car, and what
 * it tells the user about where each model input came from.
 *
 * The endpoint (services/telemetry_correlation_service.py compare_measured_vs_model)
 * starts from DEFAULT_FORWARD_PARAMS, a 320 kg corner car (m_s 320, m_u 45,
 * k_s 35000, c 2200, k_t 220000, MR 0.85), and overrides keys found in
 * `model_params`. The page used to send none, so every run scored a car nobody
 * owns. What the backend does with them depends on the model:
 *
 *   quarter_car   reads m_s, m_u, k_s, c, k_t, MR, track, h_cg. It then multiplies
 *                 k_s by 1.08 and c by 0.92 whatever it was given.
 *   lap_sim       builds LapSimVehicleParams(**params): mass_kg, wheelbase_m,
 *                 cg_height_m, track_front_m / track_rear_m are read.
 *   half_car, full_car, handling, digital_twin
 *                 ignore the vehicle: half_car runs 640 kg / 35000 N/m, the others
 *                 run the gt3_touring preset or the default corner car.
 *
 * The workspace vehicle holds mass, wheelbase, track and CG height. It holds no
 * unsprung mass, tyre rate or motion ratio, and the setup spring and damper are
 * not sent because their axis (wheel or spring seat) is an open convention
 * question. Those stay at the backend value and are listed as such.
 */

export interface VehicleLike {
  name?: string;
  mass_kg?: number;
  wheelbase_m?: number;
  track_width_m?: number;
  cg_height_m?: number;
}

export type InputSource = "workspace" | "derived" | "backend_default" | "backend_fixed";

export interface ModelInputRow {
  key: string;
  label: string;
  value: string;
  source: InputSource;
  note: string;
}

export interface CorrelationModelInputs {
  /** What to put in the request's model_params, or undefined to send none. */
  modelParams: Record<string, number> | undefined;
  rows: ModelInputRow[];
  /** One sentence for the page. */
  summary: string;
}

/** Defaults the backend uses when nothing is sent, quarter-car model. */
export const BACKEND_QUARTER_CAR_DEFAULTS = { m_s: 320, m_u: 45, k_s: 35000, c: 2200, k_t: 220000, MR: 0.85 } as const;

const num = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v > 0;

function ignoresVehicle(model: string, what: string): CorrelationModelInputs {
  return {
    modelParams: undefined,
    rows: [{ key: "vehicle", label: "Your vehicle", value: "not used", source: "backend_fixed", note: what }],
    summary: `This model does not use your vehicle. ${what}`,
  };
}

export function correlationModelInputs(model: string, vehicle: VehicleLike | null | undefined): CorrelationModelInputs {
  if (model === "half_car") return ignoresVehicle(model, "The backend runs a fixed 640 kg sprung mass with 35000 N/m springs, whatever vehicle is loaded.");
  if (model === "full_car") return ignoresVehicle(model, "The backend runs its GT3 touring preset with fixed spring and damper values, whatever vehicle is loaded.");
  if (model === "handling") return ignoresVehicle(model, "The backend runs its GT3 touring handling preset, whatever vehicle is loaded.");
  if (model === "digital_twin") return ignoresVehicle(model, "The backend runs its default 320 kg corner car, whatever vehicle is loaded.");

  const vName = vehicle?.name ?? "the workspace vehicle";

  if (model === "lap_sim") {
    const params: Record<string, number> = {};
    const rows: ModelInputRow[] = [];
    const add = (key: string, label: string, v: number | undefined, unit: string, field: string) => {
      if (num(v)) {
        params[key] = v;
        rows.push({ key, label, value: `${v} ${unit}`, source: "workspace", note: `${vName}: ${field}` });
      } else {
        rows.push({ key, label, value: "backend default", source: "backend_default", note: `${vName} has no ${field}; the backend's GT3 value is used.` });
      }
    };
    add("mass_kg", "Mass", vehicle?.mass_kg, "kg", "mass_kg");
    add("wheelbase_m", "Wheelbase", vehicle?.wheelbase_m, "m", "wheelbase_m");
    add("cg_height_m", "CG height", vehicle?.cg_height_m, "m", "cg_height_m");
    if (num(vehicle?.track_width_m)) {
      params.track_front_m = vehicle!.track_width_m!;
      params.track_rear_m = vehicle!.track_width_m!;
      rows.push({ key: "track", label: "Track (front and rear)", value: `${vehicle!.track_width_m} m`, source: "workspace", note: `${vName}: track_width_m, used for both axles` });
    } else {
      rows.push({ key: "track", label: "Track", value: "backend default", source: "backend_default", note: `${vName} has no track_width_m.` });
    }
    rows.push({ key: "rest", label: "Tyres, aero, powertrain, springs", value: "backend default", source: "backend_default", note: "The vehicle holds none of these; the backend's GT3 values are used." });
    return {
      modelParams: Object.keys(params).length ? params : undefined,
      rows,
      summary: Object.keys(params).length
        ? `Mass and geometry come from ${vName}. Everything else is the backend's GT3 default.`
        : "No vehicle values were available. The backend's GT3 defaults are used.",
    };
  }

  // quarter_car (the page default)
  const d = BACKEND_QUARTER_CAR_DEFAULTS;
  const params: Record<string, number> = {};
  const rows: ModelInputRow[] = [];
  if (num(vehicle?.mass_kg) && vehicle!.mass_kg! / 4 - d.m_u > 0) {
    const m_s = vehicle!.mass_kg! / 4 - d.m_u;
    params.m_s = m_s;
    rows.push({
      key: "m_s", label: "Corner sprung mass", value: `${m_s.toFixed(1)} kg`, source: "derived",
      note: `mass_kg / 4 minus ${d.m_u} kg unsprung. The vehicle has no unsprung mass, so ${d.m_u} kg is the backend's default.`,
    });
  } else {
    rows.push({ key: "m_s", label: "Corner sprung mass", value: `${d.m_s} kg`, source: "backend_default", note: `${vName} has no usable mass_kg.` });
  }
  rows.push({ key: "m_u", label: "Corner unsprung mass", value: `${d.m_u} kg`, source: "backend_default", note: "Not on the vehicle." });
  if (num(vehicle?.track_width_m)) {
    params.track = vehicle!.track_width_m!;
    rows.push({ key: "track", label: "Track", value: `${vehicle!.track_width_m} m`, source: "workspace", note: `${vName}: track_width_m (used by the roll channel)` });
  }
  if (num(vehicle?.cg_height_m)) {
    params.h_cg = vehicle!.cg_height_m!;
    rows.push({ key: "h_cg", label: "CG height", value: `${vehicle!.cg_height_m} m`, source: "workspace", note: `${vName}: cg_height_m (used by the roll channel)` });
  }
  rows.push({ key: "k_s", label: "Spring rate", value: `${d.k_s} N/m`, source: "backend_default", note: "Not on the vehicle. The setup spring is not sent because its axis (wheel or spring seat) is undecided." });
  rows.push({ key: "c", label: "Damping", value: `${d.c} N s/m`, source: "backend_default", note: "Not on the vehicle. Same axis question as the spring." });
  rows.push({ key: "k_t", label: "Tyre stiffness", value: `${d.k_t} N/m`, source: "backend_default", note: "Not on the vehicle." });
  rows.push({ key: "MR", label: "Motion ratio", value: `${d.MR}`, source: "backend_default", note: "Not on the vehicle." });
  rows.push({ key: "fudge", label: "Backend adjustment", value: "k_s x1.08, c x0.92", source: "backend_fixed", note: "The backend scales the spring and damper by these factors before simulating, whatever is sent." });
  return {
    modelParams: Object.keys(params).length ? params : undefined,
    rows,
    summary: Object.keys(params).length
      ? `Sprung mass, track and CG height come from ${vName}. Spring, damping, tyre and motion ratio are the backend's defaults, and the backend then scales spring by 1.08 and damping by 0.92.`
      : "No vehicle values were available. The backend's default 320 kg corner car is used.",
  };
}
