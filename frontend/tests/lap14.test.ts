import { describe, expect, it } from "vitest";
import { attitudeAt, channel, cornerStatesAt, exactPeak, loadPeakAt, peakTravelBucket } from "../lib/v2/lap14";

const tel = {
  unsprung_travel_fl_mm: [0, -1, -2, -1],
  unsprung_travel_fl_mm_min: [0, -1.5, -2.4, -1.1],
  unsprung_travel_fl_mm_max: [0.1, 0, 0, 0.2],
  unsprung_travel_fr_mm: [0, 0, 0, 0],
  wheel_speed_fl_rads: [10, 11, 12, 13],
  wheel_load_fl_n: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
  pitch_deg: Array.from({ length: 20 }, (_, i) => i / 10),
  roll_deg: Array.from({ length: 20 }, (_, i) => -i / 10),
};

describe("exactPeak", () => {
  it("takes the true extremum from bucket extrema, not the thinned line", () => {
    const p = exactPeak(channel(tel, "unsprung_travel_fl_mm"), "min");
    expect(p).toEqual({ value: -2.4, bucket: 2, side: "min" });
  });
  it("returns null when no extrema exist", () => {
    expect(exactPeak(channel(tel, "unsprung_travel_fr_mm"), "min")).toBeNull();
  });
  it("finds the travel peak bucket", () => {
    expect(peakTravelBucket(tel)).toBe(2);
  });
});

describe("index mapping", () => {
  it("reads full-rate loads at bucket*factor", () => {
    const c = cornerStatesAt(tel, 2, 5);
    expect(c[0].loadN).toBe(11);
    expect(c[0].travelMm).toBe(-2);
    expect(c[0].wheelSpeedRads).toBe(12);
  });
  it("clamps past the end and reads pitch/roll at full rate", () => {
    expect(attitudeAt(tel, 3, 5)).toEqual({ pitchDeg: 1.5, rollDeg: -1.5 });
    expect(attitudeAt(tel, 99, 5).pitchDeg).toBeCloseTo(1.9);
  });
});

import { readFileSync } from "node:fs";
import { join } from "node:path";

describe("14dof page labels", () => {
  const src = readFileSync(join(__dirname, "../app/14dof/page.tsx"), "utf8");
  it("states simulation-only and shows all four known limits", () => {
    expect(src).toContain("Simulation only.");
    for (const id of ["braking", "bumpstops", "lateral", "cornerexit"]) expect(src).toContain(`id: "${id}"`);
    expect(src).toContain("45 m/s");
    expect(src).toContain("5.3%");
    expect(src).toContain("CORNER_EXIT");
  });
});

describe("loadPeakAt", () => {
  const times = [0, 0.25, 0.5, 0.75];
  it("places the peak on the full-rate sample it happened on, not on the bucket", () => {
    // sample 7 is in bucket 1 (7 / 5 = 1) and sits 2/5 of the way to bucket 2
    const values = [1, 2, 3, 4, 5, 6, 7, 99, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20];
    const p = loadPeakAt(values, 5, times);
    expect(p).not.toBeNull();
    expect(p!.value).toBe(99);
    expect(p!.t).toBeCloseTo(0.25 + (2 / 5) * 0.25, 6);
  });
  it("returns null when there is nothing to plot", () => {
    expect(loadPeakAt([], 5, times)).toBeNull();
    expect(loadPeakAt([1, 2], 5, [])).toBeNull();
  });
});
