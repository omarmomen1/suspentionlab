/**
 * lib/aeroExtrapolation.ts
 *
 * The Studio lap page shows downforce and drag for the whole lap. The aero map those figures
 * come from is only defined down to a floor, and on a lap whose front ride height goes under
 * it the figures below the floor are extrapolation rather than the map. Nothing on the page
 * said so; this turns the lap's own ride-height trace into the sentence that does.
 *
 * The floor is the same 20.0 mm the 14-DOF disclosure uses, so the two routes say the same
 * thing about the same limit.
 */

/** Front ride height below which the aero map is extrapolated, in mm. */
export const AERO_FLOOR_MM = 20.0;

export type AeroExtrapolation = {
  /** True when at least one sample of the lap is under the floor. */
  extrapolated: boolean;
  /** How many samples are under the floor. */
  belowCount: number;
  /** How many samples the trace has. */
  totalCount: number;
  /** The lowest front ride height on the lap, in mm, or null when there is no trace. */
  lowestMm: number | null;
  /** The sentence to show, or null when there is nothing to disclose. */
  sentence: string | null;
};

const EMPTY: AeroExtrapolation = {
  extrapolated: false,
  belowCount: 0,
  totalCount: 0,
  lowestMm: null,
  sentence: null,
};

/**
 * Reads the lap's front ride-height trace and reports whether the aero figures for that lap
 * include extrapolation below the map's floor.
 *
 * A lap with no trace reports nothing rather than a clean bill: an absent trace is not
 * evidence that the car stayed above the floor.
 */
export function aeroExtrapolation(frontRideHeightMm: readonly number[] | undefined | null): AeroExtrapolation {
  if (!Array.isArray(frontRideHeightMm) || frontRideHeightMm.length === 0) return EMPTY;
  const values = frontRideHeightMm.filter((v) => typeof v === "number" && Number.isFinite(v));
  if (values.length === 0) return EMPTY;

  let below = 0;
  let lowest = values[0];
  for (const v of values) {
    if (v < AERO_FLOOR_MM) below += 1;
    if (v < lowest) lowest = v;
  }
  if (below === 0) {
    return { extrapolated: false, belowCount: 0, totalCount: values.length, lowestMm: lowest, sentence: null };
  }
  return {
    extrapolated: true,
    belowCount: below,
    totalCount: values.length,
    lowestMm: lowest,
    sentence:
      `${below} of ${values.length} samples below the ${AERO_FLOOR_MM.toFixed(1)} mm floor, ` +
      `lowest ${lowest.toFixed(2)} mm. Downforce and drag below that floor are extrapolated, not measured.`,
  };
}

/** The chip shown beside the existing simulation-only chip when the lap extrapolates. */
export const AERO_EXTRAPOLATED_CHIP = "AERO EXTRAPOLATED";
