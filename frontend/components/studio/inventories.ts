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

export const STUDIO_INVENTORIES: Record<string, StudioItem[]> = {
  apexsim: APEXSIM_INVENTORY,
  kinematics: KINEMATICS_INVENTORY,
};
