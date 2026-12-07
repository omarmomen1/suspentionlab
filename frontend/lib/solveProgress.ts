/**
 * lib/solveProgress.ts — what a running solve can honestly tell the user.
 *
 * The API reports no progress: a solve is one request that returns when it is
 * done, and the page cannot see inside it. What the page does know is which
 * step of its own work is in flight, and how long it has been waiting. Before
 * this, the running state was a spinner and one unchanging line, so a solve
 * that took 4 seconds and one that took 100 seconds read identically
 * (measured on the Render production build, 2026-12-06).
 */

export type SolveStage = "request" | "job";

/** The stage labels name the step the page is actually on, not a guess at the server. */
export const SOLVE_STAGE_LABEL: Record<SolveStage, string> = {
  request: "Sending parameters to the solver",
  job: "Solver running on the server",
};

/** Elapsed time as m:ss, so a long wait is visibly long. */
export function formatElapsed(totalSeconds: number): string {
  const whole = Number.isFinite(totalSeconds) ? Math.max(0, Math.floor(totalSeconds)) : 0;
  const minutes = Math.floor(whole / 60);
  const seconds = whole % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

/** Seconds since the solve started, or 0 when no solve is running. */
export function solveElapsedSeconds(startedAt: number | null, now: number): number {
  if (startedAt == null || !Number.isFinite(startedAt) || !Number.isFinite(now)) return 0;
  return Math.max(0, (now - startedAt) / 1000);
}

/** One line naming the stage and the wait: "Solver running on the server · 0:24". */
export function solveProgressText(stage: SolveStage, elapsedSeconds: number): string {
  return `${SOLVE_STAGE_LABEL[stage]} · ${formatElapsed(elapsedSeconds)}`;
}

/** After this long, say plainly that nothing more will be reported until it returns. */
export const LONG_SOLVE_SECONDS = 15;

/**
 * A line for a solve that has outlasted the point where a user starts to wonder
 * whether the page is broken. It says what is true: the solver reports nothing
 * in between, and the charts appear when it returns.
 */
export function longSolveNote(elapsedSeconds: number): string | null {
  if (!(elapsedSeconds >= LONG_SOLVE_SECONDS)) return null;
  return "Still solving. The solver reports no progress while it runs; the charts appear when it returns.";
}

/**
 * Which stage a lap run is in, from the phase runLap14 reports. "running" is the
 * submit; "queued" and "polling" mean the API has accepted the run and the page
 * is waiting on the job.
 */
export function stageForLapPhase(phase: "running" | "queued" | "polling" | "retrying"): SolveStage {
  return phase === "running" ? "request" : "job";
}
