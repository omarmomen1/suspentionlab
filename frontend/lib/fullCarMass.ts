/**
 * lib/fullCarMass.ts
 *
 * What the /full-car mass field is. The solver's `m_s` is the SPRUNG mass
 * (physics/full_car.py: the body); each corner also carries m_uf / m_ur of
 * unsprung mass, so the car the solver loads and integrates weighs
 *
 *     m_s + 2*m_uf + 2*m_ur
 *
 * The input used to be labelled "Total Mass" while bound to m_s, so typing a
 * measured total of 1320 kg ran a 1480 kg car (default 40 kg per corner). The
 * field keeps its binding, so every saved setup and history entry still means
 * what it did, and now says what it is. The total is shown beside it.
 */

export const FULL_CAR_MASS_INPUT_LABEL = "Sprung Mass";

export function fullCarTotalMassKg(p: { m_s: number; m_uf: number; m_ur: number }): number {
  return p.m_s + 2 * p.m_uf + 2 * p.m_ur;
}

/** The sprung mass to type for a measured total, given the unsprung mass per corner. */
export function sprungMassForTotal(totalKg: number, p: { m_uf: number; m_ur: number }): number {
  return totalKg - 2 * p.m_uf - 2 * p.m_ur;
}

export function fullCarMassNote(p: { m_s: number; m_uf: number; m_ur: number }): string {
  return `Total with unsprung mass: ${fullCarTotalMassKg(p).toFixed(0)} kg`;
}
