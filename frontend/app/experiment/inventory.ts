import type { StudioItem } from "../../components/studio/viewMode";

const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({ id, label, kind, layer });

/** Every number, panel, control and detail on /experiment, by layer. */
export const EXPERIMENT_NUMBERS: StudioItem[] = [
  item("experiment.number.candidate_rms", "Candidate ride RMS accel", "number", 1),
  item("experiment.number.peak_travel", "Candidate peak suspension travel", "number", 1),
  item("experiment.number.tire_load_var", "Candidate tire load variation", "number", 1),
  item("experiment.number.constraints", "Constraints checked", "number", 1),
  item("experiment.number.baseline_rms", "Baseline ride RMS accel", "number", 3),
  item("experiment.number.target", "Target value of the tested parameter", "number", 3),
];

export const EXPERIMENT_PANELS: StudioItem[] = [
  item("experiment.panel.question", "Engineering question", "panel", 1),
  item("experiment.panel.controls", "Parameter to test", "panel", 2),
  item("experiment.panel.pipeline", "Pipeline stages", "panel", 2),
  item("experiment.panel.result", "Result", "panel", 2),
  item("experiment.panel.tradeoffs", "What improved and what got worse", "panel", 2),
  item("experiment.panel.causality", "Causality chain and constraints", "panel", 2),
];

export const EXPERIMENT_DETAILS: StudioItem[] = [
  item("experiment.action.run", "Run experiment", "action", 1),
  item("experiment.action.preset", "Preset questions", "action", 1),
  item("experiment.action.test_change", "Test this change in the full car", "action", 3),
  item("experiment.control.param", "Parameter selector", "control", 3),
  item("experiment.control.delta", "Delta mode and value", "control", 3),
  item("experiment.detail.baseline", "Baseline model parameters returned by the run", "detail", 3),
  item("experiment.detail.provenance", "Result provenance and hash", "detail", 3),
  item("experiment.detail.cloned", "Cloned candidate banner", "detail", 3),
  item("experiment.detail.links", "Links to the Pareto optimizer and the comparison page", "detail", 3),
];

export const EXPERIMENT_INVENTORY: StudioItem[] = [...EXPERIMENT_NUMBERS, ...EXPERIMENT_PANELS, ...EXPERIMENT_DETAILS];
