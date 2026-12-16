import { describe, expect, it } from "vitest";
import {
  DAMPING_REFERENCE_VELOCITY_MM_S,
  dampingBranchBasis,
  dampingRatioLabel,
  dampingRatioTitle,
  secantDampingAt,
} from "../lib/quarterCarBasis";

/**
 * Why this test exists.
 *
 * /quarter-car used to print one "Damping Ratio ζ" computed from the linear damper rate c, with no
 * velocity attached and no word about the two branches. A hydraulic damper has no single ratio: it
 * depends on the velocity it is quoted at, and compression and rebound are separate curves that can
 * differ by a factor of four. With a damper curve loaded the linear c is not even what the solver
 * integrates (physics/damper_model.py prefers the curve), so the printed ratio described a damper the
 * user had replaced.
 *
 * Fixture: Squadra Corse PoliTo SC24, damper set 1, digitised from the supplier dynamometer plot in
 * Politecnico di Torino MSc thesis 42102, Figure 4.2 (page 50). Digitisation is tagged as such: axes
 * frame at 400 dpi gives 0.2731 mm/s and 1.0076 N per pixel, and repeat reads of the same curve agree
 * within 2 N on the flat parts and up to 8 N where the curve is steep.
 */
const SET1_V = [-200, -150, -100, -80, -60, -40, -25, -20, -15, 15, 20, 25, 40, 60, 80, 100, 150, 200];
const SET1_F = [-157.9, -134.9, -130.7, -125.7, -119.6, -124.7, -111.6, -113.6, -81.7, 61.1, 81.4, 83.4, 89.9, 93.3, 92.9, 104.2, 108.1, 117.6];

const SC24 = { mS: 51.0, kW: 70000.0, MR: 1.0 };

describe("secant damping at a stated velocity", () => {
  it("reads the compression branch at 20 mm/s", () => {
    const c = secantDampingAt({ v: SET1_V, f: SET1_F }, 20, "compression");
    expect(c).not.toBeNull();
    // 113.6 N at 20 mm/s = 5680 Ns/m at the damper
    expect(c as number).toBeGreaterThan(5600);
    expect(c as number).toBeLessThan(5760);
  });

  it("reads the rebound branch at 20 mm/s", () => {
    const c = secantDampingAt({ v: SET1_V, f: SET1_F }, 20, "rebound");
    expect(c).not.toBeNull();
    // 81.4 N at 20 mm/s = 4070 Ns/m
    expect(c as number).toBeGreaterThan(4000);
    expect(c as number).toBeLessThan(4140);
  });

  it("returns null when the curve does not reach the velocity", () => {
    expect(secantDampingAt({ v: SET1_V, f: SET1_F }, 900, "compression")).toBeNull();
  });
});

describe("branch basis", () => {
  const basis = dampingBranchBasis({ v: SET1_V, f: SET1_F }, SC24);

  it("quotes both branches at the reference velocity", () => {
    expect(basis).not.toBeNull();
    expect(basis!.referenceVelocityMmS).toBe(DAMPING_REFERENCE_VELOCITY_MM_S);
    expect(basis!.compression.zeta).toBeCloseTo(1.503, 2);
    expect(basis!.rebound.zeta).toBeCloseTo(1.077, 2);
  });

  it("reports the asymmetry between the branches", () => {
    expect(basis!.asymmetry).toBeCloseTo(1.395, 2);
    expect(basis!.asymmetry).toBeGreaterThan(1.2);
  });
});

describe("what the page says about the number", () => {
  it("never presents the linear ratio as having no basis", () => {
    const label = dampingRatioLabel(false);
    expect(label).toMatch(/linear/i);
    expect(label).toMatch(/no velocity basis/i);
  });

  it("states the velocity and the two-branch equivalence when a curve is loaded", () => {
    const label = dampingRatioLabel(true);
    expect(label).toContain(`${DAMPING_REFERENCE_VELOCITY_MM_S} mm/s`);
    expect(label).toMatch(/energy-equivalent/i);
    expect(label).toMatch(/both branches/i);
  });

  it("explains the basis in the tooltip", () => {
    const title = dampingRatioTitle(true);
    expect(title).toMatch(/compression/i);
    expect(title).toMatch(/rebound/i);
    expect(title).toMatch(/velocity/i);
  });
});
