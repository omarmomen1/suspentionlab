/**
 * The 7-DOF full-car validity card, moved out of the page so its arithmetic can be tested.
 *
 * The bug this fixes: `res.rms_heave_accel ?? 0` turned an absent measurement into 0.000 m/s², and
 * 0.000 m/s² sits comfortably inside the ISO 2631 comfort band, so a response that carried no RMS
 * heave scored "pass" on it and lifted the card's score. A check that cannot be evaluated is not a
 * check that passed.
 *
 * A check whose input the response does not carry is left out of the list, which is the pattern the
 * half-car result card already uses for its row: it spreads the row only when the value is finite.
 * The score divides by the checks that were actually evaluated, so it reports how much of the card
 * could be answered instead of treating the unanswered part as a pass.
 */
import type { ValidityReport } from "../components/ModelValidity";

export interface FullCarValidityInput {
  /** Peak roll magnitude in degrees, or null when the response carried no roll channel. */
  peakRollDeg: number | null;
  /** Peak pitch magnitude in degrees, or null when the response carried no pitch channel. */
  peakPitchDeg: number | null;
  /** RMS heave acceleration in m/s², or null when the response carried no such figure. */
  rmsHeaveAccel: number | null;
}

export function evaluateFullCarValidity(input: FullCarValidityInput): ValidityReport {
  const checks: ValidityReport["checks"] = [];

  if (input.peakRollDeg !== null) {
    checks.push({
      label: "Roll Angle Domain (< 8°)",
      status: input.peakRollDeg < 5 ? "pass" : input.peakRollDeg < 8 ? "warn" : "fail",
      detail: `Peak roll = ${input.peakRollDeg.toFixed(2)}° (Linear multi-body suspension assumption)`,
    });
  }
  if (input.peakPitchDeg !== null) {
    checks.push({
      label: "Pitch Angle Domain (< 6°)",
      status: input.peakPitchDeg < 4 ? "pass" : input.peakPitchDeg < 6 ? "warn" : "fail",
      detail: `Peak pitch = ${input.peakPitchDeg.toFixed(2)}° (Small-angle LTI kinematic validity)`,
    });
  }
  if (input.rmsHeaveAccel !== null) {
    checks.push({
      label: "Heave Comfort (ISO 2631)",
      status: input.rmsHeaveAccel < 0.5 ? "pass" : input.rmsHeaveAccel < 1.2 ? "warn" : "fail",
      detail: `RMS Heave = ${input.rmsHeaveAccel.toFixed(3)} m/s²`,
    });
  }

  const passCount = checks.filter((c) => c.status === "pass").length;
  const warnCount = checks.filter((c) => c.status === "warn").length;
  // No check evaluated is not a score of zero either: it is a card with nothing to say, and the
  // caller renders the absence rather than a band.
  const score = checks.length === 0 ? 0 : Math.round((passCount * 100 + warnCount * 50) / checks.length);
  const band = score >= 80 ? "High" : score >= 50 ? "Medium" : "Low";

  return {
    score,
    band,
    summary:
      checks.length === 0
        ? "7-DOF Full Car Multi-Body LTI State-Space Verification - this run reported none of the channels the checks need"
        : "7-DOF Full Car Multi-Body LTI State-Space Verification",
    checks,
  };
}
