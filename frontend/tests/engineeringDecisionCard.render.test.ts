/**
 * The card renders the numbers the solver produced for the run it was handed.
 *
 * The copy test (tests/decisionWording.test.ts) checks the wording against facts built from a
 * captured run. This one renders the card itself with that same run as props, so the number a
 * visitor reads on the page is the one the solver reported. The run in the fixture has an
 * unweighted body RMS of 0.4055 m/s^2 and a Wk-weighted one of 0.3416, and the card quotes the
 * weighted channel: a test that expects 0.406 here is checking a string the card never shows.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import EngineeringDecisionCard from "../components/sim/EngineeringDecisionCard";

(globalThis as any).React = React;

const SOLVER_RUN = JSON.parse(
  readFileSync(join(__dirname, "fixtures", "quarterCarDefaultRun.json"), "utf8"),
);

const PARAMS = {
  m_s: 300,
  m_u: 35,
  k_s: 25000,
  c: 2050,
  k_t: 200000,
  MR: 0.85,
  c_t: 0,
  road_profile: "step",
  amplitude: 0.02,
  frequency: 2.0,
  duration: 5.0,
  iso_class: "B",
  speed_mps: 20,
};

function cardText(): string {
  const html = renderToStaticMarkup(
    React.createElement(EngineeringDecisionCard, { currentParams: PARAMS as any, results: SOLVER_RUN }),
  );
  return html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

describe("the decision card quotes the solver's own numbers", () => {
  it("shows the Wk-weighted body RMS, not the unweighted one", () => {
    const text = cardText();
    expect(text).toContain("0.342");
    expect(text).not.toContain("0.406");
  });

  it("shows the solver's damping ratio, natural frequency and travel", () => {
    const text = cardText();
    expect(text).toContain("0.282");
    expect(text).toContain("1.20");
    expect(text).toContain("32.8");
  });
});
