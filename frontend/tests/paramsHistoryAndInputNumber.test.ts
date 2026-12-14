import { describe, expect, it } from "vitest";
import {
  canRedo,
  canUndo,
  createHistory,
  currentValue,
  HISTORY_LIMIT,
  pushHistory,
  redoHistory,
  replaceHistory,
  undoHistory,
} from "../lib/paramsHistory";
import { formatInputNumber } from "../lib/inputNumber";

describe("params history", () => {
  it("has nothing to undo or redo until the value changes", () => {
    const h = createHistory({ k_s: 25000 });
    expect(canUndo(h)).toBe(false);
    expect(canRedo(h)).toBe(false);
    expect(undoHistory(h)).toBe(h);
    expect(redoHistory(h)).toBe(h);
  });

  it("steps back to the previous value and forward again", () => {
    let h = createHistory({ k_s: 25000 });
    h = pushHistory(h, { k_s: 40000 });
    expect(currentValue(h)).toEqual({ k_s: 40000 });
    expect(canUndo(h)).toBe(true);

    h = undoHistory(h);
    expect(currentValue(h)).toEqual({ k_s: 25000 });
    expect(canRedo(h)).toBe(true);

    h = redoHistory(h);
    expect(currentValue(h)).toEqual({ k_s: 40000 });
  });

  it("does not record a step for a value that did not change", () => {
    let h = createHistory({ k_s: 25000 });
    h = pushHistory(h, { k_s: 25000 });
    expect(canUndo(h)).toBe(false);
    expect(h.stack.length).toBe(1);
  });

  it("drops the redo path once a new value is entered after an undo", () => {
    let h = createHistory({ k_s: 25000 });
    h = pushHistory(h, { k_s: 40000 });
    h = pushHistory(h, { k_s: 50000 });
    h = undoHistory(h); // back to 40000
    h = pushHistory(h, { k_s: 30000 });
    expect(currentValue(h)).toEqual({ k_s: 30000 });
    expect(canRedo(h)).toBe(false);
  });

  it("keeps the stack bounded", () => {
    let h = createHistory({ k_s: 0 });
    for (let i = 1; i <= HISTORY_LIMIT + 20; i++) h = pushHistory(h, { k_s: i });
    expect(h.stack.length).toBe(HISTORY_LIMIT);
    expect(currentValue(h)).toEqual({ k_s: HISTORY_LIMIT + 20 });
  });

  it("replaces the value at the cursor without adding a step", () => {
    let h = createHistory({ k_s: 25000 });
    h = pushHistory(h, { k_s: 40000 });
    h = replaceHistory(h, { k_s: 41000 });
    expect(currentValue(h)).toEqual({ k_s: 41000 });
    expect(h.stack.length).toBe(2);
  });
});

describe("input number formatting", () => {
  it("shows the short number for a float32 round trip", () => {
    // 0.85 as a float32 is 0.8500000238418579.
    expect(formatInputNumber(0.8500000238418579)).toBe("0.85");
    expect(formatInputNumber(25000.000000000004)).toBe("25000");
  });

  it("keeps a value the user actually typed", () => {
    expect(formatInputNumber(1.2345678)).toBe("1.2345678");
    expect(formatInputNumber(0.86)).toBe("0.86");
    expect(formatInputNumber(12345.678)).toBe("12345.678");
  });

  it("passes through values that are not finite", () => {
    expect(formatInputNumber(Number.NaN)).toBe("NaN");
    expect(formatInputNumber(Number.POSITIVE_INFINITY)).toBe("Infinity");
  });
});
