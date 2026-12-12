/**
 * The run a page is holding.
 *
 * The workspace remembers the run it last loaded (`simulation.activeRunId`) in localStorage, and
 * that memory outlives the run. A trial reset deletes the account's rows and re-seeds one run under
 * a fresh label (`scripts/reset_trial.py` -> `TrialService.reset_trial_organization`), so the next
 * page load reads a remembered id that the database no longer has. On the 13 Dec build the landing
 * page printed one of those: the evidence graph said `SimulationRun:RUN-E7A13738 does not exist in
 * the authoritative database` while the card beside it claimed a converged solve for the same id,
 * and the artifact it actually held was RUN-208D3621.
 *
 * The rule these helpers implement: a surface shows a run only when the registry it just fetched
 * lists that run. A remembered id the registry does not return is not a run this page holds, and
 * the caller says there is none rather than printing it.
 */

/** One row of `GET /api/v1/runs`. Only the fields a landing surface reads. */
export interface RunListEntry {
  label: string;
  title?: string | null;
  simulation_type?: string | null;
  result_hash?: string | null;
  created_at?: string | null;
  /** Wall-clock solve time the run recorded, when it recorded one. Null is "not reported". */
  compute_seconds?: number | null;
}

/** Rows with a usable label. A row without one cannot name a run. */
export function listedRuns(runs: RunListEntry[] | null | undefined): RunListEntry[] {
  if (!Array.isArray(runs)) return [];
  return runs.filter(
    (run): run is RunListEntry =>
      !!run && typeof run.label === "string" && run.label.trim() !== ""
  );
}

/**
 * The run this page holds: the workspace's own run when the registry lists it, otherwise the newest
 * artifact the page actually received, otherwise none.
 *
 * Falling back to the newest artifact is deliberate. The card and the artifact list are one card
 * apart on the same page, and naming the same run in both is the only way they cannot disagree.
 */
export function heldRun(
  activeRunId: string | null | undefined,
  runs: RunListEntry[] | null | undefined
): RunListEntry | null {
  const list = listedRuns(runs);
  const remembered = (activeRunId ?? "").trim();
  if (remembered) {
    const own = list.find((run) => run.label === remembered);
    if (own) return own;
  }
  return list[0] ?? null;
}

/**
 * True when the workspace remembers a run the registry did not return.
 *
 * Call this only once the registry has answered: an empty list before the fetch lands would call
 * every remembered run missing.
 */
export function rememberedRunIsMissing(
  activeRunId: string | null | undefined,
  runs: RunListEntry[] | null | undefined
): boolean {
  const remembered = (activeRunId ?? "").trim();
  if (!remembered) return false;
  return !listedRuns(runs).some((run) => run.label === remembered);
}

/**
 * What a failed confirmation of a remembered run id means.
 *
 * Only a 404 is evidence that the run is gone: the registry answered, and the answer was "I do not
 * have it". A timeout, a 5xx or a dropped connection is evidence about the network, not about the
 * run, and clearing the workspace on one of those would delete a real run's id the next time the
 * free instance is asleep.
 */
export function runCheckFailure(err: unknown): "missing" | "unverified" {
  const status = (err as { status?: unknown } | null | undefined)?.status;
  return status === 404 ? "missing" : "unverified";
}
