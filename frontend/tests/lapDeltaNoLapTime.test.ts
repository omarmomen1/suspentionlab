/**
 * A non-converged lap has no lap time, and the page used to turn that null into 0 before storing it.
 * Pinning such a run as the baseline made every later delta a difference measured from zero: a real
 * number, printed with three decimals, describing nothing.
 *
 * These tests pin the two ends of the fix: the delta view refuses when either side has no lap time
 * and says which side, and it still computes a normal delta when both sides have one.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("../components/sim/Plot", () => ({
  default: () => React.createElement("div", { "data-testid": "plot" }),
}));

import LapDeltaView from "../components/sim/LapDeltaView";

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

const trace = { s_m: [0, 100, 200], speed_kmh: [100, 120, 110] };

describe("a delta is never measured from a lap time that does not exist", () => {
  it("refuses when the baseline has no lap time, and says which side is missing", () => {
    const html = renderToStaticMarkup(
      React.createElement(LapDeltaView, {
        baselineRun: { lap_time_s: null, trace },
        currentRun: { lap_time_s: 91.2, trace },
      }),
    );
    const shown = text(html);
    expect(shown).toContain("No lap time to compare");
    expect(shown).toContain("The baseline (Setup A) produced no lap time");
    // No fabricated delta: the panel must not print a number it could not measure.
    expect(shown).not.toContain("+91.200s");
    expect(shown).not.toContain("91.200s");
  });

  it("refuses when the current run has no lap time", () => {
    const shown = text(
      renderToStaticMarkup(
        React.createElement(LapDeltaView, {
          baselineRun: { lap_time_s: 90, trace },
          currentRun: { lap_time_s: null, trace },
        }),
      ),
    );
    expect(shown).toContain("No lap time to compare");
    expect(shown).toContain("This run produced no lap time");
  });

  it("still computes a delta when both runs have a lap time", () => {
    const shown = text(
      renderToStaticMarkup(
        React.createElement(LapDeltaView, {
          baselineRun: { lap_time_s: 90, trace },
          currentRun: { lap_time_s: 91, trace },
        }),
      ),
    );
    expect(shown).not.toContain("No lap time to compare");
    expect(shown).toContain("+1.000s");
  });

  it("still treats a real zero as a number rather than as missing", () => {
    // Not a plausible lap, but the rule is about absence, not about falsiness: a 0 that arrives is a
    // value the run reported, and the comparison runs.
    const shown = text(
      renderToStaticMarkup(
        React.createElement(LapDeltaView, {
          baselineRun: { lap_time_s: 0, trace },
          currentRun: { lap_time_s: 1, trace },
        }),
      ),
    );
    expect(shown).not.toContain("No lap time to compare");
    expect(shown).toContain("+1.000s");
  });
});
