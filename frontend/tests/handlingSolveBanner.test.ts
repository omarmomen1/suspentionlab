/**
 * A refusal that only ever appears as a toast leaves the previous run's numbers on screen with
 * nothing beside them. The person who hit this concluded the button was broken: the refusal came
 * back in 211 ms, the toast was gone before they read it, and the page still showed numbers.
 *
 * The banner is rendered here, through the component the page uses, so what is asserted is the text
 * a reader gets: what happened, why, and which run the numbers belong to.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

import SolveStatusStrip from "../components/handling/SolveStatusStrip";
import { problemOf, type SolveStatus } from "../lib/handlingSolveStatus";
import { problemFromResponse } from "../lib/apiProblem";

const TRIAL_BODY = {
  detail: {
    error: "TRIAL_LIMIT_EXCEEDED",
    limit_type: "SIMULATION_LIMIT",
    message: "Trial simulation limit reached (50/50 runs used).",
    current_usage: { simulation_run_count: 50, simulation_run_limit: 50, simulations_remaining: 0 },
  },
};

function refused(): SolveStatus {
  return { state: "refused", problem: problemFromResponse({ status: 403 }, TRIAL_BODY, "Failed to solve handling dynamics") };
}

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

function render(status: SolveStatus, hasResults: boolean, runId?: string | null): string {
  return renderToStaticMarkup(React.createElement(SolveStatusStrip, { status, hasResults, runId }));
}

describe("a refused solve leaves a banner that cannot be missed", () => {
  const html = render(refused(), true);
  const shown = text(html);

  it("says what happened, in the budget's own words", () => {
    expect(shown).toContain("Your trial has no runs left");
    expect(shown).toContain("Trial simulation limit reached (50/50 runs used).");
  });

  it("says the numbers on screen are not this run's", () => {
    expect(shown).toContain("The values on this page are from the last run, not a new one.");
  });

  it("is an alert, not a status line that fades", () => {
    expect(html).toContain('role="alert"');
    expect(html).toContain('data-testid="handling-solve-refused"');
  });

  it("carries no JSON and no transport prefix", () => {
    expect(shown).not.toContain('"detail"');
    expect(shown).not.toContain("API 403");
  });
});

describe("a refusal with nothing to leave behind", () => {
  it("says no result came from this attempt", () => {
    const shown = text(render(refused(), false));
    expect(shown).toContain("Nothing on this page came from this attempt.");
    expect(shown).not.toContain("from the last run");
  });
});

describe("a solve the person can see", () => {
  it("says it is solving, and which run the charts still show", () => {
    const shown = text(render({ state: "solving" }, true, "HRUN-8E9A326C"));
    expect(shown).toContain("Solving.");
    expect(shown).toContain("The cockpit numbers stay blank until this finishes.");
    expect(shown).toContain("(HRUN-8E9A326C)");
    expect(shown).toContain("the exports are closed until this solve finishes");
  });

  it("says when the numbers are this run's", () => {
    const shown = text(render({ state: "solved" }, true));
    expect(shown).toContain("Solved. The numbers below are from this run.");
  });

  it("renders nothing before the first press", () => {
    expect(render({ state: "idle" }, false)).toBe("");
  });
});
