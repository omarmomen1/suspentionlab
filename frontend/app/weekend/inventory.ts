import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** weekend (app/weekend/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const WEEKEND_PANELS: StudioItem[] = [
  item("weekend.panel.quali", "Qualifying pick", "panel", 2),
  item("weekend.panel.race", "Race pick", "panel", 2),
  item("weekend.panel.wet", "Wet pick", "panel", 2),
  item("weekend.panel.gain", "Changes worth the garage time", "panel", 2),
  item("weekend.panel.qvr", "Same setup, quali against race", "panel", 2),
];

export const WEEKEND_INVENTORY: StudioItem[] = [
  item("weekend.number.quali", "Qualifying pick", "number", 1),
  item("weekend.number.race", "Race pick", "number", 1),
  item("weekend.number.wet", "Wet pick", "number", 1),
  item("weekend.number.best_change", "Best change per garage minute", "number", 1),
  item("weekend.number.changes_ranked", "Changes ranked", "number", 3),
  item("weekend.control.outcomes", "Outcomes entry", "control", 2),
  item("weekend.control.changes", "Changes entry", "control", 2),
  item("weekend.action.build", "Build plan", "action", 1),
  item("weekend.action.sample", "Load illustrative sample", "action", 2),
  ...WEEKEND_PANELS,
  item("weekend.detail.note", "Service note", "detail", 3),
];
