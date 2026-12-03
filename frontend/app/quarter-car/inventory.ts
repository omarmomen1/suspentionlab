import type { StudioItem } from "../../components/studio/viewMode";

const item = (
  id: string,
  label: string,
  kind: StudioItem["kind"],
  layer: StudioItem["layer"],
): StudioItem => ({ id, label, kind, layer });

/**
 * Every number, panel, control and detail on /quarter-car, by layer.
 *
 * The page mounts its seven analyses from these ids, the chips row names them and the
 * "everything on this page" drawer lists them. The test suite runs `validateInventory` over
 * this list and proves every panel id still has a mounted section on the page, so a chart
 * cannot quietly disappear.
 */

/** The four numbers in the cockpit card, in cockpit order. */
export const QCAR_NUMBERS: StudioItem[] = [
  item("qcar.number.sprung_fn", "Sprung natural frequency", "number", 1),
  item("qcar.number.sprung_zeta", "Sprung damping ratio", "number", 1),
  item("qcar.number.rms_body_accel_wk", "RMS body acceleration (Wk)", "number", 1),
  item("qcar.number.peak_susp_travel", "Peak suspension travel", "number", 1),
];

/** The seven analyses, in tab order. Each one is mounted whether or not Compact shows it. */
export const QCAR_PANELS: StudioItem[] = [
  item("qcar.panel.time_domain", "Time Domain", "panel", 2),
  item("qcar.panel.bode_frf", "Bode / FRF", "panel", 2),
  item("qcar.panel.forces_energy", "Forces & Energy", "panel", 2),
  item("qcar.panel.phase_space", "Phase Space", "panel", 2),
  item("qcar.panel.psd_analysis", "PSD Analysis", "panel", 2),
  item("qcar.panel.smart_insights", "Smart Insights", "panel", 2),
  item("qcar.panel.sensitivity", "Sensitivity", "panel", 2),
];

export const QCAR_DETAILS: StudioItem[] = [
  // Cockpit actions and controls.
  item("qcar.action.run", "Run solver", "action", 1),
  item("qcar.action.undo", "Undo a parameter change", "action", 1),
  item("qcar.action.redo", "Redo a parameter change", "action", 1),
  item("qcar.action.reset", "Reset the setup", "action", 1),

  // Page actions.
  item("qcar.action.cancel_run", "Cancel the running simulation", "action", 3),
  item("qcar.action.save_setup", "Save setup to the garage", "action", 3),
  item("qcar.action.auto_tune", "AI auto-tune", "action", 3),
  item("qcar.action.export_pdf", "Export the studio PDF", "action", 3),
  item("qcar.action.export_data", "Export the results", "action", 3),
  item("qcar.action.history", "Simulation history", "action", 3),
  item("qcar.action.apply_ai_proposal", "Apply the AI proposal", "action", 3),

  // Vehicle and road inputs.
  item("qcar.control.vehicle_presets", "Vehicle presets", "control", 3),
  item("qcar.control.sprung_mass", "Sprung mass", "control", 3),
  item("qcar.control.unsprung_mass", "Unsprung mass", "control", 3),
  item("qcar.control.spring_rate", "Spring rate", "control", 3),
  item("qcar.control.damping", "Damping", "control", 3),
  item("qcar.control.tire_stiffness", "Tire stiffness", "control", 3),
  item("qcar.control.motion_ratio", "Motion ratio", "control", 3),
  item("qcar.control.damper_lut", "Non-linear damper curve", "control", 3),
  item("qcar.control.road_profile", "Road profile type", "control", 3),
  item("qcar.control.amplitude", "Road amplitude", "control", 3),
  item("qcar.control.duration", "Run duration", "control", 3),
  item("qcar.control.frequency", "Sine frequency", "control", 3),
  item("qcar.control.iso_class", "ISO 8608 road class", "control", 3),
  item("qcar.control.iso_speed", "ISO 8608 vehicle speed", "control", 3),
  item("qcar.control.road_csv", "Custom road CSV", "control", 3),
  item("qcar.control.live_update", "Live update toggle", "control", 3),

  // Everything that reports rather than computes.
  item("qcar.detail.verdict_rail", "Verdict rail", "detail", 3),
  item("qcar.detail.test_conditions", "Test conditions card", "detail", 3),
  item("qcar.detail.parameter_column", "Derived and input numbers column", "detail", 3),
  item("qcar.detail.modal_strip", "Analytical modal strip", "detail", 3),
  item("qcar.detail.kpi_ribbon", "KPI ribbon", "detail", 3),
  item("qcar.detail.setup_score", "Setup score badge", "detail", 3),
  item("qcar.detail.trace_manager", "Trace manager", "detail", 3),
  item("qcar.detail.ledger_dock", "Quarter-car ledger", "detail", 3),
  item("qcar.detail.loading_overlay", "Run progress overlay", "detail", 3),
  item("qcar.detail.param_error", "Parameter validation error", "detail", 3),
  item("qcar.detail.ai_proposal", "AI auto-tune proposal", "detail", 3),
];

export const QCAR_INVENTORY: StudioItem[] = [...QCAR_NUMBERS, ...QCAR_PANELS, ...QCAR_DETAILS];
