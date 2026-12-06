/**
 * The track width the page derives roll stiffness from has to be visible and editable.
 *
 * The page computed front and rear roll stiffness as 0.5 * K_spring * tw^2 + K_arb and printed
 * the two figures and the front share, but track was seeded from the workspace vehicle's
 * class-typical 1.62 m and no control could change it. The same car at 1.60 m reads 966 Nm/rad
 * softer at the front, and nothing on screen said which track the number came from.
 */
import { describe, expect, it } from "vitest";

import {
  rollDistribution,
  rollStiffnessFront,
  rollStiffnessRear,
  trackUsedLabel,
  withTrack,
} from "../lib/handlingRoll";

const CAR = {
  K_spring_f: 30000,
  K_spring_r: 30000,
  K_arb_f: 20000,
  K_arb_r: 10000,
  tw_f: 1.62,
  tw_r: 1.62,
  roll_dist: 0.55,
};

describe("roll stiffness follows the track width", () => {
  it("reproduces the figures the page prints at the class-typical 1.62 m", () => {
    expect(rollStiffnessFront(CAR)).toBeCloseTo(59366, 0);
    expect(rollStiffnessRear(CAR)).toBeCloseTo(49366, 0);
    expect(rollDistribution(CAR)).toBeCloseTo(0.546, 3);
  });

  it("moves both figures when the same car is given a 1.60 m track", () => {
    const narrower = { ...CAR, tw_f: 1.6, tw_r: 1.6 };
    expect(rollStiffnessFront(narrower)).toBeCloseTo(58400, 0);
    expect(rollStiffnessRear(narrower)).toBeCloseTo(48400, 0);
    expect(rollStiffnessFront(CAR) - rollStiffnessFront(narrower)).toBeCloseTo(966, 0);
  });

  it("moves the front share as well, not only the absolute rates", () => {
    const rearHeavy = { ...CAR, tw_f: 1.55, tw_r: 1.75 };
    expect(rollDistribution(rearHeavy)).not.toBeCloseTo(rollDistribution(CAR), 4);
  });

  it("falls back to the typed share only when both stiffnesses are zero", () => {
    const noRoll = { ...CAR, K_spring_f: 0, K_spring_r: 0, K_arb_f: 0, K_arb_r: 0 };
    expect(rollDistribution(noRoll)).toBe(0.55);
  });
});

describe("the track is printed with the figure it produced", () => {
  it("names the track on the roll stiffness line", () => {
    expect(withTrack(59366, 1.62)).toBe("59366 Nm/rad on 1.62 m");
    expect(withTrack(58400, 1.6)).toBe("58400 Nm/rad on 1.60 m");
  });

  it("names both tracks in one line for the panel", () => {
    expect(trackUsedLabel(CAR)).toBe("track 1.62 / 1.62 m");
    expect(trackUsedLabel({ ...CAR, tw_f: 1.58, tw_r: 1.64 })).toBe("track 1.58 / 1.64 m");
  });
});
