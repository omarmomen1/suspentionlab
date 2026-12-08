/**
 * lib/quarterCarBasis.ts
 *
 * What /quarter-car's damper number is measured at, in the words the page uses to say it.
 *
 * The value entered in the Damping field is a rate at the damper. The solver works on the
 * wheel-referenced rate, c_w = c x MR^2 (physics/quarter_car.py: the c_w property, used by
 * build_state_space and by the modal damping ratio the decision card reports). At the page's
 * defaults that is 2050 x 0.85^2 = 1481.125 Ns/m, not 2050.
 *
 * Enter a wheel-referenced rate in that field and the model scales it down a second time, so the
 * damping ratio it reports comes out low by a factor of MR^2.
 */

/** The wheel-referenced damping the solver integrates, from the damper rate at the damper. */
export function wheelDampingNPerM(damperRateNPerM: number, motionRatio: number): number {
  return damperRateNPerM * motionRatio ** 2;
}

/** One line under the field. */
export function dampingBasisHint(damperRateNPerM: number, motionRatio: number): string {
  const wheel = wheelDampingNPerM(damperRateNPerM, motionRatio);
  return `At the damper, not at the wheel. The model uses c x MR^2 = ${wheel.toFixed(1)} Ns/m at the wheel.`;
}

/** The full sentence, as the field's tooltip. */
export function dampingBasisTitle(damperRateNPerM: number, motionRatio: number): string {
  const wheel = wheelDampingNPerM(damperRateNPerM, motionRatio);
  return (
    `This field takes the damper rate at the damper. The model scales it to the wheel by MR^2: ` +
    `${damperRateNPerM} x ${motionRatio}^2 = ${wheel.toFixed(1)} Ns/m, and the damping ratio it reports is ` +
    `computed from that wheel-referenced rate. A wheel-referenced rate entered here would be scaled down a ` +
    `second time, and the reported ratio would come out low by a factor of MR^2.`
  );
}
