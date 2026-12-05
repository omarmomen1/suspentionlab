/**
 * Three states for a model comparison, not two:
 *  - no_data: nothing has been run
 *  - not_scored: the run came back but no channel could be scored (missing, flat, or
 *    not modelled). This is not a failed fit.
 *  - below_bar / good: something was scored, against the 0.70 acceptance threshold.
 */
export const R2_ACCEPTANCE = 0.7;

export type ScoreState = "no_data" | "not_scored" | "below_bar" | "good";

export function correlationScoreState(
  data: { channels?: unknown[] | null } | null | undefined,
  activeR2: number,
): ScoreState {
  if (!data) return "no_data";
  if (!Array.isArray(data.channels) || data.channels.length === 0) return "not_scored";
  return Number.isFinite(activeR2) && activeR2 >= R2_ACCEPTANCE ? "good" : "below_bar";
}
