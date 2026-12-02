/**
 * Declared inventories for the setup and analysis studios: every number, panel, control and
 * export that exists on each page, and the layer it lives in. Kept apart from inventories.ts
 * so lanes do not collide; the drawer reads these exactly as it reads the wired pages.
 */
import { StudioItem, StudioItemKind, StudioLayer } from "./viewMode";

export function item(id: string, label: string, kind: StudioItemKind, layer: StudioLayer): StudioItem {
  return { id, label, kind, layer };
}

export const NVH_NUMBERS: StudioItem[] = [
  item("nvh.number.boom", "Boom-region response", "number", 1),
  item("nvh.number.roar", "Roar-region response", "number", 1),
  item("nvh.number.peak_transmissibility", "Peak transmissibility", "number", 1),
  item("nvh.number.peak_frequency", "Frequency of peak", "number", 1),
];
export const NVH_PANELS: StudioItem[] = [
  item("nvh.panel.transmissibility", "Structural transmissibility", "panel", 2),
  item("nvh.panel.a_weighted", "A-weighted response", "panel", 2),
];
export const NVH_DETAILS: StudioItem[] = [
  item("nvh.control.m_s", "Sprung mass", "control", 3),
  item("nvh.control.m_u", "Unsprung mass", "control", 3),
  item("nvh.control.k_s", "Spring rate", "control", 3),
  item("nvh.control.c", "Damping", "control", 3),
  item("nvh.control.k_t", "Tire stiffness", "control", 3),
  item("nvh.control.bushing", "Bushing stiffness", "control", 3),
  item("nvh.detail.scope_note", "Model scope note", "detail", 3),
  item("nvh.detail.bands", "Boom and roar bands", "detail", 3),
];
export const NVH_INVENTORY: StudioItem[] = [...NVH_NUMBERS, ...NVH_PANELS, ...NVH_DETAILS];

export const TIRE_LOAD_NUMBERS: StudioItem[] = [
  item("tire-load.number.static_load", "Static load per wheel", "number", 1),
  item("tire-load.number.worst_loss", "Worst axle grip lost", "number", 1),
  item("tire-load.number.transfers_computed", "Transfers computed", "number", 1),
  item("tire-load.number.lowest_mu", "Lowest wheel friction", "number", 1),
];
export const TIRE_LOAD_PANELS: StudioItem[] = [
  item("tire-load.panel.friction", "Friction over load", "panel", 2),
  item("tire-load.panel.loss", "Axle grip lost", "panel", 2),
  item("tire-load.panel.table", "Transfer table", "panel", 2),
];
export const TIRE_LOAD_DETAILS: StudioItem[] = [
  item("tire-load.action.run", "Plot sensitivity", "action", 1),
  item("tire-load.action.sample", "Load illustrative sample", "action", 3),
  item("tire-load.control.source", "Curve source", "control", 3),
  item("tire-load.control.kind", "Source kind", "control", 3),
  item("tire-load.control.curve", "Tyre curve", "control", 3),
  item("tire-load.control.static_load", "Static load per wheel", "control", 3),
  item("tire-load.control.transfers", "Load transfers to test", "control", 3),
  item("tire-load.detail.not_computed", "Transfers not computed", "detail", 3),
  item("tire-load.detail.model_note", "Model and lap-time note", "detail", 3),
];
export const TIRE_LOAD_INVENTORY: StudioItem[] = [...TIRE_LOAD_NUMBERS, ...TIRE_LOAD_PANELS, ...TIRE_LOAD_DETAILS];

export const AERO_NUMBERS: StudioItem[] = [
  item("aero.number.points", "Operating points on the map", "number", 1),
  item("aero.number.cl_range", "CL at the points", "number", 1),
  item("aero.number.best_ld", "Best CL/CD", "number", 1),
  item("aero.number.max_slope", "Steepest dCL per mm", "number", 1),
];
export const AERO_PANELS: StudioItem[] = [
  item("aero.panel.surface", "CL over ride height", "panel", 2),
  item("aero.panel.table", "Operating-point table", "panel", 2),
];
export const AERO_DETAILS: StudioItem[] = [
  item("aero.action.run", "Plot map", "action", 1),
  item("aero.action.sample", "Load illustrative sample", "action", 3),
  item("aero.control.source", "Map source", "control", 3),
  item("aero.control.kind", "Source kind", "control", 3),
  item("aero.control.front", "Front ride heights", "control", 3),
  item("aero.control.rear", "Rear ride heights", "control", 3),
  item("aero.control.points", "Operating points", "control", 3),
  item("aero.control.cl", "CL grid", "control", 3),
  item("aero.control.cd", "CD grid", "control", 3),
  item("aero.control.view", "3D surface / flat heatmap", "control", 3),
  item("aero.detail.out_of_map", "Points outside the map", "detail", 3),
  item("aero.detail.model_note", "Model and lap-time note", "detail", 3),
];
export const AERO_INVENTORY: StudioItem[] = [...AERO_NUMBERS, ...AERO_PANELS, ...AERO_DETAILS];

export const SENSITIVITY_NUMBERS: StudioItem[] = [
  item("sensitivity.number.best_x", "Best X value", "number", 1),
  item("sensitivity.number.best_y", "Best Y value", "number", 1),
  item("sensitivity.number.score", "Objective score at the minimum", "number", 1),
  item("sensitivity.number.points", "Grid points solved", "number", 1),
];
export const SENSITIVITY_PANELS: StudioItem[] = [
  item("sensitivity.panel.surface", "Design space topography (3D)", "panel", 2),
  item("sensitivity.panel.contour", "Design space contour (2D)", "panel", 2),
];
export const SENSITIVITY_DETAILS: StudioItem[] = [
  item("sensitivity.action.run", "Generate surface", "action", 1),
  item("sensitivity.control.var_x", "X-axis variable", "control", 3),
  item("sensitivity.control.var_y", "Y-axis variable", "control", 3),
  item("sensitivity.control.objective", "Z-axis objective", "control", 3),
  item("sensitivity.control.grid_res", "Grid density", "control", 3),
];
export const SENSITIVITY_INVENTORY: StudioItem[] = [...SENSITIVITY_NUMBERS, ...SENSITIVITY_PANELS, ...SENSITIVITY_DETAILS];

export const YAW_NUMBERS: StudioItem[] = [
  item("yaw.number.understeer_gradient", "Understeer gradient", "number", 1),
  item("yaw.number.v_speed", "Characteristic or critical speed", "number", 1),
  item("yaw.number.yaw_freq", "Yaw natural frequency", "number", 1),
  item("yaw.number.yaw_damping", "Yaw damping ratio", "number", 1),
];
export const YAW_PANELS: StudioItem[] = [
  item("yaw.panel.mmm", "MMM diagram", "panel", 2),
  item("yaw.panel.transient", "Transient yaw response", "panel", 2),
];
export const YAW_DETAILS: StudioItem[] = [
  item("yaw.action.run", "Compute MMM", "action", 1),
  item("yaw.control.mass", "Mass", "control", 3),
  item("yaw.control.iz", "Yaw inertia", "control", 3),
  item("yaw.control.wheelbase", "Wheelbase", "control", 3),
  item("yaw.control.cog", "CoG to front", "control", 3),
  item("yaw.control.caf", "Front cornering stiffness", "control", 3),
  item("yaw.control.car", "Rear cornering stiffness", "control", 3),
  item("yaw.control.speed", "Analysis speed", "control", 3),
  item("yaw.control.radius", "Corner radius", "control", 3),
  item("yaw.control.t_total", "Transient time", "control", 3),
  item("yaw.detail.generic_c_alpha", "Generic cornering-stiffness warning", "detail", 3),
  item("yaw.detail.infeasible", "Infeasible grip warning", "detail", 3),
  item("yaw.detail.scope_note", "Model scope note", "detail", 3),
];
export const YAW_INVENTORY: StudioItem[] = [...YAW_NUMBERS, ...YAW_PANELS, ...YAW_DETAILS];

export const HALF_CAR_NUMBERS: StudioItem[] = [
  item("half-car.number.heave_freq", "Heave natural frequency", "number", 1),
  item("half-car.number.pitch_freq", "Pitch natural frequency", "number", 1),
  item("half-car.number.rms_heave", "RMS heave acceleration", "number", 1),
  item("half-car.number.rms_travel_f", "RMS front suspension travel", "number", 1),
];
export const HALF_CAR_PANELS: StudioItem[] = [
  item("half-car.panel.time", "Time domain", "panel", 2),
  item("half-car.panel.coupling", "Pitch-heave coupling", "panel", 2),
  item("half-car.panel.phase", "Phase space", "panel", 2),
  item("half-car.panel.psd", "PSD analysis", "panel", 2),
];
export const HALF_CAR_DETAILS: StudioItem[] = [
  item("half-car.action.run", "Run solver", "action", 1),
  item("half-car.action.save", "Save setup", "action", 1),
  item("half-car.action.history", "Simulation history", "action", 1),
  item("half-car.action.export", "PDF and data export", "action", 1),
  item("half-car.control.presets", "Vehicle presets", "control", 3),
  item("half-car.control.sprung", "Sprung mass inputs", "control", 3),
  item("half-car.control.front", "Front axle inputs", "control", 3),
  item("half-car.control.rear", "Rear axle inputs", "control", 3),
  item("half-car.control.damper_curves", "Non-linear damper curves", "control", 3),
  item("half-car.control.road", "Road profile inputs", "control", 3),
  item("half-car.detail.compare", "Compare panel", "detail", 2),
  item("half-car.detail.scope_note", "Model scope note", "detail", 3),
];
export const HALF_CAR_INVENTORY: StudioItem[] = [...HALF_CAR_NUMBERS, ...HALF_CAR_PANELS, ...HALF_CAR_DETAILS];

export const DURABILITY_NUMBERS: StudioItem[] = [
  item("durability.number.score", "Durability score", "number", 1),
  item("durability.number.comfort", "Comfort rating", "number", 1),
  item("durability.number.vdv", "Vibration dose value", "number", 1),
  item("durability.number.limiting", "Limiting component index", "number", 1),
];
export const DURABILITY_PANELS: StudioItem[] = [
  item("durability.panel.components", "Component life", "panel", 2),
  item("durability.panel.score", "Durability score gauge", "panel", 2),
];
export const DURABILITY_DETAILS: StudioItem[] = [
  item("durability.action.run", "Analyze", "action", 1),
  item("durability.control.road_class", "Road class", "control", 1),
  item("durability.control.speed", "Vehicle speed", "control", 1),
  item("durability.control.vehicle", "Vehicle parameters", "control", 3),
  item("durability.detail.schematic", "Schematic constants badge", "detail", 2),
  item("durability.detail.ranking", "Ranking disclaimer", "detail", 2),
  item("durability.detail.summary", "Result summary", "detail", 2),
];
export const DURABILITY_INVENTORY: StudioItem[] = [...DURABILITY_NUMBERS, ...DURABILITY_PANELS, ...DURABILITY_DETAILS];

export const SETUP_SENS_NUMBERS: StudioItem[] = [
  item("setup-sensitivity.number.arb_balance", "ARB balance, front", "number", 1),
  item("setup-sensitivity.number.roll_total", "Total roll stiffness", "number", 1),
  item("setup-sensitivity.number.delta_df", "Downforce delta", "number", 1),
  item("setup-sensitivity.number.delta_lt", "Front load-transfer delta", "number", 1),
];
export const SETUP_SENS_PANELS: StudioItem[] = [
  item("setup-sensitivity.panel.arb", "ARB balance and perturbation", "panel", 2),
  item("setup-sensitivity.panel.transfer", "Load transfer change", "panel", 2),
  item("setup-sensitivity.panel.aero", "Aero delta", "panel", 2),
  item("setup-sensitivity.panel.summary", "Setup summary", "panel", 2),
];
export const SETUP_SENS_DETAILS: StudioItem[] = [
  item("setup-sensitivity.action.diff", "Setup Diff view", "action", 1),
  item("setup-sensitivity.action.sliders", "Sensitivity Sliders view", "action", 1),
  item("setup-sensitivity.control.springs", "Spring rates", "control", 1),
  item("setup-sensitivity.control.arbs", "Anti-roll bars", "control", 1),
  item("setup-sensitivity.control.rh", "Ride heights", "control", 1),
  item("setup-sensitivity.control.operating", "Operating point", "control", 1),
  item("setup-sensitivity.detail.scope_note", "Model scope note", "detail", 3),
  item("setup-sensitivity.detail.backend_note", "Backend sensitivity note", "detail", 3),
];
export const SETUP_SENS_INVENTORY: StudioItem[] = [...SETUP_SENS_NUMBERS, ...SETUP_SENS_PANELS, ...SETUP_SENS_DETAILS];

export const SETUP_ENG_NUMBERS: StudioItem[] = [
  item("setup-engineering.number.baseline_lat", "Observed peak lateral accel", "number", 1),
  item("setup-engineering.number.sim_roll", "Simulated peak roll, candidate", "number", 1),
  item("setup-engineering.number.holdout_r2", "Holdout R-squared", "number", 1),
  item("setup-engineering.number.decision", "Engineering decision", "number", 1),
];
export const SETUP_ENG_PANELS: StudioItem[] = [
  item("setup-engineering.panel.workflow", "Closed-loop workflow", "panel", 2),
  item("setup-engineering.panel.gate", "Parameter eligibility gate", "panel", 2),
  item("setup-engineering.panel.recon", "Prediction and reconciliation", "panel", 2),
  item("setup-engineering.panel.failures", "Failure-mode diagnostics", "panel", 2),
];
export const SETUP_ENG_DETAILS: StudioItem[] = [
  item("setup-engineering.action.run", "Run workflow", "action", 1),
  item("setup-engineering.action.reload", "Reload artifacts", "action", 1),
  item("setup-engineering.action.compare", "Telemetry compare link", "action", 1),
  item("setup-engineering.action.timeline", "Engineering timeline link", "action", 1),
  item("setup-engineering.detail.epistemic", "Epistemic chain cards", "detail", 3),
  item("setup-engineering.detail.manifest_ids", "Manifest identifiers", "detail", 3),
  item("setup-engineering.detail.scope_note", "Scope note", "detail", 3),
];
export const SETUP_ENG_INVENTORY: StudioItem[] = [...SETUP_ENG_NUMBERS, ...SETUP_ENG_PANELS, ...SETUP_ENG_DETAILS];
