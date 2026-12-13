/**
 * lib/aeroExtrapolation.ts
 *
 * The model is only defined above a front ride-height floor. A lap whose front ride height
 * goes under that floor is a lap the model was not set up for, and nothing on the page said
 * so; this turns the lap's own ride-height trace into the sentence that does.
 *
 * It says that and nothing more. The aero on this page is one constant CL/CD pair with the
 * ride-height sensitivity at zero (lap_sim.py, cl_rh_sens = 0.0, and the solver calls
 * downforce_front(v) with no ride height), so there is no ride-height-dependent downforce or
 * drag here to extrapolate. An earlier version of the sentence claimed the figures below the
 * floor were extrapolated, which is true of the ride-height-coupled map in
 * suspension_aero_coupling.py and false of this page.
 *
 * The floor is the same 20.0 mm the 14-DOF disclosure uses, so the two routes say the same
 * thing about the same limit.
 */

/** The front ride-height floor the model is only defined above, in mm. */
export const AERO_FLOOR_MM = 20.0;

export type AeroExtrapolation = {
  /** True when at least one sample of the lap is under the floor. */
  belowFloor: boolean;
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
  belowFloor: false,
  belowCount: 0,
  totalCount: 0,
  lowestMm: null,
  sentence: null,
};

/**
 * Reads the lap's front ride-height trace and reports how much of the lap sits under the floor
 * the model is only defined above.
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
    return { belowFloor: false, belowCount: 0, totalCount: values.length, lowestMm: lowest, sentence: null };
  }
  return {
    belowFloor: true,
    belowCount: below,
    totalCount: values.length,
    lowestMm: lowest,
    // Two claims, both checkable against the numbers beside it: how much of the front trace is
    // under the floor, and that 20.0 mm is the floor the model is only defined above. It makes
    // no claim about downforce or drag, because on this page neither depends on ride height.
    sentence:
      `${below} of ${values.length} front ride-height samples below the ${AERO_FLOOR_MM.toFixed(1)} mm floor, ` +
      `lowest ${lowest.toFixed(2)} mm. The model is only defined above that floor.`,
  };
}

