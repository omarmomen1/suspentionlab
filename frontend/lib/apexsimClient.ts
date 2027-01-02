import { apiJson } from "./api";
import type { DriveSpecIn } from "./driveLayout";

// DriveBasis is declared in this file, below; re-exporting it from ./driveLayout was a
// duplicate that TypeScript refuses (the module has no such export) and would have failed
// the build. Only the two types that live in that module are re-exported.
export type { DriveLayout, DriveSpecIn } from "./driveLayout";

export type ProvenanceTag =
  | "MEASURED"
  | "DERIVED"
  | "PUBLISHED_REF"
  | "USER_INPUT"
  | "ASSUMED_DEFAULT";
export type ConfidenceTier = "CERTIFIED_MEASURED" | "PUBLISHED_REFERENCE" | "MIXED_ASSUMED" | "MOSTLY_ASSUMED";

export interface QuantityIn {
  value: number;
  unit: string;
  provenance: ProvenanceTag | string;
  source_ref?: string | null;
  uncertainty_abs?: number | null;
  uncertainty_rel?: number | null;
}

export interface VehicleTruthManifest {
  vehicle_id: string;
  label: string;
  tire_front_id: string;
  tire_rear_id: string;
  references: Record<string, string>;
  quantities: Record<string, QuantityIn>;
  /**
   * Which axle drives. Absent on a manifest that states none, in which case the backend applies
   * its historical rear-drive traction limit and reports that it did (see lib/driveLayout.ts).
   */
  drive?: DriveSpecIn | null;
}

/** What a run says its drive layout changes, and what it must not change. */
export interface DriveBasis {
  layout: "FWD" | "RWD" | "AWD" | "NOT_STATED";
  provenance: string | null;
  source_ref: string | null;
  torque_split_front: number | null;
  traction_allocation: string;
  changes: string;
  does_not_change: string;
  not_modelled: string;
}

export interface ManifestValidation {
  run_hash: string;
  confidence_tier: ConfidenceTier | string;
  epistemic_warnings: string[];
  missing_quantities: string[];
  assumed_defaults: string[];
  unsourced_quantities: string[];
  checked_quantities: number;
  provenance_counts: Record<string, number>;
  /** What the aerodynamics rest on. Absent on responses from an older backend. */
  aero_basis?: AeroBasis;
}

export interface AeroBasis {
  basis: "SUPPLIED_MAP" | "SCALAR_COEFFICIENTS" | string;
  badge: "UNMEASURED_REFERENCE_ESTIMATE" | "SUPPLIED_NOT_VERIFIED" | "MEASURED_MAP" | string;
  ride_height_dependence: boolean;
  note: string;
  source_ref?: string | null;
}

export interface VehicleIn {
  preset_id?: string | null;
  manifest?: VehicleTruthManifest | null;
}

export interface TrackIn {
  preset_id?: string | null;
  name?: string | null;
  s_m?: number[] | null;
  x_m?: number[] | null;
  y_m?: number[] | null;
  z_m?: number[] | null;
  grade?: number[] | null;
  kappa_horiz?: number[] | null;
  kappa_vert?: number[] | null;
  banking_rad?: number[] | null;
}

export interface TireIn {
  preset_id?: string | null;
  tir_text?: string | null;
  label?: string | null;
}

export interface TireSummary {
  tire_id: string;
  label: string;
  mf_version: string;
  provenance: string;
  source_ref: string;
  nominal_load_n: number;
  coefficients: Record<string, number>;
  assumed_coefficients: string[];
  assumptions: string[];
  not_modelled: string[];
}

export interface TrackCornerMarker {
  label: string;
  name: string;
  s_m: number;
  x_m: number;
  y_m: number;
}

export interface TrackSummary {
  track_id?: string;
  name: string;
  provenance: string;
  survey_status?: string;
  source_ref: string;
  closed: boolean;
  node_count: number;
  length_m: number;
  ds_m: number;
  max_compression_kappa_vert: number;
  max_crest_kappa_vert: number;
  max_grade: number;
  sector_splits?: number[];
  corner_labels?: TrackCornerMarker[];
  profile: {
    s_m: number[];
    x_m: number[];
    y_m: number[];
    z_m: number[];
    kappa_horiz: number[];
    kappa_vert: number[];
  };
}

export interface PresetsVehicleEntry {
  vehicle_id: string;
  label: string;
  validation: ManifestValidation;
  manifest: VehicleTruthManifest;
}

export interface PresetsResponse {
  vehicles: PresetsVehicleEntry[];
  tires: TireSummary[];
  tracks: TrackSummary[];
}

export type CornerKey = "FL" | "FR" | "RL" | "RR";

export type BottleneckRegime =
  | "POWER"
  | "BRAKING"
  | "CORNER_UNDERSTEER"
  | "CORNER_OVERSTEER"
  | "BUMPSTOP_LIMITED";

export interface LapRunNodes {
  index: number[];
  s_m?: number[];
  speed_ms: number[];
  lat_g: number[];
  long_g: number[];
  bottleneck_regime?: Array<BottleneckRegime | string>;
  corner_loads_n: Record<CornerKey, number[]>;
  ride_heights_m: Record<CornerKey, number[]>;
  bumpstop_margin_m: Record<CornerKey, number[]>;
  wheel_travel_m?: Record<CornerKey, number[]>;
  camber_deg?: Record<CornerKey, number[]>;
  slip_utilization_pct?: Record<CornerKey, number[]>;
}

export interface GgvEnvelopePayload {
  speed_ms: number[];
  max_lat_g: number[];
  max_accel_g: number[];
  max_brake_g: number[];
}

export interface LapRunContract {
  lap_time_s: number | null;
  solver_converged: boolean;
  seam_speed_change_ms: number;
  seam_gap_ms: number;
  seam_gap_pct: number;
  seam_excess_ms2: number;
  seam_closed?: boolean;
  lap_completed: boolean;
  solver_warnings: string[];
  passes_used: number;
  run_hash: string;
  confidence_tier: ConfidenceTier | string;
  epistemic_warnings: string[];
  sector_times_s: number[];
  sector_edges_s: number[];
  track_length_m: number;
  understeer_gradient_deg_per_g: number;
  aero_balance_front: number;
  peak_lat_g: number;
  peak_long_g: number;
  min_ground_clearance_m: number;
  min_bumpstop_margin_m: number;
  lltd_used: number;
  nodes: LapRunNodes;
}

export interface CornerDamperLoop {
  velocity_m_per_s: number[];
  force_n: number[];
  work_j: number;
  bump_work_j: number;
  rebound_work_j: number;
  peak_velocity_m_per_s: number;
  peak_force_n: number;
}

export interface DamperWorkLoopPayload {
  available: boolean;
  reason?: string;
  corners?: Record<CornerKey, CornerDamperLoop>;
}

export interface ConservationBudgetPayload {
  regime: string;
  tolerance: number;
  delta_kinetic_j: number;
  delta_potential_j: number;
  delta_spring_j: number;
  damper_work_j: number;
  damper_work_bump_j: number;
  damper_work_rebound_j: number;
  drivetrain_work_j: number;
  brake_work_j: number;
  aero_work_j: number;
  tire_work_j: number;
  residual_j: number;
  epsilon: number;
  verdict: "CONSERVED" | "UNCONSERVED" | string;
  scope: "TIME_DOMAIN_DAMPER_PULSE_CHECK" | string;
  sprung_mass_kg: number;
  corner_mass_kg: Record<CornerKey, number>;
  per_corner: Record<
    string,
    {
      spring_energy_change_j: number;
      damper_work_j: number;
      damper_work_bump_j: number;
      damper_work_rebound_j: number;
      peak_damper_force_n: number;
      peak_damper_velocity_m_per_s: number;
    }
  >;
  hysteresis: Record<
    string,
    {
      velocity_m_per_s: number[];
      force_n: number[];
    }
  >;
}

/** What a lap reports about ride height, and what the aero model can say about it. */
export interface AeroModelRange {
  front: {
    samples: number;
    lowest_m: number | null;
    lowest_corner: string | null;
  };
  bump: {
    corners_total: number;
    corners_exhausted: number;
    smallest_m: number | null;
    smallest_corner: string | null;
  };
  datum: {
    value_m: number | null;
    is_assumed: boolean;
    provenance: string | null;
    reason: string | null;
  };
  note: string;
}

export interface SimulateRequest {
  vehicle: VehicleIn;
  track?: TrackIn;
  tire_front?: TireIn;
  tire_rear?: TireIn;
  max_passes?: number | null;
}

export interface SimulateResponse {
  run: LapRunContract;
  aero_model_range?: AeroModelRange;
  /** Absent on responses from a backend older than the drive-layout change. */
  drive?: DriveBasis;
  truth_manifest: {
    vehicle: VehicleTruthManifest;
    validation: ManifestValidation;
  };
  track: {
    name: string;
    provenance: string;
    survey_status?: string;
    source_ref: string;
    length_m: number;
    sector_splits?: number[];
    corner_labels?: TrackCornerMarker[];
    s_m?: number[];
    x_m?: number[];
    y_m?: number[];
    z_m?: number[];
    kappa_vert?: number[];
  };
  tires: {
    front: TireSummary;
    rear: TireSummary;
  };
  ggv_envelope?: GgvEnvelopePayload;
  damper_work_loop: DamperWorkLoopPayload;
  conservation: ConservationBudgetPayload | null;
  conservation_note: string;
}

export interface CompareRequest {
  vehicle: VehicleIn;
  track?: TrackIn;
  tire_front?: TireIn;
  tire_rear?: TireIn;
  setup_a: Record<string, number>;
  setup_b: Record<string, number>;
}

export interface WhyChainNode {
  channel: string;
  changed_quantities: Record<string, { from: number; to: number }>;
  delta_lap_s: number;
  cumulative_delta_s: number;
  sector_deltas_s: number[];
  note: string;
}

export interface CompareResponse {
  setup_a_id: string;
  setup_b_id: string;
  lap_time_a_s: number | null;
  lap_time_b_s: number | null;
  total_delta_s: number | null;
  sector_deltas_s: Array<number | null>;
  chain: WhyChainNode[];
  attribution_sum_s: number | null;
  closure_residual_s: number | null;
  attribution_closed: boolean;
  identical: boolean;
  channel_order: string[];
  per_corner: Record<
    string,
    {
      mean_load_n: number;
      peak_load_n: number;
      min_load_n: number;
      mean_bumpstop_margin_m: number;
    }
  >;
  run_hash_a: string;
  run_hash_b: string;
  converged_a: boolean;
  converged_b: boolean;
  warnings: string[];
}

export interface ConstraintsIn {
  min_ground_clearance_m: number;
  min_bumpstop_headroom_m: number;
  min_understeer_deg_per_g: number;
}

export interface SensitivityRequest {
  vehicle: VehicleIn;
  track?: TrackIn;
  tire_front?: TireIn;
  tire_rear?: TireIn;
  constraints: ConstraintsIn;
  candidate?: Record<string, number>;
}

export interface ConstraintReport {
  satisfied: boolean;
  violations: string[];
  measured: Record<string, number>;
}

export interface ParameterSensitivity {
  parameter: string;
  note: string;
  baseline_value: number;
  step: number;
  d_lap_s: number;
  d_understeer_deg_per_g: number;
  d_min_clearance_m: number;
  forward_slope_s: number;
  backward_slope_s: number;
  truncation_band_s: number;
  lap_time_neutral: boolean;
}

export interface SetupCardEntry {
  parameter: string;
  note: string;
  direction: string;
  current_value: number;
  proposed_value: number;
  predicted_delta_lap_s: number;
  uncertainty_band_s: number;
  allowed: boolean;
  blocked_by: string[];
  constraint_report: ConstraintReport;
}

export interface CandidateVerdict {
  label: string;
  overrides: Record<string, number>;
  lap_time_s: number | null;
  delta_lap_s: number | null;
  constraint_report: ConstraintReport;
  allowed: boolean;
}

export interface SensitivityResponse {
  baseline_run_hash: string;
  baseline_lap_s: number | null;
  baseline_understeer_deg_per_g: number;
  baseline_min_clearance_m: number;
  baseline_bumpstop_headroom_m: number;
  baseline_constraints: ConstraintReport;
  jacobian: ParameterSensitivity[];
  setup_card: SetupCardEntry[];
  constraints: ConstraintsIn;
  warnings: string[];
  candidate: CandidateVerdict | null;
}

export interface TireParseRequest {
  tir_text: string;
  label?: string | null;
}

export interface TireCurveAtLoad {
  fz_n: number;
  alpha_rad: number[];
  fy_n: number[];
  cornering_stiffness_n_per_rad: number;
  load_sensitivity_per_n: number;
  friction_ellipse_n: [number, number] | number[];
}

export interface TireParseResponse {
  tire: TireSummary;
  curves: TireCurveAtLoad[];
  peak_lateral_n_by_load: Record<string, number>;
}

export interface DiagnoseRequest {
  vehicle: VehicleIn;
  track?: TrackIn;
  tire_front?: TireIn;
  tire_rear?: TireIn;
  telemetry_csv: string;
  synthetic?: boolean;
  synthetic_source?: string | null;
  offset_m?: number | null;
}

export interface SectorResidual {
  sector: number;
  start_s_m: number;
  end_s_m: number;
  rmse_speed_ms: number;
  peak_abs_error_ms: number;
  bias_speed_ms: number;
  rmse_lat_g: number;
  rmse_long_g: number;
}

export interface CalibrationSuggestion {
  parameter: string;
  current_assumption: string;
  suggested_delta: number;
  unit: string;
  bounded_to: number;
  reason: string;
}

export interface DiagnoseResponse {
  verdict: string;
  correlation_claimed: boolean;
  r_squared: number | null;
  sample_count: number;
  alignment_offset_m: number;
  sectors: SectorResidual[];
  overall_rmse_speed_ms: number;
  overall_peak_abs_error_ms: number;
  dominant_hypothesis: string | null;
  hypothesis_scores: Record<string, number>;
  suggestions: CalibrationSuggestion[];
  warnings: string[];
  trace: {
    source: string;
    sample_count: number;
    distance_range_m: [number, number];
    synthetic: boolean;
    synthetic_source: string | null;
    column_map: Record<string, string>;
  };
}

export const APEXSIM_MAX_CSV_BYTES = 4 * 1024 * 1024;
const APEXSIM_PREFIX = "/api/v2/apexsim";

/** Where an override came from: something the user typed, or a value loaded from the workspace. */
export type OverrideOrigin = "user" | "workspace";

/**
 * Returns a new VehicleTruthManifest with edited quantities applied, preserving
 * units and provenance.
 *
 * An override is only USER_INPUT when the user typed it. A value loaded from the
 * workspace - which is itself a set of example defaults until the user supplies
 * their own car - is stamped ASSUMED_DEFAULT with a source_ref that says so. The
 * previous version stamped every override USER_INPUT, so loading the built-in
 * workspace made placeholder numbers read as the user's own measurements.
 */
/**
 * What the simulate call sends for the vehicle.
 *
 * A run that changes nothing can name the preset, which keeps the request small and lets the
 * backend read its own manifest. A run that changes anything - a numeric override, or a drive
 * layout the engineer typed - must send the whole manifest, because the preset no longer describes
 * the car being solved. Sending `preset_id` while a drive layout was chosen would silently run the
 * preset's layout instead of the chosen one.
 */
export function apexsimVehiclePayload(
  manifest: VehicleTruthManifest | null,
  overrides: Record<string, number>,
  driveChosen: boolean,
  presetId: string,
): { preset_id: string } | { manifest: VehicleTruthManifest } {
  if (!manifest) return { preset_id: presetId };
  if (Object.keys(overrides).length === 0 && !driveChosen) return { preset_id: presetId };
  return { manifest };
}

export function applySetupOverridesToManifest(
  base: VehicleTruthManifest,
  overrides: Record<string, number>,
  sourceRef: string,
  origins: Record<string, OverrideOrigin>
): VehicleTruthManifest {
  const entries = Object.entries(overrides);
  if (entries.length === 0) return base;
  const quantities: Record<string, QuantityIn> = { ...base.quantities };
  for (const [key, val] of entries) {
    const existing = quantities[key];
    if (!existing || !Number.isFinite(val)) continue;
    // Required argument, and an unlisted key counts as "workspace": the one thing
    // this must never do is claim the user typed a number nobody saw them type.
    const typed = origins[key] === "user";
    quantities[key] = {
      ...existing,
      value: val,
      provenance: typed ? "USER_INPUT" : "ASSUMED_DEFAULT",
      source_ref: typed
        ? sourceRef
        : `workspace value, not typed by the user (${sourceRef}); replace with a measured value from your own car`,
    };
  }
  return { ...base, quantities };
}

export interface WorkspaceVehicleLike {
  id?: string;
  name?: string;
  mass_kg?: number;
  wheelbase_m?: number;
  track_width_m?: number;
  cg_height_m?: number;
}

export interface WorkspaceSetupLike {
  name?: string;
  k_spring_front?: number;
  k_spring_rear?: number;
  c_damper_front?: number;
  c_damper_rear?: number;
  k_arb_front?: number;
  k_arb_rear?: number;
  ride_height_front_mm?: number;
  ride_height_rear_mm?: number;
  camber_front_deg?: number;
}

/**
 * Workspace `k_arb_*` is an anti-roll bar rate AT THE WHEEL in N/m (see
 * tests/arbUnits.test.ts). ApexSim's `roll_stiffness_*_nm_per_rad` is a torque
 * per roll angle in N*m/rad (apexsim/truth_registry.py). They differ by a
 * length squared, so the number cannot be passed through.
 *
 * Roll by phi moves each wheel by +/- phi*track/2; a wheel rate k gives a force
 * k*phi*track/2 at lever track/2 on both sides:
 *     M/phi = 2 * k * (track/2)^2 = 0.5 * k * track^2
 * This is the per-wheel reading, and it is the reading this repo has settled on:
 * arb_units.py `wheel_rate_to_roll_stiffness` (L55-57) is 0.5*k*track^2, and
 * every site that takes a wheel rate uses it (vehicle_presets.py L145-146,
 * suspension_aero_coupling.py L528-529, lap_sim.py L344-353, with a worked
 * conversion at phase3m_case_service.py L140: 25,000 N/m at 1.54 m is 29,645
 * N*m/rad). The 1.0 sites (trace_pipelines.py L442-443,
 * suspension_aero_coupling.py L557 and L562) consume FullCarParams'
 * wheel-to-wheel differential rate, which arb_units.py L23 documents as half the
 * wheel rate, so they are a different quantity rather than a disagreement.
 * handling_model.py does not use k*track^2 at all: its K_arb_f is already
 * N*m/rad and is added straight (L158-159, L249-250).
 */
export const ARB_ROLL_LEVER_FACTOR = 0.5;

export function arbWheelRateToRollStiffnessNmPerRad(kArbWheelNPerM: number, trackWidthM: number): number {
  return ARB_ROLL_LEVER_FACTOR * kArbWheelNPerM * trackWidthM * trackWidthM;
}

/**
 * The workspace setup's `k_spring_*` is a SPRING-SEAT rate, not a wheel rate.
 *
 * It is passed through unchanged on purpose. The lap engine applies the motion
 * ratio itself (apexsim/lap_engine.py L290-292, `k_spring * mr^2`), exactly as
 * the canonical-spec boundary does (physics/vehicle_presets.py L87-88 and
 * L161-162, `k_sf * MR_f^2`). Applying a motion ratio here would apply it twice,
 * and the workspace carries no motion ratio to apply in any case.
 *
 * If this is ever revisited, change this constant and the test that pins it
 * (tests/apexsimArbMapping.test.ts), not the pass-through.
 */
export const WORKSPACE_SPRING_RATE_REFERENCE = "spring_seat" as const;

/**
 * The workspace setup's `c_damper_*` has no stated reference axis, and this
 * mapping does not convert it.
 *
 * What is known: ApexSim's `damper_bump_*_n_s_per_m` fields are consumed by the
 * damper-work accounting (apexsim/conservation.py L313-315), not by the lap
 * solution, which has no damper term. So an unconverted workspace damper number
 * changes the reported damper work and nothing else.
 *
 * What is not known: whether the workspace number is a wheel-referenced or a
 * damper-rod-referenced rate. A wheel-referenced rate would need the velocity
 * ratio (the same motion ratio as the spring) before it is comparable with a
 * dyno curve taken at the rod. Until that is settled the value is passed through
 * unchanged and labelled on the ApexSim surface that reports damper work
 * (frontend/components/apexsim/DamperScopePanel.tsx) as a workspace value whose
 * axis is unresolved.
 *
 * What settles it: a damper dyno (force vs velocity at the rod) plus a measured
 * motion ratio, or the owner's ruling on which axis the workspace field means.
 */
export const WORKSPACE_DAMPER_RATE_REFERENCE = "unresolved" as const;

/**
 * Maps active Workspace vehicle & setup parameters into ApexSim SI overrides.
 *
 * Only values are mapped here. The backend stamps every override USER_INPUT when it
 * applies them (apexsim/router.py, _apply_overrides), so a value's origin on the server
 * is already right; the client's job is to label it correctly before it is sent, which
 * is what the origin argument is for. An earlier version of this comment claimed the
 * backend kept the preset's provenance, which stopped being true when that was fixed. `ownerSupplied` says the active
 * workspace vehicle is the owner's own car rather than the built-in example, and
 * the caller stamps those keys USER_INPUT; anything else stays ASSUMED_DEFAULT.
 * A value the owner supplied is user input, not a default, and the tier is not a
 * claim of measurement: USER_INPUT cannot clear PROVISIONAL or reach a certified
 * tier, because nothing here verifies a number, it only records who typed it.
 * The rebound rate is no longer derived from a ratio: it is set equal to bump, a
 * convention, and the setup sheet's own rebound rate replaces it.
 */
export function mapWorkspaceToApexSimOverrides(
  vehicle: WorkspaceVehicleLike | null | undefined,
  setup: WorkspaceSetupLike | null | undefined,
  ownerSupplied: boolean = false
): Record<string, number> {
  const out: Record<string, number> = {};
  if (vehicle) {
    if (typeof vehicle.mass_kg === "number" && vehicle.mass_kg > 50) out.mass_kg = vehicle.mass_kg;
    if (typeof vehicle.wheelbase_m === "number" && vehicle.wheelbase_m > 0.5) out.wheelbase_m = vehicle.wheelbase_m;
    if (typeof vehicle.track_width_m === "number" && vehicle.track_width_m > 0.5) {
      out.track_width_front_m = vehicle.track_width_m;
      out.track_width_rear_m = vehicle.track_width_m;
    }
    if (typeof vehicle.cg_height_m === "number" && vehicle.cg_height_m > 0.05) out.cg_height_m = vehicle.cg_height_m;
  }
  if (setup) {
    // Spring-seat rate, passed through untouched: the solver applies MR^2.
    // See WORKSPACE_SPRING_RATE_REFERENCE above.
    if (typeof setup.k_spring_front === "number" && setup.k_spring_front > 0) {
      out.spring_rate_front_n_per_m = setup.k_spring_front;
    }
    if (typeof setup.k_spring_rear === "number" && setup.k_spring_rear > 0) {
      out.spring_rate_rear_n_per_m = setup.k_spring_rear;
    }
    // Damper rate: passed through with no conversion. The reference axis is
    // unresolved; see WORKSPACE_DAMPER_RATE_REFERENCE above. These fields feed
    // damper-work accounting only, not the lap solution.
    // The setup carries one damper rate, at bump. Rebound is set equal to it: a stated
    // convention, not a fitted ratio. It used to be bump x 1.35, which invented a second
    // number the user never typed and then presented it as theirs.
    if (typeof setup.c_damper_front === "number" && setup.c_damper_front > 0) {
      out.damper_bump_front_n_s_per_m = setup.c_damper_front;
      out.damper_rebound_front_n_s_per_m = setup.c_damper_front;
    }
    if (typeof setup.c_damper_rear === "number" && setup.c_damper_rear > 0) {
      out.damper_bump_rear_n_s_per_m = setup.c_damper_rear;
      out.damper_rebound_rear_n_s_per_m = setup.c_damper_rear;
    }
    // The ARB rate is N/m at the wheel; the solver field is N*m/rad, so it needs the
    // track. Without a track the field is left at its preset value, not guessed.
    // This carries the bar only: the spring's share of the axle roll stiffness
    // depends on whether k_spring is a wheel rate or a spring-seat rate, which is
    // the owner's open ruling.
    const trackF = out.track_width_front_m;
    const trackR = out.track_width_rear_m;
    if (typeof setup.k_arb_front === "number" && setup.k_arb_front > 0 && trackF !== undefined) {
      out.roll_stiffness_front_nm_per_rad = arbWheelRateToRollStiffnessNmPerRad(setup.k_arb_front, trackF);
    }
    if (typeof setup.k_arb_rear === "number" && setup.k_arb_rear > 0 && trackR !== undefined) {
      out.roll_stiffness_rear_nm_per_rad = arbWheelRateToRollStiffnessNmPerRad(setup.k_arb_rear, trackR);
    }
    if (typeof setup.ride_height_front_mm === "number" && setup.ride_height_front_mm > 5) {
      out.ride_height_front_m = setup.ride_height_front_mm / 1000.0;
    }
    if (typeof setup.ride_height_rear_mm === "number" && setup.ride_height_rear_mm > 5) {
      out.ride_height_rear_m = setup.ride_height_rear_mm / 1000.0;
    }
    if (typeof setup.camber_front_deg === "number" && Number.isFinite(setup.camber_front_deg)) {
      out.camber_front_rad = (setup.camber_front_deg * Math.PI) / 180.0;
    }
  }
  return out;
}

export async function getApexSimPresets(): Promise<PresetsResponse> {
  return apiJson<PresetsResponse>(`${APEXSIM_PREFIX}/presets`, { method: "GET" });
}

export async function postApexSimSimulate(payload: SimulateRequest): Promise<SimulateResponse> {
  return apiJson<SimulateResponse>(`${APEXSIM_PREFIX}/simulate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function postApexSimCompare(payload: CompareRequest): Promise<CompareResponse> {
  return apiJson<CompareResponse>(`${APEXSIM_PREFIX}/compare`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function postApexSimSensitivity(payload: SensitivityRequest): Promise<SensitivityResponse> {
  return apiJson<SensitivityResponse>(`${APEXSIM_PREFIX}/sensitivity`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function postApexSimTireParse(payload: TireParseRequest): Promise<TireParseResponse> {
  return apiJson<TireParseResponse>(`${APEXSIM_PREFIX}/tire/parse`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function postApexSimTelemetryDiagnose(payload: DiagnoseRequest): Promise<DiagnoseResponse> {
  const bytes = new TextEncoder().encode(payload.telemetry_csv).length;
  if (bytes > APEXSIM_MAX_CSV_BYTES) {
    throw new Error(
      `Telemetry CSV (${(bytes / (1024 * 1024)).toFixed(2)} MB) exceeds the 4.00 MB limit.`
    );
  }
  return apiJson<DiagnoseResponse>(`${APEXSIM_PREFIX}/telemetry/diagnose`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
