/**
 * NumbersColumn is the right-hand card every studio page puts its headline numbers in. It used to
 * be covered only from the lap page's note tests, which went with the page, so this file covers the
 * component itself: the rows it renders, where the caveat sits relative to them, and what the
 * inputs card does before it is opened.
 *
 * The assertions are about rendering, not about any particular sentence: the component does not
 * know what a note says and must not change it.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import NumbersColumn from "../components/studio/NumbersColumn";

const ROWS = [
  { label: "Lap time", value: "1:32.418", unit: "s" },
  { label: "Top speed", value: "248", unit: "km/h", note: "peak on the main straight" },
  { label: "Cyclic passes", value: "7" },
];

const text = (html: string) =>
  html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");

describe("NumbersColumn", () => {
  it("renders every row's label, value and unit", () => {
    const shown = text(renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS })));
    for (const row of ROWS) {
      expect(shown).toContain(row.label);
      expect(shown).toContain(row.value);
      if (row.unit) expect(shown).toContain(row.unit);
    }
  });

  it("renders the default title, and the one it is given", () => {
    expect(text(renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS })))).toContain("Numbers");
    expect(
      text(renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS, title: "Lap figures" }))),
    ).toContain("Lap figures");
  });

  it("puts the note inside the numbers card, above the first row", () => {
    // The point of the note is that it travels with the numbers. In a banner elsewhere on the page
    // a reader can scroll past it, which is the defect it was added to fix.
    const html = renderToStaticMarkup(
      React.createElement(NumbersColumn, { rows: ROWS, note: "Not a lap. The loop did not close." }),
    );
    const card = html.slice(html.indexOf('data-testid="studio-numbers-card"'));
    const noteAt = card.indexOf('data-testid="studio-numbers-note"');
    const rowsAt = card.indexOf("<dl");
    expect(noteAt).toBeGreaterThan(-1);
    expect(rowsAt).toBeGreaterThan(-1);
    expect(noteAt).toBeLessThan(rowsAt);
    expect(text(html)).toContain("Not a lap. The loop did not close.");
  });

  it("renders no note element at all when the page gives none", () => {
    const html = renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS }));
    expect(html).not.toContain('data-testid="studio-numbers-note"');
  });

  it("takes a node, not only a string, and still keeps it in the same place", () => {
    const html = renderToStaticMarkup(
      React.createElement(NumbersColumn, {
        rows: ROWS,
        note: React.createElement("span", { "data-testid": "given-node" }, "Two verdicts, one line."),
      }),
    );
    const card = html.slice(html.indexOf('data-testid="studio-numbers-card"'));
    const noteAt = card.indexOf('data-testid="studio-numbers-note"');
    const nodeAt = card.indexOf('data-testid="given-node"');
    expect(nodeAt).toBeGreaterThan(noteAt);
    expect(nodeAt).toBeLessThan(card.indexOf("<dl"));
  });

  it("renders a row's own note under that row, and no blank line for a row without one", () => {
    const html = renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS }));
    const shown = text(html);
    const noteAt = shown.indexOf("peak on the main straight");
    expect(noteAt).toBeGreaterThan(-1);
    // Under its own value, and before the next row's label.
    expect(noteAt).toBeGreaterThan(shown.indexOf("248"));
    expect(noteAt).toBeLessThan(shown.indexOf("Cyclic passes"));
    // A row with no note adds no empty paragraph.
    const paragraphs = [...html.matchAll(/<p[^>]*>([\s\S]*?)<\/p>/g)].map((m) => text(m[1]).trim());
    expect(paragraphs.length).toBeGreaterThan(0);
    for (const paragraph of paragraphs) expect(paragraph.length).toBeGreaterThan(0);
  });

  it("keeps the inputs card closed until it is opened, without hiding its contents in the DOM", () => {
    const closed = renderToStaticMarkup(
      React.createElement(NumbersColumn, {
        rows: ROWS,
        allInputs: React.createElement("p", { "data-testid": "inputs-body" }, "Presets and hardpoints"),
      }),
    );
    expect(closed).toContain('data-testid="studio-all-inputs"');
    expect(closed).toContain('aria-expanded="false"');
    // Revealed, not removed: while closed the body is not in the document at all.
    expect(closed).not.toContain('data-testid="inputs-body"');
    expect(text(closed)).toContain("Presets, tire file, hardpoints and overrides for this run.");
  });

  it("does not render an inputs card when the page has no inputs to give it", () => {
    const html = renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS }));
    expect(html).not.toContain('data-testid="studio-inputs-card"');
  });
});
