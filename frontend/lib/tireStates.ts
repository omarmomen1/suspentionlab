/**
 * lib/tireStates.ts
 *
 * Which solver row the 4-corner tire panel shows, and why it is that row.
 *
 * The panel is headed with one lateral acceleration (TIRE_STATE_AY_G). It used to show
 * points[floor(n * 0.6)]: the row 60% of the way through whatever the solver returned.
 * The heading said 0.7 g while the numbers came from 0.7333 g on the default car, and the
 * gap is not stable, because the solver drops rows that do not converge, so 60% of a
 * shorter list lands somewhere else on the next car. The heading is the only place the
 * intent is written down and nothing on the page defines a "current" operating point, so
 * the lookup is what has to follow the heading.
 *
 * A row solved at the labelled ay is used untouched. When the sweep straddles that ay the
 * row is interpolated between the two that bracket it and the caller is told, because an
 * interpolated row is derived, not solved. When the sweep does not reach the ay at all,
 * nothing is shown: a nearest-row substitution would be the same defect with a smaller
 * offset.
 */

/** The lateral acceleration the 4-corner panel reports, in g. */
export const TIRE_STATE_AY_G = 0.7;

/** Solver ay values are rounded to 4 decimals, so an exact hit can differ in the last digit. */
const AY_TOLERANCE_G = 5e-4;

export type TireStateRow = Record<string, number>;

export type TireStateAtAy =
  | { kind: "row"; ay_g: number; row: TireStateRow }
  | { kind: "interpolated"; ay_g: number; row: TireStateRow; below_g: number; above_g: number }
  | { kind: "unreachable"; ay_g: number; min_g: number; max_g: number };

const AY_KEY = "ay_g";

/**
 * The solver row at `ay`, or the interpolation between the rows that bracket it.
 *
 * Only numeric fields present on both bracketing rows are interpolated; anything else is
 * taken from the lower row, and the returned kind says the row is derived.
 */
export function tireStateAtAy(
  points: readonly TireStateRow[] | null | undefined,
  ay: number = TIRE_STATE_AY_G,
): TireStateAtAy | null {
  const rows = (points ?? []).filter((p) => p && Number.isFinite(p[AY_KEY]));
  if (rows.length === 0) return null;

  const sorted = [...rows].sort((a, b) => a[AY_KEY] - b[AY_KEY]);
  const min_g = sorted[0][AY_KEY];
  const max_g = sorted[sorted.length - 1][AY_KEY];

  const exact = sorted.find((p) => Math.abs(p[AY_KEY] - ay) <= AY_TOLERANCE_G);
  if (exact) return { kind: "row", ay_g: exact[AY_KEY], row: exact };

  if (ay < min_g || ay > max_g) return { kind: "unreachable", ay_g: ay, min_g, max_g };

  let below = sorted[0];
  let above = sorted[sorted.length - 1];
  for (let i = 1; i < sorted.length; i += 1) {
    if (sorted[i][AY_KEY] >= ay) {
      above = sorted[i];
      below = sorted[i - 1];
      break;
    }
  }

  const span = above[AY_KEY] - below[AY_KEY];
  if (!(span > 0)) return { kind: "row", ay_g: below[AY_KEY], row: below };
  const t = (ay - below[AY_KEY]) / span;

  const row: TireStateRow = { ...below };
  for (const key of Object.keys(below)) {
    const lo = below[key];
    const hi = above[key];
    if (typeof lo === "number" && typeof hi === "number" && Number.isFinite(lo) && Number.isFinite(hi)) {
      row[key] = lo + (hi - lo) * t;
    }
  }
  row[AY_KEY] = ay;
  return { kind: "interpolated", ay_g: ay, row, below_g: below[AY_KEY], above_g: above[AY_KEY] };
}

/** The row to display, or null when the sweep has nothing to show at that ay. */
export function tireStateRow(state: TireStateAtAy | null | undefined): TireStateRow | null {
  if (!state) return null;
  return state.kind === "unreachable" ? null : state.row;
}
