/**
 * The handling model wants a spring rate at the wheel. What an engineer types is the rate
 * at the spring seat, and the two differ by the motion ratio squared.
 *
 * `lap_engine._wheel_rates` already does it this way (`k_spring * mr * mr`), and the
 * presets name their field `spring_rate_front_n_per_m` with the seat rate in it. The
 * handling page passed the seat rate straight through, so a 30000 N/m seat rate was used
 * as a 30000 N/m wheel rate: for a motion ratio of 0.6 that is 2.8 times too stiff, and
 * the roll stiffness split the page displays was computed from it.
 *
 * There is no default motion ratio here. A case without one has no wheel rate, and the
 * page says so rather than inventing a number.
 */

export function wheelRateFromSeatRate(
  seatRate: number | null | undefined,
  motionRatio: number | null | undefined,
): number | null {
  if (typeof seatRate !== "number" || !Number.isFinite(seatRate) || seatRate <= 0) return null;
  if (typeof motionRatio !== "number" || !Number.isFinite(motionRatio) || motionRatio <= 0) return null;
  return seatRate * motionRatio * motionRatio;
}

export type SpringRateReading = {
  seatRate: number;
  motionRatio: number;
  wheelRate: number;
  label: string;
};

/** One string that can never show the wheel rate without the motion ratio it came from. */
export function springRateReading(
  seatRate: number | null | undefined,
  motionRatio: number | null | undefined,
  corner: "front" | "rear",
): SpringRateReading | null {
  const wheelRate = wheelRateFromSeatRate(seatRate, motionRatio);
  if (wheelRate == null || typeof seatRate !== "number" || typeof motionRatio !== "number") return null;
  return {
    seatRate,
    motionRatio,
    wheelRate,
    label:
      `${corner} ${seatRate.toFixed(0)} N/m at the seat x MR ${motionRatio.toFixed(3)}` +
      ` = ${wheelRate.toFixed(0)} N/m at the wheel`,
  };
}

/** Why the page cannot compute a wheel rate for this case. Null when it can. */
export function springRateRefusal(
  seatRate: number | null | undefined,
  motionRatio: number | null | undefined,
  corner: "front" | "rear",
): string | null {
  const wheelRate = wheelRateFromSeatRate(seatRate, motionRatio);
  if (wheelRate != null) return null;
  if (typeof motionRatio !== "number" || !Number.isFinite(motionRatio) || motionRatio <= 0) {
    return `the ${corner} motion ratio is not supplied, so the ${corner} spring-seat rate cannot be converted to a wheel rate`;
  }
  return `the ${corner} spring-seat rate must be a positive number`;
}
