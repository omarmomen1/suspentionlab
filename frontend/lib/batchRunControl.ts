/**
 * Control for the two pages where one click spends a whole batch of solver runs:
 * /optimize (a grid-search Pareto sweep) and /compare (an A/B deep comparison).
 *
 * Nothing in here starts work on its own. A page asks the guard before it calls
 * the API, so a page that has not been asked to run spends nothing. This is the
 * same idea as `solveSchedule` (the mount/debounce policy used by /handling,
 * /setup-sensitivity and /kinematics): one table saying what a page may do
 * without the user asking, and a small module that enforces it.
 *
 * Two jobs:
 *  - a guard, so a batch cannot start while another is in flight, or again
 *    inside a short cooldown after it finishes. A double click used to buy two
 *    sweeps.
 *  - a small localStorage cache, so the last result survives a navigation and
 *    the page still shows numbers now that it no longer runs on mount.
 */

/** The subset of localStorage this module needs, so tests can pass a fake. */
export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/**
 * What each batch page may do without an explicit Run. Kept next to the guard
 * so the two pages read as one policy rather than two local decisions.
 *
 * `cooldownMs` is the wait after a run finishes. The sweep gets one because a
 * single sweep can spend a day of the deployment's CPU allowance; the A/B
 * comparison does not, because it is two solves and a preset click should run
 * immediately.
 */
export const batchRunPolicy = {
  optimize: { cooldownMs: 15_000 },
  compare: { cooldownMs: 0 },
} as const;

export type BatchPage = keyof typeof batchRunPolicy;

export type StartRefusal = {
  ok: false;
  /** "running": a batch is in flight. "cooldown": one just finished. */
  reason: "running" | "cooldown";
  /** Milliseconds until another start may succeed. 0 when the wait is the run itself. */
  retryInMs: number;
};

export type StartDecision = { ok: true } | StartRefusal;

/** How a run ended. A failed run does not hold the next one back: the user needs to retry. */
export type RunOutcome = "completed" | "failed";

export interface BatchGuard {
  /** Reserve the right to run. False means do not call the API. */
  tryStart(): StartDecision;
  /** Release the reservation. Must be called when the request settles, success or failure. */
  finish(outcome?: RunOutcome): void;
  isRunning(): boolean;
  /** Milliseconds left in the cooldown, 0 when a start is allowed. */
  cooldownRemainingMs(): number;
}

export interface BatchGuardOptions {
  cooldownMs?: number;
  /** Injected so a test can move time without sleeping. */
  now?: () => number;
}

export function createBatchGuard({
  cooldownMs = 0,
  now = () => Date.now(),
}: BatchGuardOptions = {}): BatchGuard {
  let running = false;
  let finishedAt: number | null = null;

  return {
    tryStart() {
      if (running) {
        return { ok: false, reason: "running", retryInMs: 0 };
      }
      if (finishedAt !== null) {
        const remaining = finishedAt + cooldownMs - now();
        if (remaining > 0) {
          return { ok: false, reason: "cooldown", retryInMs: remaining };
        }
      }
      running = true;
      return { ok: true };
    },

    finish(outcome = "completed") {
      // An unmatched finish must not start a cooldown: only a run that actually
      // held the reservation can make the next start wait.
      if (!running) return;
      running = false;
      // A failed run costs the user nothing to retry, so it leaves no cooldown.
      finishedAt = outcome === "failed" ? null : now();
    },

    isRunning: () => running,

    cooldownRemainingMs() {
      if (finishedAt === null) return 0;
      return Math.max(0, finishedAt + cooldownMs - now());
    },
  };
}

/** Cache key for a sweep. One per vehicle, so one car's sweep never shows against another.
 *
 *  v2 because the base parameters changed convention: v1 entries were computed with the
 *  whole vehicle mass as m_s, and a sweep restored under the corner sprung mass would be
 *  a number on screen produced by a different car model. Bump this again in the same
 *  change as any future move of which mass goes into base_params. */
export function optimizeRunKey(vehicleId: string): string {
  return `sl.optimize.lastRun.v2:${vehicleId}`;
}

/** Cache key for the last A/B comparison. Not vehicle-bound: it compares two setups. */
export const COMPARE_LAST_RUN_KEY = "sl.compare.lastRun.v1";

/** A stored run larger than this is dropped rather than risk filling the quota. */
export const LAST_RUN_LIMIT_CHARS = 1_500_000;

export interface StoredRun<T> {
  /** ISO timestamp of when the run finished. */
  savedAt: string;
  value: T;
}

function isStoredRun(candidate: unknown): candidate is StoredRun<unknown> {
  if (!candidate || typeof candidate !== "object") return false;
  const record = candidate as Record<string, unknown>;
  return typeof record.savedAt === "string" && "value" in record && record.value !== null;
}

/**
 * Remember a run so the page is not empty next time. Returns false when nothing
 * was stored: no storage available, a value that will not serialize, a payload
 * over the cap, or a full quota. Callers ignore the result; a cache miss only
 * means the page starts empty.
 */
export function saveLastRun<T>(
  key: string,
  value: T,
  storage: StorageLike | null | undefined,
  now: () => Date = () => new Date(),
): boolean {
  if (!storage) return false;
  let serialized: string;
  try {
    serialized = JSON.stringify({ savedAt: now().toISOString(), value } satisfies StoredRun<T>);
  } catch {
    return false;
  }
  if (serialized.length > LAST_RUN_LIMIT_CHARS) return false;
  try {
    storage.setItem(key, serialized);
    return true;
  } catch {
    return false;
  }
}

/**
 * Read back a remembered run. Anything unreadable is treated as absent and
 * cleared, so one bad entry cannot keep breaking the page.
 */
export function loadLastRun<T>(key: string, storage: StorageLike | null | undefined): StoredRun<T> | null {
  if (!storage) return null;
  let raw: string | null;
  try {
    raw = storage.getItem(key);
  } catch {
    return null;
  }
  if (!raw) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    clearLastRun(key, storage);
    return null;
  }
  if (!isStoredRun(parsed)) {
    clearLastRun(key, storage);
    return null;
  }
  return parsed as StoredRun<T>;
}

export function clearLastRun(key: string, storage: StorageLike | null | undefined): void {
  if (!storage) return;
  try {
    storage.removeItem(key);
  } catch {
    // Nothing to do: the entry is unreadable or the storage is gone either way.
  }
}

/** The browser's localStorage, or null during server rendering and in a locked-down browser. */
export function browserStorage(): StorageLike | null {
  try {
    if (typeof window === "undefined" || !window.localStorage) return null;
    return window.localStorage;
  } catch {
    return null;
  }
}
