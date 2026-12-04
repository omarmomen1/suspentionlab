import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** active (app/active/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const ACTIVE_PANELS: StudioItem[] = [
  item("active.panel.accel", "Body acceleration", "panel", 2),
  item("active.panel.travel", "Suspension travel", "panel", 2),
];

export const ACTIVE_INVENTORY: StudioItem[] = [
  item("active.number.passive", "Passive RMS acceleration", "number", 1),
  item("active.number.active", "Active RMS acceleration", "number", 1),
  item("active.number.improvement", "Comfort improvement", "number", 1),
  item("active.control.skyhook", "Skyhook gain and MR base damping", "control", 2),
  item("active.control.plant", "Sprung and unsprung mass, spring rate, tire stiffness, motion ratio", "control", 2),
  item("active.control.input", "Bump height", "control", 2),
  item("active.action.run", "Run Skyhook", "action", 1),
  item("active.action.undo", "Undo, redo and reset parameters", "action", 2),
  ...ACTIVE_PANELS,
];
