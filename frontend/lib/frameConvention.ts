/**
 * The coordinate frame the solver works in, in one place.
 *
 * Every surface that shows a solver output states this, so an engineer reading a
 * yaw rate or a lateral acceleration knows which way is positive without having
 * to ask. It is ISO 8855, and it is stated here rather than in a footer because
 * the point is to be findable.
 *
 * Imported telemetry is a different case: the frame is whatever the file states,
 * and a file that states nothing is not labelled with a standard. See
 * TELEMETRY_FRAME_UNVERIFIED.
 */
export const SOLVER_FRAME_NOTE =
  "ISO 8855: x forward, y left, z up; yaw positive counter-clockwise";

export const TELEMETRY_FRAME_UNVERIFIED =
  "the file's own convention, not verified";

/**
 * What to print for an imported file's frame, from what the parser recorded.
 * A file whose axes nobody read names no standard.
 */
export function frameLabelFor(frame?: { stated?: string; conversion_applied?: string | null } | null): string {
  if (!frame || !frame.stated || frame.stated === "not stated by the file") return TELEMETRY_FRAME_UNVERIFIED;
  if (frame.conversion_applied) return `file stated ${frame.stated}; converted to ISO 8855 on import`;
  return `file stated ${frame.stated}; no conversion applied`;
}
