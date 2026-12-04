/**
 * lib/units.ts
 *
 * The unit labels the anti-roll bar rate is quoted in, in one place so no two
 * files can drift apart again.
 *
 * Two different physical quantities travel under the name "ARB rate" in this
 * codebase, and both are correct where they are used:
 *
 * 1. A roll-stiffness term, N*m/rad. The handling model forms axle roll
 *    stiffness as
 *
 *        0.5 * K_spring * track^2 + K_arb
 *
 *    (physics/handling_model.py), so its K_arb enters in N*m/rad, and the
 *    backend's own setup comparison quotes the same parameter in Nm/rad
 *    (physics/handling_analysis.py). The handling report and the /handling
 *    page read this one: ARB_RATE_UNIT.
 *
 * 2. A wheel rate, N/m, the rate felt at one wheel. The canonical suspension
 *    spec's k_arb is listed at the wheel in N/m
 *    (physics/constraint_optimizer.py:385, k_arb_front and k_arb_rear), and its
 *    roll stiffness adds it to the spring's wheel rate before the track term,
 *
 *        K_phi = (k_spring + k_arb) * track^2 / 2
 *
 *    (physics/suspension_aero_coupling.py:528). k_spring there is already a
 *    wheel rate, which is why no motion-ratio factor appears: the mr^2 belongs
 *    to the step that turns a spring rate into a wheel rate, and it has already
 *    happened by the time these two numbers reach this formula.
 *
 *    The setup diff, the sensitivity page and the lap-sim setup panel read this
 *    one, in N/m, kN/m or N/mm: ARB_WHEEL_RATE_UNIT, KN_PER_M, N_PER_MM.
 *
 * Quoting the wheel rate in Nm/rad, or the roll-stiffness term in N/m, is the
 * defect this module exists to prevent. Pick the constant that matches the
 * backend field you are reading, never the one that looks familiar.
 */

/** ARB rate as a roll-stiffness term: roll moment per radian of body roll. */
export const ARB_RATE_UNIT = "Nm/rad";

/** ARB rate as a wheel rate: force at one wheel per metre of wheel travel. */
export const ARB_WHEEL_RATE_UNIT = "N/m";

/** Spring rate as a wheel rate: force per metre of wheel travel. */
export const SPRING_RATE_UNIT = "N/m";

/** N/m divided by 1000, for a panel that shows a wheel rate in kilonewtons. */
export const KN_PER_M = "kN/m";

/** N/m divided by 1000, for a panel that works in millimetres of wheel travel. */
export const N_PER_MM = "N/mm";
