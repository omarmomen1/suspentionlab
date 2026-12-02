import type { StudioItem } from "../studio/viewMode";

/** Solver Interoperability Workspace (/solver-interop): every panel and control, for the drawer. */
const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({
  id,
  label,
  kind,
  layer,
});

export const SOLVER_INTEROP_NUMBERS: StudioItem[] = [
  item("solver-interop.number.adapters", "Registered adapters", "number", 1),
  item("solver-interop.number.runtimes", "Runtimes available", "number", 1),
  item("solver-interop.number.jobs", "Solver jobs", "number", 1),
  item("solver-interop.number.contracts", "Co-simulation contracts", "number", 1),
];

export const SOLVER_INTEROP_PANELS: StudioItem[] = [
  item("solver-interop.panel.execute", "Run External Solver", "panel", 2),
  item("solver-interop.panel.jobs", "Jobs & Reconciliation", "panel", 2),
  item("solver-interop.panel.import", "Import Solver Artifact", "panel", 2),
  item("solver-interop.panel.export", "Export Engineering Model", "panel", 2),
  item("solver-interop.panel.inspect", "Inspect Operation", "panel", 2),
  item("solver-interop.panel.cosim", "Co-Simulation Contracts", "panel", 2),
];

export const SOLVER_INTEROP_DETAILS: StudioItem[] = [
  item("solver-interop.action.launch", "Launch isolated solver", "action", 1),
  item("solver-interop.action.refresh_all", "Refresh all", "action", 3),
  item("solver-interop.control.adapter_select", "Registered solver adapter selector", "control", 3),
  item("solver-interop.action.preflight", "Preflight check", "action", 3),
  item("solver-interop.action.recover_jobs", "Recover crashed jobs", "action", 3),
  item("solver-interop.detail.truth_gates", "Epistemic truth gates", "detail", 3),
  item("solver-interop.detail.runtimes", "Detected CAE solver runtimes", "detail", 3),
  item("solver-interop.detail.adapter_specs", "Adapter capabilities, formats, dependencies and limitations", "detail", 3),
  item("solver-interop.detail.operation_result", "Current operation result and diagnostics", "detail", 3),
];

export const SOLVER_INTEROP_INVENTORY: StudioItem[] = [
  ...SOLVER_INTEROP_NUMBERS,
  ...SOLVER_INTEROP_PANELS,
  ...SOLVER_INTEROP_DETAILS,
];
