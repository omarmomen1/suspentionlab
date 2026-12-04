export interface CornerWarningSummary {
  /** First distinct warning lines, in order of first appearance. */
  shown: string[];
  /** Pareto-optimal points whose warning is NOT one of the shown lines. */
  remaining: number;
  /** All points that pin a bound. */
  total: number;
}

/**
 * The service emits one warning string per Pareto-optimal point that pins a
 * bound, and many points share a string. "N more" has to count the points the
 * shown lines do not already describe, not total minus the number of lines.
 */
export function summarizeCornerWarnings(warnings: string[], maxShown = 3): CornerWarningSummary {
  const shown = Array.from(new Set(warnings)).slice(0, maxShown);
  const covered = warnings.filter((w) => shown.includes(w)).length;
  return { shown, remaining: warnings.length - covered, total: warnings.length };
}
