/**
 * tests/quarterCarStaleMarkerPage.test.ts
 *
 * Reads the page and the two surfaces as source. Both doors into this state (the SimHistory
 * "Load" and the Garage ?load=<id> deep link) end in the same params + results state, so the
 * marker is decided once and each surface reads that decision. If a surface stops reading it,
 * that surface goes back to showing an earlier run's numbers as the car on screen.
 */

import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");

const page = read("../app/quarter-car/page.tsx");
const rail = read("../components/v2/VerdictRail.tsx");
const ribbon = read("../components/quarter-car/KPIRibbon.tsx");

describe("/quarter-car marks numbers that belong to an earlier run", () => {
  it("decides staleness in one place, from the hook's flag and the run's own inputs", () => {
    expect(page.match(/staleReason\(/g)?.length).toBe(1);
    // The hook marks its lastValidResult fallback isHistorical; nothing read it before this.
    expect(page).toContain("isHistorical: Boolean((results as any)?.isHistorical)");
    // The inputs the run was solved with are the snapshot, not the live params.
    expect(page).toContain("current: params, run: simParams");
  });

  it("puts the sentence at the top of the results", () => {
    expect(page).toContain("<StaleRunNotice reason={stale} />");
    const notice = page.indexOf("<StaleRunNotice reason={stale} />");
    expect(notice).toBeGreaterThan(page.indexOf("<ModelValidity report={validity} />") - 400);
    expect(notice).toBeLessThan(page.indexOf("<ModelValidity report={validity} />"));
  });

  it("reaches the verdict rail, the KPI cards and the plots", () => {
    expect(page.match(/stale=\{Boolean\(stale\)\}/g)?.length).toBe(2);
    expect(page).toContain("<StaleRunChip />");
    expect(rail).toContain("stale");
    expect(rail).toContain("<StaleRunChip />");
    expect(ribbon).toContain('data-testid="kpi-ribbon-stale"');
  });

  it("labels without moving anything: no number, colour or order changes", () => {
    // The marker adds text and an overlay chip. It must not reach into a value, a status colour
    // or the order of the blocks it marks.
    for (const src of [rail, ribbon]) {
      expect(src).not.toMatch(/stale\s*\?\s*["'`][\d.]+/);
      expect(src).not.toMatch(/status=\{stale/);
    }
  });
});
