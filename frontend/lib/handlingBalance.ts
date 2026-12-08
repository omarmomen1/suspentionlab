/**
 * Understeer near the limit, and the front-bar step comparison.
 *
 * The solver's headline Kus (kus_linear_deg_per_g) is the mean over 0.08 to 0.35 G, the range
 * where an anti-roll bar barely acts. Roll stiffness distribution shows in Kus as lateral
 * acceleration rises, so a headline that is only that mean cannot show what the bar does.
 * These helpers read Kus at a stated acceleration off the diagram points and set two solves of
 * the same car side by side.
 */

export interface KusPoint {
  ay_g: number;
  kus_deg_per_g: number;
}

/** The lateral acceleration the page quotes beside the low-G mean. */
export const KUS_LIMIT_READING_G = 1.0;

/** Front bar change the comparison card applies, Nm/rad. Nothing else is changed. */
export const BAR_STEP_NM_PER_RAD = 15000;

export const KUS_MEAN_LABEL = "Understeer, 0.08-0.35 G mean";
export const KUS_AT_LIMIT_LABEL = "Understeer at 1 G";

/**
 * The same reading while the solve runs on defaulted roll centre heights. Until a K&C LUT
 * supplies a K&C table, the 1 G number inherits the model's canonical default kinematics, whose
 * static roll centre heights are 0.05 m front / 0.06 m rear, so the label says so
 * where the number is quoted instead of leaving it to the notice above the panel.
 */
export const KUS_AT_LIMIT_DEFAULT_RC_LABEL = "Understeer at 1 G, default RC";

/** True when the backend notice says the roll centre heights were defaulted (no K&C LUT). */
export function rcHeightsDefaulted(warnings: string[] | null | undefined): boolean {
  return (warnings ?? []).some((w) => /roll cent(er|re) heights defaulted/i.test(w));
}

/** Label for the 1 G hero, qualified only when the heights behind that number were defaulted. */
export function kusAtLimitLabel(warnings: string[] | null | undefined): string {
  return rcHeightsDefaulted(warnings) ? KUS_AT_LIMIT_DEFAULT_RC_LABEL : KUS_AT_LIMIT_LABEL;
}

export const KUS_DASH_REASON =
  "A dash means this car reaches its limit below 1 G, so the sweep has no point at 1 G to read.";

export const BAR_STEP_LESSON =
  "The mean covers the range where the bar barely acts. Near the limit it does.";

export const KUS_TIRE_CAVEAT =
  "How large the effect is at high G follows the tyre model's load sensitivity, which is not validated against measured tyre data.";

/**
 * Kus at lateral acceleration g, linearly interpolated between the two diagram points that
 * bracket it. Null when g lies outside the swept range (the car saturates first, or too few
 * points), never an extrapolation.
 */
export function kusAtG(points: KusPoint[] | null | undefined, g: number): number | null {
  if (!points || points.length < 2) return null;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1];
    const b = points[i];
    if (a.ay_g <= g && g <= b.ay_g) {
      const span = b.ay_g - a.ay_g;
      const t = span > 0 ? (g - a.ay_g) / span : 0;
      return a.kus_deg_per_g + t * (b.kus_deg_per_g - a.kus_deg_per_g);
    }
  }
  return null;
}

export interface BarStepRow {
  key: "kus_mean" | "kus_limit" | "peak_grip";
  label: string;
  unit: string;
  decimals: number;
  before: number | null;
  after: number | null;
  change: number | null;
}

interface DiagramLike {
  kus_linear_deg_per_g?: number;
  ay_peak_g?: number;
  points?: KusPoint[];
}

function row(
  key: BarStepRow["key"],
  label: string,
  unit: string,
  decimals: number,
  before: number | null | undefined,
  after: number | null | undefined,
): BarStepRow {
  const b = before ?? null;
  const a = after ?? null;
  return { key, label, unit, decimals, before: b, after: a, change: b == null || a == null ? null : a - b };
}

/** The three rows of the comparison card, from two diagrams of the same car with only the bar changed. */
export function barStepRows(before: DiagramLike, after: DiagramLike): BarStepRow[] {
  return [
    row("kus_mean", "Kus, 0.08-0.35 G mean", "deg/G", 3, before.kus_linear_deg_per_g, after.kus_linear_deg_per_g),
    row("kus_limit", "Kus at 1 G", "deg/G", 3, kusAtG(before.points, KUS_LIMIT_READING_G), kusAtG(after.points, KUS_LIMIT_READING_G)),
    row("peak_grip", "Peak lateral grip", "G", 3, before.ay_peak_g, after.ay_peak_g),
  ];
}
