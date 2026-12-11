import { describe, expect, it } from "vitest";

import { aeroModelRangeSentence } from "../components/apexsim/AeroModelRangeNotice";

const range = (over: Record<string, unknown> = {}) => ({
  front: { samples: 1200, lowest_m: 0.005, lowest_corner: "FL" },
  bump: {
    corners_total: 4,
    corners_exhausted: 2,
    smallest_m: -0.0012,
    smallest_corner: "FL",
  },
  datum: {
    value_m: 0.043,
    is_assumed: true,
    provenance: "ASSUMED",
    reason: "class-typical static front ride height, no setup sheet",
  },
  note: "the ride heights are the lap engine's own",
  ...over,
});

describe("the ride-height and aero-model notice", () => {
  it("renders nothing when there is no run", () => {
    expect(aeroModelRangeSentence(null)).toBeNull();
    expect(aeroModelRangeSentence(undefined)).toBeNull();
  });

  it("renders nothing when the run carries no ride heights", () => {
    expect(aeroModelRangeSentence(range({ front: { samples: 0, lowest_m: null, lowest_corner: null } }))).toBeNull();
  });

  it("gives the lowest front ride height and the corner from the run", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("Front ride height reached 5.00 mm at the FL");
  });

  it("gives the preset's own datum, and says in the same clause that it is assumed", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("from a static front datum of 43 mm");
    expect(s).toContain("recorded in the vehicle manifest as an assumption");
    expect(s).toContain("class-typical static front ride height, no setup sheet");
  });

  it("follows the preset rather than a written-in number", () => {
    const s = aeroModelRangeSentence(
      range({ datum: { value_m: 0.07, is_assumed: true, provenance: "ASSUMED", reason: "class-typical" } }),
    );
    expect(s).toContain("from a static front datum of 70 mm");
    expect(s).not.toContain("43 mm");
  });

  it("explains why ride height is mentioned at all", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("one fixed lift-area coefficient per axle with no ride-height dependence");
    expect(s).toContain("cannot respond to these heights");
    expect(s).toContain("not a prediction about the car");
  });

  it("reports the bump-stop margin when it runs out", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("Bump-stop margin ran out on 2 of 4 corners.");
  });

  it("reports the margin when it does not run out, rather than dropping the clause", () => {
    const s = aeroModelRangeSentence(
      range({ bump: { corners_total: 4, corners_exhausted: 0, smallest_m: 0.0084, smallest_corner: "RR" } }),
    );
    expect(s).toContain("Bump-stop margin reached 8.40 mm at its smallest, at the RR");
    expect(s).toContain("stayed off its stops");
  });

  it("carries no percentage, no fit error, no accuracy figure and no aero-map domain", () => {
    const s = aeroModelRangeSentence(range()) ?? "";
    expect(s).not.toMatch(/%/);
    expect(s.toLowerCase()).not.toContain("rmse");
    expect(s.toLowerCase()).not.toContain("accuracy");
    expect(s.toLowerCase()).not.toContain("validated");
    expect(s.toLowerCase()).not.toContain("declared domain");
    expect(s).not.toContain("25.0 mm");
  });
});
