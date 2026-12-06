/**
 * What the handling page shows must be what the solver computed, at a precision that does not lie.
 *
 * The 4-corner tire panel multiplied the axle utilization by 0.75 / 1.15 / 0.78 / 1.08 and
 * printed each product as that wheel's utilization, and the steering chart called the road-wheel
 * angle the steering wheel angle. The numbers below are a real diagram point at 0.53 G from
 * compute_handling_diagram(HandlingParams(), speed_kph=100), so the test fails on the old
 * behaviour: 0.535 * 0.75 = 0.40 and 0.535 * 1.15 = 0.62, where the solver says 0.5811 and
 * 0.5092.
 */
import { describe, expect, it } from "vitest";

import {
  ROAD_WHEEL_STEER_SERIES_LABEL,
  ROAD_WHEEL_STEER_TITLE,
  cornerUtilisation,
  formatSignedDelta,
  formatUtilisation,
  steerAngleAxis,
} from "../lib/handlingDisplay";

const REAL_POINT = {
  ay_g: 0.5333,
  mu_util_f: 0.535,
  mu_util_r: 0.5215,
  mu_util_fl: 0.5811,
  mu_util_fr: 0.5092,
  mu_util_rl: 0.5571,
  mu_util_rr: 0.5014,
};

describe("4-corner tire utilization", () => {
  it("shows each wheel's own number from the solver", () => {
    const util = cornerUtilisation(REAL_POINT);
    expect(formatUtilisation(util.fl)).toBe("0.58");
    expect(formatUtilisation(util.fr)).toBe("0.51");
    expect(formatUtilisation(util.rl)).toBe("0.56");
    expect(formatUtilisation(util.rr)).toBe("0.50");
  });

  it("never shows the axle figure scaled by a hardcoded factor", () => {
    const util = cornerUtilisation(REAL_POINT);
    // 0.535 * 0.75, 0.535 * 1.15, 0.5215 * 0.78, 0.5215 * 1.08 - the old display.
    expect(formatUtilisation(util.fl)).not.toBe("0.40");
    expect(formatUtilisation(util.fr)).not.toBe("0.62");
    expect(formatUtilisation(util.rl)).not.toBe("0.41");
    expect(formatUtilisation(util.rr)).not.toBe("0.56");
  });

  it("keeps the inner wheel above the outer wheel, as the solver computes it", () => {
    const util = cornerUtilisation(REAL_POINT);
    expect(util.fl!).toBeGreaterThan(util.fr!);
    expect(util.rl!).toBeGreaterThan(util.rr!);
  });

  it("shows a dash, not a scaled axle number, when the point carries no per-wheel value", () => {
    const util = cornerUtilisation({ mu_util_f: 0.535, mu_util_r: 0.5215 });
    expect(util.fl).toBeNull();
    expect(formatUtilisation(util.fl)).toBe("—");
    expect(formatUtilisation(util.fr)).toBe("—");
  });

  it("shows a dash when there is no point at all", () => {
    expect(formatUtilisation(cornerUtilisation(null).fl)).toBe("—");
  });
});

describe("setup comparison deltas", () => {
  it("keeps a real small change visible instead of printing zero", () => {
    expect(formatSignedDelta(0.003, "deg/g")).toBe("+0.003 deg/g");
    expect(formatSignedDelta(-0.003, "deg/g")).toBe("-0.003 deg/g");
  });

  it("still prints a true zero as zero", () => {
    expect(formatSignedDelta(0, "deg/g")).toBe("0.00 deg/g");
  });

  it("keeps two decimals for ordinary changes", () => {
    expect(formatSignedDelta(0.0123, "deg/g")).toBe("+0.01 deg/g");
    expect(formatSignedDelta(-0.42, "G")).toBe("-0.42 G");
  });

  it("says a change is under 0.001 rather than showing a zero it does not have", () => {
    expect(formatSignedDelta(0.0002, "deg/g")).toBe("+<0.001 deg/g");
  });
});

describe("steering chart axis", () => {
  it("says road-wheel angle, because that is what the series is", () => {
    const axis = steerAngleAxis({});
    expect(axis.title.text).toBe("Road-Wheel Steer Angle (deg)");
    expect(axis.title.text).not.toMatch(/Steering Wheel Angle/);
  });

  it("names the steer series on the yaw chart as road-wheel too", () => {
    expect(ROAD_WHEEL_STEER_SERIES_LABEL).toBe("Road-Wheel Steer (deg)");
    expect(ROAD_WHEEL_STEER_TITLE).not.toMatch(/Steering Input/);
  });

  it("keeps the base axis styling it was given", () => {
    const axis = steerAngleAxis({ gridcolor: "#222" }) as Record<string, unknown>;
    expect(axis.gridcolor).toBe("#222");
  });
});
