/**
 * A response that carried no RMS heave acceleration used to score "pass" on the ISO 2631 comfort
 * check, because `?? 0` turned the absent figure into 0.000 m/s² and 0.000 m/s² is comfortable. That
 * is a validity card awarding a pass on a measurement it never had, and it lifts the card's score.
 *
 * A check whose input is missing is left out now, and the score divides by the checks that were
 * actually evaluated.
 */
import { describe, expect, it } from "vitest";

import { evaluateFullCarValidity } from "../lib/fullCarValidity";

describe("the full-car validity card does not score an absent measurement", () => {
  it("drops the comfort check when the run reports no RMS heave", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: 2.1, peakPitchDeg: 1.4, rmsHeaveAccel: null });
    const labels = report.checks.map((c) => c.label);
    expect(labels).not.toContain("Heave Comfort (ISO 2631)");
    expect(labels).toEqual(["Roll Angle Domain (< 8°)", "Pitch Angle Domain (< 6°)"]);
  });

  it("does not lift the score with the check it could not run", () => {
    const withHeave = evaluateFullCarValidity({ peakRollDeg: 2.1, peakPitchDeg: 1.4, rmsHeaveAccel: 0.2 });
    const without = evaluateFullCarValidity({ peakRollDeg: 2.1, peakPitchDeg: 1.4, rmsHeaveAccel: null });
    expect(withHeave.checks).toHaveLength(3);
    expect(without.checks).toHaveLength(2);
    // Same two passes, but the denominator is honest: two of two, not three of three.
    expect(without.score).toBe(100);
    expect(without.checks.every((c) => c.status !== "pass" || c.detail.includes("="))).toBe(true);
  });

  it("still scores a real zero, because a reported zero is a measurement", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: 0, peakPitchDeg: 0, rmsHeaveAccel: 0 });
    expect(report.checks).toHaveLength(3);
    expect(report.checks.find((c) => c.label === "Heave Comfort (ISO 2631)")?.status).toBe("pass");
    expect(report.checks.find((c) => c.label === "Heave Comfort (ISO 2631)")?.detail).toContain("0.000");
  });

  it("says so when the run reported none of the channels", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: null, peakPitchDeg: null, rmsHeaveAccel: null });
    expect(report.checks).toHaveLength(0);
    expect(report.summary).toContain("reported none of the channels");
  });

  it("still fails a run that is outside the domain", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: 9, peakPitchDeg: 1, rmsHeaveAccel: 0.2 });
    expect(report.checks.find((c) => c.label === "Roll Angle Domain (< 8°)")?.status).toBe("fail");
  });
});

describe("no check scores a channel the response did not carry", () => {
  it("drops the roll check when there is no roll channel", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: null, peakPitchDeg: 1.2, rmsHeaveAccel: 0.3 });
    expect(report.checks.map((c) => c.label)).toEqual([
      "Pitch Angle Domain (< 6°)",
      "Heave Comfort (ISO 2631)",
    ]);
  });

  it("drops the pitch check when there is no pitch channel", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: 2.0, peakPitchDeg: null, rmsHeaveAccel: 0.3 });
    expect(report.checks.map((c) => c.label)).toEqual([
      "Roll Angle Domain (< 8°)",
      "Heave Comfort (ISO 2631)",
    ]);
  });

  it("does not report 0.00 degrees of roll for a run that reported none", () => {
    const report = evaluateFullCarValidity({ peakRollDeg: null, peakPitchDeg: null, rmsHeaveAccel: null });
    const details = report.checks.map((c) => c.detail).join(" ");
    expect(details).not.toContain("Peak roll = 0.00");
    expect(details).not.toContain("Peak pitch = 0.00");
    expect(details).not.toContain("RMS Heave = 0.000");
  });
});
