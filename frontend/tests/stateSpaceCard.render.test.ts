/**
 * The state-space card renders the solver's own numbers.
 *
 * The rows are the formatter's output for the run it is handed, and the run in
 * tests/fixtures/quarterCarSolverRuns.json is re-checked against the model by
 * tests/test_quarter_car_solver_runs_fixture.py, so a card wired to the wrong object fails
 * here rather than quietly showing yesterday's frequencies.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import StateSpaceCard from "../components/v2/StateSpaceCard";

(globalThis as any).React = React;

const RUNS = JSON.parse(
  readFileSync(join(__dirname, "fixtures", "quarterCarSolverRuns.json"), "utf8"),
);

const text = (runName: string) =>
  renderToStaticMarkup(
    React.createElement(StateSpaceCard, { results: RUNS[runName] as any }),
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();

describe("the state-space card shows the run it was given", () => {
  it("prints the coupled frequencies and ratios from the 5 000 N s/m run", () => {
    const t = text("c5000_ks25000");
    expect(t).toContain("State-Space Summary (Coupled 4-State Eigenvalues)");
    expect(t).toContain("8.3472 rad/s");
    expect(t).toContain("0.7479");
    expect(t).toContain("5.5414 rad/s");
    expect(t).toContain("70.2694 rad/s");
    expect(t).toContain("0.7313");
    expect(t).toContain("18062 N/m");
  });

  it("says overdamped where the solver reported no ratio, and still prints the frequencies", () => {
    const t = text("overdamped_8818_ks25000");
    expect(t).toContain("Not available (overdamped)");
    expect(t).toContain("7.7594 rad/s");
    expect(t).toContain("78.9326 rad/s");
    expect(t).not.toContain("NaN");
  });
});
