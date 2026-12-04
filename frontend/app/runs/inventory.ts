import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** runs (app/runs/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const RUNS_PANELS: StudioItem[] = [
  item("runs.panel.budget", "Lap-time budget", "panel", 2),
  item("runs.panel.seal", "Seal a run", "panel", 2),
  item("runs.panel.verify", "Verify a sealed run", "panel", 2),
];

export const RUNS_INVENTORY: StudioItem[] = [
  item("runs.number.delta", "Lap time delta", "number", 1),
  item("runs.number.off_by", "Budget off by", "number", 1),
  item("runs.number.label", "Run label", "number", 1),
  item("runs.number.export", "Export as a result", "number", 1),
  item("runs.number.tolerance", "Budget tolerance", "number", 3),
  item("runs.number.hash", "SHA-256 (short)", "number", 3),
  item("runs.number.intact", "Seal check", "number", 3),
  ...RUNS_PANELS,
  item("runs.action.budget", "Check budget", "action", 1),
  item("runs.action.seal", "Seal run", "action", 1),
  item("runs.action.verify", "Verify", "action", 1),
  item("runs.action.sample_budget", "Load budget sample", "action", 2),
  item("runs.action.sample_seal", "Load run sample", "action", 2),
  item("runs.detail.hash", "SHA-256 of the canonical record", "detail", 3),
];
