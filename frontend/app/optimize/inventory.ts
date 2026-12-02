import type { StudioItem } from "../../components/studio/viewMode";

const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({ id, label, kind, layer });

/** Every number, panel, control and detail on /optimize, by layer. */
export const OPTIMIZE_NUMBERS: StudioItem[] = [
  item("optimize.number.best_rms", "Best compromise ride RMS", "number", 1),
  item("optimize.number.best_tire_var", "Best compromise tire load variation", "number", 1),
  item("optimize.number.pareto_count", "Pareto-optimal designs", "number", 1),
  item("optimize.number.feasible_count", "Feasible designs", "number", 1),
  item("optimize.number.best_ks", "Best compromise spring rate", "number", 3),
  item("optimize.number.best_c", "Best compromise damping", "number", 3),
  item("optimize.number.evaluated", "Setups evaluated", "number", 3),
];

export const OPTIMIZE_PANELS: StudioItem[] = [
  item("optimize.panel.frontier", "Pareto frontier", "panel", 2),
  item("optimize.panel.archetypes", "Archetype setups", "panel", 2),
  item("optimize.panel.ranking", "Candidate ranking", "panel", 2),
];

export const OPTIMIZE_DETAILS: StudioItem[] = [
  item("optimize.action.run", "Run grid-search sweep", "action", 1),
  item("optimize.control.ks_range", "Spring rate range", "control", 3),
  item("optimize.control.c_range", "Damping range", "control", 3),
  item("optimize.control.road_speed", "Vehicle speed", "control", 3),
  item("optimize.control.filter", "Ranking filter: Pareto, feasible, all", "control", 3),
  item("optimize.control.inspector", "Candidate inspector", "control", 3),
  item("optimize.action.test_candidate", "Test candidate in the experiment builder", "action", 3),
  item("optimize.detail.fallbacks", "Vehicle parameter provenance and fallbacks", "detail", 3),
  item("optimize.detail.other_optimizers", "Other optimizers (API endpoints)", "detail", 3),
  item("optimize.detail.breadcrumb", "Links to Command Center and Hypothesis Testing", "detail", 3),
];

export const OPTIMIZE_INVENTORY: StudioItem[] = [...OPTIMIZE_NUMBERS, ...OPTIMIZE_PANELS, ...OPTIMIZE_DETAILS];
