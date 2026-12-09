import { describe, expect, it } from "vitest";

import { peakTransmissibility, seriesSpringRate, transmissibility, type NvhParams } from "../lib/nvhModel";

/** The page's own defaults. */
const DEFAULTS: NvhParams = {
  m_s: 300.0,
  m_u: 35.0,
  k_s: 25000.0,
  c: 1500.0,
  k_t: 200000.0,
  bushing_stiffness: 1000000.0,
};

const GRID = Array.from({ length: 4000 }, (_, i) => 0.1 + (i * 249.9) / 3999);

/** The plain 2-DOF quarter car, written out separately so the limiting case has an oracle that
 *  does not go through the code under test. */
function twoDofTx(p: NvhParams, frequencies: number[]): number[] {
  return frequencies.map((f) => {
    const w = 2 * Math.PI * f;
    const z11r = -p.m_s * w * w + p.k_s;
    const z11i = w * p.c;
    const z12r = -p.k_s;
    const z12i = -w * p.c;
    const z22r = -p.m_u * w * w + p.k_s + p.k_t;
    const z22i = w * p.c;
    const detR = z11r * z22r - z11i * z22i - (z12r * z12r - z12i * z12i);
    const detI = z11r * z22i + z11i * z22r - (z12r * z12i + z12i * z12r);
    const absDet = Math.sqrt(detR * detR + detI * detI);
    if (absDet <= 1e-10) return 0;
    const numR = p.k_t * z12r;
    const numI = p.k_t * z12i;
    return Math.sqrt(numR * numR + numI * numI) / absDet;
  });
}

describe("NVH top mount in series with the spring", () => {
  it("peaks above 1.0 m/m at the sprung resonance, not below it", () => {
    const peak = peakTransmissibility(DEFAULTS, GRID);
    expect(peak.value).toBeGreaterThan(1.0);

    const kSeries = seriesSpringRate(DEFAULTS.k_s, DEFAULTS.bushing_stiffness);
    const fResonance = Math.sqrt(kSeries / DEFAULTS.m_s) / (2 * Math.PI);
    expect(peak.frequencyHz).toBeGreaterThan(fResonance * 0.85);
    expect(peak.frequencyHz).toBeLessThan(fResonance * 1.15);
  });

  it("recovers the standard 2-DOF quarter car when the mount is rigid", () => {
    const rigid: NvhParams = { ...DEFAULTS, bushing_stiffness: Number.POSITIVE_INFINITY };
    const ours = Array.from(transmissibility(rigid, GRID));
    const oracle = twoDofTx(DEFAULTS, GRID);
    for (let i = 0; i < ours.length; i++) {
      expect(ours[i]).toBeCloseTo(oracle[i], 9);
    }
  });

  it("has no parallel mount path: the peak converges instead of growing without bound", () => {
    const at = (k: number) => peakTransmissibility({ ...DEFAULTS, bushing_stiffness: k }, GRID).value;
    const rigid = peakTransmissibility({ ...DEFAULTS, bushing_stiffness: Number.POSITIVE_INFINITY }, GRID).value;
    const stiff = at(1e9);
    const soft = at(1e6);

    expect(soft).toBeLessThan(stiff);
    expect(stiff).toBeLessThanOrEqual(rigid * 1.0001);
    expect(Math.abs(stiff - rigid) / rigid).toBeLessThan(0.005);
  });

  it("cannot amplify anything when the mount carries nothing", () => {
    // A mount at zero stiffness still transmits the static ride height (both masses settle with
    // the road), so the check is that the resonance disappears: no amplification above 1.
    const peak = peakTransmissibility({ ...DEFAULTS, bushing_stiffness: 1e-3 }, GRID);
    expect(peak.value).toBeLessThan(1.0);
  });

  it("rejects the shape this page shipped once, which put the mount in parallel as well", () => {
    // Series in the numerator and, at the same time, k_b added to the unsprung corner in the
    // denominator. Reconstructed here so the guard's threshold has teeth: this shape cannot
    // reach 1.0, so the >1.0 assertion above would have failed on it.
    const kSeries = seriesSpringRate(DEFAULTS.k_s, DEFAULTS.bushing_stiffness);
    let worst = 0;
    for (const f of GRID) {
      const w = 2 * Math.PI * f;
      const z11r = -DEFAULTS.m_s * w * w + kSeries;
      const z11i = w * DEFAULTS.c;
      const z12r = -kSeries;
      const z12i = -w * DEFAULTS.c;
      const z22r = -DEFAULTS.m_u * w * w + kSeries + DEFAULTS.bushing_stiffness + DEFAULTS.k_t;
      const z22i = w * DEFAULTS.c;
      const detR = z11r * z22r - z11i * z22i - (z12r * z12r - z12i * z12i);
      const detI = z11r * z22i + z11i * z22r - (z12r * z12i + z12i * z12r);
      const absDet = Math.sqrt(detR * detR + detI * detI);
      const numR = DEFAULTS.k_t * z12r;
      const numI = DEFAULTS.k_t * z12i;
      if (absDet > 1e-10) worst = Math.max(worst, Math.sqrt(numR * numR + numI * numI) / absDet);
    }
    expect(worst).toBeLessThan(1.0);
  });
});
