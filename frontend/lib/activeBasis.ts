/**
 * lib/activeBasis.ts
 *
 * What /active's parameters describe, in the words the page uses to say it.
 *
 * The page runs a quarter-car corner on a fixed generic set: 300 kg sprung and 35 kg unsprung,
 * which is a 1200 kg car's corner, and it never reads the workspace vehicle. Two numbers on it
 * can be mistaken for something they are not: the masses, which look like the user's car, and the
 * spring rate, which is a rate at the spring seat while the solver integrates the wheel rate
 * k_w = k_s * MR² (physics/quarter_car.py:16, 223). Both are named here so the page and its
 * tests read one source.
 */

export const GENERIC_CORNER = { m_s: 300.0, m_u: 35.0 } as const;

/** The wheel rate the solver integrates, from the spring rate at the seat. */
export function wheelRateNPerM(springRateNPerM: number, motionRatio: number): number {
  return springRateNPerM * motionRatio ** 2;
}

/** Whether the corner on screen is still the generic one. */
export function isGenericCorner(m_s: number, m_u: number): boolean {
  return m_s === GENERIC_CORNER.m_s && m_u === GENERIC_CORNER.m_u;
}

/** The sentence the parameters panel shows above the corner's numbers. */
export function cornerBasisNotice(m_s: number, m_u: number): string {
  if (isGenericCorner(m_s, m_u)) {
    return (
      `Generic corner, not your vehicle: ${m_s} kg sprung and ${m_u} kg unsprung is one corner of a 1200 kg car. ` +
      "This page does not read the workspace vehicle, so nothing here comes from your car. Change the masses below to describe your own corner."
    );
  }
  return (
    `This corner is ${m_s} kg sprung and ${m_u} kg unsprung, as set on this page. ` +
    "It is this page's own corner and is not read from or written to the workspace vehicle."
  );
}

/** The hint on the spring rate field: what the solver turns the seat rate into. The label above it already says "at seat". */
export function springRateHint(springRateNPerM: number, motionRatio: number): string {
  const wheel = wheelRateNPerM(springRateNPerM, motionRatio);
  return `The solver uses ${springRateNPerM} × ${motionRatio}² = ${wheel.toFixed(1)}\u00A0N/m at the wheel.`;
}
