/**
 * Where the handling page's tire coefficients come from, and what to say about them.
 *
 * app/handling/page.tsx sends `tire_coeffs` only after a .tir file has been parsed. With null the
 * route drops the field (routes/simulate/handling.py, `_build_params_obj`) and the handling model
 * falls back to `TireCoeffs()` in physics/magic_formula.py: the app's built-in Pacejka set. No tire
 * was measured to produce it, so the understeer gradient the page prints follows from those
 * coefficients rather than from the car on screen. A reader who sees "0.52 deg/G" has no way to
 * know that unless the page says it where the number is.
 *
 * The badge word comes from lib/numberProvenance.ts (ASSUMED_DEFAULT), which mirrors
 * apexsim/truth_registry.py, so this does not introduce a second vocabulary.
 */
import type { NumberProvenance } from "./numberProvenance";

/**
 * The whole statement, shown once beside the numbers. Its scope is the customer-facing notice's
 * inventory (the understeer gradient, the peak lateral acceleration, the tire envelopes and the
 * axle that limits first), so the page and the notice cannot name different sets of numbers. The
 * axle clause is queued as a one-line change to the notice; until it lands, this sentence is one
 * clause ahead of it rather than a second list.
 */
export const HANDLING_TIRE_SET_ASSUMED_SENTENCE =
  "Tire coefficients were not supplied: the model's default Pacejka MF 5.2 set was used, which is a generic set and not a measurement of this car. The understeer gradient, the peak lateral acceleration, the tire envelopes and the axle that limits first are derived from it. Upload a .tir to replace them.";

/** What the badge says on hover: the same fact without the page tour. */
export const HANDLING_TIRE_SET_ASSUMED_REASON =
  "Computed from the model's default Pacejka MF 5.2 set, a generic set and not a measurement of this car.";

/** The same claim in one line, for the cards that only have room for a caption. */
export const HANDLING_TIRE_SET_ASSUMED_SHORT =
  "Derived from the model's default Pacejka MF 5.2 set, a generic set and not a measurement of this car.";

/**
 * The same words for a Plotly chart title, broken after the first clause. Plotly does not wrap a
 * title, and the handling grid gives a chart cell roughly half of the right column: at that width
 * the one-line caption ran off the plot and lost its last words. Same claim, one line break.
 */
export const HANDLING_TIRE_SET_ASSUMED_CAPTION_HTML =
  "Derived from the model's default Pacejka MF 5.2 set,<br>a generic set and not a measurement of this car.";

export interface TireOrigin {
  provenance: NumberProvenance;
  provenanceReason: string;
}

/**
 * Null when the page is sending its own coefficients: nothing is claimed about a set the visitor
 * supplied. An empty object counts as not supplied, because the route treats it the same way
 * (`if p_copy.get("tire_coeffs")` is false for `{}`, so the defaults are used).
 */
export function tireSetOrigin(
  tireCoeffs: Record<string, number> | null | undefined,
): TireOrigin | null {
  if (tireCoeffs && Object.keys(tireCoeffs).length > 0) return null;
  return { provenance: "ASSUMED_DEFAULT", provenanceReason: HANDLING_TIRE_SET_ASSUMED_REASON };
}
