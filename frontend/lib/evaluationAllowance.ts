/**
 * lib/evaluationAllowance.ts — which allowance the evaluation page may show.
 *
 * A trial account carries two caps that both apply and are counted separately:
 *
 *  - the evaluation budget: `simulation_run_count` of `simulation_run_limit`, runs across the
 *    seven days, enforced by `TrialService.assert_trial_access` (403);
 *  - the plan's monthly meter: the plan's monthly ceiling, enforced by `assert_simulation_quota`
 *    (402). TRIAL has no entry of its own, so its monthly ceiling is the FREE 50.
 *
 * They drift. The monthly meter resets on the 1st while the evaluation budget does not, and a route
 * that debits the monthly meter without the evaluation budget pushes the other way. The page used
 * to show the evaluation budget unconditionally, so on an account where the monthly meter had run
 * ahead it offered runs the solver refused on the first press - measured on the deployed build,
 * 15 Dec 2026: "10 / 50 left" on the page, "Monthly simulation quota reached (50/50 on the TRIAL
 * plan for 2026-12)" from the solver, same account, same minute.
 *
 * So the page shows the smaller of the two and says which one it is. The server decides which is
 * smaller (it has both counters); this only reads that answer and, against an API that predates it,
 * falls back to the evaluation budget that API does report.
 */

export interface AllowanceSummary {
  binding: "trial" | "monthly";
  remaining: number;
  limit: number;
  trial?: { used: number; limit: number; remaining: number };
  monthly?: { used: number | null; limit: number; remaining: number | null; month: string };
}

export interface TrialAllowanceFields {
  simulation_run_count?: number | null;
  simulation_run_limit?: number | null;
  allowance?: AllowanceSummary | null;
}

export interface DisplayedAllowance {
  /** Runs left under the cap that will refuse first. */
  remaining: number;
  /** That cap's ceiling. */
  limit: number;
  cap: "trial" | "monthly";
  /** Plain name for the sentence beside the number. */
  capLabel: string;
}

export function displayedAllowance(trial: TrialAllowanceFields | null | undefined): DisplayedAllowance {
  const summary = trial?.allowance;
  if (
    summary &&
    typeof summary.remaining === "number" &&
    typeof summary.limit === "number" &&
    (summary.binding === "trial" || summary.binding === "monthly")
  ) {
    const cap = summary.binding;
    return {
      remaining: Math.max(0, summary.remaining),
      limit: summary.limit,
      cap,
      capLabel: cap === "monthly" ? "monthly limit" : "evaluation budget",
    };
  }
  // An API that predates the summary: fall back to the evaluation budget it does report.
  const used = trial?.simulation_run_count ?? 0;
  const limit = trial?.simulation_run_limit ?? 50;
  return {
    remaining: Math.max(0, limit - used),
    limit,
    cap: "trial",
    capLabel: "evaluation budget",
  };
}

/** "0 / 50 · monthly limit" — the number, and the cap it belongs to when it is not the budget. */
export function allowanceText(allowance: DisplayedAllowance): string {
  const suffix = allowance.cap === "monthly" ? " · monthly limit" : "";
  return `${allowance.remaining} / ${allowance.limit}${suffix}`;
}
