import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { ReferenceLapDisclosure } from "../components/sim/ReferenceLapDisclosure";

(globalThis as any).React = React;

/**
 * The lap-sim page shows a lap time for an assumed car, so the card has to say
 * how far that lap time sits from a real one. The test renders the disclosure
 * and reads it the way a visitor would, rather than matching the page source.
 */
function visibleText(markup: string): string {
  return markup
    .replace(/&#x27;/g, "'")
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

describe("reference-lap disclosure", () => {
  it("states the spread in both directions and the mechanism behind it", () => {
    const text = visibleText(renderToStaticMarkup(React.createElement(ReferenceLapDisclosure)));

    // The under direction, with its circuits.
    expect(text).toMatch(/3\u20114 seconds under/i);
    // The hyphen is non-breaking so the figure cannot be split from its unit at a wrap.
    expect(text).not.toMatch(/3-4 seconds/);
    expect(text).toMatch(/Spa and Silverstone/i);
    // The over direction must be present: naming only the unflattering side is selective.
    expect(text).toMatch(/about a second over at Monza/i);
    // The mechanism, so the numbers cannot be read as an unbiased model.
    expect(text).toMatch(/no thermal, wear, fuel-burn or driver modelling/i);
    expect(text).toMatch(/optimistic wherever grip is the limit/i);
    // The cause, not a cause: the gap comes from the grip value the model runs, and the sub-models'
    // effect is stated as unquantified rather than as the explanation.
    expect(text).toMatch(/the cause is the grip value it runs/i);
    expect(text).toMatch(/unquantified/i);
  });

  it("is marked for the lap-sim card it belongs to", () => {
    const markup = renderToStaticMarkup(React.createElement(ReferenceLapDisclosure));
    expect(markup).toContain('data-testid="lapsim-reference-lap-disclosure"');
  });
});
