/**
 * /setup-sensitivity printed "GOOD (Baseline Parity Verified)" beside "NOT VALIDATED" while the
 * baseline and the active setup were identical. No solve compared two setups: the verdict came
 * from parameter equality and a clearance check. Identical setups must not read as a good or
 * verified result.
 */
import { describe, expect, it } from "vitest";

import { computeLocalSetupDiff, type ActiveSetupSnapshot } from "../components/sim/SetupDiffViewer";

const SETUP: ActiveSetupSnapshot = {
  k_spring_front: 35000,
  k_spring_rear: 45000,
  k_arb_front: 15000,
  k_arb_rear: 10000,
  ride_height_front: 30,
  ride_height_rear: 60,
};

describe("identical setups", () => {
  it("do not produce a GOOD verdict or a parity claim", () => {
    const { decision } = computeLocalSetupDiff("A", "B", SETUP, { ...SETUP });
    expect(decision.verdict).not.toBe("GOOD");
    expect(decision.headline.toLowerCase()).not.toContain("verified");
    expect(decision.headline.toLowerCase()).not.toContain("parity");
  });

  it("still judge a changed setup on clearance", () => {
    const ok = computeLocalSetupDiff("A", "B", SETUP, { ...SETUP, k_arb_front: 23000 });
    expect(ok.decision.verdict).toBe("GOOD");
    const low = computeLocalSetupDiff("A", "B", SETUP, { ...SETUP, k_arb_front: 23000, ride_height_front: 10 });
    expect(low.decision.verdict).toBe("WARNING");
  });
});
