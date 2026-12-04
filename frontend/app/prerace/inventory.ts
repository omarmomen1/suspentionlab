import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** prerace (app/prerace/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const PRERACE_PANELS: StudioItem[] = [
  item("prerace.panel.spread", "Lap spread by session", "panel", 2),
  item("prerace.panel.effects", "Known effects, fastest first", "panel", 2),
  item("prerace.panel.setup", "Setup sheet", "panel", 2),
  item("prerace.panel.doavoid", "Do and avoid", "panel", 2),
];

export const PRERACE_INVENTORY: StudioItem[] = [
  item("prerace.number.verdict", "Session verdict", "number", 1),
  item("prerace.number.mean_delta", "Mean difference", "number", 1),
  item("prerace.number.base_best", "Baseline best lap", "number", 1),
  item("prerace.number.cand_best", "Candidate best lap", "number", 1),
  item("prerace.control.sessions", "Baseline and candidate: label, source, lap times", "control", 2),
  item("prerace.control.setup", "Setup lines", "control", 2),
  item("prerace.control.effects", "Known effects lines", "control", 2),
  item("prerace.action.build", "Build brief", "action", 1),
  item("prerace.action.sample", "Load illustrative sample", "action", 2),
  item("prerace.action.clear", "Clear saved inputs", "action", 3),
  item("prerace.detail.change_first", "Change first", "detail", 1),
  ...PRERACE_PANELS,
  item("prerace.detail.rules", "Comparison rule and confidence rule", "detail", 3),
];
