/**
 * Two roll-distribution numbers on the handling page must not be mistakable for each other.
 *
 * The panel printed "Roll distribution", computed from springs and bars, beside "Roll distribution
 * in", which printed the typed roll_dist input. The typed value only matters when both roll
 * stiffnesses are zero, and nothing on screen said so, so a reader who changed the rear bar watched
 * the typed row and saw a number that does not move. Measured on master: rear bar 10000 -> 20000
 * moves the computed share 54.68% -> 50.00% and leaves the typed input at whatever it was typed.
 */
import { describe, expect, it } from "vitest";

import { ROLL_DISTRIBUTION_INPUT_LABEL, rollDistribution } from "../lib/handlingRoll";
import { frontRollShare } from "../lib/handlingRequests";

const CAR = { K_spring_f: 30000, K_spring_r: 30000, K_arb_f: 20000, K_arb_r: 10000, tw_f: 1.6, tw_r: 1.6, roll_dist: 0.5 };

describe("the two roll-distribution numbers", () => {
  it("the computed row is the share the solver is given", () => {
    expect(rollDistribution(CAR)).toBeCloseTo(frontRollShare(CAR), 12);
  });

  it("the computed row moves with the rear bar and the typed row does not", () => {
    const stifferRear = { ...CAR, K_arb_r: 20000 };
    expect((rollDistribution(CAR) * 100).toFixed(1)).toBe("54.7");
    expect((rollDistribution(stifferRear) * 100).toFixed(1)).toBe("50.0");
    expect(CAR.roll_dist).toBe(stifferRear.roll_dist);
  });

  it("the typed row says when it is the number that is used", () => {
    expect(ROLL_DISTRIBUTION_INPUT_LABEL).toContain("only when both roll stiffnesses are zero");
  });
});
