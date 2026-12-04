/**
 * What one number means on the half-car and the full-car pages.
 *
 * The two pages share field names (m_uf, k_sf, c_f, k_tf) and the same default
 * values, but the solvers read them differently:
 *
 *  - half_car.py lumps each axle. k_sf, c_f, k_tf and m_uf are the TOTAL for the
 *    axle (both wheels); the heave row of its A matrix is -(k_sf + k_sr) / m_s.
 *  - full_car.py models four corners. k_sf, c_f, m_uf and k_tf are PER CORNER,
 *    and the heave stiffness is 2 (k_sf + k_sr) MR^2.
 *
 * So the same defaults describe two different cars. Entering the half-car
 * spring rate into /full-car, or the reverse, doubles or halves the stiffness.
 */
export const HALF_CAR_BASIS = "axle total, both wheels" as const;
export const FULL_CAR_BASIS = "per corner" as const;

export const halfCarAxleLabel = (name: string) => `${name} (${HALF_CAR_BASIS})`;
export const fullCarCornerLabel = (name: string) => `${name} (${FULL_CAR_BASIS})`;

export const HALF_CAR_BASIS_NOTE =
  "Spring rate, damping, tyre stiffness and unsprung mass on this page are totals for the axle (both wheels). /full-car takes the same fields per corner, so the same numbers describe a different car there.";
export const FULL_CAR_BASIS_NOTE =
  "Spring rate, damping and unsprung mass on this page are per corner. /half-car takes the same fields as axle totals, so the same numbers describe a different car there. Tyre stiffness is fixed at 250000 N/m per corner on this page.";
