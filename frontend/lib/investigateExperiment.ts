/**
 * The variables /investigate offers for a quarter-car experiment, and the rule that
 * every one of them has to be something the solver can actually receive.
 *
 * The page used to offer "Front static ride height" next to the rear damping and the
 * rear spring: a slider with a baseline, a "+42.9% vs baseline" delta and an
 * out-of-range warning, whose value was never sent. A quarter-car run has no
 * ride-height input at all, so the control could only mislead - moving it changed
 * nothing in the solve, while the page looked as if it had.
 *
 * Keep this list and the payload fields in step: `variablesWithoutSolverInput` is
 * asserted empty by tests/investigateExperiment.test.ts, so adding a control that the
 * model cannot take fails the build instead of shipping.
 */

export interface InvestigateVariable {
  /** Stable id used by the page for the slider test id and the reset path. */
  id: "rear_lsc" | "rear_spring";
  /** What the numbers panel calls it. */
  label: string;
  unit: string;
  /** The quarter-car request field this control ends up in. */
  payloadField: QuarterCarInputField;
}

/** The fields a POST /api/v1/simulate quarter-car body can carry. */
export type QuarterCarInputField = "k_s" | "c" | "m_s" | "m_u" | "k_t" | "MR" | "c_t";

export const QUARTER_CAR_INPUT_FIELDS: readonly QuarterCarInputField[] = [
  "k_s",
  "c",
  "m_s",
  "m_u",
  "k_t",
  "MR",
  "c_t",
];

export const INVESTIGATE_VARIABLES: readonly InvestigateVariable[] = [
  { id: "rear_lsc", label: "Rear low-speed damping", unit: "Ns/m", payloadField: "c" },
  { id: "rear_spring", label: "Rear spring stiffness", unit: "N/m", payloadField: "k_s" },
];

/** The sentence the panel shows so a missing ride-height control is explained. */
export const NO_RIDE_HEIGHT_NOTE =
  "The quarter-car model has no ride-height input: ride height does not change this run, so it is not offered as a variable.";

/** Empty in a correct tree. A non-empty result is a control that lies. */
export function variablesWithoutSolverInput(): InvestigateVariable[] {
  return INVESTIGATE_VARIABLES.filter((v) => !QUARTER_CAR_INPUT_FIELDS.includes(v.payloadField));
}
