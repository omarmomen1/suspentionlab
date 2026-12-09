/**
 * lib/decisionWording.ts
 *
 * Every sentence the Engineering Decision Engine puts on screen, in one place, so the wording
 * can be read and tested without a browser.
 *
 * The rule these sentences follow:
 *
 *   The engine may say what the model computed, which threshold or target it compared that
 *   against and where the threshold comes from, and what the comparison implies inside this
 *   model. It may not assert fitness for a purpose the model cannot support: no sign-off, no
 *   certification, no "safe", no optimum on a frontier that was never computed, no claim about
 *   a quantity the run did not produce, and no provenance value that is not this run's own.
 *
 * The thresholds below are the ones the card has always used. They are named here so the tests
 * and the card read the same numbers.
 */

export const ISO_COMFORT_LIMIT = 0.315; // m/s^2, ISO 2631-1 comfortable
export const ISO_UNCOMFORTABLE_LIMIT = 0.63; // m/s^2, ISO 2631-1 uncomfortable
export const TRAVEL_LIMIT_MM = 70;
export const ZETA_LOW = 0.25;
export const ZETA_HIGH = 0.65;
export const ZETA_TARGET_LOW = 0.3;
export const ZETA_TARGET_HIGH = 0.4;
export const F_N_HIGH_HZ = 1.8;
export const PASSENGER_COMFORT_BAND_HZ: readonly [number, number] = [1.1, 1.4];

export interface DecisionFacts {
  /** Body acceleration RMS in m/s^2, or null when the run did not produce one. */
  accelRms: number | null;
  /** True only when accelRms came from the Wk-weighted field. */
  accelIsIsoWeighted: boolean;
  /** Peak suspension travel in mm, or null. */
  travelMaxMm: number | null;
  zeta: number;
  /** False when zeta is the uncoupled c/c_crit estimate rather than the solver's modal value. */
  zetaFromSolver: boolean;
  fNHz: number;
  /** False when fNHz is the uncoupled sqrt(k_w/m_s) estimate. */
  fNFromSolver: boolean;
  /** Damper rate as entered, at the damper. */
  damperRateNPerM: number;
  /** 2*sqrt(k_w*m_s), the critical damping of the sprung mass on the wheel rate. */
  criticalDampingNPerM: number;
  motionRatio: number;
  /** Validity tier after gating: VALIDATED, UNVALIDATED or OUT-OF-DOMAIN. */
  validityTier: string;
  validityScore: number | null;
  roadProfile: string;
  modelLabel: string;
  modelVersion: string | null;
  solverLabel: string | null;
  buildLabel: string | null;
  runId: string | null;
}

export interface DecisionTexts {
  verdictLabel: string;
  verdictDesc: string;
  mechanism: string;
  recommendation: string;
  trustLine: string;
  provenance: {
    model: string;
    solver: string;
    build: string;
    run: string;
    roadProfile: string;
  };
}

const NOT_REPORTED = "not reported by this run";

function pct(score: number | null): string {
  return score === null ? "" : ` (${score}% of the model's checks passed)`;
}

function accelUnit(f: DecisionFacts): string {
  return f.accelIsIsoWeighted ? "m/s^2 RMS, Wk-weighted" : "m/s^2 RMS, not Wk-weighted";
}

function weightCaveat(f: DecisionFacts): string {
  return f.accelIsIsoWeighted
    ? ""
    : " This run's RMS is not Wk-weighted, so the comparison to the ISO reference is approximate.";
}

function zetaNote(f: DecisionFacts): string {
  return f.zetaFromSolver ? "" : " (uncoupled estimate)";
}

function fNNote(f: DecisionFacts): string {
  return f.fNFromSolver ? "" : " (uncoupled estimate)";
}

/** The damper rate that would put the uncoupled damping ratio on a target, back at the damper. */
export function damperRateForZeta(f: DecisionFacts, target: number): number {
  const mr2 = Math.max(f.motionRatio * f.motionRatio, 1e-6);
  return Math.round((f.criticalDampingNPerM * target) / mr2);
}

export function verdictFor(f: DecisionFacts): { label: string; desc: string } {
  if (f.accelRms === null) {
    return {
      label: "NEUTRAL / BASELINE",
      desc: "This run produced no body acceleration RMS, so nothing is compared here.",
    };
  }
  const a = f.accelRms.toFixed(3);
  const weightedLabel = f.accelIsIsoWeighted ? "ISO 2631-1 Wk" : "unweighted RMS";
  if (f.accelRms < ISO_COMFORT_LIMIT) {
    return {
      label: `EXCELLENT (${weightedLabel})`,
      desc:
        `Body acceleration is ${a} ${accelUnit(f)}, below the ${ISO_COMFORT_LIMIT} m/s^2 reference ` +
        `ISO 2631-1 sets for a comfortable ride.${weightCaveat(f)}`,
    };
  }
  if (f.accelRms < ISO_UNCOMFORTABLE_LIMIT) {
    return {
      label: `GOOD (${weightedLabel})`,
      desc:
        `Body acceleration is ${a} ${accelUnit(f)}, inside the ${ISO_COMFORT_LIMIT} to ` +
        `${ISO_UNCOMFORTABLE_LIMIT} m/s^2 band ISO 2631-1 calls moderate.${weightCaveat(f)}`,
    };
  }
  return {
    label: `WARNING (${weightedLabel})`,
    desc:
      `Body acceleration is ${a} ${accelUnit(f)}, above the ${ISO_UNCOMFORTABLE_LIMIT} m/s^2 ` +
      `reference ISO 2631-1 calls uncomfortable.${weightCaveat(f)}`,
  };
}

export function mechanismFor(f: DecisionFacts): string {
  const head =
    `Body natural frequency is ${f.fNHz.toFixed(2)} Hz${fNNote(f)} with damping ratio ` +
    `zeta = ${f.zeta.toFixed(3)}${zetaNote(f)}. `;
  if (f.zeta < 0.2) {
    return head + "At this damping ratio the body keeps oscillating after a bump in this model.";
  }
  if (f.zeta > 0.6) {
    return head + "At this damping ratio the model passes road shock through to the chassis at high frequency.";
  }
  return head + "In this range the model decays body motion after a bump without passing the impact through.";
}

export function recommendationFor(f: DecisionFacts): string {
  if (f.validityTier === "OUT-OF-DOMAIN") {
    return (
      `These parameters fall outside the validity checks for this model${pct(f.validityScore)}. ` +
      "Treat the numbers below as extrapolation and correct the flagged limits before using them for setup decisions."
    );
  }
  if (f.zeta < ZETA_LOW) {
    return (
      `Damping ratio zeta = ${f.zeta.toFixed(3)} is low. In this model body motion settles faster ` +
      `toward zeta = ${ZETA_TARGET_LOW}, which is about ${damperRateForZeta(f, ZETA_TARGET_LOW)} Ns/m at the ` +
      `damper (${Math.round(f.damperRateNPerM)} Ns/m now). That is a target inside this model, not a measured optimum.`
    );
  }
  if (f.zeta > ZETA_HIGH) {
    return (
      `Damping ratio zeta = ${f.zeta.toFixed(3)} is high. In this model the high-frequency shock passed ` +
      `to the chassis falls toward zeta = ${ZETA_TARGET_HIGH}, which is about ${damperRateForZeta(f, ZETA_TARGET_HIGH)} Ns/m ` +
      `at the damper (${Math.round(f.damperRateNPerM)} Ns/m now). That is a target inside this model, not a measured optimum.`
    );
  }
  if (f.fNHz > F_N_HIGH_HZ) {
    const [lo, hi] = PASSENGER_COMFORT_BAND_HZ;
    return (
      `Body natural frequency is ${f.fNHz.toFixed(2)} Hz, above the ${lo} to ${hi} Hz band that passenger-car ` +
      "ride work commonly targets. Lowering the spring rate moves this model's frequency toward that band. " +
      "The band is a design convention, not a result of this run."
    );
  }
  if (f.travelMaxMm !== null && f.travelMaxMm > TRAVEL_LIMIT_MM) {
    return (
      `This run used ${f.travelMaxMm.toFixed(1)} mm of suspension travel, above the ${TRAVEL_LIMIT_MM} mm ` +
      "the model treats as its clearance limit. The model has no bump stop unless one is configured, " +
      "so it cannot tell you what happens past that limit."
    );
  }
  if (f.accelRms !== null && f.accelRms >= ISO_UNCOMFORTABLE_LIMIT) {
    return (
      `Body acceleration is ${f.accelRms.toFixed(3)} ${accelUnit(f)}, above the ${ISO_UNCOMFORTABLE_LIMIT} m/s^2 ` +
      "ISO 2631-1 reference for an uncomfortable ride. In this model that comes from the spring rate and the " +
      "single damper rate; there is no separate rebound adjustment to change."
    );
  }
  const parts: string[] = [];
  if (f.accelRms !== null) parts.push(`${f.accelRms.toFixed(3)} ${accelUnit(f)}`);
  parts.push(`zeta = ${f.zeta.toFixed(3)}`);
  parts.push(`f_n = ${f.fNHz.toFixed(2)} Hz`);
  if (f.travelMaxMm !== null) parts.push(`travel ${f.travelMaxMm.toFixed(1)} mm`);
  return (
    `Every threshold this model checks is inside its limit: ${parts.join(", ")}. ` +
    "That is what an uncorrelated 2-DOF quarter car computed for these inputs. " +
    "It is not a Pareto optimum, and it is not a vehicle sign-off."
  );
}

export function trustLineFor(f: DecisionFacts): string {
  if (f.validityTier === "OUT-OF-DOMAIN") {
    return `OUT-OF-DOMAIN${pct(f.validityScore)}: these parameters exceed the model's validity bounds. Treat the predictions as uncalibrated.`;
  }
  if (f.validityTier !== "VALIDATED") {
    if (f.validityScore === null) {
      return "! UNVALIDATED: no validity report was produced for this run. These numbers are model output, not a validated result.";
    }
    return `! ${f.validityTier}${pct(f.validityScore)}: the model's own checks only. Nothing here has been compared against measured data.`;
  }
  return `VALIDATED${pct(f.validityScore)}: the inputs are inside the model's validity checks and this run carries a measured-data comparison.`;
}

export function decisionTexts(f: DecisionFacts): DecisionTexts {
  const { label, desc } = verdictFor(f);
  return {
    verdictLabel: label,
    verdictDesc: desc,
    mechanism: mechanismFor(f),
    recommendation: recommendationFor(f),
    trustLine: trustLineFor(f),
    provenance: {
      model: `${f.modelLabel} (${f.modelVersion ?? NOT_REPORTED})`,
      solver: f.solverLabel ?? NOT_REPORTED,
      build: f.buildLabel ?? NOT_REPORTED,
      run: f.runId ?? NOT_REPORTED,
      roadProfile: f.roadProfile,
    },
  };
}

/** The solver response as the page receives it, plus the params the run was made with. */
export interface DecisionFactSource {
  results: any;
  params: { k_s: number; c: number; m_s: number; MR?: number | null; road_profile?: string };
  /** Validity tier after gating: the caller holds the report, so it decides the tier. */
  validityTier: string;
  validityScore: number | null;
}

/** The intermediate quantities the card also displays, computed once beside the facts. */
export interface DecisionDerived {
  mr: number;
  k_wheel: number;
  c_wheel: number;
  omega_n: number;
  f_n_analytical: number;
  f_n: number;
  c_crit: number;
  zeta_analytical: number;
  zeta: number;
}

/**
 * Build the facts the copy is written from, out of a real solver response.
 *
 * This is the one place the numbers behind the card are read, so the card and the test that
 * checks its wording cannot drift apart: the test calls this with a solver response instead of
 * typing the numbers it expects the copy to contain.
 */
export function buildDecisionFacts(source: DecisionFactSource): {
  facts: DecisionFacts;
  derived: DecisionDerived;
} {
  const { results, params, validityTier, validityScore } = source;

  const mr = params.MR ?? 1.0;
  const k_wheel = params.k_s * mr * mr;
  const c_wheel = params.c * mr * mr;
  const omega_n = Math.sqrt(k_wheel / Math.max(1, params.m_s));
  const f_n_analytical = omega_n / (2 * Math.PI);
  const f_n = results.f_n_s ?? results.kpis?.fn_hz ?? f_n_analytical;
  const c_crit = 2 * Math.sqrt(k_wheel * Math.max(1, params.m_s));
  const zeta_analytical = c_wheel / Math.max(1e-6, c_crit);
  const zeta = results.zeta_s ?? results.kpis?.zeta ?? zeta_analytical;

  const accelRms =
    results.rms_body_accel_wk ??
    results.rms_body_accel ??
    results.kpis?.accel_rms ??
    (results.ddz_s
      ? Math.sqrt(results.ddz_s.reduce((acc: number, v: number) => acc + v * v, 0) / results.ddz_s.length)
      : null);
  const travelMaxMm =
    results.peak_susp_travel != null
      ? Number(results.peak_susp_travel) * 1000
      : (results.kpis?.travel_max_mm ??
        (results.susp_travel ? Math.max(...results.susp_travel.map(Math.abs)) * 1000 : null));

  const facts: DecisionFacts = {
    accelRms,
    accelIsIsoWeighted: results.rms_body_accel_wk != null,
    travelMaxMm,
    zeta,
    zetaFromSolver: results.zeta_s != null || results.kpis?.zeta != null,
    fNHz: f_n,
    fNFromSolver: results.f_n_s != null || results.kpis?.fn_hz != null,
    damperRateNPerM: params.c,
    criticalDampingNPerM: c_crit,
    motionRatio: mr,
    validityTier,
    validityScore,
    roadProfile: params.road_profile ?? "step",
    modelLabel: results.backend || "QuarterCar 2-DOF Lumped Parameter Core",
    modelVersion: results.provenance?.model_version ?? null,
    solverLabel: results.solver ?? results.provenance?.solver ?? results.observability?.solver ?? null,
    buildLabel: results.build?.git_commit ?? results.solver_version ?? null,
    runId: results.run_id ?? null,
  };

  return {
    facts,
    derived: { mr, k_wheel, c_wheel, omega_n, f_n_analytical, f_n, c_crit, zeta_analytical, zeta },
  };
}
