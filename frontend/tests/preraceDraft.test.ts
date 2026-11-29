import { describe, it, expect } from "vitest";
import { clearDraft, EMPTY_DRAFT, isEmptyDraft, loadDraft, PRERACE_DRAFT_KEY, saveDraft } from "../lib/preraceDraft";

function mem(initial: Record<string, string> = {}) {
  const m = { ...initial };
  return {
    m,
    getItem: (k: string) => (k in m ? m[k] : null),
    setItem: (k: string, v: string) => { m[k] = v; },
    removeItem: (k: string) => { delete m[k]; },
  };
}

describe("pre-race draft", () => {
  it("round-trips what the engineer typed", () => {
    const s = mem();
    const d = { ...EMPTY_DRAFT, baseLaps: "130.9, 131.0", setupText: "arb_front, N/m, 45000, 46000" };
    expect(saveDraft(s, d)).toBe(true);
    expect(loadDraft(s)).toEqual(d);
  });
  it("clears", () => {
    const s = mem();
    saveDraft(s, { ...EMPTY_DRAFT, baseLaps: "1" });
    clearDraft(s);
    expect(loadDraft(s)).toBeNull();
  });
  it("ignores corrupt, hostile or oversized stored data", () => {
    expect(loadDraft(mem({ [PRERACE_DRAFT_KEY]: "{not json" }))).toBeNull();
    expect(loadDraft(mem({ [PRERACE_DRAFT_KEY]: JSON.stringify({ baseSource: "HACK" }) }))).toBeNull();
    expect(loadDraft(mem({ [PRERACE_DRAFT_KEY]: JSON.stringify({ baseLaps: 5 }) }))).toBeNull();
    expect(loadDraft(mem({ [PRERACE_DRAFT_KEY]: JSON.stringify({ baseLaps: "x".repeat(20001) }) }))).toBeNull();
  });
  it("works without storage and when storage throws", () => {
    expect(loadDraft(null)).toBeNull();
    expect(saveDraft(null, EMPTY_DRAFT)).toBe(false);
    const bad = { getItem: () => { throw new Error("denied"); }, setItem: () => { throw new Error("full"); }, removeItem: () => { throw new Error("x"); } };
    expect(loadDraft(bad)).toBeNull();
    expect(saveDraft(bad, EMPTY_DRAFT)).toBe(false);
    expect(() => clearDraft(bad)).not.toThrow();
  });
  it("an untouched form counts as empty (nothing is saved)", () => {
    expect(isEmptyDraft(EMPTY_DRAFT)).toBe(true);
    expect(isEmptyDraft({ ...EMPTY_DRAFT, candLaps: "1" })).toBe(false);
  });
  it("never uses the auth token keys", () => {
    expect(PRERACE_DRAFT_KEY).not.toMatch(/token|user/);
  });
});
