import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

import { ReferenceCircuitDisclosure } from "../components/sim/ReferenceCircuitDisclosure";
import { REFERENCE_GEOMETRY_DISCLOSURE } from "../lib/referenceCircuitGeometry";

(globalThis as any).React = React;

const FRONTEND_ROOT = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(FRONTEND_ROOT, rel), "utf8");

function visibleText(markup: string): string {
  return markup
    .replace(/&#x27;/g, "'")
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

describe("reference-circuit geometry disclosure", () => {
  it("says the circuit is a geometry we built, not a surveyed centreline", () => {
    const text = visibleText(
      renderToStaticMarkup(
        React.createElement(ReferenceCircuitDisclosure, { testId: "x" })
      )
    );

    expect(text).toMatch(/reference geometries built for comparison/i);
    expect(text).toMatch(/not surveyed centrelines/i);
  });

  it("says a lap time from these circuits is not comparable to the real one", () => {
    expect(visibleText(REFERENCE_GEOMETRY_DISCLOSURE)).toMatch(
      /lap times from them are not comparable to the real circuit/i
    );
  });

  it("carries the sentence as the visible text, not as a title or a details block", () => {
    const markup = renderToStaticMarkup(
      React.createElement(ReferenceCircuitDisclosure, {
        testId: "lapsim-reference-geometry-disclosure",
      })
    );

    // The words are in the element's own text, which is what a reader sees without hovering.
    expect(markup).not.toContain("title=");
    expect(markup).not.toContain("<details");
    expect(markup).toContain('data-testid="lapsim-reference-geometry-disclosure"');
    expect(visibleText(markup)).toContain(
      visibleText(REFERENCE_GEOMETRY_DISCLOSURE)
    );
  });

  it("is rendered in the panel header where a reader meets the circuit", () => {
    const source = read("components/apexsim/CircuitMapPanel.tsx");

    const titleAt = source.indexOf("{geometry.trackName}");
    const disclosureAt = source.indexOf("<ReferenceCircuitDisclosure");
    expect(titleAt).toBeGreaterThan(-1);
    // Beside the circuit name and its DERIVED chip, under the scrub line.
    expect(disclosureAt).toBeGreaterThan(titleAt);
    expect(disclosureAt).toBeLessThan(source.indexOf("data-testid=\"circuit-map-panel\"") + 10000);
    expect(source).toContain('testId="apexsim-reference-geometry-disclosure"');
  });

  it("does not sit behind the inputs drawer, where a lap can be run without meeting it", () => {
    const rail = read("components/apexsim/SetupControlRail.tsx");
    // The rail is the Studio's inputs drawer. It shows the circuit select; it does not carry the
    // sentence, so the one copy a reader meets is the one that is always on screen.
    expect(rail).not.toContain("ReferenceCircuitDisclosure");
  });

  it("is written once, so a second copy cannot drift from the first", () => {
    const panel = read("components/apexsim/CircuitMapPanel.tsx");

    // The sentence lives in lib/referenceCircuitGeometry and is imported; no surface spells it out.
    expect(panel).not.toContain("not surveyed centrelines");
    expect(panel).toContain("ReferenceCircuitDisclosure");
    expect(read("lib/referenceCircuitGeometry.ts")).toContain("not surveyed centrelines");
  });
});
