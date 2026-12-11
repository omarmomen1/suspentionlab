/**
 * What a solver page says after a solve it did not get.
 *
 * The handling page used to print whatever the API client threw. handlingPost built that string itself,
 * `API 403 Forbidden: <body>`, and sliced the body at 300 characters, so a spent trial reached the
 * banner as a truncated JSON object: `{"detail":{"error":"TRIAL_LIMIT_EXCEEDED","limit_type":"SIM…
 * A person reading that cannot tell a spent budget from a broken solver, and the page had no quota
 * branch at all.
 *
 * The refusal is not a status code to guess at. `TrialLimitExceededException` answers 403 with a
 * detail document that names itself (`error: "TRIAL_LIMIT_EXCEEDED"`, `limit_type`, `current_usage`),
 * and lib/apiProblem.ts already reads it: this module only decides which of its sentences the
 * pages show, so the same refusal reads the same way wherever it is refused.
 */
import {
  asProblem,
  isTrialBudgetProblem,
  problemFromThrown,
  trialBudgetHeading,
  trialBudgetSentence,
  type ApiProblem,
} from "./apiProblem";

/** The strip's state. "refused" keeps the problem, so the banner can quote the server's counts. */
export type SolveStatus =
  | { state: "idle" }
  | { state: "solving" }
  | { state: "solved" }
  | { state: "refused"; problem: ApiProblem };

export interface RefusalCopy {
  heading: string;
  sentence: string;
}

const GENERIC_HEADING = "The solve did not run";

/**
 * A leading `API <status> <text>: `, a JSON body and an HTML error page are transport, not a
 * sentence. A 403 from a proxy or a 500 from a crashed container arrives as markup, and printing
 * "<html>oops" in a red banner is the same defect as printing the JSON.
 */
function readable(message: string, fallback: string): string {
  const trimmed = message.trim();
  const withoutPrefix = trimmed.replace(/^API\s+\d{3}\b[^:]*:\s*/, "").trim();
  if (!withoutPrefix) return fallback;
  if (withoutPrefix.startsWith("{") || withoutPrefix.startsWith("<")) return fallback;
  // A document embedded behind a page's own prefix ("Lap simulation failed: {\"error\":...}") is
  // still transport. There is no sentence to recover from it, so the caller's sentence stands in.
  if (withoutPrefix.includes('{"')) return fallback;
  return withoutPrefix;
}

/**
 * The failure as a thrown value, whether it arrived as an ApiProblem carried on the error (the
 * handling client now attaches one) or as the old `API <status> ...: <body>` string.
 */
export function problemOf(err: unknown, fallback: string): ApiProblem {
  const carried = (err as { problem?: unknown } | null | undefined)?.problem;
  if (carried && typeof carried === "object") {
    const problem = asProblem(carried);
    if (problem) return problem;
  }
  if (err instanceof Error) return problemFromThrown(err, fallback);
  // A problem kept in state is a plain object, not a thrown value: read it as one.
  const bare = asProblem(err);
  if (bare && bare.message) return bare;
  return problemFromThrown(err, fallback);
}

/**
 * The heading and the sentence for a failed solve.
 *
 * A spent trial gets the budget's own words, which carry the account's counts and say that signing
 * in again does not refill them. Everything else gets the server's message when it sent one a person
 * can read, and the caller's fallback when it only sent transport.
 */
export function refusalCopy(err: unknown, fallback = "The solve did not run."): RefusalCopy {
  const problem = problemOf(err, fallback);
  if (isTrialBudgetProblem(problem) && problem.trialBudget) {
    return { heading: trialBudgetHeading(problem.trialBudget), sentence: trialBudgetSentence(problem.trialBudget) };
  }
  return { heading: GENERIC_HEADING, sentence: readable(problem.message, fallback) };
}

/**
 * What the numbers on screen are, after a solve that did not succeed.
 *
 * The page keeps the last run's results rather than blanking them: they are real numbers from a real
 * solve, and the person may be reading them. What they are not is this run's, so the banner says so
 * in the same words the rest of the app uses for a spent budget.
 */
export function staleResultsSentence(hasResults: boolean): string {
  return hasResults
    ? "The values on this page are from the last run, not a new one."
    : "Nothing on this page came from this attempt.";
}
