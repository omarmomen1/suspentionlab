import { describe, expect, it } from "vitest";

import { aeroBumpStopSentence, aeroModelRangeRows } from "../components/apexsim/AeroModelRangeNotice";

const range = (over: Record<string, unknown> = {}) => ({
  front: { samples: 1200, lowest_m: 0.005, lowest_corner: "FL" },
  bump: { corners_total: 4, corners_exhausted: 2, smallest_m: -0.0012, smallest_corner: "FL" },
  datum: {
    value_m: 0.043,
    is_assumed: true,
    provenance: "ASSUMED",
    reason: "class-typical static front ride height, no setup sheet",
  },
  note: "the ride heights are the lap engine's own",
  ...over,
});

const intact = range({
  front: { samples: 1200, lowest_m: 0.0312, lowest_corner: "FR" },
  bump: { corners_total: 4, corners_exhausted: 0, smallest_m: 0.0084, smallest_corner: "RR" },
});

describe("the provenance rows", () => {
  it("are absent when there is no run", () => {
    expect(aeroModelRangeRows(null)).toEqual([]);
    expect(aeroModelRangeRows(undefined)).toEqual([]);
  });

  it("are absent when the run carries no ride heights", () => {
    expect(aeroModelRangeRows(range({ front: { samples: 0, lowest_m: null, lowest_corner: null } }))).toEqual([]);
  });

  it("state the model's aero and the height the lap reached", () => {
    const rows = aeroModelRangeRows(intact);
    expect(rows).toHaveLength(2);
    expect(rows[0].label).toBe("Aero model");
    expect(rows[0].value).toContain("fixed lift-area coefficient per axle, no ride-height dependence");
    expect(rows[1].label).toBe("Front ride height");
    expect(rows[1].value).toContain("31.20 mm at the FR");
  });

  it("name the datum as an assumption in the same row that gives it", () => {
    const rows = aeroModelRangeRows(intact);
    expect(rows[1].value).toContain("from a static datum of 43 mm");
    expect(rows[1].value).toContain("assumed: class-typical static front ride height, no setup sheet");
  });

  it("follow the preset rather than a written-in number", () => {
    const rows = aeroModelRangeRows(
      range({ datum: { value_m: 0.07, is_assumed: true, provenance: "ASSUMED", reason: "class-typical" } }),
    );
    expect(rows[1].value).toContain("70 mm");
    expect(rows[1].value).not.toContain("43 mm");
  });

  it("are present on a lap that stayed off its stops, which is the point of the split", () => {
    expect(aeroModelRangeRows(intact)).toHaveLength(2);
    expect(aeroBumpStopSentence(intact)).toBeNull();
  });
});

describe("the bump-stop card", () => {
  it("does not render when the margin never ran out", () => {
    expect(aeroBumpStopSentence(intact)).toBeNull();
  });

  it("does not render when there is no run", () => {
    expect(aeroBumpStopSentence(null)).toBeNull();
    expect(aeroBumpStopSentence(undefined)).toBeNull();
  });

  it("renders when the margin ran out, with the count and the smallest", () => {
    const s = aeroBumpStopSentence(range());
    expect(s).toContain("Bump-stop margin ran out on 2 of 4 corners");
    expect(s).toContain("smallest -1.20 mm at the FL");
  });

  it("carries its own provenance: an assumed travel limit, not a fact about the car", () => {
    const s = aeroBumpStopSentence(range());
    expect(s).toContain("measured against this preset's assumed bump travel");
    expect(s).toContain("carries no bump-stop data");
    expect(s).toContain("it says the model ran out of travel, not that the car hit its stops");
  });

  it("says the aero figure is arithmetic rather than a prediction", () => {
    const s = aeroBumpStopSentence(range());
    expect(s).toContain("aero cannot respond to ride height");
    expect(s).toContain("arithmetic rather than a prediction about the car");
  });

  it("carries no percentage, no fit error, no accuracy figure and no borrowed aero-map limit", () => {
    const s = (aeroBumpStopSentence(range()) ?? "") + JSON.stringify(aeroModelRangeRows(range()));
    expect(s).not.toMatch(/%/);
    expect(s.toLowerCase()).not.toContain("rmse");
    expect(s.toLowerCase()).not.toContain("accuracy");
    expect(s.toLowerCase()).not.toContain("validated");
    expect(s.toLowerCase()).not.toContain("declared domain");
    expect(s).not.toContain("25.0 mm");
    expect(s).not.toContain("30 mm");
  });
});
