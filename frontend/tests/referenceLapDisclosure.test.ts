import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { ReferenceLapDisclosure } from "../components/sim/ReferenceLapDisclosure";

(globalThis as any).React = React;

/**
 * The lap-sim page shows a lap time for an assumed car, so the card has to say
 * how far that lap time can be trusted. The test renders the disclosure and reads
 * it the way a visitor would, rather than matching the page source.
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
  it("states the flat-track assumption and its direction, with no figure attached", () => {
    const text = visibleText(renderToStaticMarkup(React.createElement(ReferenceLapDisclosure)));

    // The assumption, named: a per-corner demand against a per-axle capacity.
    expect(text).toMatch(/flat-track assumption/i);
    expect(text).toMatch(/each corner's demand is measured against the axle's capacity/i);
    // Its direction, and that it is the optimistic one.
    expect(text).toMatch(/the optimistic direction/i);
    expect(text).toMatch(/quicker than a real car would manage/i);
    // The figure is gone and stays gone. The band was two errors cancelling - a per-corner demand
    // over a per-axle capacity is worth 13.2 s at Spa on its own - so no seconds figure belongs
    // here, in digits or in words, and the copy says why it quotes none. Read the sentence, not the
    // markup: the className carries numbers of its own.
    const sentence = text.replace(/<[^>]*>/g, "");
    // GT3 is the class name, not a figure: strip it and there must be no digit left at all.
    expect(sentence.replace(/GT3/g, "")).not.toMatch(/\d/);
    expect(sentence).not.toMatch(/\bseconds?\s+(under|over)\b/i);
    expect(sentence).not.toMatch(/3\s*[\u2013-]\s*4/i);
    expect(text).toMatch(/quotes no figure for it/i);
    // The cause, not a cause: the gap comes from the grip value the model runs, and the sub-models'
    // effect is stated as unquantified rather than as the explanation.
    expect(text).toMatch(/optimistic wherever grip is the limit/i);
    expect(text).toMatch(/the cause is the grip value it runs/i);
    expect(text).toMatch(/no thermal, wear, fuel-burn or driver modelling/i);
    expect(text).toMatch(/unquantified/i);
  });

  it("is marked for the lap-sim card it belongs to", () => {
    const markup = renderToStaticMarkup(React.createElement(ReferenceLapDisclosure));
    expect(markup).toContain('data-testid="lapsim-reference-lap-disclosure"');
  });
});
