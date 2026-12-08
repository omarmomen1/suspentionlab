import { describe, expect, it } from "vitest";

import { computeLocalSetupDiff } from "../components/sim/SetupDiffViewer";
import { CLASS_TYPICAL_GEOMETRY, frontRollShare, frontRollStiffness, rearRollStiffness } from "../lib/rollStiffness";

// The active setup as the /setup-sensitivity page sends it, and the suspension_info the solver
// returned for it on production (POST /api/v1/lapsim/sensitivity, 2026-12-08):
//   roll_stiffness_front 148436, roll_stiffness_rear 98126, total 246562, arb_balance_fraction 0.602
const ACTIVE = {
  k_spring_front: 32_000,
  k_spring_rear: 38_000,
  k_arb_front: 45_000,
  k_arb_rear: 22_000,
  ride_height_front: 28,
  ride_height_rear: 42,
};

const BASELINE = {
  k_spring_front: 35_000,
  k_spring_rear: 45_000,
  k_arb_front: 15_000,
  k_arb_rear: 10_000,
  ride_height_front: 30,
  ride_height_rear: 60,
};

describe("roll stiffness computed the way the solver computes it", () => {
  it("reproduces the solver's axle roll stiffness for the same setup", () => {
    expect(frontRollStiffness(ACTIVE)).toBeCloseTo(148_436, -1);
    expect(rearRollStiffness(ACTIVE)).toBeCloseTo(98_126, -1);
  });

  it("reproduces the solver's front share, so the panel and the cockpit cannot disagree", () => {
    expect(frontRollShare(ACTIVE)).toBeCloseTo(60.2, 1);

    const diff = computeLocalSetupDiff("BASELINE-SETUP", "ACTIVE-SETUP", BASELINE, ACTIVE).diff;
    const tile = diff.predicted_consequences["Front Roll Dist Delta"];

    // The panel's candidate number and the cockpit's number are the same quantity for the same
    // car: they have to be equal, not merely close enough to look plausible next to each other.
    expect(tile.candidate).toBeCloseTo(frontRollShare(ACTIVE), 2);
    expect(tile.candidate).toBeCloseTo(60.2, 1);
  });

  it("takes the vehicle's track and motion ratio rather than a hardcoded pair", () => {
    const wider = { ...CLASS_TYPICAL_GEOMETRY, track_front: 1.7 };
    expect(frontRollShare(ACTIVE, wider)).not.toBeCloseTo(frontRollShare(ACTIVE), 2);
  });
});
