import { describe, expect, it } from "vitest";

import {
  batchRunPolicy,
  browserStorage,
  clearLastRun,
  COMPARE_LAST_RUN_KEY,
  createBatchGuard,
  LAST_RUN_LIMIT_CHARS,
  loadLastRun,
  optimizeRunKey,
  saveLastRun,
  type StorageLike,
} from "../lib/batchRunControl";

/** A localStorage stand-in whose clock and failures the test controls. */
function fakeStorage(initial: Record<string, string> = {}) {
  const items = new Map(Object.entries(initial));
  const storage: StorageLike & { items: Map<string, string>; failSet?: Error } = {
    items,
    getItem: (key) => (items.has(key) ? (items.get(key) as string) : null),
    setItem: (key, value) => {
      if (storage.failSet) throw storage.failSet;
      items.set(key, value);
    },
    removeItem: (key) => {
      items.delete(key);
    },
  };
  return storage;
}

function clock(start = 1_000_000) {
  let now = start;
  return {
    now: () => now,
    advance: (ms: number) => {
      now += ms;
    },
  };
}

describe("batch guard: one batch at a time", () => {
  it("allows the first run", () => {
    const guard = createBatchGuard({ cooldownMs: 0, now: () => 0 });
    expect(guard.tryStart()).toEqual({ ok: true });
    expect(guard.isRunning()).toBe(true);
  });

  it("refuses a second run while the first is still in flight", () => {
    const guard = createBatchGuard({ cooldownMs: 0, now: () => 0 });
    expect(guard.tryStart().ok).toBe(true);
    const second = guard.tryStart();
    expect(second).toEqual({ ok: false, reason: "running", retryInMs: 0 });
    expect(guard.isRunning()).toBe(true);
  });

  it("allows a new run as soon as the previous one settles when there is no cooldown", () => {
    const guard = createBatchGuard({ cooldownMs: 0, now: () => 0 });
    guard.tryStart();
    guard.finish();
    expect(guard.isRunning()).toBe(false);
    expect(guard.tryStart()).toEqual({ ok: true });
  });

  it("holds the next run for the cooldown and reports how long is left", () => {
    const time = clock();
    const guard = createBatchGuard({ cooldownMs: 15_000, now: time.now });
    guard.tryStart();
    time.advance(4_000);
    guard.finish();

    expect(guard.cooldownRemainingMs()).toBe(15_000);
    expect(guard.tryStart()).toEqual({ ok: false, reason: "cooldown", retryInMs: 15_000 });

    time.advance(9_000);
    expect(guard.cooldownRemainingMs()).toBe(6_000);
    const during = guard.tryStart();
    expect(during.ok).toBe(false);
    expect(during.ok === false && during.reason).toBe("cooldown");
  });

  it("allows the run exactly when the cooldown expires, not a millisecond before", () => {
    const time = clock();
    const guard = createBatchGuard({ cooldownMs: 15_000, now: time.now });
    guard.tryStart();
    guard.finish();

    time.advance(14_999);
    expect(guard.tryStart().ok).toBe(false);

    time.advance(1);
    expect(guard.cooldownRemainingMs()).toBe(0);
    expect(guard.tryStart()).toEqual({ ok: true });
  });

  it("does not start a cooldown for a run that never held the guard", () => {
    const time = clock();
    const guard = createBatchGuard({ cooldownMs: 15_000, now: time.now });
    guard.tryStart();
    guard.tryStart(); // refused: a second click while the first is running
    guard.finish(); // the real run settles

    expect(guard.cooldownRemainingMs()).toBe(15_000);
    time.advance(15_000);
    expect(guard.tryStart().ok).toBe(true);
    guard.finish();
    expect(guard.cooldownRemainingMs()).toBe(15_000);

    // A stray finish while the guard is already free must not restart the wait.
    time.advance(5_000);
    guard.finish();
    expect(guard.cooldownRemainingMs()).toBe(10_000);
  });

  it("never lets two runs overlap across a long sequence", () => {
    const time = clock();
    const guard = createBatchGuard({ cooldownMs: 5_000, now: time.now });
    const accepted: number[] = [];
    for (let attempt = 0; attempt < 40; attempt += 1) {
      if (guard.tryStart().ok) {
        accepted.push(attempt);
        time.advance(2_000);
        guard.finish();
      }
      time.advance(1_000);
    }
    expect(accepted.length).toBeGreaterThan(0);
    for (let i = 1; i < accepted.length; i += 1) {
      // Each accepted start is separated by at least the cooldown.
      expect((accepted[i] - accepted[i - 1]) * 1_000).toBeGreaterThanOrEqual(5_000);
    }
  });

  it("leaves no cooldown after a failed run, so Retry works straight away", () => {
    const time = clock();
    const guard = createBatchGuard({ cooldownMs: 15_000, now: time.now });
    guard.tryStart();
    time.advance(3_000);
    guard.finish("failed");

    expect(guard.isRunning()).toBe(false);
    expect(guard.cooldownRemainingMs()).toBe(0);
    expect(guard.tryStart()).toEqual({ ok: true });
  });

  it("still holds the cooldown after a completed run", () => {
    const time = clock();
    const guard = createBatchGuard({ cooldownMs: 15_000, now: time.now });
    guard.tryStart();
    guard.finish("completed");
    expect(guard.cooldownRemainingMs()).toBe(15_000);
  });

  it("says which page gets a cooldown and which does not", () => {
    expect(batchRunPolicy.optimize.cooldownMs).toBeGreaterThan(0);
    expect(batchRunPolicy.compare.cooldownMs).toBe(0);
  });
});

describe("last run: the page keeps showing numbers without solving again", () => {
  it("round-trips a run and its timestamp", () => {
    const storage = fakeStorage();
    const saved = saveLastRun("k", { total: 36 }, storage, () => new Date("2026-12-05T06:00:00.000Z"));
    expect(saved).toBe(true);

    const loaded = loadLastRun<{ total: number }>("k", storage);
    expect(loaded).toEqual({ savedAt: "2026-12-05T06:00:00.000Z", value: { total: 36 } });
  });

  it("returns nothing when the page has never run", () => {
    expect(loadLastRun("missing", fakeStorage())).toBeNull();
  });

  it("treats unreadable JSON as absent and clears it", () => {
    const storage = fakeStorage({ k: "{not json" });
    expect(loadLastRun("k", storage)).toBeNull();
    expect(storage.items.has("k")).toBe(false);
  });

  it("treats a record without a timestamp and value as absent and clears it", () => {
    const storage = fakeStorage({ k: JSON.stringify({ total: 36 }) });
    expect(loadLastRun("k", storage)).toBeNull();
    expect(storage.items.has("k")).toBe(false);
  });

  it("refuses a payload over the cap and leaves the previous run in place", () => {
    const storage = fakeStorage();
    saveLastRun("k", { total: 1 }, storage);
    const before = storage.items.get("k");

    const huge = { blob: "x".repeat(LAST_RUN_LIMIT_CHARS) };
    expect(saveLastRun("k", huge, storage)).toBe(false);
    expect(storage.items.get("k")).toBe(before);
    expect(loadLastRun<{ total: number }>("k", storage)?.value.total).toBe(1);
  });

  it("does not throw when the browser refuses to store anything", () => {
    const storage = fakeStorage();
    storage.failSet = new Error("QuotaExceededError");
    expect(saveLastRun("k", { total: 1 }, storage)).toBe(false);
    expect(loadLastRun("k", storage)).toBeNull();
  });

  it("does not throw when no storage exists at all", () => {
    expect(saveLastRun("k", { total: 1 }, null)).toBe(false);
    expect(loadLastRun("k", undefined)).toBeNull();
    expect(() => clearLastRun("k", null)).not.toThrow();
  });

  it("keeps one vehicle's sweep away from another vehicle", () => {
    const storage = fakeStorage();
    saveLastRun(optimizeRunKey("vehicle-a"), { total_evaluated: 36 }, storage);

    expect(loadLastRun<{ total_evaluated: number }>(optimizeRunKey("vehicle-a"), storage)?.value.total_evaluated).toBe(36);
    expect(loadLastRun(optimizeRunKey("vehicle-b"), storage)).toBeNull();
  });

  it("does not restore a sweep cached under the pre-corner-mass key", () => {
    // v1 sweeps were computed with the whole vehicle mass as m_s. Restoring one after the
    // corner sprung mass landed would show a figure produced by a different model.
    const storage = fakeStorage();
    saveLastRun("sl.optimize.lastRun.v1:vehicle-a", { total_evaluated: 36 }, storage);

    expect(loadLastRun(optimizeRunKey("vehicle-a"), storage)).toBeNull();
    expect(optimizeRunKey("vehicle-a")).toBe("sl.optimize.lastRun.v2:vehicle-a");
  });

  it("gives every vehicle a stable key of its own", () => {
    expect(optimizeRunKey("abc")).toBe(optimizeRunKey("abc"));
    expect(optimizeRunKey("abc")).not.toBe(optimizeRunKey("abd"));
    expect(optimizeRunKey("abc")).not.toBe(COMPARE_LAST_RUN_KEY);
  });

  it("has no storage during server rendering", () => {
    expect(browserStorage()).toBeNull();
  });
});
