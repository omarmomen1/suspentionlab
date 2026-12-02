import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const FILES = ["app/report/page.tsx", "app/report/[token]/ReportClient.tsx"];
const INVENTED = ["CAR-07", "SPA-FRANCORCHAMPS", "TIRE-MF52-COMPOUND-SOFT", "TELEMETRY-SYNC-Q2", "REV-01", "DOC-2026-SL-0001"];

describe("report provenance is never invented", () => {
  for (const f of FILES) {
    it(`${f} carries no fallback car, track, tyre, telemetry or document id`, () => {
      const src = readFileSync(join(__dirname, "..", f), "utf-8");
      for (const v of INVENTED) expect(src).not.toContain(v);
    });
  }
});
