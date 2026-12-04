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
