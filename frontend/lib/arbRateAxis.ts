/**
 * lib/arbRateAxis.ts
 *
 * An anti-roll bar number travels under two names in this codebase, and lib/units.ts
 * documents both: a roll-stiffness term in Nm/rad, and a wheel rate in N/m. They differ by
 * track^2 / 2 - on a 1.6 m track that is a factor of about 1.28 - so a label that says only
 * "ARB" leaves the reader to guess which number is on screen.
 *
 * Every page that prints one says which basis it is on, in the same words, through here.
 * The three names are the three in physics/arb_units.py: a single-wheel rate, the
 * differential (wheel-to-wheel) rate, and roll stiffness.
 */
export type ArbRateBasis = "wheel" | "differential" | "roll";

export const ARB_RATE_BASIS_TEXT: Record<ArbRateBasis, string> = {
  wheel: "at the wheel",
  differential: "wheel to wheel",
  roll: "roll stiffness",
};

/** `Anti-roll bar (at the wheel)`, or with a name: `Anti-roll bar F (at the wheel)`. */
export function arbRateLabel(basis: ArbRateBasis, name?: string): string {
  const text = ARB_RATE_BASIS_TEXT[basis];
  return name ? `Anti-roll bar ${name} (${text})` : `Anti-roll bar (${text})`;
}
