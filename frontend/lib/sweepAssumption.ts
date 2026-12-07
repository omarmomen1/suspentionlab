/**
 * The car a /sensitivity sweep solves.
 *
 * `SweepRequest` (src/suspensionlab/shared/models.py:518-522) carries four fields - var_x, var_y,
 * objective, grid_res - and no vehicle at all. So every point on the surface is evaluated on the
 * backend's `QuarterCarParams` defaults, and the page offers no control that can change them. The
 * page has to say so, because every number on it depends on a car the user did not choose.
 *
 * These are the `QuarterCarParams` defaults in src/suspensionlab/physics/quarter_car.py. If a
 * default there moves, this note and its test move with it.
 */
export const SWEEP_BASE_VEHICLE = {
  m_s: 300,      // kg, sprung mass (a quarter of the car)
  m_u: 35,       // kg, unsprung mass
  k_s: 25000,    // N/m, coil spring rate at the seat
  c: 2050,       // Ns/m, damping
  k_t: 200000,   // N/m, tire vertical stiffness
  MR: 0.85,      // -, motion ratio, wheel rate = k_s * MR^2
} as const;

/** The sentence /sensitivity shows above the grid, naming the car every point is solved on. */
export function sweepVehicleNote(): string {
  const v = SWEEP_BASE_VEHICLE;
  const wheelRate = Math.round(v.k_s * v.MR ** 2);
  return (
    `This sweep solves one built-in quarter-car and cannot take a vehicle of your own: ` +
    `${v.m_s} kg sprung, ${v.m_u} kg unsprung, ${v.k_s} N/m spring at a ${v.MR} motion ratio ` +
    `(${wheelRate} N/m wheel rate), ${v.c} Ns/m damping, ${v.k_t} N/m tire. ` +
    `Every point on the surface is that car, not yours.`
  );
}
