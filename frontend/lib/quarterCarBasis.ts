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
  return `At the damper; the model uses c × MR² = ${wheel.toFixed(1)} Ns/m at the wheel.`;
}

/** The full sentence, as the field's tooltip. */
export function dampingBasisTitle(damperRateNPerM: number, motionRatio: number): string {
  const wheel = wheelDampingNPerM(damperRateNPerM, motionRatio);
  return (
    `This field takes the damper rate at the damper. The model scales it to the wheel by MR²: ` +
    `${damperRateNPerM} × ${motionRatio}² = ${wheel.toFixed(1)} Ns/m, and the damping ratio it reports is ` +
    `computed from that wheel-referenced rate. A wheel-referenced rate entered here would be scaled down a ` +
    `second time, and the reported ratio would come out low by a factor of MR².`
  );
}

/**
 * The velocity a damping ratio has to be quoted at, and the fact that a hydraulic damper has two
 * branches, not one ratio.
 *
 * The number the page printed before this was a single ζ from the linear rate c, with no velocity
 * attached. A measured damper does not work that way: the ratio depends on the velocity it is quoted
 * at, and compression and rebound are separate curves. On the measured SC24 dampers (Politecnico di
 * Torino MSc thesis 42102, Figure 4.2) the compression branch runs 1.3 to 4.1 times the rebound branch
 * at 20 mm/s, so one number cannot describe both.
 *
 * With a damper curve loaded the solver integrates the curve, not c (physics/damper_model.py), and the
 * frequency-domain ζ it reports is an energy-equivalent of the two branches at a chosen RMS velocity
 * (Dixon energy equivalence). The page therefore has to say which velocity, and show the branches.
 */

/** Reference velocity for the branch split, the same 20 mm/s the source thesis quotes its ratios at. */
export const DAMPING_REFERENCE_VELOCITY_MM_S = 20;

export interface DamperCurveInput {
  /** Damper velocity, mm/s. Compression is the negative-velocity branch. */
  v: number[];
  /** Damper force, N, signed the same way as the velocity. */
  f: number[];
}

export type DamperBranchName = "compression" | "rebound";

export interface DampingBranch {
  branch: DamperBranchName;
  velocityMmS: number;
  forceN: number;
  /** Secant damping at the damper, Ns/m. */
  dampingNsPerM: number;
  /** Equivalent damping ratio for this branch alone, referred to the wheel. */
  zeta: number;
}

export interface DampingBasis {
  referenceVelocityMmS: number;
  compression: DampingBranch;
  rebound: DampingBranch;
  /** compression ζ / rebound ζ. 1 means the two branches are symmetric. */
  asymmetry: number;
}

function branchPoints(curve: DamperCurveInput, branch: DamperBranchName): Array<[number, number]> {
  const out: Array<[number, number]> = [];
  const n = Math.min(curve.v.length, curve.f.length);
  for (let i = 0; i < n; i += 1) {
    const v = Number(curve.v[i]);
    const f = Number(curve.f[i]);
    if (!Number.isFinite(v) || !Number.isFinite(f)) continue;
    if (branch === "compression" && v < 0) out.push([Math.abs(v), Math.abs(f)]);
    if (branch === "rebound" && v > 0) out.push([Math.abs(v), Math.abs(f)]);
  }
  out.sort((a, b) => a[0] - b[0]);
  return out;
}

/** Secant damping |F|/|v| at one velocity on one branch, in Ns/m at the damper. Null if not bracketed. */
export function secantDampingAt(
  curve: DamperCurveInput,
  velocityMmS: number,
  branch: DamperBranchName,
): number | null {
  const pts = branchPoints(curve, branch);
  if (pts.length < 2) return null;
  const target = Math.abs(velocityMmS);
  if (target <= 0) return null;
  if (target < pts[0][0] || target > pts[pts.length - 1][0]) return null;
  let force = pts[pts.length - 1][1];
  for (let i = 1; i < pts.length; i += 1) {
    const [v0, f0] = pts[i - 1];
    const [v1, f1] = pts[i];
    if (target >= v0 && target <= v1) {
      force = v1 === v0 ? f1 : f0 + ((target - v0) / (v1 - v0)) * (f1 - f0);
      break;
    }
  }
  return force / (target / 1000);
}

function branchAt(
  curve: DamperCurveInput,
  velocityMmS: number,
  branch: DamperBranchName,
  mS: number,
  kW: number,
  MR: number,
): DampingBranch | null {
  const cDamper = secantDampingAt(curve, velocityMmS, branch);
  if (cDamper === null || mS <= 0 || kW <= 0) return null;
  const cWheel = cDamper * MR ** 2;
  const critical = 2 * Math.sqrt(kW * mS);
  return {
    branch,
    velocityMmS,
    forceN: cDamper * (velocityMmS / 1000),
    dampingNsPerM: cDamper,
    zeta: cWheel / critical,
  };
}

/** Both branches at the reference velocity, with the asymmetry between them. Null if a branch is missing. */
export function dampingBranchBasis(
  curve: DamperCurveInput,
  opts: { mS: number; kW: number; MR: number; velocityMmS?: number },
): DampingBasis | null {
  const velocityMmS = opts.velocityMmS ?? DAMPING_REFERENCE_VELOCITY_MM_S;
  const compression = branchAt(curve, velocityMmS, "compression", opts.mS, opts.kW, opts.MR);
  const rebound = branchAt(curve, velocityMmS, "rebound", opts.mS, opts.kW, opts.MR);
  if (!compression || !rebound) return null;
  return {
    referenceVelocityMmS: velocityMmS,
    compression,
    rebound,
    asymmetry: rebound.zeta > 0 ? compression.zeta / rebound.zeta : Number.NaN,
  };
}

/** The label the page puts on the number. */
export function dampingRatioLabel(hasCurve: boolean, velocityMmS: number = DAMPING_REFERENCE_VELOCITY_MM_S): string {
  return hasCurve
    ? `Damping ζ at ${velocityMmS} mm/s RMS (energy-equivalent of both branches)`
    : "Damping ζ (linear rate, no velocity basis)";
}

/** The tooltip behind the label. */
export function dampingRatioTitle(hasCurve: boolean, velocityMmS: number = DAMPING_REFERENCE_VELOCITY_MM_S): string {
  const common =
    "A hydraulic damper has no single damping ratio. The ratio depends on the velocity it is quoted at, and " +
    "compression and rebound are separate branches. Measured dampers can differ by 4x between them.";
  return hasCurve
    ? `${common} With a curve loaded the solver integrates the curve, not the linear rate, and the frequency-domain ` +
        `ratio is an energy-equivalent of both branches at ${velocityMmS} mm/s RMS (Dixon energy equivalence). ` +
        `The branches are shown separately at that velocity.`
    : `${common} No curve is loaded, so the number above is the linear rate c referred to the wheel, ` +
        `c x MR^2 / (2 sqrt(k_w m_s)), and it has no velocity basis. Load a damper curve to see the branches.`;
}

/** One line under the number, for the case where a curve is loaded. */
export function dampingBranchSummary(basis: DampingBasis): string {
  const pct = (z: number) => `${(z * 100).toFixed(0)}%`;
  return (
    `at ${basis.referenceVelocityMmS} mm/s: compression ζ ${pct(basis.compression.zeta)}, ` +
    `rebound ζ ${pct(basis.rebound.zeta)} (${basis.asymmetry.toFixed(2)}x asymmetric)`
  );
}
