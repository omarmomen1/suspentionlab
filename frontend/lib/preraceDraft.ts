// Browser-only draft of the pre-race form. Holds what the engineer typed (labels,
// lap times, setup lines). No tokens, no server copy. Clearable in the UI.
export const PRERACE_DRAFT_KEY = "sl_prerace_draft_v1";

export type PreRaceDraft = {
  baseLabel: string; candLabel: string;
  baseSource: string; candSource: string;
  baseLaps: string; candLaps: string;
  setupText: string; sensText: string;
};

export const EMPTY_DRAFT: PreRaceDraft = {
  baseLabel: "FP1", candLabel: "FP2", baseSource: "LOGGED", candSource: "LOGGED",
  baseLaps: "", candLaps: "", setupText: "", sensText: "",
};

type StorageLike = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const SOURCES = new Set(["LOGGED", "PREDICTION"]);
const MAX_FIELD = 20000;

function clean(raw: unknown): PreRaceDraft | null {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const out: PreRaceDraft = { ...EMPTY_DRAFT };
  for (const k of Object.keys(EMPTY_DRAFT) as (keyof PreRaceDraft)[]) {
    const v = r[k];
    if (v === undefined) continue;
    if (typeof v !== "string" || v.length > MAX_FIELD) return null;
    out[k] = v;
  }
  if (!SOURCES.has(out.baseSource) || !SOURCES.has(out.candSource)) return null;
  return out;
}

export function loadDraft(storage: StorageLike | null): PreRaceDraft | null {
  if (!storage) return null;
  try {
    const text = storage.getItem(PRERACE_DRAFT_KEY);
    return text ? clean(JSON.parse(text)) : null;
  } catch {
    return null;
  }
}

export function saveDraft(storage: StorageLike | null, draft: PreRaceDraft): boolean {
  if (!storage) return false;
  try {
    storage.setItem(PRERACE_DRAFT_KEY, JSON.stringify(draft));
    return true;
  } catch {
    return false;
  }
}

export function clearDraft(storage: StorageLike | null): void {
  try { storage?.removeItem(PRERACE_DRAFT_KEY); } catch { /* ignore */ }
}

export function isEmptyDraft(d: PreRaceDraft): boolean {
  return (Object.keys(EMPTY_DRAFT) as (keyof PreRaceDraft)[]).every((k) => d[k] === EMPTY_DRAFT[k]);
}
