/**
 * The declared inventory for each wired studio page: every number, panel, control and
 * export that exists on the page, and the layer it lives in.
 *
 * This is the checklist. The page renders the panels and numbers from these ids, the
 * drawer lists them, and `validateInventory` proves none of them was dropped or
 * declared twice. A new control on a page is added here first, so "nothing was deleted"
 * is a test result and not a promise.
 */

import { StudioItem, StudioItemKind, StudioLayer } from "./viewMode";

function item(id: string, label: string, kind: StudioItemKind, layer: StudioLayer): StudioItem {
  return { id, label, kind, layer };
}

/**
 * ApexSim, the lap simulation studio (app/apexsim/page.tsx).
 * Numbers are declared in cockpit order: the first four are the headline numbers.
 */
export const APEXSIM_NUMBERS: StudioItem[] = [
  item("apexsim.number.lap_time", "Lap time", "number", 1),
  item("apexsim.number.peak_lat_g", "Peak lateral accel", "number", 1),
  item("apexsim.number.min_plank_clearance", "Min plank clearance", "number", 1),
  item("apexsim.number.min_bumpstop_margin", "Min bumpstop margin", "number", 1),
  item("apexsim.number.understeer_gradient", "Understeer gradient", "number", 3),
  item("apexsim.number.lltd_aero_balance", "LLTD front / aero front", "number", 3),
  item("apexsim.number.conservation_check", "Conservation check", "number", 3),
];

/** The workspace tabs. Each one is a panel, mounted whether or not Compact shows it. */
export const APEXSIM_PANELS: StudioItem[] = [
  item("apexsim.panel.pitwall", "Pit-Wall Telemetry & Map", "panel", 2),
  item("apexsim.panel.ggv", "GGV & Balance", "panel", 2),
  item("apexsim.panel.damperscope", "DamperScope", "panel", 2),
  item("apexsim.panel.compare", "Compare & Why Chain", "panel", 2),
  item("apexsim.panel.sensitivity", "Sensitivity & Setup Card", "panel", 2),
  item("apexsim.panel.telemetry", "Telemetry Diagnosis", "panel", 2),
];

export const APEXSIM_DETAILS: StudioItem[] = [
  item("apexsim.action.run", "Run coupled solve", "action", 1),
  item("apexsim.action.export_json", "Export manifest JSON", "action", 3),
  item("apexsim.action.export_csv", "Export trace CSV", "action", 3),
  item("apexsim.control.vehicle_preset", "Vehicle baseline preset", "control", 3),
  item("apexsim.control.load_workspace_vehicle", "Load active workspace vehicle", "control", 3),
  item("apexsim.control.track_preset", "3D reference circuit", "control", 3),
  item("apexsim.control.spring_rate_front", "Front spring rate", "control", 3),
  item("apexsim.control.spring_rate_rear", "Rear spring rate", "control", 3),
  item("apexsim.control.roll_stiffness_front", "Front roll / ARB", "control", 3),
  item("apexsim.control.roll_stiffness_rear", "Rear roll / ARB", "control", 3),
  item("apexsim.control.ride_height_front", "Static ride height front", "control", 3),
  item("apexsim.control.ride_height_rear", "Static ride height rear", "control", 3),
  item("apexsim.control.camber_front", "Static camber front", "control", 3),
  item("apexsim.control.camber_rear", "Static camber rear", "control", 3),
  item("apexsim.control.aero_cla_front", "Front aero ClA", "control", 3),
  item("apexsim.control.aero_cla_rear", "Rear aero ClA", "control", 3),
  item("apexsim.control.reset_overrides", "Reset setup overrides", "control", 3),
  item("apexsim.control.tir_uploader", "Pacejka .tir tire uploader", "control", 3),
  item("apexsim.control.tir_parse", "Parse .tir", "control", 3),
  item("apexsim.control.tir_clear", "Clear custom .tir", "control", 3),
  item("apexsim.detail.plan_banner", "Plan and preview banner", "detail", 3),
  item("apexsim.detail.vehicle_validation", "Vehicle validation and provenance", "detail", 3),
  item("apexsim.detail.tir_curve", "Tire curve preview", "detail", 3),
  item("apexsim.detail.sector_breakdown", "Sector breakdown", "detail", 3),
];

export const APEXSIM_INVENTORY: StudioItem[] = [
  ...APEXSIM_NUMBERS,
  ...APEXSIM_PANELS,
  ...APEXSIM_DETAILS,
];

/**
 * Kinematics, the 3D suspension study (app/kinematics/page.tsx).
 */
export const KINEMATICS_NUMBERS: StudioItem[] = [
  item("kinematics.number.camber", "Camber", "number", 1),
  item("kinematics.number.roll_centre_height", "Roll-centre height", "number", 1),
  item("kinematics.number.motion_ratio", "Motion ratio", "number", 1),
  item("kinematics.number.scrub_radius", "Scrub radius", "number", 1),
];

export const KINEMATICS_PANELS: StudioItem[] = [
  item("kinematics.panel.workspace", "3D Suspension Workspace", "panel", 2),
  item("kinematics.panel.camber", "Camber & Toe Curves", "panel", 2),
  item("kinematics.panel.rc", "Roll Center Migration (Z & Y)", "panel", 2),
  item("kinematics.panel.derivatives", "Rate Curves (dγ/dz, Bump Steer)", "panel", 2),
  item("kinematics.panel.mr", "Motion Ratio", "panel", 2),
  item("kinematics.panel.track", "Track & Wheelbase Δ", "panel", 2),
  item("kinematics.panel.caster", "Caster, KPI & Scrub", "panel", 2),
  item("kinematics.panel.comparison", "Setup A vs B Study", "panel", 2),
  item("kinematics.panel.sensitivity", "Sensitivity Matrix (Jacobian)", "panel", 2),
  item("kinematics.panel.optimizer", "Design Optimizer & Pareto", "panel", 2),
];

export const KINEMATICS_DETAILS: StudioItem[] = [
  item("kinematics.action.recompute", "Recompute sweep", "action", 1),
  item("kinematics.control.compare_setups", "Compare setups", "control", 3),
  item("kinematics.control.ask_question", "Ask engineering question", "control", 3),
  item("kinematics.control.target_bands", "Target bands", "control", 3),
  item("kinematics.action.export", "Export sweep", "action", 3),
  item("kinematics.control.preset", "Geometry preset", "control", 3),
  item("kinematics.control.droop", "Droop bound", "control", 3),
  item("kinematics.control.bump", "Bump bound", "control", 3),
  item("kinematics.control.steps", "Travel steps", "control", 3),
  item("kinematics.control.hardpoints", "Corner hardpoint table", "control", 3),
  item("kinematics.control.travel_slider", "Travel slider", "control", 3),
  item("kinematics.control.travel_play", "Travel animation", "control", 3),
  item("kinematics.control.workspace_view", "2D blueprint / 3D rig", "control", 3),
  item("kinematics.detail.provenance", "Results provenance and scope", "detail", 3),
  item("kinematics.detail.ledger", "Kinematics ledger", "detail", 3),
  item("kinematics.detail.benchmarks", "Benchmarks modal", "detail", 3),
  item("kinematics.detail.failed_point", "Failed point root cause", "detail", 3),
  item("kinematics.detail.model_validity", "Model validity", "detail", 3),
];

export const KINEMATICS_INVENTORY: StudioItem[] = [
  ...KINEMATICS_NUMBERS,
  ...KINEMATICS_PANELS,
  ...KINEMATICS_DETAILS,
];


/**
 * Lap Sim, the legacy QSS lap studio (app/lap-sim/page.tsx).
 * Numbers are declared in cockpit order: the first four are the headline numbers.
 */
export const LAPSIM_NUMBERS: StudioItem[] = [
  item("lapsim.number.lap_time", "Lap time", "number", 1),
  item("lapsim.number.top_speed", "Top speed", "number", 1),
  item("lapsim.number.max_lat_g", "Max cornering", "number", 1),
  item("lapsim.number.max_braking_g", "Max braking", "number", 1),
  item("lapsim.number.sectors", "Sector times S1/S2/S3", "number", 3),
  item("lapsim.number.front_lltd", "Front LLTD", "number", 3),
  item("lapsim.number.min_ride_height", "Min ride height F/R", "number", 3),
  item("lapsim.number.energy", "Mechanical energy", "number", 3),
  item("lapsim.number.bottoming", "Bottoming events", "number", 3),
];

export const LAPSIM_PANELS: StudioItem[] = [
  item("lapsim.panel.trackmap", "Track Map & Sectors", "panel", 2),
  item("lapsim.panel.traces", "Telemetry Traces", "panel", 2),
  item("lapsim.panel.surface", "Setup Response Surface", "panel", 2),
  // The name is true at every width: a 3D terrain view at lg and up, a 2D elevation profile below it.
  // It used to say "3D", which was a lie at any width under the lg breakpoint where the canvas is
  // not mounted. A static label in an inventory cannot know the viewport, so the label stops
  // claiming a form factor rather than growing a second copy of the threshold.
  item("lapsim.panel.terrain", "Terrain Elevation", "panel", 2),
  item("lapsim.panel.envelope", "GG Envelope", "panel", 2),
  item("lapsim.panel.delta", "Setup A vs B Delta", "panel", 2),
  item("lapsim.panel.opportunities", "Corner Opportunity Finder", "panel", 2),
  item("lapsim.panel.architect", "Custom Track Architect", "panel", 2),
];

export const LAPSIM_DETAILS: StudioItem[] = [
  item("lapsim.action.run", "Run lap simulation", "action", 1),
  item("lapsim.action.pin_baseline", "Pin as baseline (Setup A)", "action", 3),
  item("lapsim.action.compute_surface", "Compute setup grid", "action", 3),
  item("lapsim.action.apply_optimal", "Apply optimal balance", "action", 3),
  item("lapsim.control.track_input", "Track input: preset / architect / CSV", "control", 3),
  item("lapsim.control.circuit", "Championship circuit selector", "control", 3),
  item("lapsim.control.elevation", "Include elevation (Spa)", "control", 3),
  item("lapsim.control.overrides_lock", "Manual overrides lock", "control", 3),
  item("lapsim.control.csv_upload", "Upload CSV / GPX / KML telemetry", "control", 3),
  item("lapsim.control.sample_csv", "Sample MoTeC CSV", "control", 3),
  item("lapsim.control.vehicle_sliders", "Vehicle, aero and suspension setup sliders", "control", 3),
  item("lapsim.control.architect_segments", "Architect segment editor", "control", 3),
  item("lapsim.detail.legacy_banner", "Legacy QSS notice and ApexSim 2.0 link", "detail", 3),
  item("lapsim.detail.solver_warnings", "Solver warnings and truthfulness banners", "detail", 3),
  item("lapsim.detail.next_step", "Next step link", "detail", 3),
];

export const LAPSIM_INVENTORY: StudioItem[] = [
  ...LAPSIM_NUMBERS,
  ...LAPSIM_PANELS,
  ...LAPSIM_DETAILS,
];

/**
 * Telemetry & Correlation Cockpit (app/correlation/page.tsx).
 */
export const CORRELATION_NUMBERS: StudioItem[] = [
  item("correlation.number.samples", "Raw samples", "number", 1),
  item("correlation.number.channels", "Mapped channels", "number", 1),
  item("correlation.number.events", "Events detected", "number", 1),
  item("correlation.number.max_g", "Peak combined G", "number", 1),
  item("correlation.number.sample_rate", "Sample rate", "number", 3),
  item("correlation.number.duration", "Dataset duration", "number", 3),
  item("correlation.number.max_lat_g", "Peak lateral G", "number", 3),
  item("correlation.number.max_long_g", "Peak longitudinal G", "number", 3),
];

export const CORRELATION_PANELS: StudioItem[] = [
  item("correlation.panel.ingestion", "Ingestion & Audit", "panel", 2),
  item("correlation.panel.health", "Channel Health Matrix", "panel", 2),
  item("correlation.panel.events", "Event & Anomaly Detector", "panel", 2),
  item("correlation.panel.model_comparison", "Measured vs Model", "panel", 2),
  item("correlation.panel.residuals", "Residual Analysis", "panel", 2),
  item("correlation.panel.session_comparison", "Lap A vs Lap B", "panel", 2),
];

export const CORRELATION_DETAILS: StudioItem[] = [
  item("correlation.action.recalculate", "Recalculate models", "action", 1),
  item("correlation.control.sample_datasets", "Built-in sample datasets", "control", 3),
  item("correlation.control.upload_csv", "Upload telemetry CSV", "control", 3),
  item("correlation.control.model_selector", "Model architecture selector", "control", 3),
  item("correlation.control.channel_selector", "Compared channel selector", "control", 3),
  item("correlation.control.health_filter", "Channel health state filter", "control", 3),
  item("correlation.action.investigate_event", "Investigate this event", "action", 3),
  item("correlation.action.investigate_residual", "Investigate residual", "action", 3),
  item("correlation.detail.audit_log", "Audit modifications and rejections log", "detail", 3),
  item("correlation.detail.failure_ux", "Deterministic failure UX card", "detail", 3),
  item("correlation.detail.sensor_manifest", "Sensor alignment manifest and G-G circle", "detail", 3),
];

export const CORRELATION_INVENTORY: StudioItem[] = [
  ...CORRELATION_NUMBERS,
  ...CORRELATION_PANELS,
  ...CORRELATION_DETAILS,
];

/**
 * 7-Day Engineering Evaluation workspace (app/evaluation/page.tsx).
 */
export const EVALUATION_NUMBERS: StudioItem[] = [
  item("evaluation.number.days_left", "Days remaining", "number", 1),
  item("evaluation.number.simulations", "Simulations remaining", "number", 1),
  item("evaluation.number.checklist", "Checklist completed", "number", 1),
  item("evaluation.number.stage", "Current stage", "number", 1),
  item("evaluation.number.storage", "Telemetry storage used", "number", 3),
  item("evaluation.number.projects", "Vehicle projects", "number", 3),
];

export const EVALUATION_PANELS: StudioItem[] = [
  item("evaluation.panel.question", "Engineering Question & Investigation", "panel", 2),
  item("evaluation.panel.vehicle", "Vehicle & Setups Compare", "panel", 2),
  item("evaluation.panel.experiment", "Hypothesis Experiments", "panel", 2),
  item("evaluation.panel.optimize", "Pareto Optimizer", "panel", 2),
  item("evaluation.panel.decision", "Decision Workflow", "panel", 2),
  item("evaluation.panel.telemetry", "On-Track Telemetry", "panel", 2),
  item("evaluation.panel.simulate", "Quarter-Car ODE Solver", "panel", 2),
];

export const EVALUATION_DETAILS: StudioItem[] = [
  item("evaluation.action.start_investigation", "Start engineering investigation", "action", 1),
  item("evaluation.action.custom_question", "Try your own question", "action", 3),
  item("evaluation.action.explore_platform", "Explore the platform", "action", 3),
  item("evaluation.action.run_experiment", "Run prepared experiment", "action", 3),
  item("evaluation.action.run_pareto", "Execute Pareto optimizer", "action", 3),
  item("evaluation.action.create_decision", "Create formal engineering decision", "action", 3),
  item("evaluation.action.run_simulation", "Run quarter-car simulation", "action", 3),
  item("evaluation.action.submit_feedback", "Submit engineering feedback", "action", 3),
  item("evaluation.control.setup_selectors", "Setup A / Setup B selectors", "control", 3),
  item("evaluation.control.solver_params", "Solver k_s / c inputs", "control", 3),
  item("evaluation.control.telemetry_scrubber", "Telemetry time scrubber", "control", 3),
  item("evaluation.detail.studios_grid", "Full application studios links", "detail", 3),
  item("evaluation.detail.value_explainer", "Connected architecture explainer", "detail", 3),
  item("evaluation.detail.guided_path", "Guided 10-minute evaluation path", "detail", 3),
  item("evaluation.detail.checklist", "Backend-verified evaluation checklist", "detail", 3),
  item("evaluation.detail.feedback", "Evaluation feedback form", "detail", 3),
  item("evaluation.detail.limit_banner", "Limit reached banner", "detail", 3),
  item("evaluation.detail.sign_out", "Sign out", "detail", 3),
];

export const EVALUATION_INVENTORY: StudioItem[] = [
  ...EVALUATION_NUMBERS,
  ...EVALUATION_PANELS,
  ...EVALUATION_DETAILS,
];

