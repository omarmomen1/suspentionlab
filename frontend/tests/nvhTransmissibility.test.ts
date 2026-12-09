import { describe, expect, it } from "vitest";
import {
  NVH_MAX_HZ,
  NVH_SAMPLES,
  nvhTransmissibility,
  seriesSpringRate,
  sprungResonanceHz,
  transmissibilityAt,
  type NvhParams,
} from "../lib/nvhTransmissibility";

/**
 * The shipped NVH default: the same car the page opens on (app/nvh/page.tsx
 * DEFAULT_PARAMS). 300 kg sprung, 35 kg unsprung, 25 kN/m spring, 1.5 kN·s/m damper,
 * 200 kN/m tire, 1 MN/m mount bushing.
 */
const DEFAULT: NvhParams = {
  m_s: 300,
  m_u: 35,
  k_s: 25000,
  c: 1500,
  k_t: 200000,
  bushing_stiffness: 1e6,
};

const peakFor = (params: NvhParams) => nvhTransmissibility(params).peakTx;

describe("NVH peak transmissibility", () => {
  it("exceeds 1 at resonance: a passive mount cannot attenuate at its own resonance", () => {
    // This is the guard that was written nowhere. A 2-DOF mount in series with a
    // spring has to amplify somewhere near the sprung resonance; a peak at or below
    // 1 means the model has lost the path it is supposed to describe, not that the
    // car is quiet. The two-path form this file replaced (bushing in series in the
    // numerator, parallel in the denominator) returned 0.36 here.
    const { peakTx, peakFreq } = nvhTransmissibility(DEFAULT);
    expect(
      peakTx,
      `peak transmissibility ${peakTx.toFixed(4)} at ${peakFreq.toFixed(3)} Hz must exceed 1`,
    ).toBeGreaterThan(1);
  });

  it("stays above 1 across the range of cars and dampers the page lets you enter", () => {
    const dampers = [500, 1500, 3000, 6000];
    const springs = [15000, 25000, 40000];
    const bushings = [1e5, 5e5, 1e6, 1e7, 1e9];
    const failures: string[] = [];
    for (const c of dampers) {
      for (const k_s of springs) {
        for (const bushing_stiffness of bushings) {
          const params = { ...DEFAULT, c, k_s, bushing_stiffness };
          const peak = peakFor(params);
          if (!(peak > 1)) {
            failures.push(`c=${c} k_s=${k_s} k_bushing=${bushing_stiffness} -> peak ${peak.toFixed(4)}`);
          }
        }
      }
    }
    expect(failures, "every passive mount amplifies at resonance").toEqual([]);
  });

  it("puts the peak at the sprung resonance, not at a numerical artefact", () => {
    const { peakFreq } = nvhTransmissibility(DEFAULT);
    const fn = sprungResonanceHz(DEFAULT);
    // The damped peak sits slightly below the undamped natural frequency; 15% is wide
    // enough for the damping on the page and narrow enough to catch a peak that has
    // moved to the wheel hop (about 12 Hz on this car).
    expect(Math.abs(peakFreq - fn) / fn).toBeLessThan(0.15);
  });

  it("carries the bushing as one series path, so an infinitely stiff bushing is the plain spring", () => {
    // If the bushing were added in parallel anywhere, making it stiff would stiffen the
    // car without limit and the peak would not converge on the k_s-only model.
    const stiff = { ...DEFAULT, bushing_stiffness: 1e9 };
    const withoutBushing = { ...DEFAULT, bushing_stiffness: 1e12 };
    expect(seriesSpringRate(DEFAULT.k_s, 1e9) / DEFAULT.k_s).toBeCloseTo(1, 2);
    expect(peakFor(stiff) / peakFor(withoutBushing)).toBeCloseTo(1, 2);
  });

  it("softening the bushing never raises the peak", () => {
    // A series compliance can only add give: the body sees a softer path, so the peak
    // drops. A parallel path would stiffen the corner and move the peak the other way.
    const peaks = [1e5, 5e5, 1e6, 1e7, 1e9].map((bushing_stiffness) =>
      peakFor({ ...DEFAULT, bushing_stiffness }),
    );
    for (let i = 1; i < peaks.length; i++) {
      expect(peaks[i], `peak must not fall as the bushing stiffens: ${peaks}`).toBeGreaterThanOrEqual(peaks[i - 1]);
    }
  });

  it("would fail if the bushing went back into the denominator in parallel", () => {
    // The regression this guards: the same element in series in the numerator and in
    // parallel in the denominator. Reproduced here as the shape it produced, so the
    // guard above is shown to discriminate rather than merely pass.
    const twoPath = (params: NvhParams, w: number) => {
      const kSeries = seriesSpringRate(params.k_s, params.bushing_stiffness);
      const kParallel = params.k_s + params.bushing_stiffness;
      const z11_r = -params.m_s * w * w + kSeries;
      const z11_i = w * params.c;
      const z12_r = -kSeries;
      const z12_i = -w * params.c;
      const z22_r = -params.m_u * w * w + kParallel + params.k_t;
      const z22_i = w * params.c;
      const det_r = z11_r * z22_r - z11_i * z22_i - (z12_r * z12_r - z12_i * z12_i);
      const det_i = z11_r * z22_i + z11_i * z22_r - (z12_r * z12_i + z12_i * z12_r);
      const absDet = Math.sqrt(det_r * det_r + det_i * det_i);
      if (absDet <= 1e-10) return 0;
      const numR = params.k_t * z12_r;
      const numI = params.k_t * z12_i;
      return Math.sqrt(numR * numR + numI * numI) / absDet;
    };

    let twoPathPeak = 0;
    for (let i = 0; i < NVH_SAMPLES; i++) {
      const f = 0.1 + (i * (NVH_MAX_HZ - 0.1)) / (NVH_SAMPLES - 1);
      twoPathPeak = Math.max(twoPathPeak, twoPath(DEFAULT, 2 * Math.PI * f));
    }
    expect(twoPathPeak, "the two-path form attenuates at resonance, which no mounting does").toBeLessThan(1);
    expect(nvhTransmissibility(DEFAULT).peakTx).toBeGreaterThan(2 * twoPathPeak);
  });

  it("sweeps the band it claims and returns a finite curve", () => {
    const curve = nvhTransmissibility(DEFAULT);
    expect(curve.freqs.length).toBe(NVH_SAMPLES);
    expect(curve.freqs[NVH_SAMPLES - 1]).toBeCloseTo(NVH_MAX_HZ, 6);
    expect(Number.isFinite(curve.maxBoom)).toBe(true);
    expect(Number.isFinite(curve.maxRoar)).toBe(true);
    // The reported peak is the model's peak, not the highest of the 500 drawn samples:
    // the curve is too coarse to land on a 1.3 Hz resonance, so the peak is located
    // between samples and must not be below the best sample either.
    const sampled = Math.max(...Array.from(curve.txMag));
    expect(curve.peakTx).toBeGreaterThanOrEqual(sampled);
    expect(transmissibilityAt(DEFAULT, 2 * Math.PI * curve.peakFreq)).toBeCloseTo(curve.peakTx, 6);
    // A grid-limited peak was 15% low and at the wrong frequency (2.11 at 1.10 Hz).
    expect(curve.peakTx).toBeGreaterThan(sampled * 1.05);
  });
});
