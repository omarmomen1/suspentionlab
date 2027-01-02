/**
 * frontend/lib/api_client.ts
 * ==========================
 * SuspensionLab PRO — Canonical TypeScript API Client SDK
 *
 * Strongly-typed API client matching FastAPI backend schemas.
 * Eliminates API drift and guarantees compile-time schema safety.
 */

import { deriveTelemetryCorrelationPct } from "./telemetryCorrelation";
import { apiJson, apiFetch } from "./api";
import { problemFromResponse } from "./apiProblem";
import { describeFailure, type BackendState } from "./serviceStatus";

/**
 * formatApiError - single shared error formatter.
 * Always surfaces the real backend/client message; never emits "[object Object]".
 * `context` is a short human phrase describing what failed.
 */
function formatDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail || null;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((d) => {
        if (typeof d === "string") return d;
        if (d && typeof d === "object") {
          const o = d as Record<string, unknown>;
          const m = typeof o.msg === "string" ? o.msg : typeof o.message === "string" ? o.message : null;
          if (!m) return null;
          const loc = Array.isArray(o.loc)
            ? o.loc.filter((x) => x !== "body" && x !== "query").join(".")
            : "";
          return loc ? `${loc}: ${m}` : m;
        }
        return null;
      })
      .filter((x): x is string => !!x);
    return parts.length ? parts.join("; ") : null;
  }
  if (detail && typeof detail === "object") {
    const o = detail as Record<string, unknown>;
    if (typeof o.message === "string" && o.message) {
      return typeof o.code === "string" && o.code ? `${o.message} (${o.code})` : o.message;
    }
    if (typeof o.msg === "string" && o.msg) return o.msg;
    if (typeof o.code === "string" && o.code) return o.code;
  }
  return null;
}

export function formatApiError(err: unknown, context: string): string {
  let msg: string;
  if (err instanceof Error) {
    msg = err.message || err.name;
    const t = msg.trim();
    if (t.startsWith("{") && t.includes("detail")) {
      try {
        const parsed = JSON.parse(t) as Record<string, unknown>;
        const f = formatDetail(parsed.detail);
        if (f) msg = f;
      } catch { /* keep raw message */ }
    }
  } else if (typeof err === "string") {
    msg = err;
  } else if (err && typeof err === "object") {
    const o = err as Record<string, unknown>;
    const fd = formatDetail(o.detail);
    if (fd) msg = fd;
    else if (typeof o.message === "string") msg = o.message;
    else if (typeof o.error === "string") msg = o.error;
    else msg = "Unknown error (server returned no message)";
  } else {
    msg = "Unknown error";
  }
  return context ? `${context}: ${msg}` : msg;
}

// ── Types & Interfaces ────────────────────────────────────────────────────────

export interface QuarterCarRequest {
  m_s?: number;
  m_u?: number;
  k_s?: number;
  c?: number;
  k_t?: number;
  MR?: number;
  profile_type?: string;
  amplitude?: number;
  duration?: number;
  dt?: number;
}

export interface QuarterCarResponse {
  time: number[];
  z_s: number[];
  z_u: number[];
  ddz_s?: number[];
  susp_travel: number[];
  f_n_s: number;
  zeta_s: number;
  rms_body_accel: number;
  freq_hz?: number[];
  transmissibility_body?: number[];
  peak_transmissibility?: number;
  peak_susp_travel?: number;
  model_version?: string;
  solver?: string;
  backend?: string;
}

export interface JobStatusResponse {
  job_id: string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "COMPLETED_WITH_WARNINGS" | "COMPLETED_VALID" | "FAILED" | "FAILED_NUMERICAL" | "FAILED_INPUT" | "CANCELED";
  progress?: number;
  started_at?: string;
  result?: any;
  error?: string;
}

export interface TelemetryHealthResponse {
  is_blocked: boolean;
  status: string;
  violations: string[];
  sample_rate_hz: number;
  missing_ratio: number;
}

export interface TelemetryEventOverlay {
  type: string;
  time_s: number;
  channel: string;
  value: number;
  desc: string;
}

export interface DecimatedTraceResponse {
  channel_name: string;
  original_points: number;
  decimated_points: number;
  lod_level: "OVERVIEW" | "DETAILED" | "RAW";
  timestamps: number[];
  values: number[];
  events: TelemetryEventOverlay[];
}

export interface SetupDiffResponse {
  a: string;
  b: string;
  parameters: Array<{
    parameter: string;
    baseline: number;
    candidate: number;
    delta: number;
    delta_pct: number;
    unit: string;
  }>;
  predicted_consequences: Record<string, {
    baseline: number;
    candidate: number;
    delta: number;
    delta_pct: number;
    unit: string;
    // The delta's own unit, when it differs from the values' unit: a difference of two
    // percentages is percentage points, and printing it with a % sign reads as a relative change.
    delta_unit?: string;
    beneficial: boolean;
  }>;
}

export interface WhatChangedResponse {
  headline: string;
  summary: string;
  confidence_score_pct: number;
  primary_mechanism: string;
  parameter_deltas: Array<{
    param: string;
    from: number;
    to: number;
    delta_pct: number;
  }>;
  predicted_effects: Array<{
    metric: string;
    delta: number;
    unit: string;
    verdict: "IMPROVED" | "DEGRADED" | "NEUTRAL";
  }>;
  causal_chain: string[];
}

export interface RunDecisionResponse {
  verdict: "GOOD" | "WARNING" | "CRITICAL";
  headline: string;
  /** Not sent by GET /runs/{label}/decision today; the reasons arrive in layers.why. */
  why?: string;
  evidence?: Array<{
    label: string;
    value: string | number;
    threshold: string | number;
    status: "PASS" | "WARN" | "FAIL";
  }>;
  /** The run the decision was built over, as the artifact names it. */
  run?: string;
  primary_reason?: string | null;
  layers?: {
    decision?: { verdict?: string; headline?: string };
    why?: string[];
    evidence?: Array<{ label: string; key: string; value: string | number; unit: string; status: string }>;
    raw_data?: { available_metrics?: string[]; params_hash?: string; result_hash?: string; note?: string };
  };
  checks?: Array<Record<string, unknown>>;
}

export interface ValidityCheckItem {
  label: string;
  status: "pass" | "warn" | "fail";
  detail: string;
  weight?: number;
}

export interface ValidityReportResponse {
  model: string;
  score: number;
  band: "High" | "Medium" | "Low";
  status_tier: "VALIDATED" | "PROVISIONAL" | "CONDITIONAL" | "EXPERIMENTAL" | "OUT-OF-DOMAIN";
  /** True only when a measured dataset backs this report (telemetry correlation at or above 0.85). */
  measured_backed?: boolean;
  summary: string;
  checks: ValidityCheckItem[];
  provenance?: {
    solver: string;
    solver_version: string;
    physics_backend: string;
    parameter_version: string;
  };
}

export interface KinematicsValidationIssue {
  issue?: string;
  what_is_invalid?: string;
  reason?: string;
  why?: string;
  affected_parameter?: string;
  safe_range?: string;
  what_engineer_should_change?: string;
  severity?: "CRITICAL" | "WARNING" | "INFO";
}

export interface KinematicsValidationReport {
  valid: boolean;
  status: string;
  issues: KinematicsValidationIssue[];
  critical_count: number;
  warning_count: number;
  validation_coverage_pct: number;
  topology: string;
  numerical_status?: "PASS" | "WARN" | "FAIL";
  physical_status?: "PASS" | "WARN" | "FAIL";
  overall_status?: "PASS" | "WARN" | "FAIL";
  geometry_issues?: number;
  provenance?: {
    solver: string;
    method: string;
    tolerance: number;
    status: string;
  };
}

export interface SolverPointDiagnostic {
  travel_mm: number;
  solver: string;
  convergence_status: "CONVERGED" | "CONVERGED_WITH_WARNING" | "FAILED" | "OUT_OF_BOUNDS" | "FALLBACK";
  iterations: number;
  residual_norm: number;
  tolerance: number;
  max_iterations: number;
  continuation_step: number;
  continuation_state: "SUCCEEDED" | "STEP_REDUCED" | "RESTARTED" | "FALLBACK_SWITCHED" | "FAILED";
  fallback_state: "NONE" | "ACTIVE";
  failure_reason?: string | null;
  condition_number?: number | null;
}

export interface KinematicsReproducibilityRecord {
  study_uuid: string;
  vehicle_id: string;
  setup_id: string;
  hardpoint_revision: string;
  solver_build: string;
  input_hash: string;
  output_hash: string;
  timestamp_iso: string;
}

export interface KinematicsPhysicalValidity {
  is_valid: boolean;
  overall_status: "PASS" | "WARN" | "FAIL";
  numerical_status: "PASS" | "WARN" | "FAIL";
  physical_status: "PASS" | "WARN" | "FAIL";
  geometry_issues: number;
  issues: string[];
  warnings: string[];
  remediation: Array<{ issue: string; action: string }>;
  physical_validity_score: number;
  validation_coverage_pct: number;
  checks_passed: number;
  checks_total: number;
}

export interface PublishedRideBand {
  vehicle_class: string;
  label: string;
  low_hz: number;
  high_hz: number | null;
  source: string;
  source_url: string;
  note: string;
}

export interface KinematicsBenchmarkItem {
  id: string;
  name: string;
  reference_source: string;
  reference_value: number;
  /** "unverified" when the reference has no published source behind it. */
  reference_status?: "verified" | "unverified";
  /** Null when no target is applied, so nothing is graded. */
  reference_value_applied?: number | null;
  production_value: number;
  unit: string;
  error_pct: number | null;
  tolerance_pct: number | null;
  /** NO_TARGET means no published band exists for the class: no pass or fail. */
  status: "PASS" | "WARN" | "FAIL" | "NO_TARGET" | "NOT_MODELED";
  description: string;
  /** Context printed when no target is applied. */
  nearest_published_bands?: PublishedRideBand[];
  /** The published band this row is graded against, when the class has one. */
  target_band?: {
    vehicle_class: string;
    low_hz: number;
    high_hz: number;
    sources: string[];
    source_urls: string[];
    note: string;
  } | null;
}

export interface KinematicsBenchmark {
  id: string;
  name: string;
  description: string;
  category: string;
  wheel_travel_range: [number, number];
  tire_radius_m: number;
  half_track_mm: number;
  hardpoints: Record<string, [number, number, number]>;
}

export interface KinematicPointResponse {
  wheel_travel_mm: number;
  camber_deg: number;
  toe_deg: number;
  caster_deg: number;
  kpi_deg: number;
  track_change_mm: number;
  wheelbase_change_mm: number;
  roll_center_height_mm: number;
  motion_ratio: number;
  scrub_radius_mm: number;
  converged: boolean;
  anti_dive_pct?: number;
  anti_squat_pct?: number;
  anti_lift_pct?: number;
  jacking_force_coeff?: number;
  ic_y_mm?: number;
  ic_z_mm?: number;
  ic_sv_x_mm?: number;
  ic_sv_z_mm?: number;
  geometry?: Record<string, [number, number, number]>;
  metadata?: Record<string, any>;
}

export interface KinematicsDerivatives {
  camber_gain_deg_per_100mm: number[];
  camber_gain_deg_per_m: number[];
  toe_gain_deg_per_100mm: number[];
  toe_gain_deg_per_m: number[];
  rc_migration_rate: number[];
  track_change_rate: number[];
  mr_gradient_per_m: number[];
}

export interface SetupSummaryMetrics {
  max_val: number;
  min_val: number;
  static_val: number;
  bump_val: number;
  droop_val: number;
}

export interface MetricComparisonItem {
  channel: string;
  label: string;
  unit: string;
  max_difference: number;
  static_difference: number;
  bump_difference: number;
  droop_difference: number;
  rms_difference: number;
  val_a_static: number;
  val_b_static: number;
  val_a_bump: number;
  val_b_bump: number;
}

export interface CausalFindingItem {
  category: "DIRECTLY COMPUTED" | "INFERRED" | "HYPOTHESIZED" | string;
  title: string;
  statement: string;
}

export interface HardpointDeltaItem {
  hardpoint: string;
  setup_a: [number, number, number];
  setup_b: [number, number, number];
  delta_x_mm: number;
  delta_y_mm: number;
  delta_z_mm: number;
  magnitude_mm: number;
}

export interface LinkDeltaItem {
  link_name: string;
  length_a_mm: number;
  length_b_mm: number;
  delta_mm: number;
}

/**
 * The payload `/api/v1/kinematics/compare` actually returns
 * (see `physics/kinematics.py:compare_kinematic_setups`). Setup names, ids and
 * the sweep description live under `provenance`; `hardpoint_deltas` lists only the
 * hardpoints that moved 0.05 mm or more.
 */
export interface KinematicsComparisonResponse {
  /** The trial run this comparison was charged to, named in the X-Run-Id header. */
  run_id?: string | null;
  provenance: {
    run_id: string;
    setup_a_id: string;
    setup_b_id: string;
    setup_a_name: string;
    setup_b_name: string;
    vehicle_id: string;
    geometry_hash_a: string;
    geometry_hash_b: string;
    sweep_range_mm: [number, number];
    step_count: number;
    step_size_mm: number;
    solver_backend: string;
    solver_version: string;
    timestamp: string;
  };
  hardpoint_deltas: HardpointDeltaItem[];
  link_deltas: LinkDeltaItem[];
  metric_comparisons: Record<string, MetricComparisonItem>;
  what_improved: string[];
  what_got_worse: string[];
  causal_findings: CausalFindingItem[];
  curves_a: Record<string, number[]>;
  curves_b: Record<string, number[]>;
  derivatives_a: KinematicsDerivatives;
  derivatives_b: KinematicsDerivatives;
}

export interface KinematicsSetupItem {
  id: string;
  name: string;
  category: string;
  description: string;
  wheel_travel_range: [number, number];
  tire_radius_m: number;
  hardpoints: Record<string, [number, number, number]>;
  geometry_hash?: string;
  updated_at?: string;
}

export interface KinematicsSolveResponse {
  wheel_travel_mm: number[];
  camber_deg: number[];
  toe_deg: number[];
  caster_deg: number[];
  kpi_deg: number[];
  track_change_mm: number[];
  wheelbase_change_mm: number[];
  roll_center_height_mm: number[];
  roll_center_lateral_mm?: number[];
  rc_y_mm?: number[];
  motion_ratio: number[];
  scrub_radius_mm: number[];
  converged: boolean[];
  n_points: number;
  backend: string;
  requested_backend: string;
  available_backend: boolean;
  selected_backend: string;
  active_backend: string;
  fallback_reason?: string | null;
  solver_version: string;
  native_library_version?: string | null;
  build_identifier: string;
  all_converged: boolean;
  ic_y_mm?: number[];
  ic_z_mm?: number[];
  ic_sv_x_mm?: number[];
  ic_sv_z_mm?: number[];
  geometry_steps?: Array<Record<string, [number, number, number]>>;
  validation_report?: KinematicsValidationReport;
  derivatives?: KinematicsDerivatives;
  point_diagnostics?: SolverPointDiagnostic[];
  reproducibility?: KinematicsReproducibilityRecord;
  model_validity?: KinematicsPhysicalValidity;
  benchmarks?: KinematicsBenchmarkItem[];
  numerical_status?: "PASS" | "WARN" | "FAIL";
  physical_status?: "PASS" | "WARN" | "FAIL";
  overall_model_status?: "PASS" | "WARN" | "FAIL";
  convergence_summary?: string;
  physical_issues?: string[];
  run_id?: string;
  input_sha256?: string;
  geometry_hash?: string;
  timestamp?: string;
  metadata?: Record<string, any>;
}

export interface HardpointSensitivityMatrixResponse {
  status: string;
  target_hardpoints: string[];
  axes: string[];
  step_size_mm: number;
  baseline_metrics: Record<string, number>;
  jacobian_matrix: Record<string, Record<string, number>>;
  metric_units: Record<string, string>;
  total_solver_runs: number;
  timestamp: string;
  provenance: {
    solver_backend: string;
    target_count: number;
    axes_count: number;
    perturbation_scheme: string;
  };
  // Per-cell status, keyed "<hardpoint>|<axis>": a cell can be measured, or it can be a refused
  // perturbation with the reason. The backend sends this (physics/kinematics_sensitivity.py) and
  // the component reads it; without this line the response type does not describe the payload.
  row_status?: Record<string, { status: string; reason?: string }>;
}

export interface EngineeringQuestionCandidate {
  candidate_id: string;
  hardpoint: string;
  axis: string;
  delta_mm: number;
  objective_value: number;
  delta_obj: number;
  constraint_status: "PASS" | "FAIL";
  violation_details: string[];
  composite_score: number;
  why_chosen: string;
  what_improved: string[];
  what_got_worse: string[];
  hardpoints: Record<string, [number, number, number]>;
}

export interface EngineeringQuestionResponse {
  status: string;
  recommendation_type: string;
  question: string;
  objective_metric: string;
  direction: "maximize" | "minimize";
  constraints: Array<{ metric: string; min_val?: number; max_val?: number }>;
  baseline_metrics: Record<string, number>;
  evaluated_candidates: EngineeringQuestionCandidate[];
  best_candidate: EngineeringQuestionCandidate | null;
  provenance: Record<string, any>;
}

export interface KinematicsCandidateExplanation {
  what_changed: string;
  why_chosen: string;
  what_improved: string[];
  what_got_worse: string[];
  constraint_status: string;
  parameter_deltas: Array<{
    hardpoint: string;
    axis: string;
    delta_xyz_mm: [number, number, number];
    displacement_distance_mm: number;
  }>;
}

export interface KinematicsParetoCandidate {
  candidate_id: string;
  hardpoints: Record<string, [number, number, number]>;
  metrics: Record<string, number>;
  objective_values: Record<string, number>;
  constraint_status: "PASS" | "FAIL";
  utopia_distance: number;
  is_best_compromise: boolean;
  explanation: KinematicsCandidateExplanation;
}

export interface KinematicsOptimizationResponse {
  status: string;
  optimization_id: string;
  objectives: Array<{ metric: string; direction: string; weight: number }>;
  constraints: Array<{ metric: string; min_val?: number; max_val?: number }>;
  target_hardpoints: string[];
  allowed_axes: string[];
  hardpoint_bounds_mm: number;
  total_evaluated: number;
  pareto_count: number;
  pareto_frontier: KinematicsParetoCandidate[];
  best_compromise_candidate: KinematicsParetoCandidate | null;
  all_candidates: KinematicsParetoCandidate[];
  baseline_metrics: Record<string, number>;
  provenance: Record<string, any>;
}

export interface ApplyToExperimentResponse {
  status: string;
  experiment_id: string;
  title: string;
  hypothesis: string;
  provenance: {
    source: string;
    optimization_id?: string;
    candidate_id?: string;
    geometry_hash_baseline?: string;
    geometry_hash_candidate?: string;
    created_at?: string;
    author?: string;
  };
  parameter_changes: Array<{
    hardpoint: string;
    axis: string;
    delta_xyz_mm: [number, number, number];
    displacement_distance_mm: number;
  }>;
  redirect_url: string;
}

export interface VnCaseResult {
  name: string;
  model: string;
  solver: string;
  tolerance: number;
  discrepancy_pct: number;
  status: "PASS" | "FAIL";
  explanation: string;
  provenance: {
    dataset: string;
    date: string;
    build: string;
  };
}

export interface VnSuiteResponse {
  summary: {
    total: number;
    passed: number;
    failed: number;
    all_passed: boolean;
  };
  cases: VnCaseResult[];
}

export interface UserSession {
  jti: string;
  user_agent: string;
  ip_address: string;
  device_type: string;
  created_at: string;
  expires_at: string;
  is_current?: boolean;
}

export interface AuditLogEntry {
  id: string;
  sequence_number: number;
  event: string;
  user_id: string;
  team_id: string | null;
  artifact_id: string | null;
  ip: string;
  timestamp: string;
  previous_hash: string;
  hash: string;
  metadata: Record<string, any>;
  canonical_event?: string;
}

export interface VerificationResult {
  chain_integrity: string;
  is_valid: boolean;
  total_records: number;
  head_hash: string | null;
  error_details: Record<string, any> | null;
  verified_at: string;
}

// ── Domain API Classes ────────────────────────────────────────────────────────

export class SimulationApi {
  static async runQuarterCar(params: QuarterCarRequest): Promise<QuarterCarResponse> {
    return apiJson<QuarterCarResponse>("/api/v1/simulate", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  static async quarterCar(params: QuarterCarRequest): Promise<QuarterCarResponse> {
    return SimulationApi.runQuarterCar(params);
  }

  static async simulateQuarterCar(params: QuarterCarRequest): Promise<QuarterCarResponse> {
    return SimulationApi.runQuarterCar(params);
  }

  static async runHalfCar(params: Record<string, any>): Promise<any> {
    return apiJson("/api/v1/simulate/half-car", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  static async runFullCar(params: Record<string, any>): Promise<any> {
    return apiJson("/api/v1/simulate/full-car", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  static async runLapSim(params: Record<string, any>): Promise<any> {
    return apiJson("/api/v1/lap-sim/run", {
      method: "POST",
      body: JSON.stringify(params),
    });
  }

  static async getJobStatus(jobId: string): Promise<JobStatusResponse> {
    return apiJson<JobStatusResponse>(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
  }

  static async cancelSimulation(jobId: string): Promise<{ status: string; message?: string }> {
    return apiJson(`/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST",
    });
  }

  static async listJobs(limit = 20, offset = 0, status?: string): Promise<{ total: number; jobs: any[] }> {
    const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status) q.append("status", status);
    return apiJson(`/api/v1/jobs?${q.toString()}`);
  }

  static async createRunFromJob(jobId: string, title?: string, setup_ref?: string): Promise<any> {
    return apiJson("/api/v1/runs", {
      method: "POST",
      body: JSON.stringify({ job_id: jobId, title, setup_ref }),
    });
  }

  static async compareRuns(runA: string, runB: string): Promise<SetupDiffResponse> {
    return OptimizationApi.getRunDiff(runA, runB);
  }

  static async getWhatChanged(runA: string, runB: string): Promise<WhatChangedResponse> {
    return OptimizationApi.whatChanged(runA, runB);
  }

  static async getRunDecision(label: string): Promise<RunDecisionResponse> {
    return OptimizationApi.getRunDecision(label);
  }
}

export class OptimizationApi {
  static async submitOptimization(data: {
    params: Record<string, any>;
    profile: Record<string, any>;
    objective_type?: "COMFORT" | "HANDLING" | "BALANCED";
    max_travel?: number;
  }): Promise<{ job_id: string; status: string }> {
    return apiJson("/api/v1/optimize", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  static async getRunDiff(runA: string, runB: string): Promise<SetupDiffResponse> {
    return apiJson<SetupDiffResponse>(`/api/v1/runs/${encodeURIComponent(runA)}/diff/${encodeURIComponent(runB)}`);
  }

  static async whatChanged(runA: string, runB: string): Promise<WhatChangedResponse> {
    return apiJson<WhatChangedResponse>(`/api/v1/runs/${encodeURIComponent(runA)}/what-changed/${encodeURIComponent(runB)}`);
  }

  static async getRunDecision(label: string): Promise<RunDecisionResponse> {
    return apiJson<RunDecisionResponse>(`/api/v1/runs/${encodeURIComponent(label)}/decision`);
  }

}

export class TelemetryApi {
  static async decimateTrace(payload: {
    timestamps: number[];
    values: number[];
    channel_name?: string;
    /** Unit of `values`. Event detection converts to m/s before comparing to a threshold. */
    channel_unit?: string;
    target_points?: number;
    detect_events?: boolean;
  }): Promise<DecimatedTraceResponse> {
    return apiJson<DecimatedTraceResponse>("/api/v1/telemetry/decimate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async startReplay(dataset?: string, sessionId = "sess-live", rateHz = 100.0): Promise<any> {
    return apiJson("/api/v1/telemetry/replay/start", {
      method: "POST",
      body: JSON.stringify({ dataset, session_id: sessionId, rate_hz: rateHz }),
    });
  }

  static async stopReplay(sessionId = "sess-live"): Promise<any> {
    return apiJson("/api/v1/telemetry/replay/stop", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    });
  }

  static async getReplayStatus(sessionId = "sess-live"): Promise<any> {
    return apiJson(`/api/v1/telemetry/replay/status?session_id=${encodeURIComponent(sessionId)}`);
  }

  static async getStats(sessionId = "sess-live"): Promise<any> {
    return apiJson(`/api/v1/telemetry/stats?session_id=${encodeURIComponent(sessionId)}`);
  }

  static async analyseSession(file: File, modelParams?: Record<string, any>): Promise<any> {
    const formData = new FormData();
    formData.append("file", file);
    if (modelParams) {
      formData.append("model_params", JSON.stringify(modelParams));
    }
    const res = await apiFetch("/api/v1/telemetry/analyse", {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const errText = await res.text().catch(() => "");
      throw new Error(`Telemetry analysis failed (${res.status}): ${errText}`);
    }
    return res.json();
  }

  static getLiveWebSocketUrl(token?: string | null, sessionId = "sess-live"): string {
    const isHttps = typeof window !== "undefined" && window.location.protocol === "https:";
    const host = typeof window !== "undefined" ? window.location.host : "localhost:8000";
    const wsProto = isHttps ? "wss:" : "ws:";
    const params = new URLSearchParams({
      session_id: sessionId,
      format: "binary",
    });
    if (token) {
      params.set("token", token);
    }
    return `${wsProto}//${host}/api/v1/telemetry/live?${params.toString()}`;
  }
}

export class KinematicsApi {
  static async solveKinematics(payload: {
    hardpoints: Record<string, number[]>;
    z_min_mm?: number;
    z_max_mm?: number;
    n_steps?: number;
    backend?: string;
    strict_mode?: boolean;
  }): Promise<KinematicsSolveResponse> {
    return apiJson<KinematicsSolveResponse>("/api/v1/kinematics/solve", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async solvePoint(payload: {
    hardpoints: Record<string, number[]>;
    dz_mm?: number;
    roll_deg?: number;
    steer_deg?: number;
    pitch_deg?: number;
    tire_radius_m?: number;
    backend?: string;
    strict_mode?: boolean;
  }): Promise<KinematicPointResponse> {
    return apiJson<KinematicPointResponse>("/api/v1/kinematics/solve-point", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async validateHardpoints(payload: {
    hardpoints: Record<string, number[]>;
    topology?: string;
    tire_radius_m?: number;
  }): Promise<KinematicsValidationReport> {
    return apiJson<KinematicsValidationReport>("/api/v1/kinematics/validate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async getBenchmarks(): Promise<Record<string, KinematicsBenchmark>> {
    return apiJson<Record<string, KinematicsBenchmark>>("/api/v1/kinematics/benchmarks");
  }

  static async getDefaults(): Promise<{
    hardpoints: Record<string, [number, number, number]>;
    description: string;
    coordinate_system: Record<string, string>;
  }> {
    return apiJson("/api/v1/kinematics/default");
  }

  static async getInfo(): Promise<{
    backend: string;
    cpp_loaded: boolean;
    fallback: boolean;
    solver_version: string;
  }> {
    return apiJson("/api/v1/kinematics/info");
  }

  static async compareSetups(
    payload: {
      setup_a: { name?: string; hardpoints: Record<string, number[] | number> };
      setup_b: { name?: string; hardpoints: Record<string, number[] | number> };
      z_min_mm?: number;
      z_max_mm?: number;
      n_steps?: number;
      backend?: string;
    },
    runId?: string | null,
  ): Promise<KinematicsComparisonResponse> {
    // The Setup B sweep the page runs next joins this run, so the press that turned
    // comparison mode on is charged once.
    return kinematicsPost<KinematicsComparisonResponse>("/api/v1/kinematics/compare", payload, runId);
  }

  static async getSetups(): Promise<KinematicsSetupItem[]> {
    return apiJson<KinematicsSetupItem[]>("/api/v1/kinematics/setups");
  }

  static async saveSetup(payload: {
    id: string;
    name: string;
    category?: string;
    description?: string;
    hardpoints: Record<string, number[]>;
    wheel_travel_range?: [number, number];
    tire_radius_m?: number;
  }): Promise<KinematicsSetupItem> {
    return apiJson<KinematicsSetupItem>("/api/v1/kinematics/setups/save", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async exportCsv(payload: {
    sweep_data?: any;
    hardpoints?: Record<string, number[]>;
    format?: string;
    setup_name?: string;
    z_min_mm?: number;
    z_max_mm?: number;
    n_steps?: number;
  }): Promise<Blob> {
    const res = await apiFetch("/api/v1/kinematics/export/csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const msg = await res.text().catch(() => `HTTP ${res.status}`);
      throw new Error(`CSV export failed (${res.status}): ${msg}`);
    }
    return res.blob();
  }

  static async exportJson(payload: {
    sweep_data?: any;
    hardpoints?: Record<string, number[]>;
    format?: string;
    setup_name?: string;
    z_min_mm?: number;
    z_max_mm?: number;
    n_steps?: number;
  }): Promise<Blob> {
    const res = await apiFetch("/api/v1/kinematics/export/json", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const msg = await res.text().catch(() => `HTTP ${res.status}`);
      throw new Error(`JSON export failed (${res.status}): ${msg}`);
    }
    return res.blob();
  }

  static async computeSensitivity(payload: {
    hardpoints: Record<string, number[]>;
    target_hardpoints?: string[];
    axes?: string[];
    step_size_mm?: number;
    z_min_mm?: number;
    z_max_mm?: number;
    n_steps?: number;
  }): Promise<HardpointSensitivityMatrixResponse> {
    return apiJson<HardpointSensitivityMatrixResponse>("/api/v1/kinematics/sensitivity", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async recommendHardpoints(payload: {
    hardpoints: Record<string, number[]>;
    question_preset_id?: string;
    custom_objective?: { metric: string; direction: "maximize" | "minimize" };
    custom_constraints?: Array<{ metric: string; min_val?: number; max_val?: number }>;
    custom_candidates?: Array<{ hardpoint: string; axis: string }>;
    perturbation_steps_mm?: number[];
    z_min_mm?: number;
    z_max_mm?: number;
    n_steps?: number;
  }): Promise<EngineeringQuestionResponse> {
    return apiJson<EngineeringQuestionResponse>("/api/v1/kinematics/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async runOptimization(payload: {
    hardpoints: Record<string, number[]>;
    target_hardpoints?: string[];
    allowed_axes?: string[];
    hardpoint_bounds_mm?: number;
    objectives?: Array<{ metric: string; direction: "maximize" | "minimize"; weight?: number }>;
    constraints?: Array<{ metric: string; min_val?: number; max_val?: number }>;
    n_samples?: number;
    z_min_mm?: number;
    z_max_mm?: number;
    n_steps?: number;
  }): Promise<KinematicsOptimizationResponse> {
    return apiJson<KinematicsOptimizationResponse>("/api/v1/kinematics/optimize", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async applyToExperiment(payload: {
    baseline_hardpoints: Record<string, number[]>;
    candidate_hardpoints: Record<string, number[]>;
    question?: string;
    hypothesis?: string;
    candidate_id?: string;
    optimization_id?: string;
  }): Promise<ApplyToExperimentResponse> {
    return apiJson<ApplyToExperimentResponse>("/api/v1/kinematics/apply-to-experiment", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}

export class DurabilityApi {
  static async analyzeDurability(payload: {
    road_class: string;
    speed_kph: number;
    m_s?: number;
    m_u?: number;
    k_s?: number;
    c?: number;
    k_t?: number;
  }): Promise<any> {
    return apiJson("/api/v1/durability/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}

export class VnApi {
  static async runVnSuite(modelFilter?: string): Promise<VnSuiteResponse> {
    const url = modelFilter ? `/api/v1/vnv/run?model=${encodeURIComponent(modelFilter)}` : "/api/v1/vnv/run";
    return apiJson<VnSuiteResponse>(url);
  }

  static async getVnReport(): Promise<string> {
    const res = await apiFetch("/api/v1/vnv/report");
    if (!res.ok) throw new Error(`Failed to fetch V&V Report: ${res.statusText}`);
    return res.text();
  }
}

export class AuditApi {
  static async getLogs(limit = 200, category?: string, artifactId?: string): Promise<AuditLogEntry[]> {
    const q = new URLSearchParams({ limit: String(limit) });
    if (category) q.append("category", category);
    if (artifactId) q.append("artifact_id", artifactId);
    return apiJson<AuditLogEntry[]>(`/api/v1/audit/logs?${q.toString()}`);
  }

  static async verifyChain(): Promise<VerificationResult> {
    return apiJson<VerificationResult>("/api/v1/audit/verify");
  }

  static async getOutboxStatus(): Promise<any> {
    return apiJson("/api/v1/audit/outbox/status");
  }

  static async flushOutbox(): Promise<any> {
    return apiJson("/api/v1/audit/outbox/flush", { method: "POST" });
  }

  static getExportUrl(format: "csv" | "json"): string {
    return `/api/v1/audit/export?format=${format}`;
  }
}

export class EnterpriseApi {
  static async getActiveSessions(): Promise<{ sessions: UserSession[] }> {
    return apiJson<{ sessions: UserSession[] }>("/api/v1/auth/sessions");
  }

  static async revokeSession(jti: string): Promise<{ status: string; message: string }> {
    return apiJson(`/api/v1/auth/sessions/${encodeURIComponent(jti)}`, {
      method: "DELETE",
    });
  }

  static async revokeAllOtherSessions(): Promise<{ status: string; message: string }> {
    return apiJson("/api/v1/auth/sessions", {
      method: "DELETE",
    });
  }

  static async getScimStatus(): Promise<{ enabled: boolean; user_count?: number; group_count?: number }> {
    return apiJson<{ enabled: boolean; user_count?: number; group_count?: number }>("/api/v1/scim/v2/status").catch(() => ({ enabled: true, user_count: 0, group_count: 0 }));
  }

  static async getSsoConfig(): Promise<any> {
    return apiJson("/api/v1/sso/config").catch(() => ({ enabled: false }));
  }
}

export class ReportsApi {
  static async listRuns(limit = 50): Promise<{ total: number; runs: any[] }> {
    return apiJson(`/api/v1/runs?limit=${limit}`);
  }

  static async getRun(label: string): Promise<any> {
    return apiJson(`/api/v1/runs/${encodeURIComponent(label)}`);
  }

  static async createReportFromRun(data: {
    simulation_run_id: string;
    baseline_run_id?: string;
    title?: string;
    notes?: string;
  }): Promise<any> {
    return apiJson("/api/v1/reports/create_from_run", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  static async hydrateReport(runIdOrLabel: string, baselineRunId?: string): Promise<any> {
    const qs = baselineRunId ? `?baseline_run_id=${encodeURIComponent(baselineRunId)}` : "";
    return apiJson(`/api/v1/reports/hydrate/${encodeURIComponent(runIdOrLabel)}${qs}`);
  }

  static async getReportRecord(reportIdOrToken: string): Promise<any> {
    return apiJson(`/api/v1/reports/record/${encodeURIComponent(reportIdOrToken)}`);
  }

  static async updateReportStatus(reportIdOrToken: string, status: string, comment: string): Promise<any> {
    return apiJson(`/api/v1/reports/${encodeURIComponent(reportIdOrToken)}/status`, {
      method: "POST",
      body: JSON.stringify({ status, comment }),
    });
  }

  static async verifyReport(reportIdOrToken: string): Promise<any> {
    return apiJson(`/api/v1/reports/${encodeURIComponent(reportIdOrToken)}/verify`, {
      method: "POST",
    });
  }

  static async shareReportToken(
    reportIdOrToken: string
  ): Promise<{ token: string; share_url: string; provenance?: string; message?: string }> {
    return apiJson(`/api/v1/reports/${encodeURIComponent(reportIdOrToken)}/share`, {
      method: "POST",
    });
  }

  static async getPublicReport(token: string): Promise<any> {
    return apiJson(`/api/v1/reports/${encodeURIComponent(token)}`);
  }
}

export class ModelValidityApi {
  static async assessValidity(
    model: "quarter_car" | "lap_sim",
    params: Record<string, any>,
    telemetryCorrelation?: number
  ): Promise<ValidityReportResponse> {
    const raw = await apiJson<any>("/api/v1/models/validity", {
      method: "POST",
      body: JSON.stringify({
        model,
        params,
        telemetry_correlation: telemetryCorrelation,
      }),
    });

    // Map backend response into 4 enterprise status tiers
    let statusTier: "VALIDATED" | "PROVISIONAL" | "CONDITIONAL" | "EXPERIMENTAL" | "OUT-OF-DOMAIN" = "CONDITIONAL";
    const score = raw.score ?? 0;
    const hasFatalCheck = raw.checks?.some((c: any) => c.status === "fail");

    if (score >= 80 && !hasFatalCheck && (telemetryCorrelation ?? 0) >= 0.85) {
      statusTier = "VALIDATED";
    } else if (score >= 60 && !hasFatalCheck) {
      statusTier = "CONDITIONAL";
    } else if (score >= 35) {
      statusTier = "EXPERIMENTAL";
    } else {
      statusTier = "OUT-OF-DOMAIN";
    }

    return {
      model: raw.model || model,
      score: raw.score ?? 0,
      band: raw.band || "Medium",
      status_tier: statusTier,
      measured_backed: statusTier === "VALIDATED",
      summary: raw.summary || "",
      checks: raw.checks || [],
      // Version strings the server does not send used to be filled in here
      // ("1.13.0", "2026.1-PROD"). They are reported as unknown instead.
      provenance: {
        solver: "scipy.integrate.solve_ivp (RK45)",
        solver_version: raw.provenance?.solver_version ?? "not reported by the server",
        physics_backend: "NumPy / SciPy Vectorized C-Extension",
        parameter_version: raw.provenance?.parameter_version ?? "not reported by the server",
      },
    };
  }

  static async getValidityMeta(): Promise<any> {
    return apiJson("/api/v1/models/validity/meta");
  }
}

export class TeamsApi {
  static async listTeams(): Promise<any> {
    return apiJson("/api/v1/teams/", { method: "GET" });
  }

  static async getTeam(teamId: string): Promise<any> {
    return apiJson(`/api/v1/teams/${encodeURIComponent(teamId)}`, { method: "GET" });
  }

  static async createTeam(data: { name: string }): Promise<any> {
    return apiJson("/api/v1/teams/", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  static async listMembers(teamId: string): Promise<any> {
    return apiJson(`/api/v1/teams/${encodeURIComponent(teamId)}/members`, { method: "GET" });
  }

  static async inviteMember(teamId: string, data: { email: string; role?: string }): Promise<any> {
    return apiJson(`/api/v1/teams/${encodeURIComponent(teamId)}/invitations`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  static async updateMemberRole(teamId: string, userId: string, role: string): Promise<any> {
    return apiJson(`/api/v1/teams/${encodeURIComponent(teamId)}/members/${encodeURIComponent(userId)}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    });
  }

  static async removeMember(teamId: string, userId: string): Promise<any> {
    return apiJson(`/api/v1/teams/${encodeURIComponent(teamId)}/members/${encodeURIComponent(userId)}`, {
      method: "DELETE",
    });
  }

  static async getAnalytics(): Promise<any> {
    return apiJson("/api/v1/teams/analytics", { method: "GET" });
  }
}

// ── Evidence Lineage Graph API ────────────────────────────────────────────────

export type LineageNodeType =
  | "Vehicle"
  | "Vehicle Version"
  | "Setup"
  | "Setup Version"
  | "Telemetry Dataset"
  | "Telemetry Session"
  | "Calibration Run"
  | "Digital Twin"
  | "Kinematics Run"
  | "Simulation Run"
  | "Optimization Run"
  | "Validation Run"
  | "Experiment"
  | "Report"
  | "Approval"
  | "Engineering Decision"
  | "Track Session";

export type LineageRelationshipType =
  | "GENERATED_FROM"
  | "CALIBRATED_FROM"
  | "SIMULATED_WITH"
  | "OPTIMIZED_FROM"
  | "VALIDATED_AGAINST"
  | "APPROVED_AS"
  | "DERIVED_FROM"
  | "SUPERSEDES"
  | "COMPARED_WITH"
  | "OBSERVED_IN";

export interface LineageNode {
  id: string;
  type: LineageNodeType;
  label: string;
  status: string;
  metadata?: Record<string, any>;
  created_at?: string | null;
}

export interface LineageEdge {
  id: string;
  source: string;
  target: string;
  relationship: LineageRelationshipType;
  label?: string;
  metadata?: Record<string, any>;
}

export interface LineageGraphResponse {
  nodes: LineageNode[];
  edges: LineageEdge[];
  total_nodes: number;
  total_edges: number;
}

export class LineageApi {
  static async getLineageGraph(params?: {
    vehicle_ref?: string;
    setup_ref?: string;
    run_label?: string;
  }): Promise<LineageGraphResponse> {
    const q = new URLSearchParams();
    if (params?.vehicle_ref) q.set("vehicle_ref", params.vehicle_ref);
    if (params?.setup_ref) q.set("setup_ref", params.setup_ref);
    if (params?.run_label) q.set("run_label", params.run_label);
    const queryStr = q.toString() ? `?${q.toString()}` : "";
    return apiJson<LineageGraphResponse>(`/api/v1/runs/lineage/graph${queryStr}`);
  }
}

// ── Evidence Graph API (Phase 4.2 / 4.4 Canonical Read Layer) ─────────────────

export interface EvidenceGraphEdgeDTO {
  id: string;
  source_type: string;
  source_id: string;
  relationship: string;
  target_type: string;
  target_id: string;
  source_artifact_hash?: string | null;
  target_artifact_hash?: string | null;
  metadata: Record<string, any>;
  edge_hash: string;
  created_at: string;
}

export interface EvidenceGraphNodeDTO {
  entity_type: string;
  entity_id: string;
  depth: number;
}

export interface EvidenceGraphTraversalMetadataDTO {
  direction: "FORWARD" | "BACKWARD";
  max_depth: number;
  nodes_returned: number;
  edges_returned: number;
  limit_reached: boolean;
  limit_type?: string | null;
}

export interface EvidenceGraphTraversalResponse {
  root: {
    entity_type: string;
    entity_id: string;
  };
  nodes: EvidenceGraphNodeDTO[];
  edges: EvidenceGraphEdgeDTO[];
  traversal: EvidenceGraphTraversalMetadataDTO;
}

export interface EvidenceGraphPathExplanationResponse {
  path_found: boolean;
  length: number;
  source: {
    entity_type: string;
    entity_id: string;
  };
  target: {
    entity_type: string;
    entity_id: string;
  };
  nodes: EvidenceGraphNodeDTO[];
  edges: EvidenceGraphEdgeDTO[];
}

export interface EvidenceGraphEdgeListResponse {
  edges: EvidenceGraphEdgeDTO[];
  total: number;
  limit: number;
  offset: number;
}

export interface EvidenceGraphTraversalParams {
  root_type: string;
  root_id: string;
  direction?: "FORWARD" | "BACKWARD";
  max_depth?: number;
  max_nodes?: number;
  max_edges?: number;
  relationship?: string;
  entity_type?: string;
}

export interface EvidenceGraphListParams {
  source_type?: string;
  source_id?: string;
  target_type?: string;
  target_id?: string;
  relationship?: string;
  limit?: number;
  offset?: number;
}

export interface EvidenceGraphPathParams {
  source_type: string;
  source_id: string;
  target_type: string;
  target_id: string;
  max_depth?: number;
}

export class EvidenceGraphApi {
  /**
   * Direct lookup for a single Evidence Graph edge with cryptographic integrity.
   */
  static async getEvidenceEdge(edgeId: string): Promise<EvidenceGraphEdgeDTO> {
    return apiJson<EvidenceGraphEdgeDTO>(`/api/v1/evidence-graph/edges/${encodeURIComponent(edgeId)}`);
  }

  /**
   * Lists tenant-scoped edges with bounded pagination and deterministic ordering.
   */
  static async listEvidenceEdges(params?: EvidenceGraphListParams): Promise<EvidenceGraphEdgeListResponse> {
    const q = new URLSearchParams();
    if (params?.source_type) q.set("source_type", params.source_type);
    if (params?.source_id) q.set("source_id", params.source_id);
    if (params?.target_type) q.set("target_type", params.target_type);
    if (params?.target_id) q.set("target_id", params.target_id);
    if (params?.relationship) q.set("relationship", params.relationship);
    if (params?.limit !== undefined) q.set("limit", String(params.limit));
    if (params?.offset !== undefined) q.set("offset", String(params.offset));
    const queryStr = q.toString() ? `?${q.toString()}` : "";
    return apiJson<EvidenceGraphEdgeListResponse>(`/api/v1/evidence-graph/edges${queryStr}`);
  }

  /**
   * Executes bounded, deterministic, cycle-safe recursive traversal from root entity.
   */
  static async traverseEvidenceGraph(params: EvidenceGraphTraversalParams): Promise<EvidenceGraphTraversalResponse> {
    const q = new URLSearchParams();
    q.set("root_type", params.root_type);
    q.set("root_id", params.root_id);
    if (params.direction) q.set("direction", params.direction);
    if (params.max_depth !== undefined) q.set("max_depth", String(params.max_depth));
    if (params.max_nodes !== undefined) q.set("max_nodes", String(params.max_nodes));
    if (params.max_edges !== undefined) q.set("max_edges", String(params.max_edges));
    if (params.relationship) q.set("relationship", params.relationship);
    if (params.entity_type) q.set("entity_type", params.entity_type);
    return apiJson<EvidenceGraphTraversalResponse>(`/api/v1/evidence-graph/traverse?${q.toString()}`);
  }

  /**
   * Subgraph query endpoint returning deduplicated connected component rooted at entity.
   */
  static async getEvidenceSubgraph(params: EvidenceGraphTraversalParams): Promise<EvidenceGraphTraversalResponse> {
    const q = new URLSearchParams();
    q.set("root_type", params.root_type);
    q.set("root_id", params.root_id);
    if (params.direction) q.set("direction", params.direction);
    if (params.max_depth !== undefined) q.set("max_depth", String(params.max_depth));
    if (params.max_nodes !== undefined) q.set("max_nodes", String(params.max_nodes));
    if (params.max_edges !== undefined) q.set("max_edges", String(params.max_edges));
    if (params.relationship) q.set("relationship", params.relationship);
    if (params.entity_type) q.set("entity_type", params.entity_type);
    return apiJson<EvidenceGraphTraversalResponse>(`/api/v1/evidence-graph/subgraph?${q.toString()}`);
  }

  /**
   * Reconstructs the shortest deterministic directed provenance path from source to target.
   */
  static async explainEvidencePath(params: EvidenceGraphPathParams): Promise<EvidenceGraphPathExplanationResponse> {
    const q = new URLSearchParams();
    q.set("source_type", params.source_type);
    q.set("source_id", params.source_id);
    q.set("target_type", params.target_type);
    q.set("target_id", params.target_id);
    if (params.max_depth !== undefined) q.set("max_depth", String(params.max_depth));
    return apiJson<EvidenceGraphPathExplanationResponse>(`/api/v1/evidence-graph/path?${q.toString()}`);
  }
}


// ── Digital Twin & Proposal API ───────────────────────────────────────────────

export interface DigitalTwinState {
  id: string;
  car_ref: string;
  setup_ref: string;
  track_ref?: string;
  base_params: Record<string, any>;
  calibrated_params?: Record<string, any>;
  calibration_count: number;
  last_identification?: Record<string, any>;
  created_at?: string;
}

export interface SetupProposalResponse {
  id: string;
  twin_id: string;
  status: "PROPOSED" | "APPROVED" | "REJECTED" | "EXPORTED";
  problem: string;
  focus: string;
  tested_setups: number;
  feasible_found: number;
  recommended_params: Record<string, any>;
  param_changes: Array<{
    parameter: string;
    baseline: number;
    recommended: number;
    delta_pct: number;
    unit: string;
  }>;
  predicted_effects: Array<{
    metric: string;
    baseline: number;
    predicted: number;
    delta_pct: number;
    unit: string;
    beneficial: boolean;
  }>;
  confidence: number;
  proposal_hash?: string;
  approved_by_role?: string;
  approved_at?: string;
  approval_signature?: string;
  created_at: string;
}

export class DigitalTwinApi {
  static async getTwin(twinId: string): Promise<DigitalTwinState> {
    return apiJson<DigitalTwinState>(`/api/v1/twins/${encodeURIComponent(twinId)}`);
  }

  static async createTwin(name: string): Promise<any> {
    return apiJson(`/api/v1/twins`, {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  }

  static async getDynoReport(twinId: string): Promise<any> {
    return apiJson(`/api/v1/twins/${encodeURIComponent(twinId)}/report`);
  }

  static async getLearnings(twinId: string): Promise<any> {
    return apiJson(`/api/v1/twins/${encodeURIComponent(twinId)}/learnings`);
  }

  static async listProposals(twinId: string): Promise<{ proposals: SetupProposalResponse[] }> {
    return apiJson<{ proposals: SetupProposalResponse[] }>(`/api/v1/twins/${encodeURIComponent(twinId)}/proposals`);
  }

  static async createProposal(twinId: string, problem: string): Promise<SetupProposalResponse> {
    return apiJson<SetupProposalResponse>(`/api/v1/twins/${encodeURIComponent(twinId)}/propose`, {
      method: "POST",
      body: JSON.stringify({ problem }),
    });
  }

  static async setProposalStatus(
    proposalId: string,
    status: "APPROVED" | "REJECTED" | "EXPORTED"
  ): Promise<{ id: string; status: string; approved_role?: string; approval_signature?: string }> {
    return apiJson(`/api/v1/twins/proposals/${encodeURIComponent(proposalId)}/status?status=${encodeURIComponent(status)}`, {
      method: "POST",
    });
  }

  static async getOperationalState(twinId: string): Promise<DigitalTwinOperationalState> {
    return apiJson<DigitalTwinOperationalState>(`/api/v1/twins/${encodeURIComponent(twinId)}/operational-state`);
  }

  static async closeTrackLoop(
    twinId: string,
    payload: {
      session_id: string;
      telemetry_csv: string;
      proposal_id?: string;
    }
  ): Promise<{
    status: string;
    twin_id: string;
    session_id: string;
    post_track_report: any;
    calibrated_params: Record<string, number>;
    calibration_count: number;
    timeline_event_created: boolean;
  }> {
    return apiJson(`/api/v1/twins/${encodeURIComponent(twinId)}/track-loop`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}

// ── Vehicle Health Matrix API ─────────────────────────────────────────────────

export interface VehicleHealthSummary {
  model_confidence: {
    status: "VALIDATED" | "CONDITIONAL" | "EXPERIMENTAL" | "UNVALIDATED" | "DATA_UNAVAILABLE";
    score: number | null;
    band: string | null;
    checks_pass: number | null;
    checks_total: number | null;
    /** The model the validity report names, e.g. "quarter_car". Null when no report came back. */
    model: string | null;
    /** The report's own one-line summary of its checks, verbatim. */
    summary: string | null;
  };
  telemetry_freshness: {
    status: "MEASURED" | "STREAMING" | "IDLE" | "DATA_UNAVAILABLE";
    /** Packets per second the gateway reports now. Null when it reports no rate. */
    rate_hz: number | null;
    /** No endpoint this summary reads reports a channel count, so this is null today. */
    channels_count: number | null;
    dataset_name: string | null;
    session_id: string | null;
    packets_received: number | null;
    packets_valid: number | null;
    dropped_packets: number | null;
  };
  simulation_health: {
    status: "HEALTHY" | "DEGRADED" | "FAILED" | "DATA_UNAVAILABLE";
    /** The verdict word the run's decision payload returned, kept as it was worded. */
    verdict: "GOOD" | "WARNING" | "CRITICAL" | null;
    last_run_label: string | null;
    /** No payload states a convergence residual, so this is null until one does. */
    convergence: string | null;
    /** No payload states whether the residuals were clean, so this is null until one does. */
    residuals_clean: boolean | null;
    headline: string | null;
    primary_reason: string | null;
  };
  validation_health: {
    status: "VALIDATED" | "WARNING" | "CRITICAL" | "UNVALIDATED" | "DATA_UNAVAILABLE";
    correlation_pct: number | null;
    cases_passed: number | null;
    cases_total: number | null;
  };
  digital_twin_health: {
    status: "VALIDATED" | "UNCALIBRATED" | "DEGRADED" | "DATA_UNAVAILABLE";
    twin_id: string | null;
    calibration_count: number | null;
    identified_freq_hz: number | null;
    confidence: number | null;
  };
  /**
   * Nothing this summary reads runs an operating-envelope check, so every field here is null:
   * the page must say so rather than borrow the run's verdict. See the note on the tile.
   */
  operating_envelope: {
    status: "WITHIN_LIMITS" | "WARNING" | "EXCEEDED" | "UNVALIDATED" | null;
    active_warnings: string[];
    travel_utilization_pct: number | null;
    slip_envelope_safe: boolean | null;
  };
  /**
   * Why the live values above are missing, when the page can tell: `waking`
   * (Render hibernation 503 - the app is asleep), `quota` (402 - no runs left)
   * or `unavailable` (impaired or unreachable). Null when every call
   * that feeds this summary answered. A plan gate (403) or a lease refusal (429)
   * is not a service state and records nothing.
   */
  failure?: { state: BackendState; source: string; status: number | null } | null;
}

export class VehicleHealthApi {
  static async assessAggregateHealth(context: {
    modelParams: Record<string, any>;
    telemetryCorrelation?: number;
    activeRunLabel?: string;
  }): Promise<VehicleHealthSummary> {
    // Every call below is swallowed to null, so the summary used to arrive with
    // no way to say why it was empty. Keep the first reason the page can
    // honestly report, in call order: the metered validity call first, so an
    // account out of runs is named as quota rather than as an outage.
    let failure: VehicleHealthSummary["failure"] = null;
    const noteFailure = (source: string, err: unknown) => {
      if (failure) return null;
      const described = describeFailure(err);
      if (described) failure = { state: described.state, source, status: described.status };
      return null;
    };

    // A number a response did not send is absent, not zero. Everything this function returns is
    // either a value read from a response or null, and the page renders null as "not reported".
    const count = (v: unknown): number | null =>
      typeof v === "number" && Number.isFinite(v) ? v : null;

    try {
      const [valRes, vnvRes, telemStats, runData] = await Promise.all([
        ModelValidityApi.assessValidity("quarter_car", context.modelParams, context.telemetryCorrelation).catch((e) => noteFailure("models/validity", e)),
        VnApi.runVnSuite().catch((e) => noteFailure("vnv/run", e)),
        TelemetryApi.getStats().catch((e) => noteFailure("telemetry/stats", e)),
        context.activeRunLabel ? OptimizationApi.getRunDecision(context.activeRunLabel).catch((e) => noteFailure("runs/decision", e)) : null,
      ]);

      const checksPass = Array.isArray(valRes?.checks) ? valRes.checks.filter((c) => c.status === "pass").length : null;
      const checksTotal = Array.isArray(valRes?.checks) ? valRes.checks.length : null;

      const modelConfStatus = valRes
        ? (valRes.status_tier === "VALIDATED" ? "VALIDATED" : valRes.status_tier === "CONDITIONAL" ? "CONDITIONAL" : "EXPERIMENTAL")
        : "DATA_UNAVAILABLE";

      const vnvTotal = count(vnvRes?.summary?.total);
      const vnvPass = count(vnvRes?.summary?.passed);
      // SL-05: validation_health is EMPIRICAL validation only. Analytical V&V
      // pass counts are verification evidence and belong to model_confidence;
      // they must never be relabelled as telemetry correlation.
      const valHealthStatus = typeof context.telemetryCorrelation === "number"
        ? (context.telemetryCorrelation > 0.85 ? "VALIDATED" : "WARNING")
        : "UNVALIDATED";

      // GET /telemetry/stats answers with { hub, gateway }. `gateway.current_rate_hz` is the
      // packet rate it is seeing now and `total_received` is everything it has ever seen; there
      // is no channel count and no sample rate in that payload. This used to report a typed
      // 100 Hz and 14 channels, and called the card MEASURED whenever the hub object existed.
      const gateway = telemStats?.gateway ?? null;
      const rateHz = count(gateway?.current_rate_hz);
      const packetsReceived = count(gateway?.total_received);
      const telemStatus = !telemStats
        ? "DATA_UNAVAILABLE"
        : rateHz !== null && rateHz > 0
          ? "STREAMING"
          : packetsReceived !== null && packetsReceived > 0
            ? "MEASURED"
            : "IDLE";

      // A verdict is the run decision's own word. The call failing is not a healthy run: it is
      // no answer, and the tile says so. This used to default to HEALTHY.
      const verdict = runData?.verdict ?? null;
      const simHealthStatus = verdict
        ? (verdict === "GOOD" ? "HEALTHY" : verdict === "WARNING" ? "DEGRADED" : "FAILED")
        : "DATA_UNAVAILABLE";

      const twin = await DigitalTwinApi.getTwin("active").catch(() => null);
      // GET /twins/{id} names the field `calibration_count` and keeps the identified frequency
      // and its confidence in `last_identification`. Reading `calibrations_count` and a top-level
      // `identified_freq_hz` found neither, so the tile said UNCALIBRATED for a calibrated twin
      // and filled the empty frequency slot with the word SYNCED.
      const twinId = typeof (twin as any)?.id === "string" && (twin as any).id ? ((twin as any).id as string) : null;
      const twinCalibrations = count((twin as any)?.calibration_count);
      const lastIdentification = (twin as any)?.last_identification ?? null;
      const twinStatus = !twinId
        ? "DATA_UNAVAILABLE"
        : twinCalibrations !== null && twinCalibrations > 0
          ? "VALIDATED"
          : "UNCALIBRATED";

      return {
        failure,
        model_confidence: {
          status: modelConfStatus,
          score: count(valRes?.score),
          band: typeof valRes?.band === "string" ? valRes.band : null,
          checks_pass: checksPass,
          checks_total: checksTotal,
          model: typeof valRes?.model === "string" ? valRes.model : null,
          summary: typeof valRes?.summary === "string" ? valRes.summary : null,
        },
        telemetry_freshness: {
          status: telemStatus,
          rate_hz: rateHz,
          channels_count: Array.isArray(telemStats?.channels) ? telemStats.channels.length : null,
          dataset_name: typeof telemStats?.active_session === "string" ? telemStats.active_session : null,
          session_id: typeof gateway?.session_id === "string" ? gateway.session_id : null,
          packets_received: packetsReceived,
          packets_valid: count(gateway?.total_valid),
          dropped_packets: count(gateway?.dropped_packets),
        },
        simulation_health: {
          status: simHealthStatus,
          verdict,
          last_run_label: context.activeRunLabel || null,
          convergence: null,
          residuals_clean: null,
          headline: typeof runData?.headline === "string" ? runData.headline : null,
          primary_reason:
            typeof (runData as any)?.primary_reason === "string" ? ((runData as any).primary_reason as string) : null,
        },
        validation_health: {
          status: valHealthStatus,
          correlation_pct: deriveTelemetryCorrelationPct(context.telemetryCorrelation),
          cases_passed: vnvPass,
          cases_total: vnvTotal,
        },
        digital_twin_health: {
          status: twinStatus,
          twin_id: twinId,
          calibration_count: twinCalibrations,
          identified_freq_hz: count(lastIdentification?.f_n_hz),
          confidence: count(lastIdentification?.confidence),
        },
        // No payload this summary reads runs an envelope check. Reporting WITHIN_LIMITS off the
        // existence of a run decision, and 58% off nothing, was the tile inventing its own answer.
        operating_envelope: {
          status: null,
          active_warnings: [],
          travel_utilization_pct: null,
          slip_envelope_safe: null,
        },
      };
    } catch {
      return {
        // An unexpected throw inside this function is a bug here, not a service
        // state, so it records no reason for the page to name.
        failure: null,
        model_confidence: { status: "DATA_UNAVAILABLE", score: null, band: null, checks_pass: null, checks_total: null, model: null, summary: null },
        telemetry_freshness: { status: "DATA_UNAVAILABLE", rate_hz: null, channels_count: null, dataset_name: null, session_id: null, packets_received: null, packets_valid: null, dropped_packets: null },
        simulation_health: { status: "DATA_UNAVAILABLE", verdict: null, last_run_label: null, convergence: null, residuals_clean: null, headline: null, primary_reason: null },
        validation_health: { status: "DATA_UNAVAILABLE", correlation_pct: null, cases_passed: null, cases_total: null },
        digital_twin_health: { status: "DATA_UNAVAILABLE", twin_id: null, calibration_count: null, identified_freq_hz: null, confidence: null },
        operating_envelope: { status: null, active_warnings: [], travel_utilization_pct: null, slip_envelope_safe: null },
      };
    }
  }
}

// ── Engineering Experiments & Hypothesis Testing API ──────────────────────────

export interface ExperimentRunRequest {
  question: string;
  hypothesis?: string;
  parent_setup?: Record<string, number>;
  parameter_changes?: Array<{ parameter: string; change_pct?: number; candidate?: number; delta?: number }> | Record<string, number>;
  road_profile?: Record<string, any>;
  author?: string;
  clone_from?: string;
  optimization_id?: string;
}

export interface MetricDeltaEntry {
  metric: string;
  key: string;
  unit: string;
  baseline: number;
  candidate: number;
  delta_abs: number;
  delta_pct: number;
  reason: string;
  explanation?: string;
  beneficial?: boolean;
}

export interface ConstraintDetail {
  constraint: string;
  limit: string;
  actual: string;
  unit: string;
  passed: boolean;
  detail: string;
}

export interface ExperimentRecordResponse {
  id: string;
  user_id: string;
  team_id?: string | null;
  question: string;
  hypothesis: string;
  author: string;
  created_at: string;
  vehicle_version: string;
  setup_version: string;
  model_version: string;
  solver: string;
  backend: string;
  simulation_id?: string | null;
  parent_setup: Record<string, number>;
  candidate_setup: Record<string, number>;
  parameter_changes: Array<{
    parameter: string;
    unit: string;
    baseline: number;
    candidate: number;
    delta_abs: number;
    delta_pct: number;
  }>;
  baseline_metrics: Record<string, number>;
  candidate_metrics: Record<string, number>;
  improvements: MetricDeltaEntry[];
  regressions: MetricDeltaEntry[];
  causal_chain: string[];
  constraints_passed: boolean;
  constraint_details: ConstraintDetail[];
  validation_state: "VALIDATED" | "UNVALIDATED" | "DEGRADED" | "FAILED";
  confidence: number;
  recommendation: string;
  status: "COMPLETED" | "FAILED" | "VIOLATED";
  result_hash: string;
}

export interface DeepComparisonResponse {
  setup_a: Record<string, any>;
  setup_b: Record<string, any>;
  what_changed: Array<{
    parameter: string;
    unit: string;
    setup_a: number;
    setup_b: number;
    delta_abs: number;
    delta_pct: number;
  }>;
  what_improved: MetricDeltaEntry[];
  what_got_worse: MetricDeltaEntry[];
  engineering_causality: string[];
  constraints_passed: boolean;
  constraint_details: ConstraintDetail[];
  verdict: string;
  verdict_summary: string;
  validation_state: string;
  confidence: number;
  evidence: {
    solver: string;
    correlation_r2: number;
    benchmarks: string;
    limitations: string[];
  };
}

export interface ParetoCandidate {
  candidate_id: string;
  params: Record<string, number>;
  objectives: Record<string, number>;
  constraints: Record<string, number>;
  feasible: boolean;
  pareto_rank: number;
  is_pareto_optimal: boolean;
  delta_ride_pct: number;
  delta_grip_pct: number;
  explanation: string;
}

/** Receipt for a started sweep: the frontier is polled, not returned. */
export interface BatchOptimizeAccepted {
  job_id: string;
  status: string;
  poll_url: string;
}

export interface ParetoFrontierResponse {
  total_evaluated: number;
  feasible_count: number;
  pareto_optimal_count: number;
  objectives: string[];
  candidates: ParetoCandidate[];
  pareto_frontier: ParetoCandidate[];
  best_compromise?: ParetoCandidate | null;
  best_compromise_explanation?: string;
  /** Pareto-optimal points pinned to a parameter bound: the optimum may be outside the sweep. */
  corner_warnings?: string[];
  /** Rows in `candidates`; the counts above describe the full sweep. */
  candidates_shipped?: number;
  candidates_truncated?: boolean;
  candidates_note?: string | null;
  validation_state: string;
  solver: string;
}

export class ExperimentApi {
  static async runExperiment(payload: ExperimentRunRequest): Promise<ExperimentRecordResponse> {
    return apiJson<ExperimentRecordResponse>("/api/v1/experiments/run", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async getExperiment(id: string): Promise<ExperimentRecordResponse> {
    return apiJson<ExperimentRecordResponse>(`/api/v1/experiments/${encodeURIComponent(id)}`);
  }

  static async listExperiments(limit = 50): Promise<{ total: number; experiments: ExperimentRecordResponse[] }> {
    return apiJson<{ total: number; experiments: ExperimentRecordResponse[] }>(`/api/v1/experiments?limit=${limit}`);
  }

  static async retryExperiment(id: string): Promise<{
    experiment_id: string;
    reproduced: boolean;
    hash_matched: boolean;
    original_hash: string;
    reproduced_hash: string;
    metrics: Record<string, number>;
    verification_status: string;
  }> {
    return apiJson(`/api/v1/experiments/${encodeURIComponent(id)}/retry`, {
      method: "POST",
    });
  }

  static async compareSetups(payload: {
    setup_a: Record<string, any>;
    setup_b: Record<string, any>;
    road_profile?: Record<string, any>;
  }): Promise<DeepComparisonResponse> {
    return apiJson<DeepComparisonResponse>("/api/v1/experiments/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Starts a Pareto sweep. The sweep is a job, so this resolves with the job id and the
   * frontier arrives from SimulationApi.getJobStatus once the solver has finished. A
   * slow host then shows a job still running instead of a 500 that looks like a bug.
   */
  static async batchOptimize(payload?: {
    base_params?: Record<string, any>;
    param_ranges?: Record<string, number[]>;
    road_profile?: Record<string, any>;
  }): Promise<BatchOptimizeAccepted> {
    return apiJson<BatchOptimizeAccepted>("/api/v1/experiments/batch-optimize", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    });
  }
}

// ── Operational Intelligence: Correlation, Digital Twin & Timeline SDK ────────

export interface ChannelCorrelationEntry {
  channel_key: string;
  channel_name: string;
  unit: string;
  measured: number;
  model: number;
  estimated: number;
  residual: number;
  error_pct: number;
  r2_score: number;
  status: "nominal" | "warning" | "divergent";
  alert?: string | null;
}

export interface CorrelationCockpitResponse {
  session_id: string;
  car_ref: string;
  setup_ref: string;
  track_ref: string;
  channels: ChannelCorrelationEntry[];
  correlation_health: {
    /** null when no channel could be scored */
    overall_r2: number | null;
    channel_r2: Record<string, number>;
    total_samples: number;
    missingness_pct: number;
    validation_state: "VALIDATED" | "UNVALIDATED" | "DIVERGENT";
    holdout_20pct_r2: number;
    freshness: "LIVE" | "RECENT" | "STALE";
    timestamp: string;
  };
  provenance: {
    model_version: string;
    solver: string;
    backend: string;
    input_dataset_id: string;
    parameter_version: string;
    anti_tautology_verified: boolean;
  };
}

export interface InvestigationDropReport {
  previous_session_id: string;
  current_session_id: string;
  car_ref: string;
  subsystem_comparisons: {
    damping: {
      status: string;
      previous_val: number;
      current_val: number;
      delta_pct: number;
      observation: string;
    };
    aero_balance: {
      status: string;
      previous_val: number;
      current_val: number;
      delta_pct: number;
      observation: string;
    };
    tire_model: {
      status: string;
      previous_val: number;
      current_val: number;
      delta_pct: number;
      observation: string;
    };
    sensor_quality: {
      status: string;
      dropouts: number;
      snr_db: number;
      observation: string;
    };
  };
  primary_root_cause: string;
  recommended_actions: string[];
}

export interface ChannelDetailReport {
  channel_name: string;
  session_id: string;
  unit: string;
  timestamps: number[];
  measured_raw: number[];
  measured_filtered: number[];
  model_simulated: number[];
  residual: number[];
  fft_spectrum: {
    frequencies: number[];
    magnitudes_db: number[];
    dominant_peak_hz: number;
    peak_magnitude_db: number;
  };
  events: Array<{
    time_s: number;
    type: "KERB_STRIKE" | "BOTTOMING" | "TRANSIENT" | "ANOMALY";
    description: string;
    severity: "LOW" | "MED" | "HIGH";
  }>;
  operating_envelope: {
    min_safe_bound: number;
    max_safe_bound: number;
    within_bounds: boolean;
  };
}

export interface DigitalTwinOperationalState {
  twin_id: string;
  car_ref: string;
  setup_ref: string;
  track_ref: string;
  virtual_vehicle_belief: {
    headline: string;
    summary: string;
    operational_states: Array<{
      state_key: string;
      name: string;
      unit: string;
      /** null when no telemetry stream is connected: the observer does not measure. */
      measured: number | null;
      estimated: number | null;
      simulated: number | null;
      residual: number | null;
      status: "nominal" | "warning" | "divergent" | "no_measurement";
    }>;
  };
  model_health: {
    /** null when no telemetry stream is connected: there is no last update to name. */
    last_telemetry_update: string | null;
    last_calibration_at: string | null;
    calibration_count: number;
    model_version: string;
    model_confidence: number;
    operating_envelope: {
      safe: boolean;
      status: string;
      max_vertical_accel_limit: string;
      min_ride_height_limit: string;
    };
    parameter_lineage: {
      base_hash: string;
      calibrated_hash: string;
      solver: string;
    };
  };
  model_divergence: {
    detected: boolean;
    severity: "NOMINAL" | "WARNING" | "CRITICAL";
    message: string;
    investigate_route: string;
  };
}

export interface TimelineEventData {
  id: string;
  event_type: string;
  title: string;
  description: string;
  author: string;
  timestamp: string;
  vehicle_ref: string;
  setup_ref: string;
  model_version: string;
  before_state?: Record<string, any>;
  after_state?: Record<string, any>;
  parameter_changes?: Array<{
    parameter: string;
    before: number;
    after: number;
    delta: number;
    unit: string;
  }>;
  engineering_effects?: Array<{
    metric: string;
    before: number;
    after: number;
    delta: number;
    beneficial: boolean;
    unit: string;
  }>;
  validation_effects?: {
    overall_r2: number;
    holdout_r2: number;
    status: string;
  };
  decision_consequences?: string[];
  evidence?: Record<string, any>;
  result?: Record<string, any>;
  approval_status: "UNVALIDATED" | "RECOMMENDED" | "VALIDATED" | "APPROVED";
  approved_by?: string;
  approval_timestamp?: string;
  provenance_hash: string;
}

export interface EventComparisonReport {
  event_a: TimelineEventData;
  event_b: TimelineEventData;
  time_delta_seconds: number;
  parameter_deltas: Array<{
    parameter: string;
    a: number;
    b: number;
    delta: number;
    unit: string;
    delta_pct?: number;
  }>;
  parameter_diffs?: Array<{
    parameter: string;
    event_a_value: number;
    event_b_value: number;
    delta_abs: number;
    delta_pct?: number;
    unit?: string;
  }>;
  engineering_effect_deltas: Array<{
    metric: string;
    a: number;
    b: number;
    delta: number;
    beneficial: boolean;
    unit: string;
  }>;
  engineering_effects?: string[];
  validation_deltas: {
    r2_delta: number;
    holdout_r2_delta: number;
    status_changed: boolean;
  };
  validation_effects?: {
    event_a_status?: string;
    event_b_status?: string;
    confidence_change?: string;
  };
  decision_consequences: string[];
}

export interface EngineeringDecisionData {
  id: string;
  decision_id_display: string;
  title: string;
  question: string;
  vehicle_ref: string;
  setup_ref: string;
  author: string;
  status: "DRAFT" | "RECOMMENDED" | "VALIDATED" | "APPROVED" | "REJECTED";
  context_data: Record<string, any>;
  candidates_evaluated: Array<Record<string, any>>;
  selected_option: string | { id?: string; name?: string; label?: string; title?: string; [key: string]: any };
  engineering_reason: string;
  tradeoffs_accepted: Array<Record<string, any>>;
  simulation_evidence: Record<string, any>;
  telemetry_evidence: Record<string, any>;
  validation_evidence: Record<string, any>;
  risks_and_mitigations: Array<Record<string, any>>;
  artifact_hashes: Record<string, string>;
  approved_by?: string;
  approver_role?: string;
  approval_notes?: string;
  approval_signature_hmac?: string;
  approved_at?: string;
  created_at: string;
}

export class CorrelationApi {
  static async getCockpit(params?: {
    car_ref?: string;
    session_id?: string;
    dataset_id?: string;
  }): Promise<CorrelationCockpitResponse> {
    const q = new URLSearchParams();
    if (params?.car_ref) q.set("car_ref", params.car_ref);
    if (params?.session_id) q.set("session_id", params.session_id);
    if (params?.dataset_id) q.set("dataset_id", params.dataset_id);
    const qs = q.toString();
    return apiJson<CorrelationCockpitResponse>(`/api/v1/telemetry/correlation-cockpit${qs ? "?" + qs : ""}`);
  }

  static async investigateDivergence(payload: {
    previous_session_id?: string;
    current_session_id?: string;
    previous_session?: string;
    current_session?: string;
    car_ref?: string;
    parameter_deltas?: Record<string, number>;
  }): Promise<InvestigationDropReport> {
    // No sample session fallback: an investigation has to name the two real sessions it compares.
    const current = payload.current_session || payload.current_session_id;
    const previous = payload.previous_session || payload.previous_session_id;
    if (!current || !previous) {
      throw new Error(
        "investigateDivergence needs the current and previous session ids. It will not fall back to a sample session."
      );
    }
    const body = {
      current_session: current,
      previous_session: previous,
      parameter_deltas: payload.parameter_deltas,
    };
    return apiJson<InvestigationDropReport>("/api/v1/telemetry/investigate-divergence", {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  static async getChannelDetail(
    channelName: string,
    sessionId?: string
  ): Promise<ChannelDetailReport> {
    const q = new URLSearchParams({ channel_name: channelName });
    if (sessionId) q.set("session_id", sessionId);
    return apiJson<ChannelDetailReport>(`/api/v1/telemetry/channel-detail?${q.toString()}`);
  }

  static async compareModel(payload: {
    telemetry_data?: Record<string, any>;
    model_type?: string;
    model_params?: Record<string, number>;
    event_window?: [number, number];
  }): Promise<any> {
    return apiJson("/api/v1/telemetry/compare-model", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async detectEvents(
    telemetryData: Record<string, any>,
    /** Channel name to unit, for the channels whose unit the caller knows (e.g. { rh_fl: "mm" }). */
    channelUnits?: Record<string, string>,
  ): Promise<{
    events_count: number;
    events: any[];
    gg_points?: { lat_g: number[]; long_g: number[] };
    gg_stats?: { max_resultant_g: number | null; peak_lat_g: number | null; peak_long_g: number | null; sample_count: number };
  }> {
    return apiJson("/api/v1/telemetry/events", {
      method: "POST",
      body: JSON.stringify({ telemetry_data: telemetryData, channel_units: channelUnits }),
    });
  }

  static async compareSessions(payload: {
    session_a: Record<string, any>;
    session_b: Record<string, any>;
    label_a?: string;
    label_b?: string;
  }): Promise<any> {
    return apiJson("/api/v1/telemetry/compare-sessions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async investigateEvent(payload: {
    session_id: string;
    vehicle_id?: string;
    setup_id?: string;
    event_type: string;
    severity?: string;
    start_time_s: number;
    end_time_s: number;
    channel_name: string;
    evidence?: Record<string, any>;
    notes?: string;
  }): Promise<{ question_id: string; id: string; redirect_url: string; question: any }> {
    return apiJson("/api/v1/telemetry/investigate-event", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async investigateResidual(payload: {
    session_id: string;
    vehicle_id?: string;
    setup_id?: string;
    channel_key: string;
    model_type: string;
    discrepancy_magnitude: number;
    discrepancy_unit?: string;
    systematic_bias?: Record<string, any>;
    suggested_params?: string[];
    notes?: string;
  }): Promise<{ question_id: string; id: string; redirect_url: string; question: any }> {
    return apiJson("/api/v1/telemetry/investigate-residual", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}

export class TimelineDecisionApi {
  static async listEvents(params?: {
    vehicle_ref?: string;
    event_type?: string;
    limit?: number;
  }): Promise<{ total: number; events: TimelineEventData[] }> {
    const q = new URLSearchParams();
    if (params?.vehicle_ref) q.set("vehicle_ref", params.vehicle_ref);
    if (params?.event_type) q.set("event_type", params.event_type);
    if (params?.limit) q.set("limit", String(params.limit));
    const qs = q.toString();
    return apiJson<{ total: number; events: TimelineEventData[] }>(`/api/v1/timeline${qs ? "?" + qs : ""}`);
  }

  static async compareEvents(
    eventIdA: string,
    eventIdB: string
  ): Promise<EventComparisonReport> {
    const raw: any = await apiJson<any>("/api/v1/timeline/compare", {
      method: "POST",
      body: JSON.stringify({
        event_a_id: eventIdA,
        event_b_id: eventIdB,
        event_id_a: eventIdA,
        event_id_b: eventIdB,
      }),
    });
    return {
      ...raw,
      time_delta_seconds: raw.time_delta_seconds ?? 0,
      parameter_deltas:
        raw.parameter_deltas ??
        (raw.parameter_diffs || []).map((pd: any) => ({
          parameter: pd.parameter,
          a: pd.a ?? pd.event_a_value ?? 0,
          b: pd.b ?? pd.event_b_value ?? 0,
          delta: pd.delta ?? pd.delta_abs ?? 0,
          delta_pct: pd.delta_pct,
          unit: pd.unit ?? "",
        })),
      engineering_effect_deltas:
        raw.engineering_effect_deltas ??
        (raw.engineering_effects || []).map((txt: any) =>
          typeof txt === "string"
            ? { metric: txt, a: 0, b: 0, delta: 0, beneficial: true, unit: "" }
            : txt
        ),
      validation_deltas: raw.validation_deltas ?? {
        r2_delta: 0,
        holdout_r2_delta: 0,
        status_changed:
          raw.validation_effects?.event_a_status !== raw.validation_effects?.event_b_status,
      },
      decision_consequences: raw.decision_consequences ?? [],
    };
  }

  static async createEvent(payload: Partial<TimelineEventData>): Promise<TimelineEventData> {
    return apiJson<TimelineEventData>("/api/v1/timeline/events", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async listDecisions(params?: {
    vehicle_ref?: string;
    status?: string;
  }): Promise<{ total: number; decisions: EngineeringDecisionData[] }> {
    const q = new URLSearchParams();
    if (params?.vehicle_ref) q.set("vehicle_ref", params.vehicle_ref);
    if (params?.status) q.set("status", params.status);
    const qs = q.toString();
    return apiJson<{ total: number; decisions: EngineeringDecisionData[] }>(`/api/v1/decisions${qs ? "?" + qs : ""}`);
  }

  static async getDecision(id: string): Promise<EngineeringDecisionData> {
    return apiJson<EngineeringDecisionData>(`/api/v1/decisions/${encodeURIComponent(id)}`);
  }

  static async createDecision(payload: any): Promise<EngineeringDecisionData> {
    return apiJson<EngineeringDecisionData>("/api/v1/decisions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async approveDecision(
    id: string,
    payload: { approver_name: string; approver_role?: string; notes?: string }
  ): Promise<EngineeringDecisionData> {
    return apiJson<EngineeringDecisionData>(`/api/v1/decisions/${encodeURIComponent(id)}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async reconstructMemory(identifier: string): Promise<InstitutionalMemoryReconstruction> {
    return apiJson<InstitutionalMemoryReconstruction>(`/api/v1/decisions/reconstruct/${encodeURIComponent(identifier)}`);
  }
}

// ── Universal Engineering Search API ─────────────────────────────────────────

export interface UniversalSearchResultItem {
  id: string;
  title: string;
  subtitle: string;
  category: string;
  url: string;
  status: string;
  metadata: Record<string, any>;
  score: number;
}

export interface UniversalSearchResponse {
  query: string;
  total_matches: number;
  categories_searched: string[];
  results: UniversalSearchResultItem[];
}

export class SearchApi {
  static async search(
    query: string,
    params?: { category?: string; limit?: number }
  ): Promise<UniversalSearchResponse> {
    const q = new URLSearchParams({ q: query });
    if (params?.category) q.set("category", params.category);
    if (params?.limit) q.set("limit", String(params.limit));
    return apiJson<UniversalSearchResponse>(`/api/v1/search?${q.toString()}`);
  }
}

// ── Incumbent CAE Interoperability API ─────────────────────────────────────────

export interface CaeImportRequest {
  source_tool: string;
  version: string;
  solver: string;
  parameters: Record<string, number>;
  raw_trace_csv: string;
  execution_environment?: string;
  inputs_meta?: Record<string, any>;
}

export interface CaeNormalizedDataset {
  identity: {
    source_tool: string;
    version: string;
    solver: string;
    execution_environment: string;
    origin: string;
    is_external: boolean;
    artifact_hash: string;
    ingested_at: string;
    parameters: Record<string, number>;
    inputs_meta: Record<string, any>;
  };
  channels_present: string[];
  time_s: number[];
  ddz_s: number[];
  susp_travel_mm: number[];
  /** MEASURED when the file carried a tire load column, DERIVED_STATIC_LOAD when it did not. */
  tire_load_provenance?: "MEASURED" | "DERIVED_STATIC_LOAD";
  channel_units?: Record<string, string>;
  notes?: string[];
  tire_load_N: number[];
  /** The backend returns the trace summaries under kpis, not at the top level. */
  kpis: {
    rms_body_accel_mps2?: number;
    peak_body_accel_mps2?: number;
    peak_susp_travel_mm?: number;
    sample_count?: number;
    duration_s?: number;
    time_start?: number;
    time_end?: number;
    dt_mean?: number;
  };
}

export interface CaeSolverComparisonResult {
  external_identity: {
    source_tool: string;
    version: string;
    solver: string;
    artifact_hash: string;
    origin: string;
    is_external: boolean;
  };
  native_identity: {
    solver: string;
    model_version: string;
    backend: string;
    is_external: boolean;
  };
  sample_count_compared: number;
  time_start: number;
  time_end: number;
  channel_metrics: Record<
    string,
    {
      r_squared: number;
      rms_residual: number;
      max_absolute_error: number;
      mean_percentage_error: number;
      agreement_status: "STRONG_CORRELATION" | "MODERATE_CORRELATION" | "DIVERGENT";
    }
  >;
  engineering_interpretation: string;
  boundary_notes: string;
  comparison_label?: string;
  excitation_source?: string;
}

export interface CaeExportResponse {
  format: string;
  filename: string;
  syntax_validated: boolean;
  code: string;
  notes: string;
}

export interface InstitutionalMemoryReconstruction {
  target_identifier: string;
  setup_ref: string;
  vehicle_ref: string;
  title: string;
  status: string;
  reconstruction: {
    question: {
      prompt: string;
      context: Record<string, any>;
    };
    evidence: {
      telemetry: Record<string, any>;
      simulation: Record<string, any>;
      validation: Record<string, any>;
    };
    experiments: {
      candidates_evaluated: any[];
      selected_option: string;
    };
    simulation: {
      solver: string;
      model_version: string;
      summary: string;
    };
    comparison: {
      selected_option: string;
      engineering_reason: string;
      tradeoffs_accepted: string[];
      risks_and_mitigations: Record<string, any>;
    };
    validation: {
      sign_off_status: string;
      verification_protocol: string;
      evidence_score: number;
      governance_gate: string;
    };
    approval: {
      approver_name: string;
      approver_role: string;
      hmac_signature: string;
      signed_at: string;
      status: string;
    };
  };
  lineage_events: Array<{
    id: string;
    event_type: string;
    title: string;
    description: string;
    created_at: string;
    setup_ref: string;
    author: string;
  }>;
}

export class CaeApi {
  static async importExternal(payload: CaeImportRequest): Promise<CaeNormalizedDataset> {
    return apiJson<CaeNormalizedDataset>("/api/v1/cae/import", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async compareSolvers(payload: {
    import_payload: CaeImportRequest;
    override_native_params?: Record<string, number>;
  }): Promise<CaeSolverComparisonResult> {
    return apiJson<CaeSolverComparisonResult>("/api/v1/cae/compare-solver", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  static async exportDeck(
    formatType: "adams_adm" | "adams_cmd" | "adams_py" | "matlab_m",
    params: {
      m_s?: number;
      m_u?: number;
      k_s?: number;
      c?: number;
      k_t?: number;
      MR?: number;
    }
  ): Promise<CaeExportResponse> {
    return apiJson<CaeExportResponse>(`/api/v1/cae/export/${formatType}`, {
      method: "POST",
      body: JSON.stringify(params),
    });
  }
}

// ── Engineering Questions & Provenance API ────────────────────────────────────

export interface EngineeringQuestionProvenance {
  result: string;
  source: string;
  method: string;
  modelVersion: string;
  solver: string;
  backend: string;
  validation: string;
  confidence: number;
}

export interface CommandCenterKpi {
  label: string;
  value: string | null;
  unit: string;
  state: "MEASURED" | "SIMULATED" | "ESTIMATED" | "CORRELATED" | "INFERRED" | "HYPOTHESIZED" | "UNVALIDATED" | "PREDICTED";
  empty_reason: "AWAITING SIMULATION" | "NO VALID TELEMETRY" | "NOT YET VALIDATED" | null;
  delta?: {
    value: number;
    unit: string;
    beneficial: boolean;
    label: string;
  };
  provenance: EngineeringQuestionProvenance | null;
}

export interface ActiveDecisionSummary {
  decision_id: string | null;
  headline: string | null;
  reason: string | null;
  status: string;
  author: string | null;
  approver: string | null;
  approval_signature: string | null;
}

export interface CommandCenterKpiResponse {
  kpis: CommandCenterKpi[];
  active_decision: ActiveDecisionSummary | null;
}

export interface EngineeringQuestionRecord {
  id: string;
  question_id: string;
  organization_id: string | null;
  team_id: string | null;
  vehicle_id: string;
  setup_id: string;
  title: string;
  question_text: string;
  context: Record<string, any>;
  severity: "CRITICAL" | "WARNING" | "INFO";
  source: "TELEMETRY_ANOMALY" | "DRIVER_FEEDBACK" | "SIMULATION_DISCREPANCY" | "ENGINEER_INPUT";
  status: "OPEN" | "INVESTIGATING" | "HYPOTHESIS_FORMED" | "RESOLVED" | "CLOSED";
  author_id: string;
  author_name: string;
  linked_telemetry_ids: string[];
  linked_evidence: Array<Record<string, any>>;
  linked_experiments: string[];
  linked_decisions: string[];
  created_at: string;
  updated_at: string;
}

export interface CreateQuestionRequest {
  title: string;
  question_text: string;
  vehicle_id?: string;
  setup_id?: string;
  severity?: "CRITICAL" | "WARNING" | "INFO";
  source?: "TELEMETRY_ANOMALY" | "DRIVER_FEEDBACK" | "SIMULATION_DISCREPANCY" | "ENGINEER_INPUT";
  context?: Record<string, any>;
  linked_telemetry_ids?: string[];
  linked_evidence?: Array<Record<string, any>>;
  question_id?: string;
}

export class QuestionsApi {
  static async listQuestions(filters?: {
    status?: string;
    vehicle_id?: string;
    severity?: string;
    limit?: number;
  }): Promise<{ questions: EngineeringQuestionRecord[]; total: number }> {
    const params = new URLSearchParams();
    if (filters?.status) params.append("status", filters.status);
    if (filters?.vehicle_id) params.append("vehicle_id", filters.vehicle_id);
    if (filters?.severity) params.append("severity", filters.severity);
    if (filters?.limit) params.append("limit", filters.limit.toString());
    const query = params.toString() ? `?${params.toString()}` : "";
    return apiJson<{ questions: EngineeringQuestionRecord[]; total: number }>(`/api/v1/questions${query}`);
  }

  static async getQuestion(id: string): Promise<EngineeringQuestionRecord> {
    return apiJson<EngineeringQuestionRecord>(`/api/v1/questions/${encodeURIComponent(id)}`);
  }

  static async createQuestion(data: CreateQuestionRequest): Promise<EngineeringQuestionRecord> {
    return apiJson<EngineeringQuestionRecord>("/api/v1/questions", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  static async updateQuestion(
    id: string,
    data: {
      status?: string;
      linked_experiments?: string[];
      linked_decisions?: string[];
      linked_evidence?: Array<Record<string, any>>;
    }
  ): Promise<EngineeringQuestionRecord> {
    return apiJson<EngineeringQuestionRecord>(`/api/v1/questions/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  }

  static async getCommandCenterKpis(
    vehicle_id?: string,
    setup_id?: string
  ): Promise<CommandCenterKpiResponse> {
    const params = new URLSearchParams();
    if (vehicle_id) params.append("vehicle_id", vehicle_id);
    if (setup_id) params.append("setup_id", setup_id);
    const query = params.toString() ? `?${params.toString()}` : "";
    return apiJson<CommandCenterKpiResponse>(`/api/v1/questions/kpis/command-center${query}`);
  }
}

/**
 * One user action, one charge.
 *
 * The handling page sends several requests for one press of "Solve Handling". The
 * server charges the first one and names the run it opened in the X-Run-Id response
 * header; the rest carry that id back so they join it instead of paying again. A call
 * with no run id opens its own run and is charged, so a direct API call is never free.
 */
async function handlingPost<T>(
  url: string,
  data: Record<string, any>,
  runId?: string | null,
): Promise<T & { run_id?: string | null }> {
  // The run id travels in the header, not the body: it is not part of the physics input,
  // and the body must stay the answer the solver produced.
  const { runId: _runId, ...body } = data;
  const res = await apiFetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(runId ? { "X-Run-Id": runId } : {}),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    // The sentence, not the transport. A trial refusal answers 403 with a detail document, and the
    // old message here was `API 403 Forbidden: <first 300 characters of that document>`, which the
    // handling page printed as-is: a JSON object cut mid-word where a person needed a sentence.
    let body: unknown = null;
    try {
      body = text ? JSON.parse(text) : null;
    } catch {
      body = null;
    }
    const problem = problemFromResponse(
      { status: res.status },
      body,
      `API ${res.status} ${res.statusText}`.trim(),
    );
    const failure = new Error(problem.message) as Error & { problem?: unknown; status?: number };
    failure.problem = problem;
    failure.status = res.status;
    throw failure;
  }
  const payload = (await res.json()) as T & { run_id?: string | null };
  const chargedRun = res.headers.get("x-run-id");
  return chargedRun ? { ...payload, run_id: chargedRun } : payload;
}

async function kinematicsPost<T>(
  url: string,
  data: Record<string, any>,
  runId?: string | null,
): Promise<T & { run_id?: string | null }> {
  // Same contract as handlingPost: the run id rides the header so the body stays the
  // physics answer, and the run the server names comes back on the response header.
  const res = await apiFetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(runId ? { "X-Run-Id": runId } : {}),
    },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status} ${res.statusText}: ${text.slice(0, 300)}`);
  }
  const payload = (await res.json()) as T & { run_id?: string | null };
  const chargedRun = res.headers.get("x-run-id");
  return chargedRun ? { ...payload, run_id: chargedRun } : payload;
}

/**
 * One figure the handling route supplied on the caller's behalf, as the server sends it.
 *
 * Shape taken from the backend model, `AssumptionNotice` in
 * `src/suspensionlab/backend/api/routes/simulate/handling.py`, not from a stub: `code`,
 * `message`, `assumed_value`, `unit`, `affects` and `assumed_values`. `assumed_value` is a
 * required float there today; it is typed nullable here because an ignored-input notice is
 * announced to carry null with an empty unit, and the reader must take both.
 */
export interface HandlingAssumptionNotice {
  code: string;
  message: string;
  assumed_value: number | null;
  unit: string;
  affects: string[];
  assumed_values?: Record<string, number> | null;
}

/** The keys the server's notice object carries. A captured response is checked against this
 *  list, so a field the server adds or renames fails the suite until the type catches up. */
export const HANDLING_ASSUMPTION_NOTICE_KEYS = [
  "code",
  "message",
  "assumed_value",
  "unit",
  "affects",
  "assumed_values",
] as const;

export class HandlingApi {
  static async getHandlingDiagram(data: {
    params?: Record<string, any>;
    speed_kph?: number;
    max_ay_g?: number;
    setup_id?: string;
    kinematics_study_id?: string;
    /** The run this call belongs to, when it is not the first call of the action. */
    runId?: string | null;
  }): Promise<{
    diagram: any;
    validity: any;
    provenance: any;
    assumptions_warnings?: string[];
    /** The same assumptions as objects. Absent from responses written before the field existed. */
    assumption_notices?: HandlingAssumptionNotice[];
    /** The run the server charged, or opened, for this action. */
    run_id?: string | null;
  }> {
    return handlingPost("/api/v1/handling/diagram", data, data.runId);
  }

  static async runHandlingScenario(data: {
    params?: Record<string, any>;
    scenario_type?: string;
    v_kph?: number;
    steer_amplitude_deg?: number;
    duration_s?: number;
    runId?: string | null;
  }): Promise<any> {
    return handlingPost("/api/v1/handling/scenario", data, data.runId);
  }

  static async compareHandlingSetups(data: {
    setup_a: Record<string, any>;
    setup_b: Record<string, any>;
    name_a?: string;
    name_b?: string;
    speed_kph?: number;
    runId?: string | null;
  }): Promise<any> {
    return handlingPost("/api/v1/handling/compare", data, data.runId);
  }

  static async runParameterSweep(data: {
    base_params?: Record<string, any>;
    parameter_name: string;
    min_val: number;
    max_val: number;
    steps?: number;
    speed_kph?: number;
    runId?: string | null;
  }): Promise<any> {
    return handlingPost("/api/v1/handling/sweep", data, data.runId);
  }

  static async investigateHandlingFinding(data: {
    title: string;
    finding_summary: string;
    affected_regime?: string;
    setup_a_name?: string;
    setup_b_name?: string;
    metrics?: Record<string, any>;
    notes?: string;
  }): Promise<{ question_id: number; title: string; status: string; message: string }> {
    return apiJson("/api/v1/handling/investigate", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }
}

// ── BLIND ENGINEERING SESSION TYPES & API (PHASE 5.1) ─────────────────────────

export interface BlindSessionDTO {
  id: string;
  status: "DRAFT" | "ARMED" | "BLIND_ACTIVE" | "SUBMISSION_LOCKED" | "READY_FOR_REVEAL" | "REVEALED" | "COMPLETED" | "ABORTED";
  name: string;
  root_entity_type: string;
  root_entity_id: string;
  visibility_summary: {
    hidden_outcome_withheld: boolean;
    visible_relationships_count?: number;
    visible_entities_count?: number;
  };
  has_submission: boolean;
  submission_id?: string | null;
  submission_hash?: string | null;
  has_comparison?: boolean;
  comparison_id?: string | null;
  comparison_hash?: string | null;
  session_hash: string;
  visible_context_hash?: string | null;
  created_at: string;
  locked_at?: string | null;
  revealed_at?: string | null;
  completed_at?: string | null;
}

export interface VisibleContextDTO {
  session_id: string;
  status: string;
  root_entity: Record<string, any>;
  visible_entities: Array<Record<string, any>>;
  visible_edges: Array<{
    source_type: string;
    source_id: string;
    relationship: string;
    target_type: string;
    target_id: string;
    edge_hash?: string;
  }>;
  visible_context_hash: string;
  accessed_at: string;
}

export interface BlindSubmissionDTO {
  id: string;
  session_id: string;
  submitted_by_user_id: string;
  submission_hash: string;
  submitted_at: string;
  status: string;
}

// ── PREDICTION CONTRACT TYPES (PHASE 5.2) ──────────────────────────────────

export type PredictionType = "CATEGORICAL" | "DIRECTIONAL" | "QUANTITATIVE" | "ENGINEERING_DECISION";

export type ExpectedDirection = "INCREASE" | "DECREASE" | "NEUTRAL" | "CONSTANT";

export interface PredictionTarget {
  entity_type: string;
  entity_id: string;
  metric: string;
  aggregation?: string;
}

export interface ExpectedEffect {
  metric: string;
  direction: ExpectedDirection;
  expected_delta?: number;
  unit?: string;
}

export interface PredictionContractPayload {
  schema_version: "1";
  prediction_type: PredictionType;
  target: PredictionTarget;
  confidence: number;
  predicted_value?: number;
  unit?: string;
  predicted_category?: string;
  allowed_categories?: string[];
  expected_direction?: ExpectedDirection;
  expected_delta?: number;
  selected_candidate_id?: string;
  rationale?: string;
  assumptions?: string[];
  expected_effect?: ExpectedEffect;
  visible_context_hash?: string;
}

export interface CreateBlindSessionRequest {
  name: string;
  root_entity_type: string;
  root_entity_id: string;
  hidden_outcome_type: string;
  hidden_outcome_id: string;
  configuration?: Record<string, any>;
}

export class BlindEngineeringApi {
  static async createSession(data: CreateBlindSessionRequest): Promise<BlindSessionDTO> {
    return apiJson("/api/v1/blind-sessions", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  static async getSession(sessionId: string): Promise<BlindSessionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}`);
  }

  static async getVisibleContext(sessionId: string): Promise<VisibleContextDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/context`);
  }

  static async armSession(sessionId: string): Promise<BlindSessionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/arm`, {
      method: "POST",
    });
  }

  static async activateSession(sessionId: string): Promise<BlindSessionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/activate`, {
      method: "POST",
    });
  }

  static async submitPrediction(sessionId: string, payload: PredictionContractPayload | Record<string, any>): Promise<BlindSubmissionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/submit`, {
      method: "POST",
      body: JSON.stringify({ submission_payload: payload }),
    });
  }

  static async lockSubmission(sessionId: string, payload: PredictionContractPayload | Record<string, any>): Promise<BlindSubmissionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/lock`, {
      method: "POST",
      body: JSON.stringify({ submission_payload: payload }),
    });
  }

  static async prepareReveal(sessionId: string): Promise<BlindSessionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/prepare-reveal`, {
      method: "POST",
    });
  }

  static async abortSession(sessionId: string, reason?: string): Promise<BlindSessionDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/abort`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "User requested abort" }),
    });
  }

  static async revealSession(sessionId: string): Promise<BlindComparisonDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/reveal`, {
      method: "POST",
    });
  }

  static async getComparison(sessionId: string): Promise<BlindComparisonDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/comparison`);
  }

  static async getReveal(sessionId: string): Promise<RevealedOutcomeDTO> {
    return apiJson(`/api/v1/blind-sessions/${encodeURIComponent(sessionId)}/reveal`);
  }
}

// ── BLIND COMPARISON & REVEALED OUTCOME TYPES (PHASE 5.3) ─────────────────

export interface BlindComparisonDTO {
  id: string;
  session_id: string;
  submission_id: string;
  outcome_identity: Record<string, any>;
  prediction_schema_version: string;
  comparison_policy_version: string;
  comparison_type: string;
  verdict: string;
  comparison_metrics: Record<string, any>;
  tolerance_applied?: Record<string, any> | null;
  interpretation: string;
  comparison_hash: string;
  computed_at: string;
  prediction_payload?: Record<string, any> | null;
}

export interface RevealedOutcomeDTO {
  session_id: string;
  status: string;
  outcome_entity_type: string;
  outcome_entity_id: string;
  outcome_identity: Record<string, any>;
  outcome_hash: string;
  revealed_at?: string | null;
}


// ── Parameter Trust Map API (Phase 6.1) ───────────────────────────────────────

export type ParameterTrustState =
  | "UNASSESSED"
  | "SUPPORTED"
  | "VALIDATED"
  | "HIGH_CONFIDENCE"
  | "PROVISIONAL"
  | "CONFLICTED"
  | "STALE"
  | "INSUFFICIENT_EVIDENCE"
  | "REJECTED";

export type ValidationCoverage =
  | "NO_VALIDATION"
  | "PARTIAL_VALIDATION"
  | "VALIDATED"
  | "CONFLICTING_VALIDATION";

export interface ParameterIdentityDTO {
  entity_type: string;
  entity_id: string;
  parameter_name: string;
  parameter_path: string;
}

export interface ValueReferenceDTO {
  value: any;
  value_identity: string;
  unit: string;
  source_entity: string;
}

export interface ParameterTrustEvidenceDTO {
  id?: string;
  evidence_type: string;
  evidence_id: string;
  artifact_hash: string;
  relationship: string;
  timestamp?: string | null;
  evidence_timestamp?: string | null;
  metadata?: Record<string, any>;
}

export interface ParameterTrustConflictDTO {
  conflict_type: string;
  source_a: string;
  value_a?: any;
  verdict_a?: string | null;
  source_b: string;
  value_b?: any;
  verdict_b?: string | null;
  delta?: number | null;
  delta_pct?: number | null;
  detail: string;
}

export interface ParameterTrustRecencyDTO {
  recency_policy_version?: string;
  recency_condition?: string;
  reassessment_recommended?: boolean;
  reassessment_reason?: string | null;
  is_validity_expired?: boolean;
  is_superseded?: boolean;
  evidence_timestamp?: string | null;
  validation_timestamp?: string | null;
  source_version?: string | null;
  latest_supporting_validation?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
  age_days?: number | null;
  advisory_threshold_days?: number;
  epistemic_aging_note?: string;
  reference_time?: string;
}

export interface ParameterTrustExplanationDTO {
  state: string;
  reasons: string[];
  supporting_evidence: ParameterTrustEvidenceDTO[];
  conflicts: ParameterTrustConflictDTO[];
  scope: Record<string, any>;
  limitations: string[];
}

export interface ParameterTrustResponseDTO {
  parameter_identity: ParameterIdentityDTO;
  value_reference: ValueReferenceDTO;
  unit: string;
  current_trust_state: ParameterTrustState;
  policy_version: string;
  scope: Record<string, any>;
  supporting_evidence: ParameterTrustEvidenceDTO[];
  validation_coverage: ValidationCoverage;
  recency: ParameterTrustRecencyDTO;
  conflicts: ParameterTrustConflictDTO[];
  explanation: ParameterTrustExplanationDTO;
  assessment_hash: string;
}

export interface ParameterTrustExplanationResponseDTO {
  parameter_identity: ParameterIdentityDTO;
  trust_state: string;
  policy_version: string;
  assessment_hash: string;
  explanation: ParameterTrustExplanationDTO;
}

export interface ParameterTrustHistoryItemDTO {
  id: string;
  trust_state: ParameterTrustState;
  validation_coverage: ValidationCoverage;
  policy_version: string;
  assessment_hash: string;
  value_identity: string;
  supporting_evidence_hashes: string[];
  explanation: Record<string, any>;
  conflicts: ParameterTrustConflictDTO[];
  recency_metadata: Record<string, any>;
  created_at: string;
}

export interface ParameterTrustHistoryResponseDTO {
  parameter_identity: ParameterIdentityDTO;
  history: ParameterTrustHistoryItemDTO[];
  total: number;
}

// ── Phase 6.2 Ingestion & Sweep Analysis DTOs ───────────────────────────────

export interface BatchEntityItemDTO {
  entity_type: string;
  entity_id: string;
}

export interface BatchIngestRequestDTO {
  entities: BatchEntityItemDTO[];
  force_reassess?: boolean;
}

export interface BatchIngestProfileSummaryDTO {
  entity_type: string;
  entity_id: string;
  parameter_name: string;
  trust_state: ParameterTrustState;
  validation_coverage: ValidationCoverage;
  assessment_hash: string;
  unit: string;
  has_conflicts: boolean;
  recency_condition: string;
}

export interface BatchIngestSummaryDTO {
  batch_id: string;
  batch_hash: string;
  policy_version: string;
  recency_policy_version: string;
  discovered_entities: number;
  discovered_parameters: number;
  new_profiles: number;
  refreshed_assessments: number;
  unchanged_assessments: number;
  linked_evidence_count: number;
  conflicts_found: number;
  skipped_entities: Array<{ entity_type: string; entity_id: string; reason: string; detail?: string }>;
  errors: Array<{ entity_type: string; entity_id: string; reason: string; detail?: string }>;
  profiles: BatchIngestProfileSummaryDTO[];
}

export interface ParameterSweepCandidateDTO {
  entity_type: string;
  entity_id: string;
}

export interface ParameterSweepAnalysisRequestDTO {
  parameter_name: string;
  candidates: ParameterSweepCandidateDTO[];
  baseline_candidate?: ParameterSweepCandidateDTO;
}

export interface ParameterSweepObservationDTO {
  entity_type: string;
  entity_id: string;
  value: any;
  numeric_value?: number | null;
  unit: string;
  trust_state: ParameterTrustState;
  validation_coverage: ValidationCoverage;
  provenance_class: string;
  assessment_hash: string;
  is_comparable: boolean;
  exclusion_reason?: string | null;
  scope: Record<string, any>;
  conflicts_count: number;
}

export interface ParameterSweepMetricsDTO {
  min?: number | null;
  max?: number | null;
  delta?: number | null;
  mean?: number | null;
  spread?: number | null;
  unit: string;
}

export interface ParameterSweepEvidenceGapsDTO {
  unvalidated_candidates: string[];
  validated_candidates: string[];
  coverage_pct: number;
}

export interface ParameterSweepAnalysisResponseDTO {
  parameter_name: string;
  policy_version: string;
  canonical_unit: string;
  sweep_hash: string;
  total_observations: number;
  comparable_count: number;
  excluded_count: number;
  baseline_value?: number | null;
  baseline_unit?: string | null;
  summary_metrics: ParameterSweepMetricsDTO;
  validation_coverage_breakdown: Record<string, number>;
  trust_state_breakdown: Record<string, number>;
  evidence_gaps: ParameterSweepEvidenceGapsDTO;
  observations: ParameterSweepObservationDTO[];
  excluded_observations: any[];
  conflicts: any[];
  outcome_associations: any[];
}

// ── Phase 6.3 Fleet-Wide Trust Synchronization & Sensitivity Propagation DTOs ──

export interface FleetMemberLocatorDTO {
  entity_type: string;
  entity_id: string;
}

export interface FleetCompareRequestDTO {
  fleet_id: string;
  parameter_name: string;
  members: FleetMemberLocatorDTO[];
  canonical_unit?: string | null;
  persist_report?: boolean;
}

export interface FleetSynchronizationResponseDTO {
  fleet_id: string;
  parameter_name: string;
  policy_version: string;
  canonical_unit?: string | null;
  report_hash: string;
  cohort_size: number;
  comparable_count: number;
  excluded_count: number;
  missing_count: number;
  summary_metrics: {
    min?: number | null;
    max?: number | null;
    delta?: number | null;
    spread?: number | null;
    mean?: number | null;
    median?: number | null;
    unit: string;
    sample_count: number;
    missing_count: number;
    excluded_count: number;
  };
  comparable_instances: any[];
  excluded_instances: any[];
  missing_instances: any[];
  conflicts: any[];
  outliers: any[];
  validation_coverage_breakdown: Record<string, number>;
  trust_state_breakdown: Record<string, number>;
  provenance_distribution: Record<string, number>;
}

export interface FleetSummaryItemDTO {
  id: string;
  fleet_id: string;
  parameter_name: string;
  canonical_unit?: string | null;
  report_hash: string;
  cohort_size: number;
  comparable_count: number;
  excluded_count: number;
  missing_count: number;
  summary_metrics: Record<string, any>;
  created_at: string;
}

export interface FleetSummaryResponseDTO {
  fleet_id: string;
  reports: FleetSummaryItemDTO[];
  total: number;
}

export interface AssemblyImpactAssessmentResponseDTO {
  vehicle_id: string;
  parameter_name: string;
  assembly_name?: string | null;
  component_name?: string | null;
  policy_version: string;
  impact_hash?: string | null;
  can_propagate: boolean;
  reason?: string | null;
  dependency_path?: string[] | null;
  direct_trust_assessment?: {
    trust_state: string;
    validation_coverage: string;
    conflicts_count: number;
    assessment_hash?: string | null;
  } | null;
  sensitivity_evidence?: any;
  impact_assessment?: {
    impact_classification: string;
    impact_summary: string;
    downstream_metrics: any[];
    evidence_gaps: string[];
    threshold_provenance?: string;
    threshold_metadata?: any;
    deployment_safety_inferred?: boolean;
    deployment_authorization?: string;
    deployment_safety_notice?: string;
  } | null;
  threshold_provenance?: string;
  deployment_safety_inferred?: boolean;
  lineage_note?: string | null;
}

export interface SensitivityEvidenceResponseDTO {
  status: string;
  input_parameter: string;
  source_type?: string | null;
  source_id?: string | null;
  artifact_hash?: string | null;
  downstream_metrics?: any[] | null;
  method?: string | null;
  model_version?: string | null;
  solver_version?: string | null;
  operating_regime?: string | null;
  created_at?: string | null;
  warning?: string | null;
}

export class ParameterTrustApi {
  /**
   * Retrieves authoritative trust posture for a specific engineering parameter.
   */
  static async getParameterTrust(
    entityType: string,
    entityId: string,
    parameter: string
  ): Promise<ParameterTrustResponseDTO> {
    return apiJson<ParameterTrustResponseDTO>(
      `/api/v1/parameter-trust/${encodeURIComponent(entityType)}/${encodeURIComponent(entityId)}/${encodeURIComponent(parameter)}`
    );
  }

  /**
   * Returns supporting evidence references linking this parameter to authoritative engineering artifacts.
   */
  static async getParameterEvidence(
    entityType: string,
    entityId: string,
    parameter: string
  ): Promise<ParameterTrustEvidenceDTO[]> {
    return apiJson<ParameterTrustEvidenceDTO[]>(
      `/api/v1/parameter-trust/${encodeURIComponent(entityType)}/${encodeURIComponent(entityId)}/${encodeURIComponent(parameter)}/evidence`
    );
  }

  /**
   * Returns the deterministic, auditable explanation object for this parameter's trust state.
   */
  static async explainParameterTrust(
    entityType: string,
    entityId: string,
    parameter: string
  ): Promise<ParameterTrustExplanationResponseDTO> {
    return apiJson<ParameterTrustExplanationResponseDTO>(
      `/api/v1/parameter-trust/${encodeURIComponent(entityType)}/${encodeURIComponent(entityId)}/${encodeURIComponent(parameter)}/explain`
    );
  }

  /**
   * Returns chronological assessment history for this parameter.
   */
  static async getParameterTrustHistory(
    entityType: string,
    entityId: string,
    parameter: string
  ): Promise<ParameterTrustHistoryResponseDTO> {
    return apiJson<ParameterTrustHistoryResponseDTO>(
      `/api/v1/parameter-trust/${encodeURIComponent(entityType)}/${encodeURIComponent(entityId)}/${encodeURIComponent(parameter)}/history`
    );
  }

  /**
   * Ingests all parameters for a single authoritative entity.
   */
  static async ingestEntity(
    entityType: string,
    entityId: string,
    forceReassess?: boolean
  ): Promise<BatchIngestSummaryDTO> {
    return apiJson<BatchIngestSummaryDTO>("/api/v1/parameter-trust/ingest/entity", {
      method: "POST",
      body: JSON.stringify({ entity_type: entityType, entity_id: entityId, force_reassess: !!forceReassess }),
    });
  }

  /**
   * Performs idempotent batch ingestion across multiple authoritative entities.
   */
  static async ingestBatch(
    payload: BatchIngestRequestDTO
  ): Promise<BatchIngestSummaryDTO> {
    return apiJson<BatchIngestSummaryDTO>("/api/v1/parameter-trust/ingest/batch", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Analyzes parameter sweep comparability, range, validation coverage, and conflicts.
   */
  static async analyzeSweep(
    payload: ParameterSweepAnalysisRequestDTO
  ): Promise<ParameterSweepAnalysisResponseDTO> {
    return apiJson<ParameterSweepAnalysisResponseDTO>("/api/v1/parameter-trust/sweep/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Synchronizes and compares parameter values and trust across a fleet cohort.
   */
  static async compareFleet(
    payload: FleetCompareRequestDTO
  ): Promise<FleetSynchronizationResponseDTO> {
    return apiJson<FleetSynchronizationResponseDTO>("/api/v1/parameter-trust/fleet/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Retrieves historical fleet cohort reports.
   */
  static async getFleetSummary(
    fleetId: string,
    parameterName?: string
  ): Promise<FleetSummaryResponseDTO> {
    const q = new URLSearchParams();
    if (parameterName) q.set("parameter_name", parameterName);
    return apiJson<FleetSummaryResponseDTO>(`/api/v1/parameter-trust/fleet/${encodeURIComponent(fleetId)}/summary?${q.toString()}`);
  }

  /**
   * Assesses assembly-level propagated impact under SENSITIVITY_PROPAGATION_POLICY_V1.
   */
  static async getAssemblyImpact(
    vehicleId: string,
    parameterName: string,
    assemblyName?: string,
    componentName?: string
  ): Promise<AssemblyImpactAssessmentResponseDTO> {
    const q = new URLSearchParams({
      vehicle_id: vehicleId,
      parameter_name: parameterName,
    });
    if (assemblyName) q.set("assembly_name", assemblyName);
    if (componentName) q.set("component_name", componentName);
    return apiJson<AssemblyImpactAssessmentResponseDTO>(`/api/v1/parameter-trust/assembly/impact?${q.toString()}`);
  }

  /**
   * Resolves authoritative sensitivity evidence for a parameter.
   */
  static async getSensitivityEvidence(
    parameterName: string,
    vehicleId?: string,
    setupId?: string
  ): Promise<SensitivityEvidenceResponseDTO> {
    const q = new URLSearchParams({ parameter_name: parameterName });
    if (vehicleId) q.set("vehicle_id", vehicleId);
    if (setupId) q.set("setup_id", setupId);
    return apiJson<SensitivityEvidenceResponseDTO>(`/api/v1/parameter-trust/sensitivity/evidence?${q.toString()}`);
  }

  /**
   * Assesses decision exposure to parameter uncertainty under DECISION_TRUST_POLICY_V1.
   */
  static async assessDecisionExposure(
    payload: DecisionExposureAssessRequestDTO
  ): Promise<DecisionExposureAssessmentResponseDTO> {
    return apiJson<DecisionExposureAssessmentResponseDTO>("/api/v1/parameter-trust/decision/assess", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Retrieves active exposure assessment for an engineering decision.
   */
  static async getDecisionExposure(
    decisionId: string,
    decisionType: string = "EngineeringDecision"
  ): Promise<DecisionExposureAssessmentResponseDTO> {
    const q = new URLSearchParams({ decision_type: decisionType });
    return apiJson<DecisionExposureAssessmentResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}?${q.toString()}`
    );
  }

  /**
   * Inspects parameter dependencies relevant to an engineering decision.
   */
  static async getDecisionDependencies(
    decisionId: string,
    decisionType: string = "EngineeringDecision"
  ): Promise<DecisionDependenciesResponseDTO> {
    const q = new URLSearchParams({ decision_type: decisionType });
    return apiJson<DecisionDependenciesResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/dependencies?${q.toString()}`
    );
  }

  /**
   * Retrieves actionable evidence gaps and candidate experiment recommendations.
   */
  static async getDecisionGaps(
    decisionId: string,
    decisionType: string = "EngineeringDecision"
  ): Promise<DecisionGapsResponseDTO> {
    const q = new URLSearchParams({ decision_type: decisionType });
    return apiJson<DecisionGapsResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/gaps?${q.toString()}`
    );
  }

  /**
   * Retrieves chronological assessment revisions and supersession lineage for a decision.
   */
  static async getDecisionHistory(
    decisionId: string,
    limit: number = 50
  ): Promise<DecisionHistoryResponseDTO> {
    const q = new URLSearchParams({ limit: limit.toString() });
    return apiJson<DecisionHistoryResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/history?${q.toString()}`
    );
  }

  /**
   * Forces fresh assessment of decision exposure with differential supersession tracking.
   */
  static async reassessDecisionExposure(
    payload: DecisionReassessRequestDTO
  ): Promise<DecisionExposureAssessmentResponseDTO> {
    return apiJson<DecisionExposureAssessmentResponseDTO>("/api/v1/parameter-trust/decision/reassess", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Preflight check validating parameter uncertainty inputs against decision dependencies (Phase 6.5).
   */
  static async preflightDecisionRobustness(
    payload: RobustnessPreflightRequestDTO
  ): Promise<RobustnessPreflightResponseDTO> {
    return apiJson<RobustnessPreflightResponseDTO>("/api/v1/parameter-trust/decision/robustness/preflight", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Runs deterministic decision robustness evaluation and uncertainty propagation (Phase 6.5).
   */
  static async runDecisionRobustness(
    payload: RobustnessAnalysisRequestDTO
  ): Promise<RobustnessAnalysisResponseDTO> {
    return apiJson<RobustnessAnalysisResponseDTO>("/api/v1/parameter-trust/decision/robustness/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Retrieves active robustness assessment for an engineering decision (Phase 6.5).
   */
  static async getDecisionRobustness(
    decisionId: string
  ): Promise<RobustnessAnalysisResponseDTO> {
    return apiJson<RobustnessAnalysisResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/robustness`
    );
  }

  /**
   * Retrieves demonstrated and numerically approximated decision boundary crossings (Phase 6.5).
   */
  static async getDecisionBoundaries(
    decisionId: string
  ): Promise<DecisionBoundariesResponseDTO> {
    return apiJson<DecisionBoundariesResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/robustness/boundaries`
    );
  }

  /**
   * Retrieves Value-of-Information (VOI) evidence prioritizations (Phase 6.5).
   */
  static async getDecisionVOI(
    decisionId: string
  ): Promise<DecisionVOIResponseDTO> {
    return apiJson<DecisionVOIResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/robustness/voi`
    );
  }

  /**
   * Retrieves audit history of robustness evaluations (Phase 6.5).
   */
  static async getDecisionRobustnessHistory(
    decisionId: string
  ): Promise<RobustnessHistoryResponseDTO> {
    return apiJson<RobustnessHistoryResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/robustness/history`
    );
  }
}

// ── Phase 6.6 Engineering Validation Planning & Evidence Closure API ────────

export class ValidationPlanningApi {
  /**
   * Creates an Engineering Validation Plan bound to an engineering decision, parameter, and gap (Phase 6.6).
   */
  static async createValidationPlan(
    payload: ValidationPlanCreateRequestDTO
  ): Promise<ValidationPlanResponseDTO> {
    return apiJson<ValidationPlanResponseDTO>("/api/v1/parameter-trust/validation/plans", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /**
   * Retrieves a validation plan by ID including criteria and evidence items (Phase 6.6).
   */
  static async getValidationPlan(
    planId: string
  ): Promise<ValidationPlanResponseDTO> {
    return apiJson<ValidationPlanResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}`
    );
  }

  /**
   * Lists all validation plans associated with an engineering decision (Phase 6.6).
   */
  static async listValidationPlansForDecision(
    decisionId: string
  ): Promise<ValidationPlanListResponseDTO> {
    return apiJson<ValidationPlanListResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/validation-plans`
    );
  }

  /**
   * Transitions plan status in the state machine (Phase 6.6).
   */
  static async transitionValidationPlan(
    planId: string,
    payload: ValidationPlanTransitionRequestDTO
  ): Promise<ValidationPlanResponseDTO> {
    return apiJson<ValidationPlanResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}/transition`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Creates a new immutable plan version when authorized criteria require modification (Phase 6.6).
   */
  static async createNewPlanVersion(
    planId: string,
    payload?: Partial<ValidationPlanCreateRequestDTO>
  ): Promise<ValidationPlanResponseDTO> {
    return apiJson<ValidationPlanResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}/version`,
      {
        method: "POST",
        body: JSON.stringify(payload || {}),
      }
    );
  }

  /**
   * Submits an observed validation evidence item (Phase 6.6).
   */
  static async submitValidationEvidence(
    planId: string,
    payload: EvidenceSubmissionRequestDTO
  ): Promise<EvidenceItemResponseDTO> {
    return apiJson<EvidenceItemResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}/evidence`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Reviews a submitted validation evidence item (Phase 6.6).
   */
  static async reviewValidationEvidence(
    planId: string,
    evidenceId: string,
    payload: EvidenceReviewRequestDTO
  ): Promise<EvidenceItemResponseDTO> {
    return apiJson<EvidenceItemResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}/evidence/${encodeURIComponent(evidenceId)}/review`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  /**
   * Evaluates evidence closure for a plan against its acceptance criteria (Phase 6.6).
   */
  static async evaluateEvidenceClosure(
    planId: string,
    payload?: ClosureAssessmentRequestDTO
  ): Promise<ClosureAssessmentResponseDTO> {
    return apiJson<ClosureAssessmentResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}/closure-assessment`,
      {
        method: "POST",
        body: JSON.stringify(payload || {}),
      }
    );
  }

  /**
   * Reassesses an engineering decision using newly closed validation evidence (Phase 6.6).
   */
  static async reassessDecision(
    planId: string,
    payload?: DecisionReassessmentRequestDTO
  ): Promise<DecisionReassessmentResponseDTO> {
    return apiJson<DecisionReassessmentResponseDTO>(
      `/api/v1/parameter-trust/validation/plans/${encodeURIComponent(planId)}/reassess`,
      {
        method: "POST",
        body: JSON.stringify(payload || {}),
      }
    );
  }

  /**
   * Retrieves historical decision reassessments for an engineering decision (Phase 6.6).
   */
  static async getDecisionReassessments(
    decisionId: string
  ): Promise<DecisionReassessmentHistoryResponseDTO> {
    return apiJson<DecisionReassessmentHistoryResponseDTO>(
      `/api/v1/parameter-trust/decision/${encodeURIComponent(decisionId)}/reassessments`
    );
  }

  // ── Phase 6.7 Evidence Integrity & Decision Dossiers Methods ─────────────────

  static async verifyEvidenceSource(
    itemId: string,
    payload: SourceVerificationRequestDTO
  ): Promise<SourceVerificationResponseDTO> {
    return apiJson<SourceVerificationResponseDTO>(
      `/api/v1/parameter-trust/validation/evidence/${encodeURIComponent(itemId)}/verify-source`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  static async revokeEvidenceSource(
    itemId: string,
    payload: SourceRevocationRequestDTO
  ): Promise<SourceVerificationResponseDTO> {
    return apiJson<SourceVerificationResponseDTO>(
      `/api/v1/parameter-trust/validation/evidence/${encodeURIComponent(itemId)}/revoke-source`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  static async getEvidenceSourceVerification(
    itemId: string
  ): Promise<SourceVerificationResponseDTO> {
    return apiJson<SourceVerificationResponseDTO>(
      `/api/v1/parameter-trust/validation/evidence/${encodeURIComponent(itemId)}/source-verification`
    );
  }

  static async compileDecisionDossier(
    payload: DecisionDossierCompileRequestDTO
  ): Promise<EngineeringDecisionDossierResponseDTO> {
    return apiJson<EngineeringDecisionDossierResponseDTO>(
      "/api/v1/parameter-trust/validation/dossiers/compile",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  static async getDecisionDossier(
    dossierId: string
  ): Promise<EngineeringDecisionDossierResponseDTO> {
    return apiJson<EngineeringDecisionDossierResponseDTO>(
      `/api/v1/parameter-trust/validation/dossiers/${encodeURIComponent(dossierId)}`
    );
  }

  static async listDossiersForDecision(
    decisionId: string
  ): Promise<DecisionDossierListResponseDTO> {
    return apiJson<DecisionDossierListResponseDTO>(
      `/api/v1/parameter-trust/validation/dossiers/by-decision/${encodeURIComponent(decisionId)}`
    );
  }

  static async advanceDossierGovernance(
    dossierId: string,
    payload: DecisionDossierGovernanceTransitionRequestDTO
  ): Promise<EngineeringDecisionDossierResponseDTO> {
    return apiJson<EngineeringDecisionDossierResponseDTO>(
      `/api/v1/parameter-trust/validation/dossiers/${encodeURIComponent(dossierId)}/governance-transition`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  static async supersedeDossier(
    dossierId: string,
    payload: DecisionDossierSupersedeRequestDTO
  ): Promise<EngineeringDecisionDossierResponseDTO> {
    return apiJson<EngineeringDecisionDossierResponseDTO>(
      `/api/v1/parameter-trust/validation/dossiers/${encodeURIComponent(dossierId)}/supersede`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  static async registerTrustedSource(
    payload: TrustedSourceRegisterRequestDTO
  ): Promise<TrustedSourceRegistryResponseDTO> {
    return apiJson<TrustedSourceRegistryResponseDTO>(
      "/api/v1/parameter-trust/validation/registries/trusted-sources",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  static async listTrustedSources(): Promise<TrustedSourceRegistryResponseDTO[]> {
    return apiJson<TrustedSourceRegistryResponseDTO[]>(
      "/api/v1/parameter-trust/validation/registries/trusted-sources"
    );
  }
}

export const DecisionDossierApi = ValidationPlanningApi;

export const ParameterTrustValidationApi = ValidationPlanningApi;

// ── Phase 6.4 Decision Trust DTO Interfaces ──────────────────────────────────

export interface DecisionExposureAssessRequestDTO {
  decision_id: string;
  decision_type?: string;
  force_reassess?: boolean;
  persist_record?: boolean;
}

export interface DecisionReassessRequestDTO {
  decision_id: string;
  decision_type?: string;
}

export interface DecisionExposureAssessmentResponseDTO {
  decision_id: string;
  decision_type: string;
  policy_version: string;
  assessment_id?: string | null;
  assessment_hash: string;
  input_snapshot_hash: string;
  exposure_classification: string;
  exposure_summary: string;
  threshold_provenance?: string;
  threshold_metadata?: Record<string, any>;
  parameter_dependencies: Array<{
    decision_id: string;
    decision_type: string;
    parameter_name: string;
    entity_type: string;
    entity_id: string;
    dependency_nature: string;
    kpi_metrics: string[];
    sensitivity_status: string;
    elasticity?: number | null;
    numerical_derivative?: number | null;
    derivative_unit?: string | null;
    source_artifact_hashes: string[];
    source_evidence_ids: string[];
    operating_conditions: Record<string, any>;
    model_version?: string | null;
    notes?: string | null;
    direct_profile: {
      trust_state: string;
      validation_coverage: string;
      conflicts: any[];
      recency_metadata: Record<string, any>;
      assessment_hash?: string | null;
    };
  }>;
  evidence_gaps: Array<{
    parameter_name: string;
    decision_id: string;
    severity: string;
    reason: string;
    supporting_sources: string[];
    contradicting_sources: string[];
    relevant_operating_conditions: Record<string, any>;
    candidate_experiment_type: string;
    expected_information_gain: string;
    unresolved_assumptions: string[];
    recommendation_disclaimer: string;
  }>;
  actionable_recommendations: Array<{
    target_parameter: string;
    severity: string;
    candidate_experiment_type: string;
    expected_information_gain: string;
    unresolved_assumptions: string[];
    notice: string;
  }>;
  differential?: {
    previous_assessment_id: string;
    previous_classification: string;
    new_classification: string;
    classification_changed: boolean;
    previous_hash: string;
    new_hash: string;
    rationale: string;
  } | null;
  governance_separation: {
    parameter_trust_states: Record<string, string>;
    sensitivity_impacts: Record<string, string>;
    evidence_completeness: Record<string, any>;
    decision_exposure: string;
    approval_authorization: {
      decision_status: string;
      approver?: string | null;
      approved_at?: string | null;
      is_human_approved: boolean;
    };
    deployment_safety: {
      deployment_safety_inferred: boolean;
      deployment_authorization: string;
      notice: string;
    };
  };
  governance_separation_notice: string;
  created_at: string;
}

export interface DecisionDependenciesResponseDTO {
  decision_id: string;
  decision_type: string;
  dependencies: Array<any>;
  total: number;
}

export interface DecisionGapsResponseDTO {
  decision_id: string;
  decision_type: string;
  exposure_classification: string;
  evidence_gaps: Array<any>;
  actionable_recommendations: Array<any>;
  total_gaps: number;
}

export interface DecisionHistoryItemDTO {
  assessment_id: string;
  decision_id: string;
  policy_version: string;
  assessment_hash: string;
  input_snapshot_hash: string;
  exposure_classification: string;
  exposure_summary: string;
  gaps_count: number;
  dependencies_count: number;
  is_active: boolean;
  superseded_by?: string | null;
  created_at: string;
}

export interface DecisionHistoryResponseDTO {
  decision_id: string;
  history: DecisionHistoryItemDTO[];
  total: number;
}

// ── Phase 6.5 Decision Robustness Interfaces ────────────────────────────────

export interface UncertaintyInputDTO {
  parameter_name: string;
  nominal_value: number;
  min_value?: number;
  max_value?: number;
  tolerance?: number;
  unit: string;
  representation_type?: string;
  source_evidence_id?: string;
  reason?: string;
}

export interface RobustnessPreflightRequestDTO {
  decision_id: string;
  decision_type?: string;
  uncertainty_inputs?: UncertaintyInputDTO[];
}

export interface RobustnessPreflightResponseDTO {
  decision_id: string;
  decision_type: string;
  is_ready: boolean;
  validation_errors: string[];
  warnings: string[];
  matched_parameters_count: number;
  missing_evidence_parameters: string[];
  recomputable_kpis: Array<{ kpi: string; model: string; unit: string }>;
  policy_version: string;
}

export interface RobustnessAnalysisRequestDTO {
  decision_id: string;
  decision_type?: string;
  uncertainty_inputs?: UncertaintyInputDTO[];
  correlated_groups?: Array<Record<string, any>>;
  target_kpi?: string;
  decision_threshold?: number | null;
  optimization_direction?: string;
  threshold_range?: [number, number] | null;
  persist_record?: boolean;
}

export interface ReversalScenarioDTO {
  scenario_id: string;
  parameter_values: Record<string, number>;
  original_selection: string;
  scenario_winner: string;
  target_kpi: string;
  selected_option_kpi?: number | null;
  scenario_winner_kpi?: number | null;
  decision_margin?: number | null;
  is_ranking_reversal: boolean;
  threshold_breach: boolean;
  nature: string;
}

export interface BoundaryCrossingDTO {
  scenario_id: string;
  crossing_type: string;
  critical_parameter?: string;
  nominal_value?: number;
  boundary_value?: number;
  parameter_shift_pct?: number;
  critical_parameters?: string[];
  parameter_values?: Record<string, number>;
  target_kpi: string;
  description: string;
}

export interface DominantUncertaintyDTO {
  parameter_name: string;
  impact_score: number;
  elasticity: number;
  relative_uncertainty_span_pct: number;
  reversals_participated: number;
  unit: string;
}

export interface VOIPrioritizationDTO {
  parameter_name: string;
  priority_level: string;
  urgency: string;
  recommended_experiment: string;
  current_trust_state: string;
  elasticity: number;
  justification: string;
}

export interface RobustnessAnalysisResponseDTO {
  decision_id: string;
  decision_type: string;
  policy_version: string;
  analysis_hash: string;
  input_snapshot_hash: string;
  robustness_classification: string;
  robustness_summary: string;
  selected_option: string;
  target_kpi: string;
  evaluated_envelope: Record<string, any>;
  evaluated_scenarios_count: number;
  reversals_count: number;
  reversal_scenarios: ReversalScenarioDTO[];
  boundary_crossings: BoundaryCrossingDTO[];
  dominant_uncertainties: DominantUncertaintyDTO[];
  voi_prioritizations: VOIPrioritizationDTO[];
  solver_failures: Array<Record<string, any>>;
  governance_separation_notice: string;
  deployment_safety_inferred: boolean;
  deployment_authorization: string;
  is_active: boolean;
  created_at?: string | null;
}

export interface DecisionBoundariesResponseDTO {
  decision_id: string;
  boundary_crossings: BoundaryCrossingDTO[];
  total: number;
}

export interface DecisionVOIResponseDTO {
  decision_id: string;
  voi_prioritizations: VOIPrioritizationDTO[];
  total: number;
}

export interface RobustnessHistoryResponseDTO {
  decision_id: string;
  history: Array<Record<string, any>>;
  total: number;
}

// ── Phase 6.6 Engineering Validation Planning & Evidence Closure Interfaces ─

export type ValidationPlanStatusType =
  | "DRAFT"
  | "PROPOSED"
  | "AUTHORIZED"
  | "IN_PROGRESS"
  | "EVIDENCE_SUBMITTED"
  | "UNDER_REVIEW"
  | "ACCEPTED"
  | "REJECTED"
  | "INCONCLUSIVE"
  | "SUPERSEDED";

export type ValidationMethodType =
  | "PHYSICAL_TEST_TRACK"
  | "LAB_COMPONENT_DYNOMETER"
  | "RIG_TEST_4_POST"
  | "DAMPER_DYNO_FORCE_VELOCITY"
  | "TIRE_FORCE_MOMENT_DRUM"
  | "KINEMATICS_COMPLIANCE_RIG"
  | "SURFACE_PROFILOMETRY"
  | "PRODUCTION_METROLOGY"
  | "METROLOGY_INSPECTION"
  | "NUMERICAL_CAE_RECOMPUTATION"
  | "CALIBRATED_HARDWARE_IN_LOOP"
  | "FLEET_OPERATIONAL_LOG";

export type EvidenceClosureVerdictType =
  | "CLOSED_WITH_SUPPORTING_EVIDENCE"
  | "CLOSED_WITH_QUALIFIED_UNCERTAINTY"
  | "EVIDENCE_CONFLICTED"
  | "EVIDENCE_NOT_APPLICABLE"
  | "UNRESOLVED_LIMITATIONS"
  | "CRITERIA_FAILED"
  | "REMAINS_OPEN";

export type ReversalResolutionStatusType =
  | "REVERSAL_RESOLVED"
  | "REVERSAL_PERSISTS"
  | "NEW_REVERSAL_INTRODUCED"
  | "NO_REVERSAL_DEMONSTRATED";

export interface AcceptanceCriterionDTO {
  metric_name: string;
  target_value?: number | null;
  tolerance_band?: [number, number] | number[] | null;
  unit: string;
  status: "PROPOSED" | "AUTHORIZED" | "SATISFIED" | "BREACHED" | "SUPERSEDED" | string;
  rationale?: string;
  provenance?: string;
  measured_value?: number | null;
  passed?: boolean | null;
}

export interface ValidationPlanCreateRequestDTO {
  decision_id: string;
  parameter_name: string;
  evidence_gap_id?: string | null;
  parameter_path?: string | null;
  validation_objective?: string | null;
  validation_method?: ValidationMethodType | string | null;
  unit?: string | null;
  measurement_definition?: string | null;
  acceptance_criteria?: AcceptanceCriterionDTO[] | Array<Record<string, any>> | null;
  input_artifact_requirements?: string[] | null;
  operating_conditions?: Record<string, any> | null;
  applicability_envelope?: Record<string, any> | null;
  expected_outputs?: string[] | null;
  required_reviewer_role?: string | null;
}

export interface ValidationPlanResponseDTO {
  id: string;
  plan_id: string;
  decision_id: string;
  decision_type?: string | null;
  parameter_name: string;
  parameter_path?: string | null;
  evidence_gap_id?: string | null;
  validation_objective?: string | null;
  validation_method?: string | null;
  status: ValidationPlanStatusType | string;
  plan_version: number;
  parent_plan_id?: string | null;
  exposure_assessment_id?: string | null;
  robustness_analysis_id?: string | null;
  analysis_snapshot_hash?: string | null;
  input_artifact_requirements?: string[] | null;
  operating_conditions?: Record<string, any> | null;
  applicability_envelope?: Record<string, any> | null;
  unit?: string | null;
  measurement_definition?: string | null;
  acceptance_criteria?: AcceptanceCriterionDTO[] | Array<Record<string, any>> | null;
  criteria_established_at?: string | null;
  criteria_authorized_by_user_id?: string | null;
  expected_outputs?: string[] | null;
  required_reviewer_role?: string | null;
  authorized_by_user_id?: string | null;
  authorized_at?: string | null;
  plan_hash?: string | null;
  is_active: boolean;
  governance_separation_notice?: string | null;
  deployment_safety_inferred: boolean;
  deployment_authorization: string;
  organization_id?: string | null;
  team_id?: string | null;
  created_by_user_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  evidence_items?: EvidenceItemResponseDTO[] | Array<Record<string, any>> | null;
  closures?: ClosureAssessmentResponseDTO[] | Array<Record<string, any>> | null;
  reassessments?: DecisionReassessmentResponseDTO[] | Array<Record<string, any>> | null;
}

export interface ValidationPlanListResponseDTO {
  decision_id: string;
  plans: ValidationPlanResponseDTO[];
  total: number;
}

export interface ValidationPlanTransitionRequestDTO {
  target_status: ValidationPlanStatusType | string;
  reason?: string | null;
  authorized_by_role?: string | null;
}

export interface EvidenceSubmissionRequestDTO {
  evidence_source_type: string;
  source_identifier: string;
  parameter_name?: string | null;
  observed_value?: number | null;
  observed_interval?: [number, number] | number[] | null;
  observed_samples?: number[] | null;
  unit?: string | null;
  operating_scope?: Record<string, any> | null;
  integrity_hash?: string | null;
  provenance?: Record<string, any> | null;
  calibration_metadata?: Record<string, any> | null;
  is_physically_validated?: boolean;
  physical_limitations?: string | null;
  source_timestamp?: string | null;
}

export interface EvidenceItemResponseDTO {
  id: string;
  plan_id: string;
  evidence_source_type: string;
  source_identifier: string;
  source_timestamp?: string | null;
  parameter_name: string;
  observed_value?: number | null;
  observed_interval?: [number, number] | number[] | null;
  observed_samples?: number[] | null;
  unit?: string | null;
  operating_scope?: Record<string, any> | null;
  integrity_hash?: string | null;
  provenance?: Record<string, any> | null;
  calibration_metadata?: Record<string, any> | null;
  is_physically_validated: boolean;
  physical_limitations?: string | null;
  review_status: string;
  review_notes?: string | null;
  reviewed_by_user_id?: string | null;
  reviewed_at?: string | null;
  organization_id?: string | null;
  team_id?: string | null;
  submitted_by_user_id?: string | null;
  created_at?: string | null;
}

export interface EvidenceReviewRequestDTO {
  review_status: "ACCEPTED" | "REJECTED" | "REVISION_REQUESTED" | string;
  review_notes?: string | null;
  reviewer_role?: string | null;
}

export interface ClosureAssessmentRequestDTO {
  reviewer_notes?: string | null;
  evidence_item_ids?: string[] | null;
}

export interface ClosureAssessmentResponseDTO {
  id: string;
  plan_id: string;
  decision_id: string;
  parameter_name: string;
  evidence_gap_id?: string | null;
  closure_verdict: EvidenceClosureVerdictType | string;
  criteria_met: boolean;
  criteria_evaluated?: Array<Record<string, any>> | null;
  applicability_check?: Record<string, any> | null;
  conflict_assessment?: Record<string, any> | null;
  uncertainty_update?: Record<string, any> | null;
  requires_robustness_reassessment: boolean;
  closure_summary?: string | null;
  closure_hash?: string | null;
  governance_separation_notice?: string | null;
  finite_sample_notice?: string | null;
  deployment_safety_inferred: boolean;
  deployment_authorization: string;
  is_active: boolean;
  superseded_by?: string | null;
  organization_id?: string | null;
  team_id?: string | null;
  evaluated_by_user_id?: string | null;
  created_at?: string | null;
}

export interface DecisionReassessmentRequestDTO {
  closure_id?: string | null;
  rationale?: string | null;
}

export interface DecisionReassessmentResponseDTO {
  id: string;
  decision_id: string;
  decision_type?: string | null;
  plan_id: string;
  closure_id: string;
  original_exposure_assessment_id?: string | null;
  original_robustness_analysis_id?: string | null;
  new_robustness_analysis_id?: string | null;
  reassessment_delta?: {
    classification_before?: string;
    classification_after?: string;
    reversals_before_count?: number;
    reversals_after_count?: number;
    reversal_status?: ReversalResolutionStatusType | string;
    parameter_uncertainty_updated?: string;
    boundaries_before_count?: number;
    boundaries_after_count?: number;
    dominant_uncertainties_after?: DominantUncertaintyDTO[];
    gap_closure_verdict?: string;
  } | null;
  reversal_status: ReversalResolutionStatusType | string;
  envelope_coverage_statement?: string | null;
  governance_separation_notice?: string | null;
  deployment_safety_inferred: boolean;
  deployment_authorization: string;
  reassessment_hash?: string | null;
  is_active: boolean;
  superseded_by?: string | null;
  organization_id?: string | null;
  team_id?: string | null;
  reassessed_by_user_id?: string | null;
  created_at?: string | null;
}

export interface DecisionReassessmentHistoryResponseDTO {
  decision_id: string;
  reassessments: DecisionReassessmentResponseDTO[];
  total: number;
}

// ── Phase 6.7 Evidence Integrity & Decision Dossiers DTOs ─────────────────────

export type SourceVerificationMethodType =
  | "TRUSTED_REGISTRY_CHECK"
  | "AUTHENTICATED_SUPPLIER_ATTESTATION"
  | "AUTHORIZED_CUSTODIAN_REVIEW"
  | "CRYPTOGRAPHIC_SIGNATURE";

export type SourceVerificationStatusType =
  | "UNVERIFIED"
  | "VERIFIED"
  | "REJECTED"
  | "REVOKED";

export type EvidenceIntegrityStageType =
  | "SOURCE_CLAIMED"
  | "PROVENANCE_DOCUMENTED"
  | "SOURCE_IDENTITY_VERIFIED"
  | "MEASUREMENT_QUALITY_ASSESSED"
  | "CRITERIA_EVALUATED"
  | "EVIDENCE_ACCEPTED";

export type DossierGovernanceStateType =
  | "DRAFT"
  | "IN_REVIEW"
  | "EVIDENCE_ACCEPTED"
  | "CONCLUSION_REVIEWED"
  | "DECISION_APPROVED"
  | "SUPERSEDED"
  | "REJECTED";

export type ReviewActionType =
  | "VERIFY_SOURCE"
  | "ADMIT_EVIDENCE"
  | "EVALUATE_CRITERIA"
  | "CLOSE_GAP"
  | "REVIEW_CONCLUSION"
  | "APPROVE_DECISION"
  | "REJECT"
  | "SUPERSEDE";

export interface SourceVerificationRequestDTO {
  verification_method: SourceVerificationMethodType | string;
  verifier_identity?: string | null;
  supporting_references?: Record<string, any> | null;
  scope?: Record<string, any> | null;
  verification_notes?: string | null;
  signature_hex?: string | null;
  public_key_pem?: string | null;
  expected_artifact_hash?: string | null;
}

export interface SourceVerificationResponseDTO {
  id: string;
  evidence_item_id: string;
  verification_method: SourceVerificationMethodType | string;
  verification_status: SourceVerificationStatusType | string;
  verifier_identity: string;
  verifier_role: string;
  verifier_user_id?: string | null;
  verification_timestamp: string;
  artifact_hash: string;
  supporting_references: Record<string, any>;
  scope: Record<string, any>;
  verification_notes?: string | null;
  verification_hash: string;
  is_revoked: boolean;
  revocation_reason?: string | null;
  created_at: string;
}

export interface SourceRevocationRequestDTO {
  reason?: string;
}

export interface DecisionDossierCompileRequestDTO {
  decision_id: string;
  plan_id: string;
  closure_id: string;
  reassessment_id: string;
  engineering_question?: string | null;
  decision_type?: string;
}

export interface DecisionDossierGovernanceTransitionRequestDTO {
  action_type: ReviewActionType | string;
  rationale?: string;
}

export interface DecisionDossierSupersedeRequestDTO {
  new_plan_id?: string | null;
  new_closure_id?: string | null;
  new_reassessment_id?: string | null;
  reason?: string;
}

export interface TrustedSourceRegisterRequestDTO {
  source_identifier: string;
  source_name: string;
  source_type: string;
  certificate_ref?: string | null;
  public_key_pem?: string | null;
  valid_until?: string | null;
}

export interface TrustedSourceRegistryResponseDTO {
  id: string;
  source_identifier: string;
  source_name: string;
  source_type: string;
  is_authorized: boolean;
  certificate_ref?: string | null;
  public_key_pem?: string | null;
  valid_from: string;
  valid_until?: string | null;
  created_at: string;
}

export interface EngineeringDecisionDossierResponseDTO {
  id: string;
  dossier_number: string;
  decision_id: string;
  decision_type: string;
  engineering_question: string;
  dossier_version: number;
  parent_dossier_id?: string | null;
  plan_id: string;
  plan_version: number;
  plan_hash: string;
  sealed_acceptance_criteria: Array<Record<string, any>>;
  exposure_assessment_id?: string | null;
  exposure_hash?: string | null;
  baseline_robustness_analysis_id?: string | null;
  baseline_robustness_hash?: string | null;
  closure_id: string;
  closure_hash: string;
  reassessment_id: string;
  reassessment_hash: string;
  reassessed_robustness_analysis_id?: string | null;
  reassessed_robustness_hash?: string | null;
  evidence_item_ids: string[];
  source_verification_ids: string[];
  evidence_lineage_summary: Record<string, any>;
  contradictory_evidence_summary: Record<string, any>;
  unresolved_assumptions: Array<Record<string, any>>;
  before_after_comparison: Record<string, any>;
  governance_state: DossierGovernanceStateType | string;
  admissibility_status: string;
  criteria_satisfaction_status: string;
  closure_status: string;
  conclusion_review_status: string;
  decision_approval_status: string;
  governance_separation_notice: string;
  deployment_authorization_status: string;
  deployment_safety_inferred: boolean;
  review_audit_trail: Array<Record<string, any>>;
  dossier_content_hash: string;
  is_active: boolean;
  superseded_by?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DecisionDossierListResponseDTO {
  decision_id: string;
  dossiers: EngineeringDecisionDossierResponseDTO[];
  total: number;
}


// ── Blind Engineering Calibration & Longitudinal Track Record (Phase 5.4) ─────

export interface OutcomeStatisticsDTO {
  total_completed_evaluations: number;
  comparable_evaluations: number;
  uncomparable_evaluations: number;
  metrics_only_evaluations: number;
  binary_evaluated_count: number;
  correct_outcomes: number;
  incorrect_outcomes: number;
  observed_accuracy?: number | null;
  observed_accuracy_ci?: [number, number] | null;
  comparison_coverage?: number | null;
  excluded_counts: Record<string, number>;
  cohort_breakdown: Record<string, any>;
}

export interface BrierScoreDTO {
  brier_score?: number | null;
  eligible_sample_size: number;
  status: "AVAILABLE" | "INSUFFICIENT_SAMPLE";
  excluded_count: number;
  excluded_reasons: Record<string, number>;
  interpretation: string;
}

export interface CalibrationBinDTO {
  bin_index: number;
  range: [number, number];
  label: string;
  sample_count: number;
  positive_count: number;
  mean_forecast_probability?: number | null;
  observed_frequency?: number | null;
  uncertainty_interval?: [number, number] | null;
  is_empty: boolean;
}

export interface CalibrationCurveResponseDTO {
  status: "AVAILABLE" | "INSUFFICIENT_SAMPLE" | "NO_DATA";
  status_message: string;
  total_eligible_samples: number;
  excluded_observations_count: number;
  bins: CalibrationBinDTO[];
  policy_version: string;
  binning_method: string;
  uncertainty_method: string;
  aggregate_hash?: string;
  cohort_definition?: Record<string, any>;
}

export interface CalibrationSummaryResponseDTO {
  calibration_policy_version: string;
  calibration_policy_hash: string;
  aggregate_hash: string;
  cohort_definition: Record<string, any>;
  outcome_statistics: OutcomeStatisticsDTO;
  brier_score: BrierScoreDTO;
  calibration_curve_summary: {
    status: string;
    status_message: string;
    total_eligible_samples: number;
  };
  source_comparisons_count: number;
  source_comparison_ids: string[];
}

export interface EvaluationHistoryItemDTO {
  comparison_id: string;
  comparison_hash: string;
  comparison_policy_version: string;
  comparison_type: string;
  verdict: string;
  interpretation: string;
  comparison_metrics: Record<string, any>;
  computed_at?: string | null;
  session_id: string;
  session_name: string;
  session_status: string;
  root_entity_type: string;
  root_entity_id: string;
  revealed_at?: string | null;
  submission_id: string;
  submission_hash: string;
  submitted_at?: string | null;
  prediction_payload: Record<string, any>;
  outcome_identity: Record<string, any>;
  eligibility: Record<string, any>;
}

export interface CalibrationHistoryResponseDTO {
  calibration_policy_version: string;
  total_count: number;
  limit: number;
  offset: number;
  evaluations: EvaluationHistoryItemDTO[];
}

export class BlindCalibrationApi {
  static async getMySummary(params?: {
    prediction_type?: string;
    window_start?: string;
    window_end?: string;
  }): Promise<CalibrationSummaryResponseDTO> {
    const q = new URLSearchParams();
    if (params?.prediction_type) q.set("prediction_type", params.prediction_type);
    if (params?.window_start) q.set("window_start", params.window_start);
    if (params?.window_end) q.set("window_end", params.window_end);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return apiJson<CalibrationSummaryResponseDTO>(`/api/v1/blind-calibration/me${qs}`);
  }

  static async getMyCurve(params?: {
    prediction_type?: string;
  }): Promise<CalibrationCurveResponseDTO> {
    const q = new URLSearchParams();
    if (params?.prediction_type) q.set("prediction_type", params.prediction_type);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return apiJson<CalibrationCurveResponseDTO>(`/api/v1/blind-calibration/me/curve${qs}`);
  }

  static async getMyHistory(params?: {
    limit?: number;
    offset?: number;
    prediction_type?: string;
  }): Promise<CalibrationHistoryResponseDTO> {
    const q = new URLSearchParams();
    if (params?.limit !== undefined) q.set("limit", String(params.limit));
    if (params?.offset !== undefined) q.set("offset", String(params.offset));
    if (params?.prediction_type) q.set("prediction_type", params.prediction_type);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return apiJson<CalibrationHistoryResponseDTO>(`/api/v1/blind-calibration/me/history${qs}`);
  }

  static async getTeamSummary(
    teamId: string,
    params?: {
      prediction_type?: string;
      window_start?: string;
      window_end?: string;
    }
  ): Promise<CalibrationSummaryResponseDTO> {
    const q = new URLSearchParams();
    if (params?.prediction_type) q.set("prediction_type", params.prediction_type);
    if (params?.window_start) q.set("window_start", params.window_start);
    if (params?.window_end) q.set("window_end", params.window_end);
    const qs = q.toString() ? `?${q.toString()}` : "";
    return apiJson<CalibrationSummaryResponseDTO>(
      `/api/v1/blind-calibration/team/${encodeURIComponent(teamId)}${qs}`
    );
  }
}

// ── Solver Interoperability API (Phase 7.2) ──────────────────────────────────

export interface AdapterCapabilityDTO {
  adapter_id: string;
  adapter_version: string;
  solver_name: string;
  supported_formats: string[];
  supported_import_formats: string[];
  supported_export_formats: string[];
  supported_versions: string[];
  supported_categories: string[];
  unit_restrictions: string[];
  frame_restrictions: string[];
  import_capability: "SUPPORTED" | "PARTIALLY_SUPPORTED" | "UNSUPPORTED" | "UNAVAILABLE_DEPENDENCY";
  export_capability: "SUPPORTED" | "PARTIALLY_SUPPORTED" | "UNSUPPORTED" | "UNAVAILABLE_DEPENDENCY";
  required_dependencies: Array<{
    name: string;
    version_spec?: string;
    is_available: boolean;
    description: string;
  }>;
  known_limitations: string[];
  verification_status: "VERIFIED" | "UNVERIFIED" | "EXPERIMENTAL";
}

export interface SolverImportRequestDTO {
  adapter_id: string;
  filename: string;
  content: string;
  is_base64?: boolean;
  idempotency_key?: string;
  expected_sha256?: string;
  options?: Record<string, any>;
}

export interface SolverExportRequestDTO {
  adapter_id: string;
  target_format: string;
  manifest: Record<string, any>;
  idempotency_key?: string;
  options?: Record<string, any>;
}

export interface SolverOperationResponseDTO {
  id: string;
  organization_id?: string | null;
  team_id?: string | null;
  user_id: string;
  operation_type: "IMPORT" | "EXPORT";
  adapter_id: string;
  adapter_version: string;
  solver_name: string;
  state: "PENDING" | "VALIDATING" | "TRANSFORMING" | "COMPLETED" | "REJECTED" | "FAILED";
  input_artifact_id?: string | null;
  output_artifact_id?: string | null;
  canonical_manifest_version: string;
  manifest_hash?: string | null;
  coordinate_frame: Record<string, any>;
  units_summary: Record<string, any>;
  mapping_diagnostics: Record<string, any>;
  validation_diagnostics: Record<string, any>;
  failure_reason?: string | null;
  idempotency_key?: string | null;
  is_executed: boolean;
  is_physically_validated: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface SolverDiagnosticsResponseDTO {
  operation_id: string;
  operation_type: string;
  state: string;
  is_executed: boolean;
  is_physically_validated: boolean;
  coordinate_frame: Record<string, any>;
  units_summary: Record<string, any>;
  mapping_diagnostics: Record<string, any>;
  validation_diagnostics: Record<string, any>;
  failure_reason?: string | null;
}

export class SolverInteropApi {
  static async listAdapters(direction?: "import" | "export"): Promise<AdapterCapabilityDTO[]> {
    const qs = direction ? `?direction=${direction}` : "";
    return apiJson<AdapterCapabilityDTO[]>(`/api/v1/interop/adapters${qs}`);
  }

  static async getAdapter(adapterId: string): Promise<AdapterCapabilityDTO> {
    return apiJson<AdapterCapabilityDTO>(`/api/v1/interop/adapters/${encodeURIComponent(adapterId)}`);
  }

  static async startImport(req: SolverImportRequestDTO): Promise<SolverOperationResponseDTO> {
    return apiJson<SolverOperationResponseDTO>("/api/v1/interop/import", {
      method: "POST",
      body: JSON.stringify(req),
    });
  }

  static async startExport(req: SolverExportRequestDTO): Promise<SolverOperationResponseDTO> {
    return apiJson<SolverOperationResponseDTO>("/api/v1/interop/export", {
      method: "POST",
      body: JSON.stringify(req),
    });
  }

  static async getOperation(operationId: string): Promise<SolverOperationResponseDTO> {
    return apiJson<SolverOperationResponseDTO>(`/api/v1/interop/operations/${encodeURIComponent(operationId)}`);
  }

  static async getDiagnostics(operationId: string): Promise<SolverDiagnosticsResponseDTO> {
    return apiJson<SolverDiagnosticsResponseDTO>(`/api/v1/interop/operations/${encodeURIComponent(operationId)}/diagnostics`);
  }

  static async downloadArtifact(operationId: string): Promise<Blob> {
    const resp = await apiFetch(`/api/v1/interop/operations/${encodeURIComponent(operationId)}/artifact`);
    return resp.blob();
  }

  static async validateManifest(manifest: Record<string, any>): Promise<{ is_valid: boolean; warnings: string[]; manifest?: any }> {
    return apiJson("/api/v1/interop/manifests/validate", {
      method: "POST",
      body: JSON.stringify(manifest),
    });
  }

  static async checkUnits(unitA: string, unitB: string): Promise<{ status: string; dimension?: string; detail?: string }> {
    return apiJson("/api/v1/interop/units/check", {
      method: "POST",
      body: JSON.stringify({ unit_a: unitA, unit_b: unitB }),
    });
  }

  static async checkFrame(frame: Record<string, any>): Promise<{ status: string; is_valid: boolean; reasons: string[] }> {
    return apiJson("/api/v1/interop/frames/check", {
      method: "POST",
      body: JSON.stringify(frame),
    });
  }
}

// ── Solver Execution & Reconciliation API (Phase 7.3) ─────────────────────────

export interface RuntimeEnvironmentInfoDTO {
  solver_name: string;
  is_available: boolean;
  version: string;
  executable_path?: string | null;
  licensing_model: string;
  is_sandboxed: boolean;
  supported_input_formats: string[];
  output_format: string;
  notes: string;
}

export interface JobPreflightRequestDTO {
  solver_name: string;
  input_artifact_id: string;
}

export interface JobPreflightResponseDTO {
  is_supported: boolean;
  is_available: boolean;
  solver_name: string;
  licensing_model: string;
  executable_path?: string | null;
  notes?: string;
  warnings: string[];
}

export interface ExecuteJobRequestDTO {
  solver_name: string;
  input_artifact_id: string;
  execution_config?: Record<string, any>;
  resource_limits?: Record<string, any>;
  idempotency_key?: string;
  wait_for_completion?: boolean;
}

export interface JobResponseDTO {
  id: string;
  organization_id?: string | null;
  team_id?: string | null;
  user_id: string;
  solver_name: string;
  solver_version: string;
  adapter_id: string;
  state: "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED" | "TIMED_OUT";
  input_artifact_id?: string | null;
  input_artifact_hash?: string | null;
  output_artifact_ids: string[];
  execution_config: Record<string, any>;
  resource_limits: Record<string, any>;
  pid?: number | null;
  exit_code?: number | null;
  stdout_excerpt?: string | null;
  stderr_excerpt?: string | null;
  failure_reason?: string | null;
  error_category?: string | null;
  lease_expires_at?: string | null;
  heartbeat_at?: string | null;
  execution_mode?: string;
  benchmark_reference_type?: string | null;
  worker_id?: string | null;
  lease_generation?: number;
  coupling_contract_id?: string | null;
  co_simulation_diagnostics?: Record<string, any>;
  is_executed: boolean;
  is_physically_validated: boolean;
  execution_provenance: Record<string, any>;
  reconciliation_summary: Record<string, any>;
  created_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  updated_at?: string | null;
}

export interface ReconciliationSignalMetricDTO {
  channel_name: string;
  unit: string;
  peak_external: number;
  peak_reference: number;
  peak_error_abs: number;
  peak_error_pct: number;
  rms_external: number;
  rms_reference: number;
  rms_error_abs: number;
  nrmse_pct: number;
  peak_phase_delay_ms: number;
  passed_tolerance: boolean;
  applied_tolerances: Record<string, any>;
}

export interface ReconciliationReportDTO {
  reconciliation_id: string;
  job_id: string;
  solver_name: string;
  evaluated_at: string;
  signals: Record<string, ReconciliationSignalMetricDTO>;
  dynamic_energy_ratio: number;
  overall_reconciliation_verdict: "CONCORDANT" | "TOLERANCE_EXCEEDED" | "DIVERGENT";
  epistemic_notice: string;
}

export class SolverExecutionApi {
  static async getRuntimes(): Promise<RuntimeEnvironmentInfoDTO[]> {
    return apiJson<RuntimeEnvironmentInfoDTO[]>("/api/v1/interop/runtimes");
  }

  static async getBenchmarkCapabilities(): Promise<any> {
    return apiJson<any>("/api/v1/interop/benchmarks/capabilities");
  }

  static async preflightExecution(req: JobPreflightRequestDTO): Promise<JobPreflightResponseDTO> {
    return apiJson<JobPreflightResponseDTO>("/api/v1/interop/execute/preflight", {
      method: "POST",
      body: JSON.stringify(req),
    });
  }

  static async executeJob(req: ExecuteJobRequestDTO): Promise<JobResponseDTO> {
    return apiJson<JobResponseDTO>("/api/v1/interop/execute", {
      method: "POST",
      body: JSON.stringify(req),
    });
  }

  static async listJobs(limit = 50): Promise<JobResponseDTO[]> {
    return apiJson<JobResponseDTO[]>(`/api/v1/interop/jobs?limit=${limit}`);
  }

  static async getJob(jobId: string): Promise<JobResponseDTO> {
    return apiJson<JobResponseDTO>(`/api/v1/interop/jobs/${encodeURIComponent(jobId)}`);
  }

  static async cancelJob(jobId: string): Promise<JobResponseDTO> {
    return apiJson<JobResponseDTO>(`/api/v1/interop/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST",
    });
  }

  static async recoverCrashedJobs(): Promise<JobResponseDTO[]> {
    return apiJson<JobResponseDTO[]>("/api/v1/interop/jobs/recover-crashed", {
      method: "POST",
    });
  }

  static async reconcileJob(
    jobId: string,
    customTolerances?: Record<string, any>,
    benchmarkMethod?: string,
    customAbsoluteTolerances?: Record<string, any>,
    requiredSignals?: string[]
  ): Promise<any> {
    const payload: Record<string, any> = {
      custom_tolerances: customTolerances || {},
    };
    if (customAbsoluteTolerances !== undefined) {
      payload.custom_absolute_tolerances = customAbsoluteTolerances;
    }
    if (benchmarkMethod !== undefined) {
      payload.benchmark_method = benchmarkMethod;
    }
    if (requiredSignals !== undefined) {
      payload.required_signals = requiredSignals;
    }
    return apiJson<any>(`/api/v1/interop/jobs/${encodeURIComponent(jobId)}/reconcile`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}

export interface CoSimVariableDTO {
  name: string;
  causality: "input" | "output" | "parameter" | "calculatedParameter" | "local" | "independent";
  variability: "constant" | "fixed" | "tunable" | "discrete" | "continuous";
  data_type: string;
  unit?: string | null;
  description?: string | null;
}

export interface FMICapabilityReportDTO {
  fmi_version: string;
  model_name: string;
  guid: string;
  generation_tool?: string | null;
  supports_model_exchange: boolean;
  supports_cosimulation: boolean;
  can_handle_variable_communication_step_size: boolean;
  can_interpolate_inputs: boolean;
  max_output_derivative_order: number;
  can_run_asynchronuously: boolean;
  can_be_instantiated_only_once_per_process: boolean;
  can_not_use_memory_management_functions: boolean;
  can_get_and_set_fmu_state: boolean;
  can_serialize_fmu_state: boolean;
  provides_directional_derivative: boolean;
  variables: CoSimVariableDTO[];
  available_binaries: string[];
  feedthrough_matrix: Record<string, string[]>;
  algebraic_loop_risk: boolean;
  truthful_limitations: string[];
}

export interface SignalConnectionDTO {
  source_component: string;
  source_variable: string;
  target_component: string;
  target_variable: string;
  source_unit: string;
  target_unit: string;
  scale_factor: number;
  offset: number;
  delay_steps: number;
  extrapolation_allowed: boolean;
}

export interface TimeSyncConfigDTO {
  policy: "GAUSS_SEIDEL" | "JACOBI";
  communication_step_size: number;
  interpolation_mode: "ZERO_ORDER_HOLD" | "FIRST_ORDER_HOLD" | "HERMITE";
  max_macro_steps: number;
  relative_tolerance: number;
  absolute_tolerance: number;
  energy_drift_tolerance_pct: number;
  time_master: string;
  allow_rollback: boolean;
}

export interface CoSimContractDTO {
  id: string;
  organization_id?: string | null;
  team_id?: string | null;
  user_id: string;
  contract_name: string;
  contract_version: string;
  status: "DRAFT" | "SEALED" | "SUPERSEDED" | "REJECTED";
  time_sync_config: TimeSyncConfigDTO;
  participating_components: Record<string, any>;
  signal_connections: SignalConnectionDTO[];
  operating_bounds: Record<string, any>;
  failure_propagation_policy: "FAIL_STOP" | "BEST_EFFORT" | "CLAMP_TO_BOUNDS";
  feedback_topology?: string;
  staggered_execution_order?: string[];
  energy_residual_tolerance?: number;
  contract_hash?: string | null;
  preflight_report?: Record<string, any>;
  sealed_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface CoSimPreflightReportDTO {
  valid: boolean;
  errors: string[];
  warnings: string[];
  algebraic_loops: string[][];
  causality_violations: string[];
  unit_mismatches: string[];
  operating_bounds_status: string;
  time_sync_feasibility: string;
}

export interface CoSimCapabilitiesDTO {
  vetted_fmus: Array<{
    filename: string;
    hash_sha256: string;
    model_name: string;
    path: string;
  }>;
  internal_components: Array<{
    name: string;
    description: string;
    signals: Record<string, any>;
  }>;
  supported_policies: string[];
  supported_interpolation: string[];
  truthful_status: {
    two_fmu_cosimulation_verified: boolean;
    feedback_cosimulation_verified?: boolean;
    plant_controller_feedback_verified?: boolean;
    untrusted_fmu_isolation_verified: boolean;
    fmu_state_rollback_supported: boolean;
  };
}

export interface CreateContractRequestDTO {
  contract_name: string;
  contract_version?: string;
  time_sync_config?: Partial<TimeSyncConfigDTO>;
  participating_components: Record<string, any>;
  signal_connections: SignalConnectionDTO[];
  operating_bounds?: Record<string, any>;
  failure_propagation_policy?: "FAIL_STOP" | "BEST_EFFORT" | "CLAMP_TO_BOUNDS";
  seal_now?: boolean;
}

export interface ExecuteCoupledRequestDTO {
  t_end?: number;
  idempotency_key?: string;
  worker_id?: string;
  resource_limits?: Record<string, any>;
  wait_for_completion?: boolean;
}

export class CoSimulationApi {
  static async getCapabilities(): Promise<CoSimCapabilitiesDTO> {
    return apiJson<CoSimCapabilitiesDTO>("/api/v1/interop/cosim/capabilities");
  }

  static async inspectFmu(fmuPath?: string): Promise<FMICapabilityReportDTO> {
    const url = fmuPath
      ? `/api/v1/interop/cosim/fmu-capabilities?fmu_path=${encodeURIComponent(fmuPath)}`
      : "/api/v1/interop/cosim/fmu-capabilities";
    return apiJson<FMICapabilityReportDTO>(url);
  }

  static async createContract(req: CreateContractRequestDTO): Promise<CoSimContractDTO> {
    return apiJson<CoSimContractDTO>("/api/v1/interop/cosim/contracts", {
      method: "POST",
      body: JSON.stringify(req),
    });
  }

  static async listContracts(limit = 50): Promise<CoSimContractDTO[]> {
    return apiJson<CoSimContractDTO[]>(`/api/v1/interop/cosim/contracts?limit=${limit}`);
  }

  static async getContract(contractId: string): Promise<CoSimContractDTO> {
    return apiJson<CoSimContractDTO>(`/api/v1/interop/cosim/contracts/${encodeURIComponent(contractId)}`);
  }

  static async preflightContract(contractId: string): Promise<CoSimPreflightReportDTO> {
    return apiJson<CoSimPreflightReportDTO>(`/api/v1/interop/cosim/contracts/${encodeURIComponent(contractId)}/preflight`, {
      method: "POST",
    });
  }

  static async executeCoupled(contractId: string, req: ExecuteCoupledRequestDTO = {}): Promise<JobResponseDTO> {
    return apiJson<JobResponseDTO>(`/api/v1/interop/cosim/contracts/${encodeURIComponent(contractId)}/execute`, {
      method: "POST",
      body: JSON.stringify(req),
    });
  }

  static async getDiagnostics(jobId: string): Promise<any> {
    return apiJson<any>(`/api/v1/interop/cosim/jobs/${encodeURIComponent(jobId)}/diagnostics`);
  }

  static async heartbeat(jobId: string, workerId: string, leaseGeneration: number): Promise<any> {
    return apiJson<any>(`/api/v1/interop/cosim/jobs/${encodeURIComponent(jobId)}/heartbeat`, {
      method: "POST",
      body: JSON.stringify({ worker_id: workerId, lease_generation: leaseGeneration }),
    });
  }
}


