import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** stint (app/stint/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const STINT_PANELS: StudioItem[] = [
  item("stint.panel.laps", "Lap time by lap", "panel", 2),
  item("stint.panel.gap", "Gap between compounds", "panel", 2),
];

export const STINT_INVENTORY: StudioItem[] = [
  item("stint.number.no_stop", "Best without a stop", "number", 1),
  item("stint.number.one_stop", "Best one stop", "number", 1),
  item("stint.number.gain", "Stop gain or cost", "number", 1),
  item("stint.number.stop_lap", "Stop after lap", "number", 1),
  item("stint.control.inputs", "Race inputs: laps, base lap, fuel, pit loss, fuel source", "control", 2),
  item("stint.control.compounds", "Compounds with wear bands and sources", "control", 2),
  item("stint.action.build", "Build stint plan", "action", 1),
  item("stint.action.sample", "Load illustrative sample", "action", 2),
  item("stint.control.scrub", "Inspect lap scrubber", "control", 2),
  ...STINT_PANELS,
  item("stint.detail.note", "Service note", "detail", 3),
];
