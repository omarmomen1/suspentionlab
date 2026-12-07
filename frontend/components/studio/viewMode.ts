/**
 * Studio layer model: Compact / Full data, pinning, and the "everything on this page" inventory.
 *
 * Pure functions only. No React, no DOM, so the rules can be tested without a browser and
 * reused by every studio (lap sim, kinematics, handling, quarter car ...).
 */

export type ViewMode = "compact" | "full";

/** Layer 1 is the cockpit, 2 is the panel grid, 3 is the details. */
export type StudioLayer = 1 | 2 | 3;

export type StudioItemKind = "number" | "panel" | "control" | "action" | "detail";

/** Only panels and numbers can be pinned: they are the things a layer can show or hide. */
export function isPinnable(kind: StudioItemKind): boolean {
  return kind === "panel" || kind === "number";
}

export interface StudioItem {
  /** Stable id, unique on the page. Used for pinning and for the drawer list. */
  id: string;
  label: string;
  kind: StudioItemKind;
  layer: StudioLayer;
}

export const VIEW_MODE_STORAGE_KEY = "suspensionlab.studio.viewMode";
export const PINNED_STORAGE_PREFIX = "suspensionlab.studio.pinned.";

/** Minimal storage shape, so callers can pass localStorage or a test double. */
export interface KeyValueStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function isViewMode(value: unknown): value is ViewMode {
  return value === "compact" || value === "full";
}

/** Compact is the default. Anything unrecognised falls back to it. */
export function parseViewMode(raw: string | null | undefined): ViewMode {
  return isViewMode(raw) ? raw : "compact";
}

export function loadViewMode(store: KeyValueStore | null | undefined): ViewMode {
  if (!store) return "compact";
  try {
    return parseViewMode(store.getItem(VIEW_MODE_STORAGE_KEY));
  } catch {
    return "compact";
  }
}

export function saveViewMode(store: KeyValueStore | null | undefined, mode: ViewMode): void {
  if (!store) return;
  try {
    store.setItem(VIEW_MODE_STORAGE_KEY, mode);
  } catch {
    /* private mode or quota: the toggle still works for this session */
  }
}

export function pinnedStorageKey(pageId: string): string {
  return `${PINNED_STORAGE_PREFIX}${pageId}`;
}

export function parsePinned(raw: string | null | undefined): string[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((v): v is string => typeof v === "string");
  } catch {
    return [];
  }
}

export function loadPinned(store: KeyValueStore | null | undefined, pageId: string): string[] {
  if (!store) return [];
  try {
    return parsePinned(store.getItem(pinnedStorageKey(pageId)));
  } catch {
    return [];
  }
}

export function savePinned(store: KeyValueStore | null | undefined, pageId: string, pinned: string[]): void {
  if (!store) return;
  try {
    store.setItem(pinnedStorageKey(pageId), JSON.stringify(pinned));
  } catch {
    /* see saveViewMode */
  }
}

/** Pinning is a toggle. Order is preserved so the cockpit does not jump about. */
export function togglePin(pinned: readonly string[], id: string): string[] {
  return pinned.includes(id) ? pinned.filter((p) => p !== id) : [...pinned, id];
}

export function isPinned(pinned: readonly string[], id: string): boolean {
  return pinned.includes(id);
}

/**
 * Panels shown in the grid. Full data shows every panel. Compact shows the pinned ones,
 * and if nothing is pinned it shows the first panel so the page is never blank.
 */
export function visiblePanelIds(
  mode: ViewMode,
  panels: readonly StudioItem[],
  pinned: readonly string[],
): string[] {
  const panelIds = panels.map((p) => p.id);
  if (mode === "full") return panelIds;
  const pinnedPanels = panelIds.filter((id) => pinned.includes(id));
  if (pinnedPanels.length > 0) return pinnedPanels;
  return panelIds.slice(0, 1);
}

/** Panels that exist but are not on screen, shown as chips so nothing looks deleted. */
export function hiddenPanelIds(
  mode: ViewMode,
  panels: readonly StudioItem[],
  pinned: readonly string[],
): string[] {
  const shown = new Set(visiblePanelIds(mode, panels, pinned));
  return panels.map((p) => p.id).filter((id) => !shown.has(id));
}

/** Numbers in the cockpit: the four headline numbers plus anything pinned. */
export function cockpitNumberIds(
  numbers: readonly StudioItem[],
  pinned: readonly string[],
  limit = 4,
): string[] {
  const ids = numbers.map((n) => n.id);
  const pinnedNumbers = ids.filter((id) => pinned.includes(id));
  const rest = ids.filter((id) => !pinned.includes(id));
  // The default headline numbers keep their place and a pinned number is added on top,
  // so pinning never costs a number that was already in the cockpit.
  return [...pinnedNumbers, ...rest].slice(0, limit + pinnedNumbers.length);
}

export interface InventoryGroup {
  layer: StudioLayer;
  title: string;
  items: StudioItem[];
}

export const LAYER_TITLES: Record<StudioLayer, string> = {
  1: "Cockpit",
  2: "Panels",
  3: "Details",
};

/** The drawer: every item on the page, grouped by the layer it lives in. */
export function buildInventory(items: readonly StudioItem[]): InventoryGroup[] {
  return ([1, 2, 3] as StudioLayer[])
    .map((layer) => ({
      layer,
      title: LAYER_TITLES[layer],
      items: items.filter((item) => item.layer === layer),
    }))
    .filter((group) => group.items.length > 0);
}

/**
 * Guard used by the inventory checklist: every item declared for a page must appear in
 * exactly one layer, and ids must be unique. Returns the problems, empty means clean.
 */
export function validateInventory(items: readonly StudioItem[]): string[] {
  const problems: string[] = [];
  const seen = new Set<string>();
  for (const item of items) {
    if (seen.has(item.id)) problems.push(`duplicate id: ${item.id}`);
    seen.add(item.id);
    if (![1, 2, 3].includes(item.layer)) problems.push(`bad layer for ${item.id}: ${item.layer}`);
    if (!item.label.trim()) problems.push(`empty label for ${item.id}`);
  }
  return problems;
}

/**
 * What the panel grid shows, and what is only named in the chips row.
 *
 * Full data shows every panel. Compact shows the pinned panels plus the one the user is
 * looking at, so the tab strip keeps working in Compact and a pinned panel never
 * disappears when another is selected. Every panel stays mounted either way; this only
 * decides which ones get the hidden class.
 */
export interface PanelVisibility {
  shown: string[];
  hidden: string[];
}

export function panelVisibility(
  mode: ViewMode,
  panels: readonly StudioItem[],
  pinned: readonly string[],
  activeId?: string | null,
): PanelVisibility {
  const ids = panels.map((p) => p.id);
  if (mode === "full") return { shown: ids, hidden: [] };
  const keep = new Set<string>();
  if (activeId && ids.includes(activeId)) keep.add(activeId);
  for (const id of ids) if (pinned.includes(id)) keep.add(id);
  let shown = ids.filter((id) => keep.has(id));
  // Nothing pinned and no active panel: fall back to the first panel, never a blank page.
  if (shown.length === 0) shown = visiblePanelIds(mode, panels, pinned);
  const shownSet = new Set(shown);
  return { shown, hidden: ids.filter((id) => !shownSet.has(id)) };
}

/** One panel's class: mounted always, on screen only when the layer model says so. */
export function panelClassName(visibility: PanelVisibility, id: string): string {
  return visibility.shown.includes(id) ? "" : "hidden";
}

/** One of the four numbers in the cockpit card. Shared so cards and pages agree on the shape. */
export type CockpitTone = "ok" | "warn" | "bad" | "plain";

export interface CockpitNumber {
  id: string;
  label: string;
  value: string;
  unit?: string;
  hint?: string;
  /** Where the number came from, when the page can say. Omitted means unlabelled. */
  provenance?: import("../../lib/numberProvenance").NumberProvenance;
  /** The sentence behind the badge, shown on hover. */
  provenanceReason?: string;
  /** ok paints it signal green, warn amber, bad red, plain white. Defaults to ok. */
  tone?: CockpitTone;
}
