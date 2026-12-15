import { describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("../components/PlanGate", () => ({
  default: ({ children }: { children: React.ReactNode }) => React.createElement(React.Fragment, null, children),
}));

import PDFExport from "../components/PDFExport";

/**
 * DataExport got the in-flight-solve guard on the three ride studios; PDFExport
 * did not, so a press during a solve still produced a document. These pin the
 * same two properties: the PDF button is closed while a solve runs, and the
 * handler refuses before it builds anything when it is reached another way.
 */

const WHY = "A solve is running. The export opens when it finishes.";
const PAGES = ["app/quarter-car/page.tsx", "app/full-car/page.tsx", "app/half-car/page.tsx"];

const read = (rel: string) => fs.readFileSync(path.join(__dirname, "..", rel), "utf8");

function pdfExportElement(page: string): string {
  const match = page.match(/<PDFExport[\s\S]*?\/>/);
  expect(match, "no <PDFExport ... /> element found").not.toBeNull();
  return match![0];
}

describe("the PDF export is closed while a solve runs", () => {
  it("renders disabled with the reason on it", () => {
    const html = renderToStaticMarkup(
      React.createElement(PDFExport, {
        report: { hasRun: false, sections: [], provenance: [], subject: "x", title: "x" } as any,
        disabled: true,
        disabledReason: WHY,
      })
    );
    expect(html).toContain('disabled=""');
    expect(html).toContain(WHY);
  });

  it("renders enabled when nothing is running", () => {
    const html = renderToStaticMarkup(
      React.createElement(PDFExport, {
        report: { hasRun: false, sections: [], provenance: [], subject: "x", title: "x" } as any,
        disabled: false,
      })
    );
    expect(html).not.toContain('disabled=""');
  });

  it("refuses before it builds any document", () => {
    const src = read("components/PDFExport.tsx");
    const body = src.slice(src.indexOf("const handleExport = useCallback"));
    const guard = body.indexOf("if (disabled)");
    expect(guard, "no disabled guard in handleExport").toBeGreaterThan(-1);
    for (const build of ["buildReport(", "deliverFile(", "fetchDecisionReport(", "legacyReport("]) {
      const at = body.indexOf(build);
      expect(at, `${build} not found in handleExport`).toBeGreaterThan(-1);
      expect(guard, `${build} runs before the disabled guard`).toBeLessThan(at);
    }
    // And nothing asynchronous can start before the guard: the first await in the handler
    // comes after it, so no build or delivery path can be entered while a run is in flight.
    const firstAwait = body.indexOf("await ");
    expect(firstAwait, "no await in handleExport").toBeGreaterThan(-1);
    expect(guard, "the first await runs before the disabled guard").toBeLessThan(firstAwait);
  });
});

describe("the three ride studios wire the guard", () => {
  for (const rel of PAGES) {
    it(`${rel} closes the PDF export while the solve is in flight`, () => {
      const element = pdfExportElement(read(rel));
      expect(element, rel).toContain("disabled={isRunning}");
      expect(element, rel).toContain("disabledReason=");
    });
  }
});
