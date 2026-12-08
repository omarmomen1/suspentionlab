import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("next/navigation", () => ({ usePathname: () => "/setup-sensitivity" }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));

import EngineeringErrorDisplay from "../components/sim/EngineeringErrorDisplay";
import SessionEndedNotice from "../components/sim/SessionEndedNotice";
import {
  asProblem,
  isAccessProblem,
  isSessionProblem,
  isTrialBudgetProblem,
  plainRunFailure,
  problemFromResponse,
  trialBudgetHeading,
} from "../lib/apiProblem";

/**
 * The body `TrialLimitExceededException` produces, wrapped the way the API sends it:
 * problem+json with the structured document under `detail`.
 */
function trialRefusal(
  overrides: { limitType?: string; message?: string; withCounts?: boolean } = {},
) {
  const {
    limitType = "SIMULATION_LIMIT",
    message = "Trial simulation limit reached (50/50 runs used).",
    withCounts = true,
  } = overrides;
  const expired = limitType === "TRIAL_EXPIRED";
  return {
    type: "https://api.suspensionlab.com/errors/http_403",
    status: 403,
    detail: {
      error: "TRIAL_LIMIT_EXCEEDED",
      limit_type: limitType,
      message,
      what_limit_was_reached: "Simulation / Experiment Executions (50 runs limit)",
      ...(withCounts
        ? {
            current_usage: {
              simulation_run_limit: 50,
              simulation_run_count: 50,
              simulations_remaining: 0,
              is_expired: expired,
              status: expired ? "EXPIRED" : "ACTIVE",
            },
          }
        : {}),
      what_remains_available: ["Read-only access to the evaluation workspace and previous findings"],
      how_to_request_continuation: "Contact enterprise@suspensionlab.pro",
    },
    request_id: "req-trial-71c4",
  };
}

const read = (body: Record<string, unknown>, status = 403) =>
  problemFromResponse({ status }, body, "Request failed");

const renderNotice = (problem: unknown) =>
  renderToStaticMarkup(React.createElement(SessionEndedNotice, { problem }));

const renderDisplay = (problem: unknown, props: Record<string, unknown> = {}) =>
  renderToStaticMarkup(React.createElement(EngineeringErrorDisplay, { error: problem, ...props }));

describe("a spent trial budget is read from the refusal the API sends", () => {
  it("keeps the server's own sentence, code and counts instead of the fallback", () => {
    const problem = read(trialRefusal());

    expect(problem.status).toBe(403);
    expect(problem.code).toBe("TRIAL_LIMIT_EXCEEDED");
    expect(problem.message).toBe("Trial simulation limit reached (50/50 runs used).");
    expect(problem.trialBudget).toEqual({
      limitType: "SIMULATION_LIMIT",
      message: "Trial simulation limit reached (50/50 runs used).",
      used: 50,
      limit: 50,
      remaining: 0,
      expired: false,
    });
    expect(isTrialBudgetProblem(problem)).toBe(true);
  });

  it("is not reported as a session problem, and says the budget rather than access", () => {
    const problem = read(trialRefusal());

    expect(isSessionProblem(problem)).toBe(false);
    expect(isAccessProblem(problem)).toBe(true); // still a 403, but it is the budget's 403
    expect(plainRunFailure(problem)).toBe("Trial simulation limit reached (50/50 runs used).");
    expect(plainRunFailure(problem)).not.toContain("does not have access");
  });

  it("treats an expired evaluation as an ended trial, not as used-up runs", () => {
    const problem = read(
      trialRefusal({
        limitType: "TRIAL_EXPIRED",
        message: "Your 7-day evaluation period has expired. Simulations and mutations are disabled.",
      }),
    );

    expect(problem.trialBudget?.expired).toBe(true);
    expect(trialBudgetHeading(problem.trialBudget!)).toBe("Your trial has ended");
  });

  it("builds the sentence from the counts when the server sent none", () => {
    const body = trialRefusal({ withCounts: false });
    (body.detail as any).message = "";
    const problem = read(body);

    expect(problem.trialBudget?.used).toBeUndefined();
    expect(problem.message).toBe("Your trial has used all of its solver runs.");
  });

  it("survives the round trip a page keeps", () => {
    const problem = read(trialRefusal());
    const again = asProblem(JSON.parse(JSON.stringify(problem)));

    expect(isTrialBudgetProblem(again)).toBe(true);
    expect(again?.trialBudget?.limit).toBe(50);
  });

  it("leaves an ordinary 403 an access answer", () => {
    const problem = read({
      type: "https://api.suspensionlab.com/errors/http_403",
      status: 403,
      detail: "Free tier cannot run the full car solver.",
      request_id: "req-403xyz",
    });

    expect(problem.trialBudget).toBeUndefined();
    expect(plainRunFailure(problem)).toBe("This account does not have access to this run.");
  });
});

describe("the cards say a spent budget, not an access or session fault", () => {
  it("the inline notice offers the plans and never a sign-in", () => {
    const html = renderNotice(read(trialRefusal()));

    expect(html).toContain("Your trial has no runs left");
    expect(html).toContain("Trial simulation limit reached (50/50 runs used).");
    expect(html).toContain("Signing in again will not add runs or time");
    expect(html).toContain('data-testid="trial-budget-plans"');
    expect(html).not.toContain("Sign in again");
    expect(html).not.toContain("does not have access to this run");
  });

  it("the full error panel does the same, with no Retry and no sign-in", () => {
    const html = renderDisplay(read(trialRefusal()), { onRetry: () => {}, retryCount: 2 });

    expect(html).toContain("Your trial has no runs left");
    expect(html).toContain("Trial simulation limit reached (50/50 runs used).");
    expect(html).toContain('data-testid="engineering-error-plans"');
    expect(html).not.toContain("Sign in again");
    expect(html).not.toContain("does not have access to this run");
    expect(html).not.toContain("Retry Simulation");
  });

  it("a plain 403 still renders the access answer it always did", () => {
    const problem = read({
      type: "https://api.suspensionlab.com/errors/http_403",
      status: 403,
      detail: "Free tier cannot run the full car solver.",
      request_id: "req-403xyz",
    });
    const html = renderDisplay(problem, { onRetry: () => {} });

    expect(html).toContain("does not have access to this run");
    expect(html).toContain("Sign in again");
  });
});
