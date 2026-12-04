/**
 * lib/units.ts
 *
 * Unit labels the handling setup is quoted in, in one place so the page and the
 * report cannot disagree about them.
 *
 * The ARB rate is a roll-stiffness term, not a wheel rate. The handling model
 * forms roll stiffness as
 *
 *     0.5 * K_spring * track^2 + K_arb
 *
 * (handling_model.py), so K_arb enters in N*m/rad, and the backend's own setup
 * comparison quotes the same parameter in Nm/rad (handling_analysis.py). The
 * page's roll stiffness readout closes only that way: on its shipped defaults
 * 0.5 * 30000 * 1.6^2 = 38400 N*m/rad of spring roll stiffness plus 20000 of bar
 * is the 58400 it prints as "Roll stiffness F".
 */

/** Anti-roll bar rate: roll moment per radian of body roll. */
export const ARB_RATE_UNIT = "Nm/rad";

/** Spring rate: force per metre of wheel travel. */
export const SPRING_RATE_UNIT = "N/m";
