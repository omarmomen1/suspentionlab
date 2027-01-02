/**
 * A run that never started is not a failed analysis.
 *
 * On 2 January the audit found the same defect three times on the live app: the plan's
 * concurrency limit refused a run before it began, and the page rendered that refusal as
 * VERDICT FAILED with "Simulation Error". /durability went WORKING for twenty seconds and then
 * flipped to FAILED with "Analysis failed" while nothing had been analysed at all. The alert text
 * was correct every time; the verdict pill was the lie.
 *
 * The server already distinguishes the two cases: a concurrency refusal is a 429 whose sentence
 * says the run was not started. That is the only signal used here, so a genuine failure that
 * happens to mention a limit is not swallowed.
 */

const NOT_STARTED = /was not started|Concurrency limit reached|still finishing/i;

function statusOf(error: unknown): number | null {
  if (typeof error === "object" && error !== null) {
    const status = (error as { status?: unknown }).status;
    if (typeof status === "number") return status;
  }
  return null;
}

function textOf(error: unknown): string {
  if (typeof error === "string") return error;
  const message = (error as { message?: unknown } | null)?.message;
  return typeof message === "string" ? message : "";
}

/** True when the server refused to start the run rather than running it and failing. */
export function runWasNotStarted(error: unknown): boolean {
  if (!error) return false;
  const status = statusOf(error);
  const text = textOf(error);
  if (status !== null && status !== 429) return false;
  return NOT_STARTED.test(text);
}

/** The verdict a page should show: a refusal leaves the verdict alone rather than failing it. */
export function verdictStatusFor(error: unknown): "FAILED" | "NOT_RUN" {
  return runWasNotStarted(error) ? "NOT_RUN" : "FAILED";
}
