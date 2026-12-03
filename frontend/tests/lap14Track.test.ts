import { describe, expect, it } from "vitest";

import { buildTrack } from "../lib/v2/lap14Track";

/**
 * The form has to be able to express every legal solver input it offers, so a
 * zero-length corner window must build a straight rather than being rejected.
 */
describe("14-DOF test track builder", () => {
  const base = { length: "300", radius: "80", cornerStart: "100", cornerEnd: "220" };

  it("puts curvature only inside the corner window", () => {
    const t = buildTrack(base);
    expect("error" in t).toBe(false);
    if ("error" in t) return;
    expect(t.straight).toBe(false);
    expect(t.curvatures).toHaveLength(t.distances.length);
    const inside = t.distances.map((d, i) => [d, t.curvatures[i]] as const).filter(([d]) => d >= 100 && d <= 220);
    const outside = t.distances.map((d, i) => [d, t.curvatures[i]] as const).filter(([d]) => d < 100 || d > 220);
    expect(inside.every(([, k]) => Math.abs(k - 1 / 80) < 1e-12)).toBe(true);
    expect(outside.every(([, k]) => k === 0)).toBe(true);
  });

  it("treats a zero-length corner window as a straight, with zero curvature everywhere", () => {
    const t = buildTrack({ ...base, cornerStart: "100", cornerEnd: "100" });
    expect("error" in t).toBe(false);
    if ("error" in t) return;
    expect(t.straight).toBe(true);
    expect(t.curvatures.every((k) => k === 0)).toBe(true);
    expect(t.distances[t.distances.length - 1]).toBe(300);
  });

  it("accepts a corner that ends at the end of the track", () => {
    const t = buildTrack({ ...base, cornerStart: "220", cornerEnd: "300" });
    expect("error" in t).toBe(false);
    if ("error" in t) return;
    expect(t.curvatures.some((k) => k > 0)).toBe(true);
  });

  it("still rejects a corner that ends before it starts, or runs off the track", () => {
    expect(buildTrack({ ...base, cornerStart: "220", cornerEnd: "100" })).toHaveProperty("error");
    expect(buildTrack({ ...base, cornerStart: "100", cornerEnd: "400" })).toHaveProperty("error");
    expect(buildTrack({ ...base, cornerStart: "-10", cornerEnd: "100" })).toHaveProperty("error");
  });

  it("keeps the physical floors", () => {
    expect(buildTrack({ ...base, length: "40" })).toHaveProperty("error");
    expect(buildTrack({ ...base, radius: "10" })).toHaveProperty("error");
    expect(buildTrack({ ...base, length: "abc" })).toHaveProperty("error");
  });
});
