import type { StudioItem } from "../../components/studio/viewMode";

/** AI Race Engineer (app/ai-engineer/page.tsx): everything the page has, for the drawer. */
const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({
  id,
  label,
  kind,
  layer,
});

export const AI_ENGINEER_NUMBERS: StudioItem[] = [
  item("ai-engineer.number.confidence", "Confidence", "number", 1),
  item("ai-engineer.number.simulations", "Simulations run", "number", 1),
  item("ai-engineer.number.tool_calls", "Tool calls", "number", 1),
  item("ai-engineer.number.citations", "Citations", "number", 1),
  item("ai-engineer.number.tools_registered", "Registered tools", "number", 1),
];

export const AI_ENGINEER_PANELS: StudioItem[] = [
  item("ai-engineer.panel.analysis", "Diagnosis & Recommendations", "panel", 2),
  item("ai-engineer.panel.citations", "Grounded Citations Store", "panel", 2),
  item("ai-engineer.panel.tools", "Deterministic Tools Registry", "panel", 2),
];

export const AI_ENGINEER_DETAILS: StudioItem[] = [
  item("ai-engineer.action.run", "Run engineering analysis", "action", 1),
  item("ai-engineer.control.query", "Handling query or natural language report", "control", 3),
  item("ai-engineer.control.standard_presets", "Standard query presets", "control", 3),
  item("ai-engineer.control.target_workflows", "Target engineering workflows", "control", 3),
  item("ai-engineer.control.attack_prompts", "Attack prompts and red-team tests", "control", 3),
  item("ai-engineer.detail.pipeline", "Execution pipeline", "detail", 3),
  item("ai-engineer.detail.attack_result", "Attack intercepted and refused notice", "detail", 3),
  item("ai-engineer.detail.epistemic_badges", "Epistemic evidence classification", "detail", 3),
  item("ai-engineer.control.approval_gate", "Human approval gate and sign-off notes", "control", 3),
  item("ai-engineer.detail.provenance", "Provenance, result hash and model version", "detail", 3),
  item("ai-engineer.detail.predicted_effects", "Predicted effects", "detail", 3),
  item("ai-engineer.detail.best_feasible", "Best feasible parameter changes", "detail", 3),
  item("ai-engineer.action.compare", "Compare baseline vs proposed", "action", 3),
];

export const AI_ENGINEER_INVENTORY: StudioItem[] = [
  ...AI_ENGINEER_NUMBERS,
  ...AI_ENGINEER_PANELS,
  ...AI_ENGINEER_DETAILS,
];
