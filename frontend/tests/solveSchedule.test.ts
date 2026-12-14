import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  SOLVE_DEBOUNCE_MS,
  createAdoptedInputsGate,
  createDebouncedRunner,
  createSolveBaseline,
  solveInputKey,
  solveDebounceMs,
  solveOnMount,
  solvePolicy,
} from "../lib/solveSchedule";

describe("studio solve trigger policy", () => {
  it("does not spend a run on mount on handling or setup-sensitivity", () => {
    expect(solveOnMount("handling")).toBe(false);
    expect(solveOnMount("setup-sensitivity")).toBe(false);
  });

  it("does not spend a run just for opening the kinematics page", () => {
    // A free mount solve would be an unmetered solver path anyone could drive by loading
    // the page; a charged one spends the trial before the customer asks for anything.
    // Recompute Sweep is the press that runs it.
    expect(solveOnMount("kinematics")).toBe(false);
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
    expect(solvePolicy("kinematics")).toEqual({ onMount: false, debounceMs: SOLVE_DEBOUNCE_MS });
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

describe("adopting inputs is not an edit (no run for a page load)", () => {
  it("starts nothing on mount and nothing for the workspace sync that follows it", () => {
    const gate = createAdoptedInputsGate();
    // Mount: the effect that follows the workspace adopts the setup and sets state,
    // which is what re-runs the change effect.
    gate.adopt();
    expect(gate.allowRun()).toBe(false); // the change effect on the first render
    expect(gate.allowRun()).toBe(false); // the change effect after setSetup re-renders
  });

  it("starts a run for the first change the user makes", () => {
    const gate = createAdoptedInputsGate();
    gate.adopt();
    expect(gate.allowRun()).toBe(false);
    expect(gate.allowRun()).toBe(false);
    expect(gate.allowRun()).toBe(true); // the slider the user just moved
    expect(gate.allowRun()).toBe(true); // and every change after it
  });

  it("does not spend the next edit when the workspace car changes again", () => {
    const gate = createAdoptedInputsGate();
    gate.adopt();
    expect(gate.allowRun()).toBe(false);
    expect(gate.allowRun()).toBe(false);
    expect(gate.allowRun()).toBe(true); // an edit
    gate.adopt(); // another workspace vehicle is adopted
    expect(gate.allowRun()).toBe(false);
    expect(gate.allowRun()).toBe(true); // the edit after the adoption still solves
  });
});

describe("solve baseline (seeding is not an edit)", () => {
  const base = { m: 800, h: 0.3 };
  const seeded = { m: 1320, h: 0.42 };
  const k = (o: { m: number; h: number }) => solveInputKey([o.m, o.h]);

  it("does not solve when the inputs only moved to the seeded baseline", () => {
    const b = createSolveBaseline();
    b.set(k(seeded)); // seeding records where the screen now stands
    expect(b.shouldSolve(k(seeded))).toBe(false);
  });

  it("solves on the first real edit and on every edit after it", () => {
    const b = createSolveBaseline();
    b.set(k(seeded));
    expect(b.shouldSolve(k({ m: 1400, h: 0.42 }))).toBe(true);
    // editing back to the seeded value is now an edit, not the baseline
    expect(b.shouldSolve(k(seeded))).toBe(true);
  });

  it("solves normally when no baseline was recorded", () => {
    const b = createSolveBaseline();
    expect(b.has()).toBe(false);
    expect(b.shouldSolve(k(base))).toBe(true);
  });

  it("builds equal keys for equal inputs and different keys otherwise", () => {
    expect(k(seeded)).toBe(k({ ...seeded }));
    expect(k(seeded)).not.toBe(k(base));
  });
});
