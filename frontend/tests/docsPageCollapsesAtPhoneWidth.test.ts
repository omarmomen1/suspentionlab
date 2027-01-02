/**
 * /docs has to be readable on a phone.
 *
 * At 390 px the page was a two-column flex with a fixed 48-unit sidebar, so the content column
 * measured 102 px and the five-column reference table (499 px wide) sat inside a wrapper with
 * overflow-x hidden. The document did not scroll horizontally either, so the clipped columns
 * could not be reached at all: measured on the deployed build on 2 January, scrollWidth 390
 * against clientWidth 390 with the table's own wrapper at 100 px.
 *
 * This test reads the page's markup rather than its rendering, so it can only hold the shape of
 * the fix: one column below the desktop breakpoint, and a table container that scrolls instead of
 * clipping. The rendered check is the audit pass at both widths.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const source = readFileSync(join(process.cwd(), "app/docs/page.tsx"), "utf8");

describe("/docs at phone width", () => {
  it("stacks the sidebar above the content below the desktop breakpoint", () => {
    expect(source).toMatch(/flex flex-col gap-8 lg:flex-row/);
    expect(source).not.toMatch(/className="max-w-6xl mx-auto px-6 py-12 flex gap-12"/);
  });

  it("gives the sidebar its width only from the desktop breakpoint up", () => {
    expect(source).toMatch(/w-full shrink-0 lg:w-48/);
    expect(source).not.toMatch(/className="w-48 shrink-0 sticky top-16 self-start"/);
  });

  it("lets the reference table scroll in its own container instead of clipping it", () => {
    expect(source).toMatch(/overflow-x-auto rounded-xl border/);
    expect(source).toMatch(/min-w-\[560px\]/);
    expect(source).not.toMatch(/overflow-hidden rounded-xl border border-\[#1e1e1e\]">\s*<table/);
  });
});
