import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** garage (app/garage/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const GARAGE_INVENTORY: StudioItem[] = [
  item("garage.number.saved", "Saved setups", "number", 1),
  item("garage.number.shown", "Shown after filters", "number", 1),
  item("garage.number.types", "Vehicle types", "number", 1),
  item("garage.number.updated", "Last updated", "number", 1),
  item("garage.control.search", "Search setups", "control", 1),
  item("garage.control.filter", "Vehicle type filter", "control", 1),
  item("garage.action.refresh", "Refresh", "action", 1),
  item("garage.action.new", "New setup", "action", 1),
  item("garage.panel.setups", "Saved setups", "panel", 2),
  item("garage.action.load", "Load setup", "action", 2),
  item("garage.action.delete", "Delete setup", "action", 2),
  item("garage.detail.params", "Every parameter of the selected setup", "detail", 2),
];
