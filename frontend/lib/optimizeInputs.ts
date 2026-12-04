/**
 * Inputs /optimize sends to the quarter-car Pareto sweep.
 *
 * The solver models ONE corner, so m_s must be a corner sprung mass. The page
 * used to send the whole vehicle mass (1320 kg for GT3 Spec Baseline), which
 * made every corner four times too heavy.
 *
 * Convention: corner mass = vehicle mass_kg / 4 (equal split). The vehicle
 * state carries no axle split, no unsprung mass and no corner weights, so this
 * is the only defensible figure that does not invent data. It is slightly high
 * as a SPRUNG mass, because mass_kg includes the unsprung mass at each wheel.
 */
export const CORNER_MASS_LABEL = "corner mass, equal split, no axle split on this vehicle";

export interface CornerMass {
  /** Value for base_params.m_s, or undefined when the vehicle has no usable mass. */
  m_s: number | undefined;
  /** Provenance line shown on the page, so an engineer can check the convention. */
  note: string;
}

export function cornerSprungMass(massKg: number | null | undefined): CornerMass {
  if (typeof massKg !== "number" || !Number.isFinite(massKg) || massKg <= 0) {
    return {
      m_s: undefined,
      note: "Sprung mass: the vehicle has no mass, so the solver default was used.",
    };
  }
  const corner = massKg / 4;
  return {
    m_s: corner,
    note:
      `Sprung mass: ${corner.toFixed(0)} kg per corner = ${massKg.toFixed(0)} kg / 4 (${CORNER_MASS_LABEL}). ` +
      "Vehicle mass includes unsprung mass, so this is slightly high as a sprung figure. " +
      "A real axle split would move front and rear corners apart.",
  };
}

/** The vehicle fields /optimize reads. The last three are not on VehicleState yet, so they are always undefined today. */
export interface OptimizeVehicle {
  mass_kg?: number | null;
  unsprung_mass_kg?: number;
  tire_rate_n_m?: number;
  motion_ratio?: number;
}

/** base_params exactly as the page sends them to the batch optimizer. */
export function optimizeBaseParams(vehicle: OptimizeVehicle): {
  m_s: number | undefined;
  m_u: number | undefined;
  k_t: number | undefined;
  MR: number | undefined;
} {
  return {
    m_s: cornerSprungMass(vehicle.mass_kg).m_s,
    m_u: vehicle.unsprung_mass_kg,
    k_t: vehicle.tire_rate_n_m,
    MR: vehicle.motion_ratio,
  };
}
