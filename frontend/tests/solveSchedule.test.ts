import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  SOLVE_DEBOUNCE_MS,
  createDebouncedRunner,
  solveDebounceMs,
  solveOnMount,
  solvePolicy,
} from "../lib/solveSchedule";

describe("studio solve trigger policy", () => {
  it("does not spend a run on mount on handling or setup-sensitivity", () => {
    expect(solveOnMount("handling")).toBe(false);
    expect(solveOnMount("setup-sensitivity")).toBe(false);
  });

  it("keeps the mount solve on kinematics, whose sweep is the whole page", () => {
    expect(solveOnMount("kinematics")).toBe(true);
  });

  it("waits the same debounce on all three pages", () => {
    expect(solveDebounceMs("handling")).toBe(SOLVE_DEBOUNCE_MS);
    expect(solveDebounceMs("kinematics")).toBe(SOLVE_DEBOUNCE_MS);
    expect(solveDebounceMs("setup-sensitivity")).toBe(SOLVE_DEBOUNCE_MS);
  });

  it("debounces for long enough that a slider drag is one run, not a burst", () => {
    expect(SOLVE_DEBOUNCE_MS).toBeGreaterThanOrEqual(1000);
  });

  it("reports the policy the pages read", () => {
    expect(solvePolicy("handling")).toEqual({ onMount: false, debounceMs: SOLVE_DEBOUNCE_MS });
    expect(solvePolicy("kinematics")).toEqual({ onMount: true, debounceMs: SOLVE_DEBOUNCE_MS });
    expect(solvePolicy("setup-sensitivity")).toEqual({
      onMount: false,
      debounceMs: SOLVE_DEBOUNCE_MS,
    });
  });
});

describe("createDebouncedRunner", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("does not run until something schedules it", () => {
    const run = vi.fn();
    createDebouncedRunner(run, 1500);
    vi.advanceTimersByTime(10_000);
    expect(run).not.toHaveBeenCalled();
  });

  it("collapses a burst of schedules into one run", () => {
    const run = vi.fn();
    const runner = createDebouncedRunner(run, 1500);

    for (let i = 0; i < 5; i += 1) {
      runner.schedule();
      vi.advanceTimersByTime(100);
    }
    expect(run).not.toHaveBeenCalled();

    vi.advanceTimersByTime(1500);
    expect(run).toHaveBeenCalledTimes(1);
  });

  it("runs exactly at the debounce delay, not before", () => {
    const run = vi.fn();
    const runner = createDebouncedRunner(run, 1500);

    runner.schedule();
    vi.advanceTimersByTime(1499);
    expect(run).not.toHaveBeenCalled();

    vi.advanceTimersByTime(1);
    expect(run).toHaveBeenCalledTimes(1);
  });

  it("drops a queued run when cancelled, as an unmount must", () => {
    const run = vi.fn();
    const runner = createDebouncedRunner(run, 1500);

    runner.schedule();
    expect(runner.isPending()).toBe(true);
    runner.cancel();
    expect(runner.isPending()).toBe(false);

    vi.advanceTimersByTime(10_000);
    expect(run).not.toHaveBeenCalled();
  });

  it("can run again after a run, and is no longer pending", () => {
    const run = vi.fn();
    const runner = createDebouncedRunner(run, 1500);

    runner.schedule();
    vi.advanceTimersByTime(1500);
    expect(runner.isPending()).toBe(false);

    runner.schedule();
    vi.advanceTimersByTime(1500);
    expect(run).toHaveBeenCalledTimes(2);
  });

  it("uses the page debounce when none is passed", () => {
    const run = vi.fn();
    const runner = createDebouncedRunner(run);

    runner.schedule();
    vi.advanceTimersByTime(SOLVE_DEBOUNCE_MS - 1);
    expect(run).not.toHaveBeenCalled();

    vi.advanceTimersByTime(1);
    expect(run).toHaveBeenCalledTimes(1);
  });
});
