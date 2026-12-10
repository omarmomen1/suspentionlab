import type { StudioItem } from "../../components/studio/viewMode";

const item = (
  id: string,
  label: string,
  kind: StudioItem["kind"],
  layer: StudioItem["layer"],
): StudioItem => ({ id, label, kind, layer });

/**
 * Every number, panel, control and detail on /14dof, by layer.
 *
 * The page mounts its three panels from these ids, the chips row names them and the
 * "everything on this page" drawer lists them. The test suite runs `validateInventory`
 * over the list and proves every panel id still has a mounted section on the page, so a
 * chart cannot quietly disappear when the view mode changes.
 */

/** The four numbers in the cockpit card, in cockpit order. A dash means no run has produced them. */
export const LAP14_NUMBERS: StudioItem[] = [
  item("lap14.number.lap_time", "Lap time", "number", 1),
  item("lap14.number.top_speed", "Top speed", "number", 1),
  item("lap14.number.track_length", "Track", "number", 1),
  item("lap14.number.outcome", "Outcome", "number", 1),
];

/** The three panels, in reading order. Each one is mounted whether or not Compact shows it. */
export const LAP14_PANELS: StudioItem[] = [
  item("lap14.panel.travel", "Unsprung travel", "panel", 2),
  item("lap14.panel.load", "Wheel load", "panel", 2),
  item("lap14.panel.attitude", "Vehicle view", "panel", 2),
];

export const LAP14_DETAILS: StudioItem[] = [
  // Controls and actions.
  item("lap14.control.track_length", "Track length (m)", "control", 3),
  item("lap14.control.corner_radius", "Corner radius (m)", "control", 3),
  item("lap14.control.corner_start", "Corner starts at (m)", "control", 3),
  item("lap14.control.corner_end", "Corner ends at (m)", "control", 3),
  item("lap14.action.run", "Run 14-DOF lap", "action", 3),
  item("lap14.control.time_scrub", "Vehicle view time scrubber", "control", 3),
  // The page's own words: what it is, what it cannot do, and what a run did not return.
  item("lap14.detail.description", "What this page shows", "detail", 3),
  item("lap14.detail.sim_only", "Simulation-only notice", "detail", 3),
  item("lap14.detail.known_limits", "Known limits of the 14-DOF model", "detail", 3),
  item("lap14.detail.solver_warnings", "Solver warnings for the finished run", "detail", 3),
  item("lap14.detail.run_ceiling", "Bounded-run notice", "detail", 3),
  item("lap14.detail.track_shape", "How the test track is built", "detail", 3),
  item("lap14.detail.over_ceiling", "Over-ceiling warning", "detail", 3),
  item("lap14.detail.no_run", "No run yet notice", "detail", 3),
  item("lap14.detail.run_error", "Run error", "detail", 3),
  item("lap14.detail.readout", "Attitude readout: pitch, roll, per-corner travel and load", "detail", 3),
  item("lap14.detail.thinning", "Sample-thinning note", "detail", 3),
];

/**
 * The PDF export is a page control that does not exist yet: the report work adds it.
 * Declared here so the checklist already has a place for it, and only listed on the page
 * when the page actually renders it, so the drawer never claims a control that is missing.
 */
export const LAP14_EXPORT_ITEM: StudioItem = item(
  "lap14.action.export_pdf",
  "Export the run as a PDF",
  "action",
  3,
);

export const LAP14_INVENTORY: StudioItem[] = [...LAP14_NUMBERS, ...LAP14_PANELS, ...LAP14_DETAILS];

/** What the page should pass: its own inventory plus the export only if it renders one. */
export function lap14Inventory(hasExport: boolean): StudioItem[] {
  return hasExport ? [...LAP14_INVENTORY, LAP14_EXPORT_ITEM] : [...LAP14_INVENTORY];
}
