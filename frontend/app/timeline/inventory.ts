import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** timeline (app/timeline/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const TIMELINE_PANELS: StudioItem[] = [
  item("timeline.panel.feed", "Timeline feed", "panel", 2),
  item("timeline.panel.compare", "What changed? (diff engine)", "panel", 2),
  item("timeline.panel.decisions", "Engineering decisions", "panel", 2),
];

export const TIMELINE_INVENTORY: StudioItem[] = [
  item("timeline.number.events", "Events", "number", 1),
  item("timeline.number.decisions", "Decisions", "number", 1),
  item("timeline.number.signed", "Signed decisions", "number", 1),
  item("timeline.number.types", "Events by type", "number", 2),
  item("timeline.control.filter", "Filter event type", "control", 1),
  item("timeline.action.refresh", "Refresh history", "action", 1),
  item("timeline.action.diff", "Execute diff analysis", "action", 1),
  item("timeline.action.sign", "Sign decision (HMAC)", "action", 1),
  ...TIMELINE_PANELS,
];
