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
    expect(html).toContain("nothing was simulated");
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

  it("the wording says nothing was simulated, and never claims a result", () => {
    expect(NETWORK_FAILURE_MESSAGE.toLowerCase()).toContain("nothing was simulated");
  });
});
