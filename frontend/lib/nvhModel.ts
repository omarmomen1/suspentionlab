/**
 * lib/nvhModel.ts
 *
 * The NVH preview's transfer model, as a pure function so a test can hold it to the physics
 * without rendering the page.
 *
 * Topology. The load path from the road to the body is: road -> tyre (k_t) -> unsprung mass ->
 * spring (k_s) and damper (c) -> top mount (k_b) -> sprung mass. The top mount sits between the
 * top of the strut and the body, so the wheel-to-body path passes through the mount and the
 * spring one after the other: they are in series, and the stiffness the body feels is
 *
 *     k_series = k_s * k_b / (k_s + k_b)
 *
 * That single element appears in the numerator and the denominator of the transfer function, and
 * nowhere else. The shape this page shipped once added the mount at the unsprung corner as well,
 * which is a parallel path no suspension produces: the same element was in series in the
 * numerator and in parallel in the denominator, and the curve described no real arrangement. It
 * drove the resonance peak about seven times low.
 *
 * Limiting cases, both asserted in tests/nvhTopMountSeries.test.ts:
 *   k_b -> infinity  a rigid mount: the model must collapse to the standard 2-DOF quarter car
 *   k_b -> 0         no load path to the body: the body cannot move, transmissibility goes to 0
 */

export type NvhParams = {
  m_s: number;
  m_u: number;
  k_s: number;
  c: number;
  k_t: number;
  bushing_stiffness: number;
};

/** Series combination of the spring and the top mount. A rigid mount returns the spring alone. */
export function seriesSpringRate(kSpring: number, kBushing: number): number {
  if (!Number.isFinite(kBushing)) return kSpring;
  const sum = kSpring + kBushing;
  if (!(sum > 0)) return 0;
  return (kSpring * kBushing) / sum;
}

/**
 * Magnitude of body displacement per unit road displacement, |z_s / z_r|, from the impedance
 * matrix of the two masses connected through the series spring and the damper.
 */
export function transmissibility(params: NvhParams, frequencies: ArrayLike<number>): Float64Array {
  const kSeries = seriesSpringRate(params.k_s, params.bushing_stiffness);
  const out = new Float64Array(frequencies.length);
  for (let i = 0; i < frequencies.length; i++) {
    const w = 2 * Math.PI * frequencies[i];
    const w2 = w * w;

    const z11r = -params.m_s * w2 + kSeries;
    const z11i = w * params.c;
    const z12r = -kSeries;
    const z12i = -w * params.c;
    const z22r = -params.m_u * w2 + kSeries + params.k_t;
    const z22i = w * params.c;

    const detR = z11r * z22r - z11i * z22i - (z12r * z12r - z12i * z12i);
    const detI = z11r * z22i + z11i * z22r - (z12r * z12i + z12i * z12r);
    const absDet = Math.sqrt(detR * detR + detI * detI);

    if (absDet > 1e-10) {
      const numR = params.k_t * z12r;
      const numI = params.k_t * z12i;
      out[i] = Math.sqrt(numR * numR + numI * numI) / absDet;
    }
  }
  return out;
}

export type NvhPeak = { frequencyHz: number; value: number };

/** Where the transfer function is largest, over the frequencies it was evaluated at. */
export function peakTransmissibility(params: NvhParams, frequencies: ArrayLike<number>): NvhPeak {
  const tx = transmissibility(params, frequencies);
  let best = -Infinity;
  let at = 0;
  for (let i = 0; i < tx.length; i++) {
    if (tx[i] > best) {
      best = tx[i];
      at = i;
    }
  }
  return { frequencyHz: frequencies[at] ?? 0, value: best };
}
