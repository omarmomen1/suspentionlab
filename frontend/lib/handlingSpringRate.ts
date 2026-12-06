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
 * A motion ratio is computable from suspension hardpoints, and the handling page has none:
 * the workspace vehicle carries mass, wheelbase, track and CG height only. So a case with
 * no motion ratio falls back to a class-typical value that is labelled as an assumption on
 * screen and can be overridden, rather than a blank field or a silent number.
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

/**
 * Class-typical motion ratio for a road or race car with inboard springs. Used only when
 * nothing better exists: no hardpoints in the workspace, and nothing typed. It is shown as
 * an assumption wherever it is used, never as a measurement.
 */
export const CLASS_TYPICAL_MOTION_RATIO = 0.7;

export type MotionRatioSource = "entered" | "computed" | "assumed";

export type ResolvedMotionRatio = { value: number; source: MotionRatioSource };

/** Typed beats computed beats assumed. A blank page is not an option, and neither is a silent number. */
export function resolveMotionRatio(
  entered: number | null | undefined,
  computed?: number | null,
): ResolvedMotionRatio {
  if (typeof entered === "number" && Number.isFinite(entered) && entered > 0) {
    return { value: entered, source: "entered" };
  }
  if (typeof computed === "number" && Number.isFinite(computed) && computed > 0) {
    return { value: computed, source: "computed" };
  }
  return { value: CLASS_TYPICAL_MOTION_RATIO, source: "assumed" };
}

/** The words shown beside the number, so an assumption can never read as a measurement. */
export function motionRatioNote(r: ResolvedMotionRatio): string {
  if (r.source === "entered") return `motion ratio ${r.value.toFixed(3)}, entered`;
  if (r.source === "computed") return `motion ratio ${r.value.toFixed(3)}, computed from hardpoints`;
  return `motion ratio ${r.value.toFixed(3)}, assumed class-typical: this workspace carries no spring or damper geometry`;
}

/**
 * One line naming every motion ratio the run assumed, for the report, the export and the page
 * banner. Empty when both corners carry a number the engineer supplied.
 */
export function motionRatioAssumptionNotice(
  front: ResolvedMotionRatio,
  rear: ResolvedMotionRatio,
): string | null {
  const assumed: string[] = [];
  if (front.source === "assumed") assumed.push(`front ${front.value.toFixed(3)}`);
  if (rear.source === "assumed") assumed.push(`rear ${rear.value.toFixed(3)}`);
  if (assumed.length === 0) return null;
  return (
    `motion ratio assumed class-typical (${assumed.join(", ")}): this workspace carries no spring or damper geometry, ` +
    `so the wheel rates and the roll split come from an assumption, not from a measurement or a linkage solve`
  );
}
