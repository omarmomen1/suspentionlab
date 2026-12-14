/**
 * Which end of the motion ratio a spring rate is measured at.
 *
 * The product holds two different numbers for "the spring rate": a rate at the
 * spring seat, which the solver turns into a wheel rate with `k_s * MR^2`, and a
 * rate already at the wheel, which the solver uses as it stands. A page that
 * prints one without saying which is printing a number the reader cannot
 * compare with the page next to it.
 *
 * These are the only three ways a page is allowed to say it. `unresolved` is for
 * a page whose model applies no motion ratio while its input is not described as
 * a wheel rate: saying "at the spring seat" there would be false, and saying "at
 * the wheel" would describe the model rather than the number the user typed.
 */
export type SpringRateAxis = "seat" | "wheel" | "unresolved";

export const SPRING_RATE_AXIS_TEXT: Record<SpringRateAxis, string> = {
  seat: "at the spring seat",
  wheel: "at the wheel",
  unresolved: "used as a wheel rate, no motion ratio applied",
};

/**
 * The label a page prints for its spring rate.
 *
 * `basis` carries the half-car page's axle-total qualifier, so the two facts sit
 * in one parenthesis instead of two: "Spring rate (axle total, both wheels, at
 * the wheel)".
 */
export function springRateLabel(axis: SpringRateAxis, basis?: string): string {
  const parts = basis ? [basis, SPRING_RATE_AXIS_TEXT[axis]] : [SPRING_RATE_AXIS_TEXT[axis]];
  return `Spring rate (${parts.join(", ")})`;
}
