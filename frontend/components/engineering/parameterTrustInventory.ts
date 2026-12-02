import type { StudioItem } from "../studio/viewMode";

/** Parameter Trust Map (/parameter-trust): every panel and control, for the drawer. */
const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({
  id,
  label,
  kind,
  layer,
});

export const PARAMETER_TRUST_NUMBERS: StudioItem[] = [
  item("parameter-trust.number.value", "Parameter value", "number", 1),
  item("parameter-trust.number.trust_state", "Trust state", "number", 1),
  item("parameter-trust.number.validation_coverage", "Validation coverage", "number", 1),
  item("parameter-trust.number.evidence_count", "Supporting evidence", "number", 1),
];

export const PARAMETER_TRUST_PANELS: StudioItem[] = [
  item("parameter-trust.panel.overview", "Overview & Scope", "panel", 2),
  item("parameter-trust.panel.evidence", "Supporting Evidence", "panel", 2),
  item("parameter-trust.panel.history", "Audit History", "panel", 2),
  item("parameter-trust.panel.sweep", "Sweep Analysis", "panel", 2),
  item("parameter-trust.panel.ingestion", "Automated Ingestion", "panel", 2),
  item("parameter-trust.panel.fleet", "Fleet Sync", "panel", 2),
  item("parameter-trust.panel.propagation", "Assembly Propagation", "panel", 2),
  item("parameter-trust.panel.decisions", "Decision Trust", "panel", 2),
  item("parameter-trust.panel.robustness", "Decision Robustness", "panel", 2),
  item("parameter-trust.panel.validation", "Validation Planning", "panel", 2),
  item("parameter-trust.panel.dossiers", "Decision Dossiers", "panel", 2),
];

export const PARAMETER_TRUST_DETAILS: StudioItem[] = [
  item("parameter-trust.action.inspect", "Inspect parameter", "action", 1),
  item("parameter-trust.control.entity_type", "Entity type", "control", 3),
  item("parameter-trust.control.entity_id", "Entity ID", "control", 3),
  item("parameter-trust.control.parameter", "Parameter name", "control", 3),
  item("parameter-trust.detail.conflicts", "Conflict alerts", "detail", 3),
  item("parameter-trust.detail.policy", "Trust policy version", "detail", 3),
];

export const PARAMETER_TRUST_INVENTORY: StudioItem[] = [
  ...PARAMETER_TRUST_NUMBERS,
  ...PARAMETER_TRUST_PANELS,
  ...PARAMETER_TRUST_DETAILS,
];
