import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { summarizeCornerWarnings } from "../lib/cornerWarnings";

/**
 * GT3 production run: 13 Pareto points, 8 pinned a bound, 5 distinct strings.
 * The page listed 3 distinct lines and said "5 more" (8 minus 3 lines). Those 3
 * lines already describe 6 of the 8 points, so only 2 were undescribed.
 */
const A = "k_s=LOWER(15000.0)";
const B = "k_s=LOWER(15000.0), c=LOWER(900.0)";
const C = "k_s=LOWER(15000.0), c=UPPER(3900.0)";
const D = "c=LOWER(900.0)";
const E = "c=UPPER(3900.0)";

describe("corner warning summary", () => {
  it("counts only points the shown lines do not describe (GT3 production case)", () => {
    const warnings = [B, A, A, A, A, C, D, E];
    const s = summarizeCornerWarnings(warnings, 3);
    expect(s.shown).toEqual([B, A, C]);
    expect(s.total).toBe(8);
    expect(s.remaining).toBe(2);
  });

  it("reports no remainder when the shown lines cover every point", () => {
    expect(summarizeCornerWarnings([A, A, A, B, B], 3).remaining).toBe(0);
  });

  it("with all distinct strings the remainder is total minus shown", () => {
    expect(summarizeCornerWarnings([A, B, C, D, E], 3).remaining).toBe(2);
  });

  it("handles no warnings", () => {
    expect(summarizeCornerWarnings([], 3)).toEqual({ shown: [], remaining: 0, total: 0 });
  });

  it("the page uses the summary, not length minus shown", () => {
    const src = readFileSync(path.join(__dirname, "../app/optimize/page.tsx"), "utf8");
    expect(src).not.toMatch(/cornerWarnings\.length\s*-\s*cornerWarningsShown\.length/);
    expect(src).toMatch(/summarizeCornerWarnings\(/);
  });
});
