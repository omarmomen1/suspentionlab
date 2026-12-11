import { describe, expect, it } from "vitest";

import { aeroModelRangeSentence } from "../components/apexsim/AeroModelRangeNotice";

const range = (over: Partial<Record<string, unknown>> = {}) => ({
  front: {
    floor_m: 0.025,
    below_floor: true,
    corner_samples_below: 300,
    corner_samples: 600,
    lowest_m: 0.0137,
    lowest_corner: "FL",
    ...over,
  },
  rear: {
    floor_m: 0.025,
    below_floor: false,
    corner_samples_below: 0,
    corner_samples: 600,
    lowest_m: 0.0337,
    lowest_corner: "RL",
  },
  assumed_static_front_datum_mm: 30,
  measured_car: "2017 Golf VII GTI Performance (Mk7)",
  published_min_ground_clearance_mm: 128,
  note: "the floor is the model's own assumption",
});

describe("the aero model range notice", () => {
  it("renders nothing when the lap never left the range", () => {
    expect(aeroModelRangeSentence(range({ below_floor: false }))).toBeNull();
  });

  it("renders nothing when there is no run at all", () => {
    expect(aeroModelRangeSentence(null)).toBeNull();
    expect(aeroModelRangeSentence(undefined)).toBeNull();
  });

  it("states the range, the count and the lowest figure from the run", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("below 25.0 mm");
    expect(s).toContain("300 of 600 front corner samples");
    expect(s).toContain("13.70 mm at the FL");
  });

  it("says the static ride height is an assumption rather than a measurement", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("The model's 30 mm static datum is a class-typical assumption, not a measurement");
  });

  it("names the contradiction with the published ground clearance, and does not use it as a datum", () => {
    const s = aeroModelRangeSentence(range());
    expect(s).toContain("2017 Golf VII GTI Performance (Mk7)");
    expect(s).toContain("the manufacturer publishes 128 mm of minimum ground clearance");
    expect(s).toContain("roughly a factor of four");
    expect(s).toContain("Neither figure moves the datum");
  });

  it("ends by saying the result is not a prediction about the car", () => {
    const s = aeroModelRangeSentence(range());
    expect(s?.endsWith("not a prediction about the car.")).toBe(true);
  });

  it("carries no accuracy figure, no percentage, no fit error and no caution", () => {
    const s = aeroModelRangeSentence(range()) ?? "";
    expect(s).not.toMatch(/%/);
    expect(s.toLowerCase()).not.toContain("rmse");
    expect(s.toLowerCase()).not.toContain("caution");
    expect(s.toLowerCase()).not.toContain("interpret carefully");
    expect(s.toLowerCase()).not.toContain("accuracy");
    expect(s.toLowerCase()).not.toContain("validated");
  });
});
