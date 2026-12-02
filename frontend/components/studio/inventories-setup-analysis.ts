/**
 * Declared inventories for the setup and analysis studios: every number, panel, control and
 * export that exists on each page, and the layer it lives in. Kept apart from inventories.ts
 * so lanes do not collide; the drawer reads these exactly as it reads the wired pages.
 */
import { StudioItem, StudioItemKind, StudioLayer } from "./viewMode";

export function item(id: string, label: string, kind: StudioItemKind, layer: StudioLayer): StudioItem {
  return { id, label, kind, layer };
}

export const NVH_NUMBERS: StudioItem[] = [
  item("nvh.number.boom", "Boom-region response", "number", 1),
  item("nvh.number.roar", "Roar-region response", "number", 1),
  item("nvh.number.peak_transmissibility", "Peak transmissibility", "number", 1),
  item("nvh.number.peak_frequency", "Frequency of peak", "number", 1),
];
export const NVH_PANELS: StudioItem[] = [
  item("nvh.panel.transmissibility", "Structural transmissibility", "panel", 2),
  item("nvh.panel.a_weighted", "A-weighted response", "panel", 2),
];
export const NVH_DETAILS: StudioItem[] = [
  item("nvh.control.m_s", "Sprung mass", "control", 3),
  item("nvh.control.m_u", "Unsprung mass", "control", 3),
  item("nvh.control.k_s", "Spring rate", "control", 3),
  item("nvh.control.c", "Damping", "control", 3),
  item("nvh.control.k_t", "Tire stiffness", "control", 3),
  item("nvh.control.bushing", "Bushing stiffness", "control", 3),
  item("nvh.detail.scope_note", "Model scope note", "detail", 3),
  item("nvh.detail.bands", "Boom and roar bands", "detail", 3),
];
export const NVH_INVENTORY: StudioItem[] = [...NVH_NUMBERS, ...NVH_PANELS, ...NVH_DETAILS];
