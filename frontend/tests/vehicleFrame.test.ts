import { describe, expect, it } from "vitest";

import { HUB_REST_Y, bodyRotationRad, hubY, wheelSpinRad } from "../lib/v2/vehicleFrame";

/**
 * These pin the scene signs to the solver's conventions. Each expectation names
 * the measurement it comes from; see lib/v2/vehicleFrame.ts for the probe.
 */

describe("hub height", () => {
  it("tucks a loaded corner up: negative travel, the compressed corner, draws above rest", () => {
    expect(hubY(-5, 8)).toBeGreaterThan(HUB_REST_Y);
  });

  it("hangs an unloaded corner down: positive travel, in droop, draws below rest", () => {
    expect(hubY(+5, 8)).toBeLessThan(HUB_REST_Y);
  });

  it("scales the drawn travel by the exaggeration the panel labels", () => {
    expect(hubY(0, 8) - hubY(1, 8)).toBeCloseTo(0.008, 6);
    expect(hubY(-1, 8) - hubY(0, 8)).toBeCloseTo(0.008, 6);
    expect(hubY(0, 1) - hubY(10, 1)).toBeCloseTo(0.01, 6);
  });

  it("is strictly decreasing in travel, so no sign flip can hide inside a range", () => {
    const series = [-30, -5, -0.5, 0, 0.5, 5, 30].map((t) => hubY(t, 8));
    for (let i = 1; i < series.length; i++) expect(series[i]).toBeLessThan(series[i - 1]);
  });
});

describe("body rotation", () => {
  it("keeps the pitch sign: nose up is a positive rotation about X, nose at -Z", () => {
    expect(bodyRotationRad(2, 0)[0]).toBeCloseTo((2 * Math.PI) / 180, 9);
    expect(bodyRotationRad(-2, 0)[0]).toBeLessThan(0);
  });

  it("flips the roll sign: solver roll is positive right side down, and +Z rotation lifts +X", () => {
    expect(bodyRotationRad(0, 1)[2]).toBeCloseTo(-Math.PI / 180, 9);
    expect(bodyRotationRad(0, -1)[2]).toBeGreaterThan(0);
  });

  it("leaves the vertical axis alone", () => {
    expect(bodyRotationRad(3, 4)[1]).toBe(0);
  });
});

describe("wheel spin", () => {
  it("turns a forward-rolling wheel forwards: positive wheel speed is a negative X rotation", () => {
    expect(wheelSpinRad(60, 1 / 60)).toBeLessThan(0);
    expect(wheelSpinRad(-60, 1 / 60)).toBeGreaterThan(0);
  });

  it("scales with the frame time and is zero when the wheel is stopped", () => {
    expect(wheelSpinRad(10, 0.1)).toBeCloseTo(-1, 9);
    expect(wheelSpinRad(0, 0.1)).toBeCloseTo(0, 12);
  });
});
