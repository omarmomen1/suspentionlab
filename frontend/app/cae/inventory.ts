import type { StudioItem } from "../../components/studio/viewMode";

const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({ id, label, kind, layer });

/** Every number, panel, control and detail on /cae, by layer. */
export const CAE_NUMBERS: StudioItem[] = [
  item("cae.number.samples", "Samples imported", "number", 1),
  item("cae.number.channels", "Channels mapped", "number", 1),
  item("cae.number.dt", "Mean sample interval", "number", 1),
  item("cae.number.span", "Time span of the trace", "number", 1),
  item("cae.number.worst_r2", "Worst channel R squared", "number", 3),
  item("cae.number.compared", "Samples compared", "number", 3),
];

export const CAE_PANELS: StudioItem[] = [
  item("cae.panel.import", "Import an external CAE trace", "panel", 1),
  item("cae.panel.compare", "Solver comparison", "panel", 2),
  item("cae.panel.export", "Parameter deck export", "panel", 2),
];

export const CAE_DETAILS: StudioItem[] = [
  item("cae.action.import", "Import trace", "action", 1),
  item("cae.action.compare", "Compare against the C++ kinematics solver", "action", 2),
  item("cae.action.export", "Export a parameter deck", "action", 3),
  item("cae.control.source", "Source tool, version and solver", "control", 3),
  item("cae.control.csv", "Trace CSV", "control", 3),
  item("cae.control.params", "Setup parameters sent with the import", "control", 3),
  item("cae.detail.hash", "Artifact hash and provenance", "detail", 3),
  item("cae.detail.notes", "Boundary notes from the comparison", "detail", 3),
];

export const CAE_INVENTORY: StudioItem[] = [...CAE_NUMBERS, ...CAE_PANELS, ...CAE_DETAILS];
