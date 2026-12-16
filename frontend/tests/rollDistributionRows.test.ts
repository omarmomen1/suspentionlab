/**
 * Roll-distribution display labels and typed-vs-effective relationship on the handling page.
 */
import { describe, expect, it } from "vitest";

import { ROLL_DISTRIBUTION_COMPUTED_LABEL, ROLL_DISTRIBUTION_INPUT_LABEL, rollDistribution, rollDistributionReadout, rollDistributionRelationshipNote } from "../lib/handlingRoll";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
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


describe("roll distribution labels and relationship", () => {
  it("renders the computed label and the conditional note on the typed row", () => {
    const page = readFileSync(fileURLToPath(new URL("../app/handling/page.tsx", import.meta.url)), "utf8");
    const readout = rollDistributionReadout(CAR);
    expect(ROLL_DISTRIBUTION_COMPUTED_LABEL).toContain("computed from springs and anti-roll bars");
    expect(page).toContain("label: rollDistReadout.computed.label");
    expect(page).toContain("note: rollDistReadout.input.note");
    expect(readout.input.note).toBe(
      "50.0% typed; not used while either anti-roll bar is non-zero. Effective 54.7%.",
    );
    const conditions = page.split('testId="handling-test-conditions"')[1]?.split("</StudioCard>")[0] ?? "";
    expect(conditions).not.toContain("rollDistReadout.computed");
  });

  it("describes the active-bar difference and the spring-only fallback condition accurately", () => {
    const noBars = { ...CAR, K_arb_f: 0, K_arb_r: 0 };
    expect(rollDistributionRelationshipNote(CAR)).toBe(
      "50.0% typed; not used while either anti-roll bar is non-zero. Effective 54.7%.",
    );
    expect(rollDistributionRelationshipNote({ ...noBars, roll_dist: 0.6 })).toBe(
      "60.0% typed; used only when both roll stiffnesses are zero. Effective 50.0%.",
    );
  });
});
