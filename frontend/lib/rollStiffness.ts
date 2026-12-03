/**
 * lib/rollStiffness.ts
 *
 * Elastic roll stiffness from wheel rates, and the front axle's share of it.
 *
 * Both inputs are rates at the wheel, in N/m: a spring's wheel rate (spring
 * rate times motion ratio squared) and an anti-roll bar's rate at the wheel.
 * A roll angle phi lifts one wheel and drops the other by (track / 2) * phi,
 * so a rate k at the wheel resists roll with
 *
 *   K_phi = 2 * k * (track / 2) * (track / 2) = 0.5 * k * track^2   [Nm/rad]
 *
 * The same 0.5 * track^2 term applies to the spring and to the bar: a bar rate
 * quoted at the wheel is not a roll rate. Adding a wheel rate to a roll
 * stiffness without the track term understates it by 0.5 * track^2, which at a
 * 1.62 m track is a factor of 1.31.
 *
 * The page used to add the bar rate to the spring's roll stiffness 1:1, which
 * is what put the front share at 54.6% instead of 55.6% on the default car
 * (springs 30000 N/m, bars 20000 / 10000 N/m, track 1.62 m).
 */

export interface RollStiffnessInputs {
  /** Front spring wheel rate, N/m. */
  kSpringFront: number;
  /** Rear spring wheel rate, N/m. */
  kSpringRear: number;
  /** Front anti-roll bar rate at the wheel, N/m. */
  kArbFront: number;
  /** Rear anti-roll bar rate at the wheel, N/m. */
  kArbRear: number;
  /** Front track width, m. */
  trackFront: number;
  /** Rear track width, m. */
  trackRear: number;
}

export interface RollStiffnessResult {
  /** Front roll stiffness, Nm/rad. */
  frontNmPerRad: number;
  /** Rear roll stiffness, Nm/rad. */
  rearNmPerRad: number;
  /** Front share of the total, 0..1, or null when the total is not positive. */
  frontShare: number | null;
}

/** Roll stiffness of one rate at the wheel, Nm/rad: 0.5 * k * track^2. */
export function cornerRollStiffness(kWheel: number, track: number): number {
  if (!Number.isFinite(kWheel) || !Number.isFinite(track) || track <= 0) return 0;
  return 0.5 * kWheel * track * track;
}

/** Axle roll stiffness from the spring and bar wheel rates, Nm/rad. */
export function axleRollStiffness(kSpringWheel: number, kArbWheel: number, track: number): number {
  return cornerRollStiffness(kSpringWheel, track) + cornerRollStiffness(kArbWheel, track);
}

export function rollStiffnessFrom(inputs: RollStiffnessInputs): RollStiffnessResult {
  const frontNmPerRad = axleRollStiffness(inputs.kSpringFront, inputs.kArbFront, inputs.trackFront);
  const rearNmPerRad = axleRollStiffness(inputs.kSpringRear, inputs.kArbRear, inputs.trackRear);
  const total = frontNmPerRad + rearNmPerRad;
  return {
    frontNmPerRad,
    rearNmPerRad,
    frontShare: total > 0 && Number.isFinite(total) ? frontNmPerRad / total : null,
  };
}
