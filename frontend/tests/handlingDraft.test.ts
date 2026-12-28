/**
 * The handling page lost everything typed into it on reload, and seeded the workspace vehicle over
 * the top of whatever was on screen without saying so.
 *
 * These tests cover the two halves of the fix: a draft that survives a reload, and a seed that leaves
 * a typed field alone and reports what it did either way.
 */
import { describe, expect, it } from "vitest";

import {
  HANDLING_DRAFT_KEY,
  applyVehicleSeed,
  clearHandlingDraft,
  loadHandlingDraft,
  saveHandlingDraft,
  seedNotice,
} from "../lib/handlingDraft";

function memoryStorage(seed: Record<string, string> = {}) {
  const store = new Map(Object.entries(seed));
  return {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
    dump: () => Object.fromEntries(store),
  };
}

const VEHICLE = [
  { key: "m", label: "mass", unit: "kg", value: 1300 },
  { key: "h_cg", label: "CG height", unit: "m", value: 0.45 },
  { key: "tw_f", label: "front track", unit: "m", value: 1.58 },
];

describe("a value typed into the handling inputs survives a reload", () => {
  it("round-trips the parameters and the fields the reader typed", () => {
    const storage = memoryStorage();
    saveHandlingDraft(storage, { m: 1250, h_cg: 0.38 }, ["m", "h_cg"]);
    const draft = loadHandlingDraft(storage);
    expect(draft?.params).toEqual({ m: 1250, h_cg: 0.38 });
    expect(draft?.edited).toEqual(["m", "h_cg"]);
  });

  it("returns null when nothing has been saved", () => {
    expect(loadHandlingDraft(memoryStorage())).toBeNull();
  });

  it("ignores a stored value it cannot read rather than throwing", () => {
    expect(loadHandlingDraft(memoryStorage({ [HANDLING_DRAFT_KEY]: "{not json" }))).toBeNull();
    expect(loadHandlingDraft(memoryStorage({ [HANDLING_DRAFT_KEY]: '{"params":null}' }))).toBeNull();
    expect(loadHandlingDraft(memoryStorage({ [HANDLING_DRAFT_KEY]: "[]" }))).toBeNull();
  });

  it("clears", () => {
    const storage = memoryStorage();
    saveHandlingDraft(storage, { m: 1250 }, ["m"]);
    clearHandlingDraft(storage);
    expect(loadHandlingDraft(storage)).toBeNull();
  });

  it("does nothing at all without a store", () => {
    expect(() => saveHandlingDraft(null, { m: 1 }, [])).not.toThrow();
    expect(loadHandlingDraft(null)).toBeNull();
    expect(() => clearHandlingDraft(undefined)).not.toThrow();
  });
});

describe("the vehicle seed leaves a typed field alone and says what it did", () => {
  it("fills untouched fields and reports each one", () => {
    const result = applyVehicleSeed({ m: 1200, h_cg: 0.4, tw_f: 1.6 }, [], VEHICLE);
    expect(result.params.m).toBe(1300);
    expect(result.changed.map((c) => c.key)).toEqual(["m", "h_cg", "tw_f"]);
    expect(result.kept).toEqual([]);
    expect(seedNotice("Test GT3", result, false)).toBe(
      'Your vehicle "Test GT3" set mass (1300 kg), CG height (0.45 m) and front track (1.58 m) when this page opened.',
    );
  });

  it("keeps a typed field and names both values", () => {
    const result = applyVehicleSeed({ m: 1250, h_cg: 0.4, tw_f: 1.6 }, ["m"], VEHICLE);
    expect(result.params.m).toBe(1250);
    expect(result.kept).toEqual([{ key: "m", label: "mass", unit: "kg", from: 1300, to: 1250 }]);
    const notice = seedNotice("Test GT3", result, false) ?? "";
    expect(notice).toContain("CG height (0.45 m)");
    expect(notice).toContain("The same vehicle carries 1300 kg, but mass 1250 kg is what you typed, so it was kept.");
  });

  it("does not claim to have set a value that was already there", () => {
    const result = applyVehicleSeed({ m: 1300, h_cg: 0.45, tw_f: 1.58 }, [], VEHICLE);
    expect(result.changed).toEqual([]);
    expect(seedNotice("Test GT3", result, false)).toBeNull();
  });

  it("says the draft was restored", () => {
    const result = applyVehicleSeed({ m: 1200 }, [], []);
    expect(seedNotice("Test GT3", result, true)).toBe(
      "Your values from your last visit on this browser were restored.",
    );
  });

  it("ignores a vehicle field with no usable number", () => {
    const result = applyVehicleSeed({ m: 1200 }, [], [
      { key: "m", label: "mass", unit: "kg", value: Number.NaN },
    ]);
    expect(result.params.m).toBe(1200);
    expect(result.changed).toEqual([]);
  });
});
