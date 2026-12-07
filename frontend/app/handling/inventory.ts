import type { StudioItem } from "../../components/studio/viewMode";

const item = (
  id: string,
  label: string,
  kind: StudioItem["kind"],
  layer: StudioItem["layer"],
): StudioItem => ({ id, label, kind, layer });

/**
 * Every number, panel, control and detail on /handling, by layer.
 *
 * The page renders its six analyses from these ids, the chips row names them and the
 * "everything on this page" drawer lists them. `validateInventory` in the test suite proves
 * none of them is declared twice and every panel id still has a mounted section on the page,
 * so a chart cannot quietly disappear from the cockpit.
 */

/** The five numbers in the cockpit card, in cockpit order. */
export const HANDLING_NUMBERS: StudioItem[] = [
  item("handling.number.understeer_gradient", "Understeer, 0.08-0.35 G mean", "number", 1),
  item("handling.number.understeer_1g", "Understeer at 1 G", "number", 1),
  item("handling.number.peak_lat_g", "Peak lateral grip", "number", 1),
  item("handling.number.yaw_time_constant", "Yaw time constant", "number", 1),
  item("handling.number.limiting_axle", "Limiting axle", "number", 1),
];

/** The six analyses, in tab order. Each one is mounted whether or not Compact shows it. */
export const HANDLING_PANELS: StudioItem[] = [
  item("handling.panel.diagram", "Handling Diagram", "panel", 2),
  item("handling.panel.load_transfer", "Load Transfer", "panel", 2),
  item("handling.panel.tire_utilization", "Tire Utilization", "panel", 2),
  item("handling.panel.yaw_scenarios", "Yaw Scenarios", "panel", 2),
  item("handling.panel.setup_comparison", "Setup Comparison", "panel", 2),
  item("handling.panel.sensitivity", "Sensitivity", "panel", 2),
];

export const HANDLING_DETAILS: StudioItem[] = [
  // Cockpit actions and controls: always in the header, never hidden by a layer.
  item("handling.action.solve", "Solve handling", "action", 1),
  item("handling.action.undo", "Undo a parameter change", "action", 1),
  item("handling.action.redo", "Redo a parameter change", "action", 1),
  item("handling.action.reset", "Reset the setup", "action", 1),

  // Actions on the panels.
  item("handling.action.sweep", "Calculate sensitivity sweep", "action", 3),
  item("handling.action.create_experiment", "Create experiment from comparison", "action", 3),
  item("handling.action.export_pdf", "Export the studio PDF", "action", 3),
  item("handling.action.export_data", "Export the results", "action", 3),
  item("handling.action.history", "Simulation history", "action", 3),
  item("handling.action.validity", "Mathematical and physical validity checks", "action", 3),

  // The vehicle inputs, all of them in the parameter column.
  item("handling.control.vehicle_speed", "Vehicle speed", "control", 3),
  item("handling.control.maneuver", "Dynamic scenario", "control", 3),
  item("handling.control.spring_front", "Front spring rate", "control", 3),
  item("handling.control.spring_rear", "Rear spring rate", "control", 3),
  item("handling.control.arb_front", "Front ARB stiffness", "control", 3),
  item("handling.control.arb_rear", "Rear ARB stiffness", "control", 3),
  item("handling.control.mass", "Total vehicle mass", "control", 3),
  item("handling.control.cg_height", "CG height", "control", 3),
  item("handling.control.tire_upload", "Pacejka .tir tire uploader", "control", 3),
  item("handling.control.telemetry_upload", "Telemetry uploader", "control", 3),
  item("handling.control.sweep_parameter", "Sweep parameter selector", "control", 3),

  // Everything that reports rather than computes.
  item("handling.detail.verdict_rail", "Verdict rail", "detail", 3),
  item("handling.detail.test_conditions", "Test conditions card", "detail", 3),
  item("handling.detail.parameter_column", "Derived and input numbers column", "detail", 3),
  item("handling.detail.assumptions_warning", "Geometry assumption notice", "detail", 3),
  item("handling.detail.provenance", "Solver provenance", "detail", 3),
  item("handling.detail.validity_modal", "Validity modal", "detail", 3),
  item("handling.detail.envelope_gg", "G-G envelope view", "detail", 3),
  item("handling.detail.load_transfer_summary", "Load transfer summary", "detail", 3),
  item("handling.detail.comparison_diagnostics", "What changed, why, improved and worse", "detail", 3),
  item("handling.detail.solver_note", "Scenario solver note", "detail", 3),
];

export const HANDLING_INVENTORY: StudioItem[] = [
  ...HANDLING_NUMBERS,
  ...HANDLING_PANELS,
  ...HANDLING_DETAILS,
];
