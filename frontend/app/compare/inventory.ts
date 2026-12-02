import type { StudioItem } from "../../components/studio/viewMode";

const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({ id, label, kind, layer });

/** Every number, panel, control and detail on /compare, by layer. */
export const COMPARE_NUMBERS: StudioItem[] = [
  item("compare.number.verdict", "Verdict", "number", 1),
  item("compare.number.improved", "Metrics improved", "number", 1),
  item("compare.number.worse", "Metrics worse", "number", 1),
  item("compare.number.changed", "Parameters changed", "number", 1),
  item("compare.number.confidence", "Confidence reported by the run", "number", 1),
  item("compare.number.r2", "Correlation R squared, when the run reports one", "number", 3),
];

export const COMPARE_PANELS: StudioItem[] = [
  item("compare.panel.changed", "What changed", "panel", 1),
  item("compare.panel.improved", "What improved", "panel", 2),
  item("compare.panel.worse", "What got worse", "panel", 2),
  item("compare.panel.causality", "Causality chain", "panel", 2),
  item("compare.panel.evidence", "Evidence and constraints", "panel", 2),
  item("compare.panel.limits", "What this comparison cannot claim", "panel", 2),
];

export const COMPARE_DETAILS: StudioItem[] = [
  item("compare.action.run", "Run comparison", "action", 1),
  item("compare.action.preset", "Preset comparisons", "action", 1),
  item("compare.action.test", "Test this change in the full car", "action", 3),
  item("compare.control.setup_b", "Setup B parameters", "control", 3),
  item("compare.control.durable", "Load a stored experiment by id", "control", 3),
  item("compare.detail.links", "Links to the optimizer and the experiment builder", "detail", 3),
];

export const COMPARE_INVENTORY: StudioItem[] = [...COMPARE_NUMBERS, ...COMPARE_PANELS, ...COMPARE_DETAILS];
