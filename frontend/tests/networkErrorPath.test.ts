import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("next/navigation", () => ({ usePathname: () => "/quarter-car" }));

import EngineeringErrorDisplay, {
  parseEngineeringError,
} from "../components/sim/EngineeringErrorDisplay";
import {
  isNetworkFailure,
  networkProblem,
  problemFromThrown,
  NETWORK_FAILURE_MESSAGE,
} from "../lib/apiProblem";

const render = (error: unknown, props: Record<string, unknown> = {}) =>
  renderToStaticMarkup(React.createElement(EngineeringErrorDisplay, { error, ...props }));

describe("a request that never reached the server is not a solver failure", () => {
  it("recognises what fetch rejects with in each browser", () => {
    expect(isNetworkFailure(new TypeError("Failed to fetch"))).toBe(true);
    expect(isNetworkFailure(new TypeError("Load failed"))).toBe(true);
    expect(isNetworkFailure(new TypeError("NetworkError when attempting to fetch resource."))).toBe(true);
    expect(isNetworkFailure(new TypeError("fetch failed"))).toBe(true);
  });

  it("does not mistake a cancel or a real server failure for a network failure", () => {
    const abort = new Error("aborted");
    abort.name = "AbortError";
    expect(isNetworkFailure(abort)).toBe(false);
    expect(isNetworkFailure(new Error("Solver diverged"))).toBe(false);
    expect(isNetworkFailure(null)).toBe(false);
  });

  it("renders its own answer, not the solver's clothes", () => {
    const problem = networkProblem();
    const diag = parseEngineeringError(problem);

    expect(diag.networkFailure).toBe(true);
    expect(diag.severity).toBe("NETWORK");
    expect(diag.requestId).toBeUndefined();

    const html = render(problem, { onRetry: () => {} });
    expect(html).toContain("The server could not be reached");
    expect(html).toContain("no result came back");
    expect(html).toContain("Retry");
    expect(html).not.toContain("Numerical Solver Execution");
    expect(html).not.toContain("Backend Solver Service");
    expect(html).not.toContain("Engineering Solver Diagnostics");
    expect(html).not.toContain("Ref:");
  });

  it("a real server failure still gets the diagnostics card and its reference", () => {
    const html = render(
      problemFromThrown(
        new Error('API 500 Internal Server Error: {"type":"https://x/errors/http_500","status":500,"detail":"Solver timed out","request_id":"req-500"}'),
        "Simulation failed",
      ),
      { onRetry: () => {} },
    );
    expect(html).toContain("Engineering Solver Diagnostics");
    expect(html).toContain("req-500");
    expect(html).not.toContain("The server could not be reached");
  });

  it("the wording never claims the solver did not run, because the page cannot know", () => {
    const wording = NETWORK_FAILURE_MESSAGE.toLowerCase();
    // A dropped connection is also what a request that reached the API and was
    // still solving looks like. Claiming "nothing was simulated" would be a
    // statement the page has no evidence for.
    expect(wording).not.toContain("nothing was simulated");
    expect(wording).not.toContain("no solver ran");
    expect(wording).not.toContain("did not start");
    expect(wording).toContain("no result came back");
  });

  it("puts the cost of a retry on the card itself, where the customer reads it", () => {
    const html = render(networkProblem(), { onRetry: () => {} });
    // Rendered text, not the diagnostic object. A sentence that lives in the
    // object and not on the page is a sentence the customer never reads, and a
    // test that asserts on the object passes while the page says nothing.
    expect(html).toContain('data-testid="engineering-error-network-charge"');
    expect(html).toContain("a retry is a second run");
    expect(html).toContain("the retry is the first run charged");
  });
});
