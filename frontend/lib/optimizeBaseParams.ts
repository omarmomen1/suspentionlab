/**
 * The base parameters the /optimize sweep sends to the batch solver.
 *
 * The solver's `m_s` is a CORNER SPRUNG mass, not the whole car. Sending the total
 * vehicle mass made every corner four times too heavy, and because the backend marks
 * any field it receives as "supplied", no fallback warning fired to say so.
 *
 * A corner carries one quarter of the car: m_s + m_u = mass_kg / 4. When the vehicle
 * does not carry its own unsprung mass, the backend's own per-corner default is
 * subtracted here, so the corner total still comes out at mass_kg / 4. When the mass
 * itself is unknown nothing is sent: the backend's fallback is loud, and inventing a
 * number here would hide it.
 */

export interface OptimizeVehicleInput {
  mass_kg?: number | null;
  unsprung_mass_kg?: number | null;
  tire_rate_n_m?: number | null;
  motion_ratio?: number | null;
}

export interface OptimizeBaseParams {
  m_s?: number;
  m_u?: number;
  k_t?: number;
  MR?: number;
}

/** Per-corner unsprung mass the batch solver assumes when the vehicle has none
 *  (experiment_service.DEFAULT_BASELINE_PARAMS, m_u = 45.0 kg). */
export const BACKEND_DEFAULT_UNSPRUNG_KG = 45.0;

/** Tire rate the batch solver assumes when the vehicle carries none
 *  (experiment_service.DEFAULT_BASELINE_PARAMS, k_t = 220000.0 N/m). */
export const BACKEND_DEFAULT_TIRE_RATE_N_M = 220000.0;

/** Motion ratio the batch solver assumes when the vehicle carries none
 *  (experiment_service.DEFAULT_BASELINE_PARAMS, MR = 0.85). The sweep's k_s is a
 *  spring rate and the solver derives the wheel rate as k_s * MR^2, so this number
 *  decides every optimum the sweep reports. */
export const BACKEND_DEFAULT_MOTION_RATIO = 0.85;

const finite = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

const round3 = (value: number) => Math.round(value * 1000) / 1000;

/** The corner-mass breakdown behind `m_s`. One source for both the number that is
 *  sent and the note the page shows, so the two cannot drift apart. */
export interface BaseParamsProvenance {
  /** The whole corner the car's mass gives: `mass_kg / 4`. */
  cornerTotal: number;
  /** The per-corner unsprung mass taken out of it. */
  unsprungUsed: number;
  /** True when `unsprungUsed` is the backend default rather than the vehicle's own figure. */
  unsprungIsDefault: boolean;
  /** The sprung mass actually sent as `m_s`. */
  sprung: number;
}

/** The breakdown, or null when no `m_s` is sent (no vehicle, no usable mass, or a
 *  corner that is not heavier than its unsprung mass). */
export function baseParamsProvenance(
  vehicle: OptimizeVehicleInput | null | undefined,
): BaseParamsProvenance | null {
  if (!vehicle) {
    return null;
  }

  const mass = finite(vehicle.mass_kg) ? vehicle.mass_kg : null;
  if (mass === null) {
    return null;
  }

  const unsprung = finite(vehicle.unsprung_mass_kg) ? vehicle.unsprung_mass_kg : null;
  const unsprungUsed = unsprung ?? BACKEND_DEFAULT_UNSPRUNG_KG;
  const cornerTotal = mass / 4;
  const cornerSprung = cornerTotal - unsprungUsed;
  if (cornerSprung <= 0) {
    return null;
  }

  return {
    cornerTotal,
    unsprungUsed,
    unsprungIsDefault: unsprung === null,
    sprung: round3(cornerSprung),
  };
}

const kg = (value: number) => String(Math.round(value * 10) / 10);

/** One line of number provenance for /optimize: which figure went to the solver, and
 *  the subtraction that produced it. Reads the same breakdown that is sent, so it
 *  cannot state a number the solver did not receive. */
export function describeBaseParamsProvenance(
  vehicle: OptimizeVehicleInput | null | undefined,
): string | null {
  if (!vehicle) {
    return null;
  }

  const provenance = baseParamsProvenance(vehicle);
  if (!provenance) {
    return (
      "Sprung mass: no usable vehicle mass for this car, so none was sent and the solver's own fallback applies. " +
      "Nothing was invented here to fill the gap."
    );
  }

  const { cornerTotal, unsprungUsed, unsprungIsDefault, sprung } = provenance;
  const unsprungSource = unsprungIsDefault
    ? `the solver's own ${kg(BACKEND_DEFAULT_UNSPRUNG_KG)} kg default, since this car carries no unsprung mass`
    : "this car's own unsprung mass";

  return (
    `Sprung mass sent as m_s: ${kg(sprung)} kg per corner. ` +
    `The corner is ${kg(cornerTotal * 4)} kg / 4 = ${kg(cornerTotal)} kg, less ${kg(unsprungUsed)} kg unsprung (${unsprungSource}). ` +
    `${kg(cornerTotal)} kg would be the whole corner with the unsprung mass still in it.` +
    assumedDefaultsNote(vehicle)
  );
}

/** What the sweep assumes for a quantity this car does not carry, named with the value
 *  the solver uses. Without this the page explains one assumption (the unsprung mass) and
 *  leaves the two that decide the answer (tire rate and motion ratio) unsaid. */
function assumedDefaultsNote(vehicle: OptimizeVehicleInput): string {
  const assumed: string[] = [];
  if (!finite(vehicle.tire_rate_n_m)) {
    assumed.push(`tire rate k_t ${kg(BACKEND_DEFAULT_TIRE_RATE_N_M)} N/m`);
  }
  if (!finite(vehicle.motion_ratio)) {
    assumed.push(`motion ratio MR ${BACKEND_DEFAULT_MOTION_RATIO}`);
  }
  if (assumed.length === 0) {
    return "";
  }
  return ` The sweep also uses the solver's own ${assumed.join(" and ")}, which this car does not carry.`;
}

export function optimizeBaseParams(vehicle: OptimizeVehicleInput | null | undefined): OptimizeBaseParams {
  const params: OptimizeBaseParams = {};
  if (!vehicle) {
    return params;
  }

  const provenance = baseParamsProvenance(vehicle);
  if (provenance) {
    params.m_s = provenance.sprung;
  }

  const unsprung = finite(vehicle.unsprung_mass_kg) ? vehicle.unsprung_mass_kg : null;

  if (unsprung !== null) {
    params.m_u = unsprung;
  }
  if (finite(vehicle.tire_rate_n_m)) {
    params.k_t = vehicle.tire_rate_n_m;
  }
  if (finite(vehicle.motion_ratio)) {
    params.MR = vehicle.motion_ratio;
  }

  return params;
}
