/**
 * A capped trial account pressing Run Lap Simulation got 403 with a detail document, and the page
 * printed the document: `Lap simulation failed: {"error":"TRIAL_LIMIT_EXCEEDED","limit_type":
 * "SIMULATION_LIMIT",...}`. The page read only a string detail and stringified the object, so the
 * refusal arrived as a JSON object where a person needed a sentence.
 *
 * The banner is rendered here through the component the page uses, so what is asserted is the text a
 * reader gets.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

import RefusalBanner from "../components/solve/RefusalBanner";
import { problemOf, refusalCopy } from "../lib/solveRefusal";
import { problemFromResponse } from "../lib/apiProblem";

const TRIAL_BODY = {
  detail: {
    error: "TRIAL_LIMIT_EXCEEDED",
    limit_type: "SIMULATION_LIMIT",
    message: "Trial simulation limit reached (50/50 runs used).",
    what_limit_was_reached: "simulation runs",
    current_usage: { simulation_run_count: 50, simulation_run_limit: 50, simulations_remaining: 0 },
  },
};

/** What the page throws now: the server's sentence, with the problem riding along. */
function thrown(): Error {
  const problem = problemFromResponse({ status: 403 }, TRIAL_BODY, "Lap simulation failed");
  const failure = new Error(problem.message) as Error & { problem?: unknown; status?: number };
  failure.problem = problem;
  failure.status = 403;
  return failure;
}

/** What the page threw before: the stringified detail document behind its own prefix. */
function oldThrown(): Error {
  return new Error(
    `Lap simulation failed: ${JSON.stringify((TRIAL_BODY as any).detail)}`,
  );
}

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

describe("the lap-sim page reads the refusal the API sends", () => {
  it("finds the trial budget in the 403 detail document", () => {
    const problem = problemOf(thrown(), "Lap simulation failed");
    expect(problem.status).toBe(403);
    expect(problem.trialBudget?.limitType).toBe("SIMULATION_LIMIT");
    expect(problem.trialBudget?.used).toBe(50);
    expect(problem.trialBudget?.limit).toBe(50);
  });

  it("does not print the old stringified document", () => {
    // The old throw carried no status, so there is no document to read back: what matters is that the
    // fragment never reaches the reader. The caller's sentence stands in for it.
    const copy = refusalCopy(problemOf(oldThrown(), "Lap simulation failed"), "Lap simulation failed");
    expect(copy.sentence).toBe("Lap simulation failed");
    expect(copy.sentence).not.toContain('"error"');
    expect(copy.sentence).not.toContain("TRIAL_LIMIT_EXCEEDED");
  });

  it("shows the sentence, not the document, in the banner", () => {
    const shown = text(
      renderToStaticMarkup(
        React.createElement(RefusalBanner, {
          problem: problemOf(thrown(), "Lap simulation failed"),
          hasResults: false,
          testId: "lapsim-solve-refused",
        }),
      ),
    );
    expect(shown).toContain("Your trial has no runs left");
    expect(shown).toContain("Trial simulation limit reached (50/50 runs used).");
    expect(shown).toContain("Signing in again will not add runs or time");
    expect(shown).toContain("Nothing on this page came from this attempt.");
    expect(shown).not.toContain('"error"');
    expect(shown).not.toContain("TRIAL_LIMIT_EXCEEDED");
  });

  it("says the numbers on screen belong to the previous run", () => {
    const shown = text(
      renderToStaticMarkup(
        React.createElement(RefusalBanner, {
          problem: problemOf(thrown(), "Lap simulation failed"),
          hasResults: true,
          testId: "lapsim-solve-refused",
        }),
      ),
    );
    expect(shown).toContain("The values on this page are from the last run, not a new one.");
  });

  it("is wired into the page, and the JSON stringifier is gone", () => {
    const page = fs.readFileSync(path.join(__dirname, "..", "app", "lap-sim", "page.tsx"), "utf8");
    expect(page).toContain('testId="lapsim-solve-refused"');
    expect(page).toContain("problemFromResponse");
    expect(page).not.toContain("JSON.stringify(errJson.detail)");
  });
});
