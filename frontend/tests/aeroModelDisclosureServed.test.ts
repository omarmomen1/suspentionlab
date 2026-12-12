/**
 * The aero disclosure was written as a repository document and nothing in the product served it, so
 * a reader of the product never met the sentence that says what the aero numbers are built on.
 *
 * These tests pin three things: the page serves the document's own words rather than a paraphrase,
 * the copy it serves cannot drift from the document (byte-identical, checked here), and the renderer
 * turns the document's structure into structure instead of one wall of text.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));

import MarkdownDoc from "../components/docs/MarkdownDoc";
import AeroModelDisclosurePage from "../app/docs/aero-model/page";

const root = path.resolve(import.meta.dirname, "..");
const DOC = path.resolve(root, "..", "docs", "phase3h_aero_model_disclosure.md");
const COPY = path.join(root, "content", "aero-model-disclosure.md");

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

describe("the aero model disclosure is served by the product", () => {
  it("serves a byte-identical copy of the repository document", () => {
    const doc = fs.readFileSync(DOC);
    const copy = fs.readFileSync(COPY);
    expect(copy.equals(doc), "content/aero-model-disclosure.md has drifted from docs/phase3h_aero_model_disclosure.md").toBe(true);
  });

  it("prints the document's own sentences, not a summary of them", () => {
    const shown = text(renderToStaticMarkup(React.createElement(AeroModelDisclosurePage)));
    // Section 1, section 3 and section 4 - the load-bearing claims, quoted from the document.
    expect(shown).toContain("There is no measured map");
    expect(shown).toContain("These are assumed sensitivities, not measurements.");
    expect(shown).toContain("The static ride heights are assumptions.");
    expect(shown).toContain(
      "No output of this run may be described as validated, certified or wind-tunnel-backed aerodynamics.",
    );
  });

  it("keeps the code citations the document was checked against", () => {
    const shown = text(renderToStaticMarkup(React.createElement(AeroModelDisclosurePage)));
    expect(shown).toContain("suspension_aero_coupling.py:312-332");
    expect(shown).toContain("dynamic_lap_sim.py:670-671");
  });

  it("gives the reader a way back to the documentation", () => {
    const html = renderToStaticMarkup(React.createElement(AeroModelDisclosurePage));
    expect(html).toContain('href="/docs"');
  });

  it("renders structure rather than one paragraph", () => {
    const html = renderToStaticMarkup(
      React.createElement(MarkdownDoc, {
        source: "# Title\n\nOne line.\n\n## Section\n\n- first\n- second\n\nA `code` span and **bold**.",
      }),
    );
    expect(html).toContain("<h1");
    expect(html).toContain("<h2");
    expect(html.match(/<li/g)?.length).toBe(2);
    expect(html).toContain("<code");
    expect(html).toContain("<strong");
    expect(text(html)).toContain("A code span and bold.");
  });
});

describe("the lap-sim page says which aero model it runs", () => {
  /**
   * The lap-sim page cannot be rendered in a unit test without the whole solver harness, so this
   * checks the copy where it lives. The point is not the wording: it is that a page showing
   * downforce and balance carries a sentence saying its aero is a constant CL/CD pair with
   * ride-height sensitivity off, so nobody reads those figures as the ride-height-coupled map.
   */
  it("carries the sentence next to the result banners", () => {
    const page = fs.readFileSync(path.join(root, "app", "lap-sim", "page.tsx"), "utf8");
    expect(page).toContain('data-testid="lapsim-aero-model-note"');
    expect(page).toContain("one constant CL/CD pair with ride-height sensitivity off by default");
    expect(page).toContain("Downforce here does not follow ride height");
    expect(page).toContain("no\n              figure on this page comes from the ride-height-coupled map");
  });
});
