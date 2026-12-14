/**
 * lib/nvhTransmissibility.ts — the 2-DOF acoustic transmissibility the NVH page draws.
 *
 * The page used to compute this inside a `useMemo`, which meant no test could reach
 * it: the numbers were on screen and nothing checked them. It lives here so the
 * physics can be asserted (see tests/nvhTransmissibility.test.ts).
 *
 * The arrangement this models: sprung mass on a spring whose rate is the suspension
 * spring in series with the mount bushing, unsprung mass on the tire spring, damper
 * between the two masses. The bushing is in series in one place only. An earlier
 * version added it to the unsprung corner as well, so the same element was in series
 * in the numerator and in parallel in the denominator: a path no mounting produces.
 *
 * No measurement anywhere: this is a two-degree-of-freedom transfer model, and the
 * page labels it as a relative trend rather than a sound-pressure prediction.
 */

export interface NvhParams {
  /** Sprung (body) mass, kg. */
  m_s: number;
  /** Unsprung (wheel) mass, kg. */
  m_u: number;
  /** Suspension spring rate at the wheel, N/m. */
  k_s: number;
  /** Damping coefficient, N·s/m. */
  c: number;
  /** Tire vertical stiffness, N/m. */
  k_t: number;
  /** Mount bushing stiffness, N/m. In series with the spring, one path. */
  bushing_stiffness: number;
}

export interface NvhCurve {
  freqs: Float32Array;
  txMag: Float32Array;
  aWeightedDb: Float32Array;
  /** Largest A-weighted response in the 30-50 Hz boom band, dB. */
  maxBoom: number;
  /** Largest A-weighted response in the 100-200 Hz roar band, dB. */
  maxRoar: number;
  /** Peak structural transmissibility over the swept band, m/m. */
  peakTx: number;
  /** Frequency the peak sits at, Hz. */
  peakFreq: number;
}

export const NVH_SAMPLES = 500;
export const NVH_MIN_HZ = 0.1;
export const NVH_MAX_HZ = 250;

/** The spring rate the body sees: the suspension spring in series with the bushing. */
export function seriesSpringRate(kSpring: number, kBushing: number): number {
  return (kSpring * kBushing) / (kSpring + kBushing);
}

/** Structural transmissibility |z_body / z_road| at angular frequency w, rad/s. */
export function transmissibilityAt(params: NvhParams, w: number): number {
  const kSpringSeries = seriesSpringRate(params.k_s, params.bushing_stiffness);

  const z11_r = -params.m_s * w * w + kSpringSeries;
  const z11_i = w * params.c;

  const z12_r = -kSpringSeries;
  const z12_i = -w * params.c;

  const z22_r = -params.m_u * w * w + kSpringSeries + params.k_t;
  const z22_i = w * params.c;

  const det_r = z11_r * z22_r - z11_i * z22_i - (z12_r * z12_r - z12_i * z12_i);
  const det_i = z11_r * z22_i + z11_i * z22_r - (z12_r * z12_i + z12_i * z12_r);
  const abs_det = Math.sqrt(det_r * det_r + det_i * det_i);
  if (abs_det <= 1e-10) return 0;

  const num_r = params.k_t * z12_r;
  const num_i = params.k_t * z12_i;
  return Math.sqrt(num_r * num_r + num_i * num_i) / abs_det;
}

/** ISO 2631-1 Wk frequency weighting as a linear gain (same curve the page applies). */
export function wkWeight(f: number): number {
  const f2 = f * f;
  const r_a =
    (148693636 * f2 * f2) /
    ((f2 + 424.36) * Math.sqrt((f2 + 11599.29) * (f2 + 544496.41)) * (f2 + 148693636));
  return r_a > 0 ? 20 * Math.log10(r_a) + 2.0 : -100;
}

export function nvhTransmissibility(params: NvhParams): NvhCurve {
  const freqs = new Float32Array(NVH_SAMPLES);
  const txMag = new Float32Array(NVH_SAMPLES);
  const aWeightedDb = new Float32Array(NVH_SAMPLES);

  for (let i = 0; i < NVH_SAMPLES; i++) {
    const f = NVH_MIN_HZ + (i * (NVH_MAX_HZ - NVH_MIN_HZ)) / (NVH_SAMPLES - 1);
    freqs[i] = f;
    const tx = transmissibilityAt(params, 2 * Math.PI * f);
    txMag[i] = tx;
    aWeightedDb[i] = 20 * Math.log10(Math.max(tx, 1e-6)) + wkWeight(f);
  }

  let maxBoom = -Infinity;
  let maxRoar = -Infinity;
  for (let i = 0; i < NVH_SAMPLES; i++) {
    if (freqs[i] >= 30 && freqs[i] <= 50) maxBoom = Math.max(maxBoom, aWeightedDb[i]);
    if (freqs[i] >= 100 && freqs[i] <= 200) maxRoar = Math.max(maxRoar, aWeightedDb[i]);
  }

  let peakIdx = 0;
  for (let i = 1; i < NVH_SAMPLES; i++) {
    if (txMag[i] > txMag[peakIdx]) peakIdx = i;
  }

  // The curve is 500 linear samples over 250 Hz, so the nearest sample to a 1.3 Hz
  // resonance is up to 0.5 Hz away: reading the peak off the grid reported 2.11 at
  // 1.10 Hz where the mount actually peaks at 2.47 near 1.31 Hz. The peak is located
  // between samples instead, over one grid step either side of the highest sample.
  const step = (NVH_MAX_HZ - NVH_MIN_HZ) / (NVH_SAMPLES - 1);
  const lo = Math.max(NVH_MIN_HZ, freqs[peakIdx] - step);
  const hi = Math.min(NVH_MAX_HZ, freqs[peakIdx] + step);
  const refineSteps = 400;
  let peakTx = -Infinity;
  let peakFreq = freqs[peakIdx];
  for (let i = 0; i <= refineSteps; i++) {
    const f = lo + ((hi - lo) * i) / refineSteps;
    const tx = transmissibilityAt(params, 2 * Math.PI * f);
    if (tx > peakTx) {
      peakTx = tx;
      peakFreq = f;
    }
  }

  return { freqs, txMag, aWeightedDb, maxBoom, maxRoar, peakTx, peakFreq };
}

/** The sprung-mass natural frequency the model's resonance sits at, Hz. */
export function sprungResonanceHz(params: NvhParams): number {
  return Math.sqrt(seriesSpringRate(params.k_s, params.bushing_stiffness) / params.m_s) / (2 * Math.PI);
}
