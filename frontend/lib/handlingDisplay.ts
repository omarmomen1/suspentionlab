/**
 * How the handling page turns solver output into what a reader sees.
 *
 * Two things were wrong here. The 4-corner tire panel multiplied the axle utilization by
 * hardcoded factors - 0.75 front left, 1.15 front right, 0.78 rear left, 1.08 rear right -
 * and printed the result as that wheel's utilization, so three of the four numbers on screen
 * were the solver's number times a constant that nothing justified. And a real setup delta
 * of 0.003 deg/g printed with two decimals as "+0.00 deg/g", which reads as "the anti-roll
 * bar did nothing".
 *
 * The solver now reports |Fy| / Fz per wheel (handling_analysis.HandlingDiagramPoint), and
 * this module displays exactly that, with a dash when a point does not carry it. No factor,
 * no invented tier word.
 */

export type CornerUtilisation = {
  fl: number | null;
  fr: number | null;
  rl: number | null;
  rr: number | null;
};

function finiteOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** Per-wheel utilization exactly as the solver reported it, or null where it reported none. */
export function cornerUtilisation(point: Record<string, unknown> | null | undefined): CornerUtilisation {
  return {
    fl: finiteOrNull(point?.mu_util_fl),
    fr: finiteOrNull(point?.mu_util_fr),
    rl: finiteOrNull(point?.mu_util_rl),
    rr: finiteOrNull(point?.mu_util_rr),
  };
}

/** Two decimals, the precision the solver rounds to. A missing value is a dash, never a zero. */
export function formatUtilisation(value: number | null): string {
  return value === null ? "—" : value.toFixed(2);
}

/**
 * A signed delta with enough significant figures that a real change never reads as zero.
 * Mirrors suspensionlab.physics.handling_analysis.format_measured_delta so the page and the
 * narrative text cannot disagree about the same number.
 */
export function formatSignedDelta(value: number, unit: string): string {
  let text: string;
  if (!Number.isFinite(value)) {
    text = "—";
  } else if (value === 0) {
    text = "0.00";
  } else if (Math.abs(value) >= 0.01) {
    text = `${value > 0 ? "+" : ""}${value.toFixed(2)}`;
  } else if (Math.abs(value) >= 0.0005) {
    text = `${value > 0 ? "+" : ""}${value.toFixed(3)}`;
  } else {
    text = `${value > 0 ? "+" : "-"}<0.001`;
  }
  return `${text} ${unit}`.trim();
}

/**
 * Axis titles that say what the series actually is. The steering plots draw the road-wheel
 * steer angle (handling_analysis: delta_steer_deg = ackermann + alpha_f - alpha_r), not the
 * angle at the rim.
 */
/**
 * The yaw-response chart's steer series is the same road-wheel angle, applied at the front
 * wheels by the scenario (steer_amplitude_deg, default 3 deg), not an angle at the rim. The
 * chart used to call it "Steer Input" in both its title and its legend.
 */
export const ROAD_WHEEL_STEER_TITLE = "Yaw Response Transient vs Road-Wheel Steer";
export const ROAD_WHEEL_STEER_SERIES_LABEL = "Road-Wheel Steer (deg)";

export const HANDLING_AXIS_LABELS = {
  steerVsAy: "Road-Wheel Steer Angle (deg)",
  steerComparison: "Road-Wheel Steer Angle (deg)",
  ayG: "Lateral Accel Ay (G)",
} as const;

/**
 * The y-axis config for a steering plot. The series is delta_steer_deg, the road-wheel steer
 * angle (Ackermann angle plus front minus rear slip angle), not the angle at the rim, so the
 * title says road-wheel. Built here so the label a chart shows is the label under test.
 */
export function steerAngleAxis(base: Record<string, unknown>) {
  return {
    ...base,
    title: { text: HANDLING_AXIS_LABELS.steerVsAy, font: { color: "#777", size: 10 } },
  };
}
