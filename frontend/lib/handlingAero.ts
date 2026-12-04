/**
 * lib/handlingAero.ts
 *
 * What the handling model's C_l means, in one place.
 *
 * physics/handling_model.py forms
 *
 *     F_aero_l = 0.5 * rho * C_l * frontal_area * v^2
 *
 * and adds it to the axle loads (Fz_f_total = ... + F_aero_l * b / L). A
 * positive C_l therefore PRESSES THE CAR INTO THE ROAD. It is a downforce
 * coefficient, not a lift coefficient. The request field keeps the name `C_l`
 * (renaming it would change the API and every saved setup), so the sign
 * convention is stated wherever the number is shown instead.
 *
 * Nothing here changes a stored value. A saved setup with C_l = 1.65 still
 * sends 1.65 and still produces the same downforce; it now reads as
 * "downforce coefficient 1.65 (positive = downforce)".
 */

export const HANDLING_AERO_LABEL = "Downforce coefficient Cl (positive = downforce)";

export type HandlingAeroSense = "downforce" | "lift" | "none";

/** Which way the handling solver pushes the car for this C_l. */
export function handlingAeroSense(cl: number): HandlingAeroSense {
  if (!Number.isFinite(cl) || cl === 0) return "none";
  return cl > 0 ? "downforce" : "lift";
}

/**
 * Vertical aero force the solver applies, N. Positive adds to axle load
 * (downforce), negative takes load off. Same expression as handling_model.py.
 */
export function handlingAeroVerticalForceN(cl: number, frontalAreaM2: number, speedMps: number, rho = 1.225): number {
  return 0.5 * rho * cl * frontalAreaM2 * speedMps * speedMps;
}
