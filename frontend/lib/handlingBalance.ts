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

/**
 * The 1 G reading is never quoted bare. The number swings about threefold across plausible
 * roll-centre pairs, so the label always names the heights behind it: the model's canonical
 * defaults when no K&C table was supplied, and the user's own table when one was. This is the
 * approved wording for the defaulted case.
 */
export const KUS_AT_LIMIT_DEFAULT_RC_LABEL = "Understeer at 1 G, RC 0.05/0.06 m default";
export const KUS_AT_LIMIT_KC_LABEL = "Understeer at 1 G, RC from your K&C table";

/** True when the backend notice says the roll centre heights were defaulted (no K&C LUT). */
export function rcHeightsDefaulted(warnings: string[] | null | undefined): boolean {
  return (warnings ?? []).some((w) => /roll cent(er|re) heights defaulted/i.test(w));
}

/**
 * Label for the 1 G hero. There is deliberately no unqualified form: every caller gets a
 * label that names the roll-centre heights, so the number cannot be read as a property of
 * the car when it is a property of the assumed heights.
 */
export function kusAtLimitLabel(warnings: string[] | null | undefined): string {
  return rcHeightsDefaulted(warnings) ? KUS_AT_LIMIT_DEFAULT_RC_LABEL : KUS_AT_LIMIT_KC_LABEL;
}

/**
 * The label before any solve has returned a notice. No warnings exist yet, so nothing on the page
 * has read the heights behind the 1 G number and it cannot name a source. It names none of them
 * rather than guessing at one, and it still says which quantity is in doubt, because the rule above
 * is that the 1 G reading is never quoted bare.
 */
export const KUS_AT_LIMIT_UNSOLVED_LABEL = "Understeer at 1 G, RC not known yet";

/**
 * The 1 G label for the page. `hasResults` is whether a solve has returned a diagram; only then
 * does a warning list describe the heights behind the number, and only then may a source be named.
 * Once it has, this is exactly kusAtLimitLabel: the defaulted-versus-K&C choice is untouched.
 */
export function kusAtLimitHeroLabel(hasResults: boolean, warnings: string[] | null | undefined): string {
  return hasResults ? kusAtLimitLabel(warnings) : KUS_AT_LIMIT_UNSOLVED_LABEL;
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
