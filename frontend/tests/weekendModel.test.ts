import { describe, it, expect } from "vitest";
import { EMPTY_WEEKEND, parseWeekend, SAMPLE_WEEKEND } from "../lib/weekendModel";

describe("weekend model parsing", () => {
  it("parses the sample into the request shape", () => {
    const r = parseWeekend(SAMPLE_WEEKEND);
    expect(r.outcomes).toHaveLength(6);
    expect(r.outcomes[0]).toEqual({ setup: "Setup A", objective: "quali", lap_s: 91.42, n_laps: 6, source: "LOGGED" });
    expect(r.changes[0]).toEqual({ change: "Rear wing +1 step", delta_lap_s: -0.06, minutes: 6, confidence: "MEDIUM" });
  });
  it("refuses bad input with a line number", () => {
    expect(() => parseWeekend(EMPTY_WEEKEND)).toThrow(/at least one/);
    expect(() => parseWeekend({ outcomes: "A | sprint | 90 | 3", changes: "" })).toThrow(/line 1.*objective/);
    expect(() => parseWeekend({ outcomes: "A | race | 0 | 3", changes: "" })).toThrow(/above zero/);
    expect(() => parseWeekend({ outcomes: "A | race | 90 | 2.5", changes: "" })).toThrow(/whole number/);
    expect(() => parseWeekend({ outcomes: "A | race | 90 | 3 | GUESS", changes: "" })).toThrow(/LOGGED or PREDICTION/);
    expect(() => parseWeekend({ outcomes: "A | race | 90 | 3", changes: "x | -0.1 | 0" })).toThrow(/minutes/);
  });
  it("the sample has a predicted setup with no logged laps, so the label split is visible", () => {
    const r = parseWeekend(SAMPLE_WEEKEND);
    expect(r.outcomes.some((o) => o.source === "PREDICTION" && o.n_laps === 0)).toBe(true);
  });
});
