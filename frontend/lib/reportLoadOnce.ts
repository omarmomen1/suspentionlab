/**
 * One create_from_run POST per run per page visit.
 *
 * /report loads a run by calling POST /api/v1/reports/create_from_run. That call
 * also writes the active run into the workspace context, which changes the page's
 * queryRunId and runs its load effect a second time: a second POST for the run that
 * was just created. Production logged both on 2026-12-08 (08:40:56Z and 08:40:57Z,
 * same report id), so the route is idempotent and the second request is only wasted,
 * not a second record - but a page that fires a write twice on every visit will do
 * it again after the next refactor.
 *
 * The guard is a plain object so the count can be asserted without a DOM. The page
 * keeps one in a ref, asks it before loading a run, and marks the run once the load
 * succeeded so a failed load can still be retried.
 */

export type RunLoadGuard = {
  /** True when this run was already loaded on this page visit, for any baseline. */
  hasRun: (runId: string) => boolean;
  /** Record that a report for this run (and baseline) was created. */
  mark: (runId: string, baselineId?: string | null) => void;
  /** The keys loaded so far, for tests and debugging. */
  loaded: () => string[];
};

export function runLoadKey(runId: string, baselineId?: string | null): string {
  return `${runId || ""}|${baselineId || ""}`;
}

export function createRunLoadGuard(): RunLoadGuard {
  const loaded = new Set<string>();
  return {
    hasRun(runId: string) {
      if (!runId) return false;
      for (const key of loaded) {
        if (key.split("|")[0] === runId) return true;
      }
      return false;
    },
    mark(runId: string, baselineId?: string | null) {
      const key = runLoadKey(runId, baselineId);
      if (key.split("|")[0]) loaded.add(key);
    },
    loaded() {
      return Array.from(loaded);
    },
  };
}
