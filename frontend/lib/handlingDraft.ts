/**
 * lib/handlingDraft.ts — what the handling page keeps between visits, and what it says when it
 * changes a value under the reader.
 *
 * Two defects, one module. Values typed into the handling inputs were lost on reload and on a
 * navigation away and back, because nothing was stored; and the page seeded mass, CG height and
 * track widths from the workspace vehicle on mount without saying that it had replaced what was
 * already on screen.
 *
 * The store is `localStorage`, per browser, under one versioned key. The alternative was a saved
 * draft on the account, which would survive a different machine but needs a write endpoint and a
 * save affordance before it is worth anything; this is the smallest thing that makes a typed value
 * survive a reload and come back after a navigation.
 *
 * The seed rule: a field the reader typed is theirs. The workspace vehicle fills the fields they
 * have not touched, and the page says which of the two happened to which field.
 */

export const HANDLING_DRAFT_KEY = "suspensionlab:handling:draft:v1";

export interface HandlingDraft {
  /** The values to restore, keyed by the page's parameter names. */
  params: Record<string, unknown>;
  /** The fields the reader typed. A vehicle seed never overwrites one of these. */
  edited: string[];
  saved_at: string;
}

interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** The browser's storage, or null where there is none (server render, private mode, tests). */
export function browserStorage(): StorageLike | null {
  try {
    if (typeof window === "undefined" || !window.localStorage) return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadHandlingDraft(storage: StorageLike | null | undefined): HandlingDraft | null {
  if (!storage) return null;
  let raw: string | null = null;
  try {
    raw = storage.getItem(HANDLING_DRAFT_KEY);
  } catch {
    return null;
  }
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    const params = (parsed as { params?: unknown }).params;
    if (!params || typeof params !== "object" || Array.isArray(params)) return null;
    const edited = (parsed as { edited?: unknown }).edited;
    return {
      params: params as Record<string, unknown>,
      edited: Array.isArray(edited) ? edited.filter((k): k is string => typeof k === "string") : [],
      saved_at: typeof (parsed as { saved_at?: unknown }).saved_at === "string" ? (parsed as { saved_at: string }).saved_at : "",
    };
  } catch {
    return null;
  }
}

export function saveHandlingDraft(
  storage: StorageLike | null | undefined,
  params: Record<string, unknown>,
  edited: string[],
  now: Date = new Date(),
): void {
  if (!storage) return;
  try {
    storage.setItem(HANDLING_DRAFT_KEY, JSON.stringify({ params, edited, saved_at: now.toISOString() }));
  } catch {
    // A full or blocked store is not worth a broken page: the values stay live in memory.
  }
}

export function clearHandlingDraft(storage: StorageLike | null | undefined): void {
  if (!storage) return;
  try {
    storage.removeItem(HANDLING_DRAFT_KEY);
  } catch {
    // Nothing to do: a store that cannot be written cannot be cleared either.
  }
}

/** One field a vehicle can supply, in the page's own words. */
export interface VehicleSeedField {
  key: string;
  label: string;
  unit: string;
  value: number;
}

export interface SeedChange {
  key: string;
  label: string;
  unit: string;
  from: number;
  to: number;
}

export interface VehicleSeedResult {
  params: Record<string, unknown>;
  /** Fields the vehicle changed, with both values, for the sentence the page shows. */
  changed: SeedChange[];
  /** Fields the reader had typed, kept, with the vehicle's figure for the same sentence. */
  kept: SeedChange[];
}

/**
 * Apply a vehicle's fields to the page's parameters, leaving anything the reader typed alone.
 *
 * A field whose value would not actually change is reported as neither changed nor kept: the page
 * should not claim to have set a number that was already there.
 */
export function applyVehicleSeed(
  params: Record<string, unknown>,
  edited: string[],
  fields: VehicleSeedField[],
): VehicleSeedResult {
  const typed = new Set(edited);
  const next = { ...params };
  const changed: SeedChange[] = [];
  const kept: SeedChange[] = [];
  for (const field of fields) {
    if (typeof field.value !== "number" || !Number.isFinite(field.value)) continue;
    const current = params[field.key];
    const currentNumber = typeof current === "number" && Number.isFinite(current) ? current : null;
    if (typed.has(field.key)) {
      if (currentNumber !== null && currentNumber !== field.value) {
        kept.push({ key: field.key, label: field.label, unit: field.unit, from: field.value, to: currentNumber });
      }
      continue;
    }
    if (currentNumber === field.value) continue;
    next[field.key] = field.value;
    changed.push({
      key: field.key,
      label: field.label,
      unit: field.unit,
      from: currentNumber ?? Number.NaN,
      to: field.value,
    });
  }
  return { params: next, changed, kept };
}

const fmt = (value: number, unit: string): string => {
  if (!Number.isFinite(value)) return "—";
  const rounded = Math.abs(value) >= 100 ? value.toFixed(0) : value.toFixed(2).replace(/0$/, "");
  return `${rounded} ${unit}`;
};

const listOf = (items: SeedChange[]): string => {
  const names = items.map((c) => `${c.label} (${fmt(c.to, c.unit)})`);
  if (names.length === 1) return names[0];
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
};

/**
 * The sentence the page shows after seeding. One line, naming every field it touched and every field
 * it left alone, so a reader can see which of their numbers survived and why.
 */
export function seedNotice(
  vehicleName: string,
  seed: VehicleSeedResult,
  restoredFromDraft: boolean,
): string | null {
  const parts: string[] = [];
  if (restoredFromDraft) parts.push("Your values from your last visit on this browser were restored.");
  if (seed.changed.length > 0) {
    parts.push(`Your vehicle "${vehicleName}" set ${listOf(seed.changed)} when this page opened.`);
  }
  if (seed.kept.length > 0) {
    const kept = seed.kept.map((c) => `${c.label} ${fmt(c.to, c.unit)}`).join(", ");
    const offered = seed.kept.map((c) => fmt(c.from, c.unit)).join(", ");
    parts.push(
      `The same vehicle carries ${offered}, but ${kept} ${seed.kept.length === 1 ? "is" : "are"} what you typed, so ${seed.kept.length === 1 ? "it was" : "they were"} kept.`,
    );
  }
  return parts.length > 0 ? parts.join(" ") : null;
}
