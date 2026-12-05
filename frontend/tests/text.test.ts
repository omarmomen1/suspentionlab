import { describe, expect, it } from "vitest";

import { middleTruncate } from "../lib/text";

/**
 * The status bar keeps both ends of an identifier and drops the middle. This was
 * checked by reading the slice calls out of the source; it now checks the
 * behaviour, so the function can be rewritten as long as it still does its job.
 */
describe("middleTruncate", () => {
  it("keeps the head and the tail and marks the cut in the middle", () => {
    const out = middleTruncate("Porsche 911 GT3 R — Rear ARB Stiff Test 3", 24);
    expect(out).toHaveLength(24);
    expect(out).toContain("…");
    expect(out.startsWith("Porsche")).toBe(true);
    expect(out.endsWith("Test 3")).toBe(true);
  });

  it("tells two identifiers apart that end truncation would merge", () => {
    const a = middleTruncate("Porsche 911 GT3 R — Rear ARB Stiff Test 3", 24);
    const b = middleTruncate("Porsche 911 GT3 R — Rear ARB Stiff Test 4", 24);
    expect(a).not.toBe(b);
  });

  it("leaves a value that already fits alone", () => {
    expect(middleTruncate("GT3-R", 32)).toBe("GT3-R");
    expect(middleTruncate("x".repeat(32), 32)).toBe("x".repeat(32));
  });

  it("trims surrounding whitespace before deciding", () => {
    expect(middleTruncate("  GT3-R  ", 32)).toBe("GT3-R");
  });

  it("never returns more than the maximum it was given", () => {
    for (const max of [4, 8, 12, 24, 40]) {
      expect(middleTruncate("a".repeat(120), max).length).toBeLessThanOrEqual(max);
    }
  });

  it("survives an empty or missing value", () => {
    expect(middleTruncate("", 10)).toBe("");
    expect(middleTruncate(undefined as unknown as string, 10)).toBe("");
  });
});
