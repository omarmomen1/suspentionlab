import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import EngineeringMetric from "../components/engineering/EngineeringMetric";
import { backendStateCopy } from "../lib/serviceStatus";

/**
 * The classifier was already tested; what was never tested is whether its answer
 * reaches the screen. Before this file the command centre computed the sentence
 * and used it only as a boolean, so every card read "SYSTEM OFFLINE / STALE" -
 * a false statement about our own product when the server is merely waking.
 *
 * These two links are checked separately, because they fail separately:
 *   1. the slot renders whatever sentence it is given (a real render to HTML);
 *   2. the command centre passes the sentence instead of a literal (a source
 *      assertion, labelled as one - a render of the parent would need a DOM).
 */

const STATES = ["waking", "quota", "unavailable"] as const;

describe("the metric slot renders the sentence it is given", () => {
  for (const state of STATES) {
    it(`prints the ${state} sentence verbatim`, () => {
      const sentence = backendStateCopy(state);
      const html = renderToStaticMarkup(
        React.createElement(EngineeringMetric, {
          label: "Lap Time Delta",
          value: null,
          state: "UNVALIDATED",
          emptyReason: sentence,
        }),
      );
      expect(html).toContain(sentence);
      expect(html).not.toContain("SYSTEM OFFLINE / STALE");
      expect(html).not.toContain("DATA UNAVAILABLE");
    });
  }

  it("keeps the card's own reason when the backend reported nothing", () => {
    const html = renderToStaticMarkup(
      React.createElement(EngineeringMetric, {
        label: "Lap Time Delta",
        value: null,
        emptyReason: "NO RUN IN THIS SESSION",
      }),
    );
    expect(html).toContain("NO RUN IN THIS SESSION");
  });

  it("falls back to DATA UNAVAILABLE when there is no reason at all", () => {
    const html = renderToStaticMarkup(
      React.createElement(EngineeringMetric, { label: "Lap Time Delta", value: null }),
    );
    expect(html).toContain("DATA UNAVAILABLE");
  });
});

describe("the command centre passes the sentence, not a literal", () => {
  const source = readFileSync(
    fileURLToPath(new URL("../components/CommandCenterWorkspace.tsx", import.meta.url)),
    "utf8",
  );

  it("no longer prints the stale label", () => {
    expect(source).not.toContain("SYSTEM OFFLINE / STALE");
  });

  it("hands every KPI card the backend sentence when there is one", () => {
    const passes = source.match(/emptyReason=\{healthError \?\?/g) ?? [];
    expect(passes.length).toBe(5);
  });
});
