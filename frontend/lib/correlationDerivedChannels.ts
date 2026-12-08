/**
 * Channels the correlation page builds in the browser instead of reading from the
 * upload. They are sent to the backend as if measured, so the page has to say so
 * wherever a comparison against them is shown.
 */
export const DERIVED_VERT_G =
  "Not in your file. Built in the browser by double-differentiating damper_fl travel, clamped to plus or minus 4 g. It is not an accelerometer reading.";
export const DERIVED_RH_FL =
  "Not in your file. Copied from damper_fl, so it is damper travel, not a ride-height reading.";

export interface DerivedChannel {
  key: string;
  note: string;
}

export function derivedChannelList(derived: Record<string, string> | null | undefined): DerivedChannel[] {
  return Object.entries(derived ?? {}).map(([key, note]) => ({ key, note }));
}

/** True when a comparison channel is one of the derived inputs. */
export function isDerivedChannel(key: string | undefined, derived: Record<string, string> | null | undefined): boolean {
  return !!key && !!derived && Object.prototype.hasOwnProperty.call(derived, key);
}

/**
 * A synthesized channel is never scored. An R-squared between a browser-derived proxy
 * and a model run says nothing about the vehicle, so the page states what was compared
 * instead of printing the statistic.
 */
export const DERIVED_SCORE_HEADLINE =
  "Vertical G was derived from damper travel in this file, not measured. The model output is a quarter-car run on a synthetic 1.8 Hz sine road, so R-squared compares those two signals, not the car.";

export const DERIVED_SCORE_CLIPPED =
  "The derived trace also clips: it saturates at the plus or minus 4 g rail, so part of it is a clamp, not a signal.";

export const NO_MEASURED_VERTICAL_G = "Not scored: this file has no measured vertical G channel";

/** Note to show in place of any score for a derived channel, or null when the channel was measured. */
export function derivedChannelScoreNote(
  key: string | undefined,
  derived: Record<string, string> | null | undefined,
  clipped = false,
): string | null {
  if (!isDerivedChannel(key, derived)) return null;
  if (key !== "vert_g") return `Not scored: ${key} was derived in the browser, not measured in your file.`;
  return clipped ? `${DERIVED_SCORE_HEADLINE} ${DERIVED_SCORE_CLIPPED}` : DERIVED_SCORE_HEADLINE;
}
