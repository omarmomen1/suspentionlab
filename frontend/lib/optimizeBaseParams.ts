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

const finite = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value);

const round3 = (value: number) => Math.round(value * 1000) / 1000;

export function optimizeBaseParams(vehicle: OptimizeVehicleInput | null | undefined): OptimizeBaseParams {
  const params: OptimizeBaseParams = {};
  if (!vehicle) {
    return params;
  }

  const unsprung = finite(vehicle.unsprung_mass_kg) ? vehicle.unsprung_mass_kg : null;
  const mass = finite(vehicle.mass_kg) ? vehicle.mass_kg : null;

  if (mass !== null) {
    const cornerTotal = mass / 4;
    const cornerSprung = cornerTotal - (unsprung ?? BACKEND_DEFAULT_UNSPRUNG_KG);
    if (cornerSprung > 0) {
      params.m_s = round3(cornerSprung);
    }
  }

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
