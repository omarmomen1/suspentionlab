import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** telemetry (app/telemetry/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const TELEMETRY_PANELS: StudioItem[] = [
  item("telemetry.panel.sessions", "Your sessions", "panel", 2),
  item("telemetry.panel.qa", "QA", "panel", 2),
  item("telemetry.panel.channels", "Channel map", "panel", 2),
  item("telemetry.panel.health", "Health per channel", "panel", 2),
  item("telemetry.panel.segments", "Lap segments", "panel", 2),
];

export const TELEMETRY_INVENTORY: StudioItem[] = [
  item("telemetry.number.samples", "Samples", "number", 1),
  item("telemetry.number.duration", "Duration", "number", 1),
  item("telemetry.number.rate", "Sample rate", "number", 1),
  item("telemetry.number.channels", "Channels", "number", 1),
  item("telemetry.number.speed", "Mean speed and peak g", "number", 2),
  item("telemetry.control.upload", "Upload a telemetry session", "action", 1),
  item("telemetry.control.label", "Session label", "control", 1),
  item("telemetry.action.refresh", "Refresh sessions", "action", 1),
  item("telemetry.action.correlation", "Correlation cockpit", "action", 1),
  ...TELEMETRY_PANELS,
];
