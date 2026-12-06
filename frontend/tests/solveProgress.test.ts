import { describe, expect, it } from "vitest";
import {
  LONG_SOLVE_SECONDS,
  SOLVE_STAGE_LABEL,
  formatElapsed,
  longSolveNote,
  solveElapsedSeconds,
  solveProgressText,
  stageForLapPhase,
} from "../lib/solveProgress";

describe("formatElapsed", () => {
  it("reads as minutes and zero-padded seconds", () => {
    expect(formatElapsed(0)).toBe("0:00");
    expect(formatElapsed(4)).toBe("0:04");
    expect(formatElapsed(24)).toBe("0:24");
    expect(formatElapsed(100)).toBe("1:40");
    expect(formatElapsed(3600)).toBe("60:00");
  });

  it("never shows a negative or fractional wait", () => {
    expect(formatElapsed(-3)).toBe("0:00");
    expect(formatElapsed(7.9)).toBe("0:07");
    expect(formatElapsed(Number.NaN)).toBe("0:00");
  });
});

describe("solveElapsedSeconds", () => {
  it("counts seconds from the start of the solve", () => {
    expect(solveElapsedSeconds(1_000, 4_500)).toBe(3.5);
  });

  it("is zero when no solve is running", () => {
    expect(solveElapsedSeconds(null, 5_000)).toBe(0);
  });
});

describe("solveProgressText", () => {
  it("tells a 4 second solve from a 100 second one", () => {
    const quick = solveProgressText("job", 4);
    const slow = solveProgressText("job", 100);
    expect(quick).not.toBe(slow);
    expect(quick).toBe("Solver running on the server · 0:04");
    expect(slow).toBe("Solver running on the server · 1:40");
  });

  it("names the stage the page is on", () => {
    expect(solveProgressText("request", 2)).toBe("Sending parameters to the solver · 0:02");
    expect(SOLVE_STAGE_LABEL.request).not.toBe(SOLVE_STAGE_LABEL.job);
  });
});

describe("longSolveNote", () => {
  it("says nothing while the wait is still short", () => {
    expect(longSolveNote(0)).toBeNull();
    expect(longSolveNote(LONG_SOLVE_SECONDS - 0.1)).toBeNull();
  });

  it("says the solver reports no progress once the wait is long", () => {
    const note = longSolveNote(LONG_SOLVE_SECONDS);
    expect(note).toBeTruthy();
    expect(note).toContain("reports no progress");
    expect(longSolveNote(100)).toBe(note);
  });
});

describe("stageForLapPhase", () => {
  it("calls the submit the request stage and the wait for the accepted run the job stage", () => {
    expect(stageForLapPhase("running")).toBe("request");
    expect(stageForLapPhase("queued")).toBe("job");
    expect(stageForLapPhase("polling")).toBe("job");
  });
});
