/**
 * lib/inputNumber.ts — how a number goes into a parameter field.
 *
 * A value that has been through a float32 (a 3D scene, a physics buffer, a preset that
 * came back from the API) reads as 0.8500000238418579 in a field that means 0.85. The
 * number is not wrong, but it looks like a measurement to fourteen digits, and the
 * engineer cannot tell whether the app knows something they do not.
 *
 * The field shows the short number when the difference is within float32 noise of it,
 * and the full number otherwise: nothing is rounded away that the source did not
 * already round.
 */

/** Relative tolerance of a float32 round trip (2^-23 is 1.19e-7). */
const FLOAT32_RELATIVE = 1.2e-7;

export function formatInputNumber(value: number, decimals = 6): string {
  if (!Number.isFinite(value)) return String(value);
  const rounded = Number(value.toFixed(decimals));
  const tolerance = Math.abs(value) * FLOAT32_RELATIVE;
  return Math.abs(rounded - value) <= tolerance ? String(rounded) : String(value);
}
