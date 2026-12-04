import type { StudioItem } from "../../components/studio/viewMode";

const item = (
  id: string,
  label: string,
  kind: StudioItem["kind"],
  layer: StudioItem["layer"],
): StudioItem => ({ id, label, kind, layer });

/**
 * Every number, panel, control and detail on /full-car, by layer.
 *
 * The page mounts its five analyses from these ids, the chips row names them and the
 * "everything on this page" drawer lists them. The test suite runs `validateInventory` over
 * this list and proves every panel id still has a mounted section on the page.
 */

/** The four numbers in the cockpit card, in cockpit order. */
export const FCAR_NUMBERS: StudioItem[] = [
  item("fcar.number.heave_fn", "Heave natural frequency", "number", 1),
  item("fcar.number.roll_fn", "Roll natural frequency", "number", 1),
  item("fcar.number.pitch_fn", "Pitch natural frequency", "number", 1),
  item("fcar.number.rms_heave_accel", "RMS heave acceleration", "number", 1),
];

/** The five analyses, in tab order. Each one is mounted whether or not Compact shows it. */
export const FCAR_PANELS: StudioItem[] = [
  item("fcar.panel.footprints", "Footprints & Attitude", "panel", 2),
  item("fcar.panel.time_domain", "Time Domain", "panel", 2),
  item("fcar.panel.pitch_roll", "Pitch & Roll", "panel", 2),
  item("fcar.panel.load_transfer", "Load Transfer", "panel", 2),
  item("fcar.panel.psd_analysis", "PSD Analysis", "panel", 2),
];

export const FCAR_DETAILS: StudioItem[] = [
  // Cockpit actions and controls.
  item("fcar.action.run", "Run solver", "action", 1),
  item("fcar.action.undo", "Undo a parameter change", "action", 1),
  item("fcar.action.redo", "Redo a parameter change", "action", 1),
  item("fcar.action.reset", "Reset the setup", "action", 1),
  item("fcar.action.save_setup", "Save the setup", "action", 1),

  // Page actions.
  item("fcar.action.export_pdf", "Export the studio PDF", "action", 3),
  item("fcar.action.export_data", "Export the results", "action", 3),
  item("fcar.action.history", "Simulation history", "action", 3),
  item("fcar.action.next_step", "Next step link", "action", 3),

  // Vehicle and environment inputs.
  item("fcar.control.presets", "7-DOF full-car presets", "control", 3),
  item("fcar.control.total_mass", "Sprung mass", "control", 3),
  item("fcar.control.roll_inertia", "Roll inertia Ix", "control", 3),
  item("fcar.control.pitch_inertia", "Pitch inertia Iy", "control", 3),
  item("fcar.control.wheelbase", "Wheelbase", "control", 3),
  item("fcar.control.weight_dist", "Front weight distribution", "control", 3),
  item("fcar.control.unsprung_front", "Front unsprung mass", "control", 3),
  item("fcar.control.unsprung_rear", "Rear unsprung mass", "control", 3),
  item("fcar.control.spring_front", "Front spring rate", "control", 3),
  item("fcar.control.spring_rear", "Rear spring rate", "control", 3),
  item("fcar.control.damping_front", "Front damping", "control", 3),
  item("fcar.control.damping_rear", "Rear damping", "control", 3),
  item("fcar.control.arb_front", "Front anti-roll bar", "control", 3),
  item("fcar.control.arb_rear", "Rear anti-roll bar", "control", 3),
  item("fcar.control.track_front", "Front track width", "control", 3),
  item("fcar.control.track_rear", "Rear track width", "control", 3),
  item("fcar.control.speed", "Vehicle speed", "control", 3),
  item("fcar.control.step_height", "Step height", "control", 3),
  item("fcar.control.time_scrub", "Time scrubber", "control", 3),

  // Everything that reports rather than computes.
  item("fcar.detail.verdict_rail", "Verdict rail", "detail", 3),
  item("fcar.detail.test_conditions", "Test conditions card", "detail", 3),
  item("fcar.detail.parameter_column", "Derived and input numbers column", "detail", 3),
  item("fcar.detail.kpi_cards", "Elastic roll, LLTD and RMS pitch/roll cards", "detail", 3),
  item("fcar.detail.lateral_model_note", "Where roll and load transfer come from", "detail", 3),
  item("fcar.detail.ledger_dock", "Full-car ledger", "detail", 3),
  item("fcar.detail.empty_state", "No-run empty state", "detail", 3),
  item("fcar.detail.plan_gate", "PRO plan gate", "detail", 3),
];

export const FCAR_INVENTORY: StudioItem[] = [...FCAR_NUMBERS, ...FCAR_PANELS, ...FCAR_DETAILS];
