/**
 * V2 truth model: six display states and the single canonical adapter from
 * backend status strings.
 *
 * Source enums (src/suspensionlab): PhysicsValidityStatus, confidence_banner
 * ValidityStatus, LapSimulationOutcome, TelemetryPipelineStatus, plus the
 * kinematics benchmark and Wave 5A-2/5B statuses NOT_EVALUATED, UNVERIFIED,
 * PASS, WARN, FAIL. tests/test_v2_status_enum_coverage.py fails if a backend
 * enum value is missing here, and the unit tests fail if a key maps twice.
 *
 * Rule: an unknown or empty status is NOT_RUN. It is never upgraded to VERIFIED.
 */
import { asProblem, isAccessProblem, isNetworkFailure, isSessionProblem, isUnansweredProblem, problemFromThrown } from "../apiProblem";

export const V2_STATES = ["NOT_RUN", "RUNNING", "VERIFIED", "WARNING", "OUT_OF_DOMAIN", "FAILED"] as const;
export type V2Status = (typeof V2_STATES)[number];

export const V2_LABEL: Record<V2Status, string> = {
  NOT_RUN: "Not run",
  RUNNING: "Running",
  VERIFIED: "Verified",
  WARNING: "Warning",
  OUT_OF_DOMAIN: "Out of domain",
  FAILED: "Failed",
};

// One entry per backend value. Keys are unique by construction of an object literal;
// a duplicate key would be a TypeScript error under strict mode.
export const BACKEND_STATUS_MAP: Readonly<Record<string, V2Status>> = {
  // VERIFIED
  PASS: "VERIFIED", PASSED: "VERIFIED", VERIFIED: "VERIFIED", VALIDATED: "VERIFIED",
  EMPIRICALLY_VALIDATED: "VERIFIED", LAP_COMPLETED: "VERIFIED", ACCEPTED: "VERIFIED",
  SUCCESS: "VERIFIED", COMPLETED: "VERIFIED", APPROVED: "VERIFIED", OK: "VERIFIED",
  // WARNING: usable, with caveats
  WARN: "WARNING", WARNING: "WARNING", DEGRADED: "WARNING", CONDITIONAL: "WARNING",
  CORRELATED: "WARNING", MODEL_SUPPORTED: "WARNING", ACCEPTED_WITH_WARNINGS: "WARNING",
  PARTIAL: "WARNING", INCONCLUSIVE: "WARNING", SIMULATION_ESTIMATE: "WARNING",
  // OUT_OF_DOMAIN: the model does not cover this case
  OUT_OF_DOMAIN: "OUT_OF_DOMAIN", EXTRAPOLATED: "OUT_OF_DOMAIN", UNSUPPORTED: "OUT_OF_DOMAIN",
  NOT_MODELED: "OUT_OF_DOMAIN", NOT_SUPPORTED: "OUT_OF_DOMAIN", UNIDENTIFIABLE: "OUT_OF_DOMAIN",
  // FAILED: ran, and the result must not be trusted
  FAIL: "FAILED", FAILED: "FAILED", ERROR: "FAILED", REJECTED: "FAILED",
  PHYSICAL_INSTABILITY: "FAILED", NUMERICAL_FAILURE: "FAILED", NUMERICALLY_FAILED: "FAILED",
  PROCESSING_FAILED: "FAILED", ANALYSIS_INVALID: "FAILED", TERMINATED: "FAILED", VIOLATION: "FAILED",
  // RUNNING
  RUNNING: "RUNNING", PROCESSING: "RUNNING",
  // NOT_RUN: nothing to verify against yet
  NOT_RUN: "NOT_RUN", NOT_EVALUATED: "NOT_RUN", UNVERIFIED: "NOT_RUN", UNVALIDATED: "NOT_RUN",
  DATA_MISSING: "NOT_RUN", PENDING: "NOT_RUN", QUEUED: "NOT_RUN", UNKNOWN: "NOT_RUN",
  IN_PROGRESS: "NOT_RUN",
};

/** Single canonical adapter. Never throws; unknown input is NOT_RUN. */
export function mapBackendStatusToV2(raw: unknown): V2Status {
  if (typeof raw !== "string") return "NOT_RUN";
  const key = raw.trim().toUpperCase().replace(/[\s-]+/g, "_");
  if (!key) return "NOT_RUN";
  if (key in BACKEND_STATUS_MAP) return BACKEND_STATUS_MAP[key];
  // Compound values such as NOT_MODELED_RIGID_SPHERICAL_JOINTS keep their prefix meaning.
  if (key.startsWith("NOT_MODELED")) return "OUT_OF_DOMAIN";
  return "NOT_RUN";
}

/**
 * Status for an API result object. Honours the lap-sim contract: an incomplete
 * lap is FAILED even when a stale solver_converged flag says true.
 */
export function mapResultToV2(res: unknown): V2Status {
  if (!res || typeof res !== "object") return "NOT_RUN";
  const o = res as Record<string, unknown>;
  if (o.lap_completed === false) return "FAILED";
  for (const k of ["status", "outcome", "validity_status", "physical_status"]) {
    if (typeof o[k] === "string" && o[k]) return mapBackendStatusToV2(o[k]);
  }
  return "NOT_RUN";
}

export interface VerdictInput {
  isRunning?: boolean;
  /** Any error text or object for the current run. */
  error?: unknown;
  /** True only when real solver output is on screen. */
  hasResults: boolean;
  /** ModelValidity tier ("VALIDATED" | "CONDITIONAL" | "EXPERIMENTAL" | "OUT-OF-DOMAIN"), or the handling model status ("VALIDATED" | "PROVISIONAL" | "UNVALIDATED") when a report exists. */
  validityTier?: string | null;
  /** Backend overall status ("PASS" | "WARN" | "FAIL") when the endpoint reports one. */
  backendStatus?: string | null;
  /** Pass false when the page has no baseline or measured reference. A validity tier alone then never reads VERIFIED. */
  hasBaseline?: boolean;
}

/**
 * One verdict for a studio: running, failed, not run, or the validity-derived state.
 * A solved run with no validity report is WARNING with an explicit label, never VERIFIED.
 */
export function verdictStatus(v: VerdictInput): { status: V2Status; label?: string } {
  if (v.isRunning) return { status: "RUNNING" };
  if (v.error) {
    // A refused session is not a failed run. Nothing was simulated, so the verdict goes
    // back to NOT_RUN with the reason in its label instead of the red FAILED pill: a
    // customer glancing past the sign-in dialog must not read the panel as broken.
    const problem = v.error instanceof Error ? problemFromThrown(v.error, "") : asProblem(v.error);
    if (isSessionProblem(problem)) return { status: "NOT_RUN", label: "Session ended" };
    if (isAccessProblem(problem)) return { status: "NOT_RUN", label: "No access" };
    // A request that never got an answer is the same lie: no solve reached the solver, so
    // nothing failed. It keeps its own words, because a dropped connection and an ended
    // session need different sentences and different next steps.
    if (isNetworkFailure(v.error) || isUnansweredProblem(problem)) {
      return { status: "NOT_RUN", label: "No answer" };
    }
    return { status: "FAILED" };
  }
  if (!v.hasResults) return { status: "NOT_RUN" };
  if (v.backendStatus) {
    const m = mapBackendStatusToV2(v.backendStatus);
    return m === "VERIFIED" && v.hasBaseline === false ? { status: "NOT_RUN", label: "No baseline" } : { status: m };
  }
  switch ((v.validityTier ?? "").toUpperCase()) {
    case "VALIDATED":
      return v.hasBaseline === false ? { status: "NOT_RUN", label: "No baseline" } : { status: "VERIFIED" };
    case "CONDITIONAL":
    case "EXPERIMENTAL":
    case "PROVISIONAL": return { status: "WARNING" };
    case "UNVALIDATED": return { status: "WARNING", label: "Unvalidated model" };
    case "OUT-OF-DOMAIN":
    case "OUT_OF_DOMAIN": return { status: "OUT_OF_DOMAIN" };
    default: return { status: "WARNING", label: "No validity report" };
  }
}

/**
 * What a verdict pill says.
 *
 * The pill reports the model's own checks, not where the numbers came from. It names that subject,
 * because a bare "Verified" or "Warning" over a card of numbers that carry provenance of their own
 * reads as a statement about the data. A state that has not run yet claims nothing, so it keeps
 * its own words.
 */
export function verdictPillLabel(v: { status: V2Status; label?: string }, isRunning: boolean): string {
  if (isRunning) return "Solving";
  const label = v.label ?? V2_LABEL[v.status];
  if (v.status === "NOT_RUN" || v.status === "RUNNING") return label;
  return `Model checks: ${label}`;
}

/**
 * A VALIDATED model tier means the model was checked against measured data. No measured
 * vehicle or rig dataset ships with this release, so a studio that has no measured reference
 * must never show VALIDATED, even if a backend response carries it.
 *
 * Pass hasMeasuredData = true only when a measured dataset really backs the current result.
 * A VALIDATED tier without one is downgraded to PROVISIONAL, which renders as WARNING.
 */
export function gateValidatedTier(raw: unknown, hasMeasuredData: boolean): string | null {
  if (typeof raw !== "string") return null;
  const tier = raw.trim();
  if (!tier) return null;
  if (tier.toUpperCase() === "VALIDATED" && !hasMeasuredData) return "PROVISIONAL";
  return tier;
}
