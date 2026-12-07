/**
 * The headline Kus is a mean over 0.08-0.35 G, where an anti-roll bar barely acts. These tests pin
 * the reading the page now quotes beside it, and the comparison of two solves of the same car.
 */
import { describe, expect, it } from "vitest";

import { barStepRows, kusAtG, KUS_LIMIT_READING_G } from "../lib/handlingBalance";

const pts = (rows: Array<[number, number]>) => rows.map(([ay_g, kus_deg_per_g]) => ({ ay_g, kus_deg_per_g }));

describe("kusAtG", () => {
  const points = pts([[0.8, 0.5], [0.9, 0.6], [1.0, 0.7], [1.1, 1.0]]);

  it("returns the point value at a sweep point", () => {
    expect(kusAtG(points, 1.0)).toBeCloseTo(0.7, 12);
  });

  it("interpolates linearly between the bracketing points", () => {
    expect(kusAtG(points, 1.05)).toBeCloseTo(0.85, 12);
  });

  it("is null, never extrapolated, when the sweep stops below the requested G", () => {
    expect(kusAtG(pts([[0.8, 0.5], [0.9, 0.6]]), 1.0)).toBeNull();
  });

  it("is null when there are too few points", () => {
    expect(kusAtG(pts([[1.0, 0.7]]), 1.0)).toBeNull();
    expect(kusAtG(undefined, 1.0)).toBeNull();
  });
});

describe("barStepRows", () => {
  const soft = { kus_linear_deg_per_g: 0.29, ay_peak_g: 1.149, points: pts([[0.9, 0.7], [1.0, 0.8], [1.1, 1.0]]) };
  const stiff = { kus_linear_deg_per_g: 0.29, ay_peak_g: 1.145, points: pts([[0.9, 0.8], [1.0, 1.01], [1.1, 1.3]]) };

  it("shows the bar acting at 1 G while the low-G mean barely moves", () => {
    const rows = barStepRows(soft, stiff);
    const mean = rows.find((r) => r.key === "kus_mean")!;
    const limit = rows.find((r) => r.key === "kus_limit")!;
    expect(KUS_LIMIT_READING_G).toBe(1.0);
    expect(mean.change).toBeCloseTo(0, 12);
    expect(limit.before).toBeCloseTo(0.8, 12);
    expect(limit.after).toBeCloseTo(1.01, 12);
    expect(limit.change).toBeCloseTo(0.21, 12);
  });

  it("carries peak grip and its signed change", () => {
    const peak = barStepRows(soft, stiff).find((r) => r.key === "peak_grip")!;
    expect(peak.change).toBeCloseTo(-0.004, 12);
  });

  it("gives a null change, not a number, when 1 G is not reached", () => {
    const short = { ...stiff, points: pts([[0.8, 0.7], [0.9, 0.8]]) };
    const limit = barStepRows(soft, short).find((r) => r.key === "kus_limit")!;
    expect(limit.after).toBeNull();
    expect(limit.change).toBeNull();
  });
});
