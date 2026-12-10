import { describe, it, expect } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

// The files this guard exists to protect. ReportClient moved out of the [token]
// route when the studio became a static export: a static site cannot render a
// dynamic segment, so /report/shared/page.tsx reads the token the API injects.
// When a file moves again, the missing-file check below fails by name instead of
// leaving this list quietly asserting nothing.
const FILES = [
  "app/report/page.tsx",
  "app/report/ReportClient.tsx",
  "app/report/shared/page.tsx",
];
const INVENTED = ["CAR-07", "SPA-FRANCORCHAMPS", "TIRE-MF52-COMPOUND-SOFT", "TELEMETRY-SYNC-Q2", "REV-01", "DOC-2026-SL-0001"];

describe("report provenance is never invented", () => {
  for (const f of FILES) {
    it(`${f} carries no fallback car, track, tyre, telemetry or document id`, () => {
      const path = join(__dirname, "..", f);
      // Explicit, named failure. A readFileSync throw would also fail, but it
      // reads as an I/O error; this says which path to fix in the list.
      if (!existsSync(path)) {
        throw new Error(
          `reportProvenanceHonesty: ${f} does not exist (looked for ${path}). ` +
            "The file moved or was deleted - update FILES to the path that now holds it. " +
            "Do not delete the entry: an unlisted file is unprotected.",
        );
      }
      const src = readFileSync(path, "utf-8");
      for (const v of INVENTED) expect(src).not.toContain(v);
    });
  }
});
