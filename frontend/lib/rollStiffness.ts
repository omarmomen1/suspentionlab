/**
 * Axle roll stiffness, computed the way the solver computes it.
 *
 * This mirrors `suspension_aero_coupling`'s `roll_stiffness_front` / `roll_stiffness_rear`,
 * which is what /api/v1/lapsim/sensitivity reports as `suspension_info`:
 *
 *   K_phi = 0.5 * k_spring * motion_ratio^2 * track^2 + k_arb * track^2
 *
 * The spring's contribution goes through the motion ratio; the ARB's rate is already at the
 * wheel. Keeping the two terms separate is the point: a panel that added them first and used
 * one track width printed a front share three points away from the cockpit for the same car.
 */

export interface RollSetup {
  k_spring_front: number; // N/m, at the spring
  k_spring_rear: number;
  k_arb_front: number; // N/m, at the wheel
  k_arb_rear: number;
}

export interface RollGeometry {
  track_front: number; // m
  track_rear: number; // m
  mr_front: number; // motion ratio, dimensionless
  mr_rear: number;
}

/**
 * The class-typical GT3 vehicle the studio defaults to: 1.62 m track front and rear, motion
 * ratios 0.85 and 0.90. These are the values the solver is given for that car, so a panel using
 * them agrees with it. Pass the workspace vehicle's own numbers when it has them.
 */
export const CLASS_TYPICAL_GEOMETRY: RollGeometry = {
  track_front: 1.62,
  track_rear: 1.62,
  mr_front: 0.85,
  mr_rear: 0.9,
};

export function axleRollStiffness(
  k_spring: number,
  k_arb: number,
  motion_ratio: number,
  track: number
): number {
  return 0.5 * k_spring * motion_ratio * motion_ratio * track * track + k_arb * track * track;
}

export function frontRollStiffness(setup: RollSetup, geometry: RollGeometry = CLASS_TYPICAL_GEOMETRY): number {
  return axleRollStiffness(setup.k_spring_front, setup.k_arb_front, geometry.mr_front, geometry.track_front);
}

export function rearRollStiffness(setup: RollSetup, geometry: RollGeometry = CLASS_TYPICAL_GEOMETRY): number {
  return axleRollStiffness(setup.k_spring_rear, setup.k_arb_rear, geometry.mr_rear, geometry.track_rear);
}

/** Front share of total roll stiffness, as a percentage. 0 when the car has no roll stiffness at all. */
export function frontRollShare(setup: RollSetup, geometry: RollGeometry = CLASS_TYPICAL_GEOMETRY): number {
  const front = frontRollStiffness(setup, geometry);
  const total = front + rearRollStiffness(setup, geometry);
  return total > 0 ? (front / total) * 100 : 0;
}
