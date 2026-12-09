import { describe, expect, it } from "vitest";

import { kinematicsChipLabel } from "../lib/handlingProvenance";

describe("kinematicsChipLabel", () => {
  it("names the study the run actually carried", () => {
    expect(
      kinematicsChipLabel({
        kinematics_study_id: "KIN-2026-014",
        solver_versions: { handling_dynamics: "2.4.0-BDF" },
      }),
    ).toBe("LUT KIN-2026-014 | 2.4.0-BDF");
  });

  it("says there was no study rather than inventing a LUT name", () => {
    const label = kinematicsChipLabel({
      kinematics_study_id: null,
      solver_versions: { handling_dynamics: "2.4.0-BDF" },
    });

    expect(label).toBe("Default kinematics, no study | 2.4.0-BDF");
    expect(label).not.toContain("KIN-DEFAULT-LUT");
    expect(label).not.toContain("LUT ");
  });

  it("treats a blank study id as no study", () => {
    expect(
      kinematicsChipLabel({ kinematics_study_id: "   ", solver_versions: { handling_dynamics: "2.4.0-BDF" } }),
    ).toBe("Default kinematics, no study | 2.4.0-BDF");
  });

  it("has nothing to say without provenance", () => {
    expect(kinematicsChipLabel(null)).toBeNull();
    expect(kinematicsChipLabel(undefined)).toBeNull();
  });
});
