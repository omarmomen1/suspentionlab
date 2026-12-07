import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("next/navigation", () => ({ usePathname: () => "/quarter-car" }));

import EngineeringErrorDisplay, {
  parseEngineeringError,
} from "../components/sim/EngineeringErrorDisplay";
import SessionEndedNotice from "../components/sim/SessionEndedNotice";
import {
  problemFromResponse,
  problemFromThrown,
  isSessionProblem,
  isAccessProblem,
} from "../lib/apiProblem";

const problemResponse = (status: number, body: Record<string, unknown>) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/problem+json" },
  });

async function readProblem(status: number, body: Record<string, unknown>, fallback = "Simulation failed") {
  const res = problemResponse(status, body);
  return problemFromResponse(res, await res.json(), fallback);
}

const render = (error: unknown, props: Record<string, unknown> = {}) =>
  renderToStaticMarkup(React.createElement(EngineeringErrorDisplay, { error, ...props }));

describe("a refused session is never reported as a solver failure", () => {
  it("carries the status, problem type and request_id the server sent", async () => {
    const problem = await readProblem(401, {
      type: "https://api.suspensionlab.com/errors/token_revoked",
      status: 401,
      detail: "Token has been revoked.",
      request_id: "req-9f2c41",
    });

    expect(problem.status).toBe(401);
    expect(problem.code).toBe("token_revoked");
    expect(problem.requestId).toBe("req-9f2c41");
    expect(problem.message).toBe("Token has been revoked.");
    expect(isSessionProblem(problem)).toBe(true);

    const diag = parseEngineeringError(problem);
    expect(diag.sessionEnded).toBe(true);
    expect(diag.severity).toBe("SESSION");
    expect(diag.requestId).toBe("req-9f2c41");
    expect(diag.whatUserCanDoNext.toLowerCase()).toContain("sign in");
    expect(diag.whyFailed).toContain("Token has been revoked.");
  });

  it("renders a sign-in action and no Retry for a 401", async () => {
    const problem = await readProblem(401, {
      type: "https://api.suspensionlab.com/errors/http_401",
      status: 401,
      detail: "Token is invalid or expired.",
      request_id: "req-401abc",
    });

    const html = render(problem, { onRetry: () => {}, retryCount: 2 });

    expect(html).toContain("This run did not start: your session ended");
    expect(html).toContain("Sign in again");
    expect(html).toContain('href="/auth/login?redirect=%2Fquarter-car"');
    expect(html).toContain("req-401abc");
    expect(html).not.toContain("Retry Simulation");
    expect(html).not.toContain("Numerical Solver Execution");
    expect(html).not.toContain("Backend Solver Service");
  });

  it("recognises a credential code even when the caller passed no status", () => {
    const diag = parseEngineeringError({ message: "Session rejected", code: "token_expired" });
    expect(diag.sessionEnded).toBe(true);
    expect(diag.severity).toBe("SESSION");
  });

  it("a 403 is an access answer about a signed-in account, not an ended session", async () => {
    const problem = await readProblem(403, {
      type: "https://api.suspensionlab.com/errors/http_403",
      status: 403,
      detail: "Free tier cannot run the full car solver.",
      request_id: "req-403xyz",
    });

    expect(isAccessProblem(problem)).toBe(true);
    expect(isSessionProblem(problem)).toBe(false);

    const html = render(problem, { onRetry: () => {} });
    expect(html).toContain("does not have access to this run");
    expect(html).toContain("Free tier cannot run the full car solver.");
    expect(html).toContain("Sign in again");
    expect(html).toContain("req-403xyz");
    expect(html).not.toContain("Your session has ended");
    expect(html).not.toContain("Retry Simulation");
  });
});

describe("the reference shown is the server's or none at all", () => {
  it("does not invent a request id when the server sent none", () => {
    const first = parseEngineeringError({ detail: "Solver blew up", status: 500 });
    const second = parseEngineeringError({ detail: "Solver blew up", status: 500 });

    expect(first.requestId).toBeUndefined();
    expect(second.requestId).toBeUndefined();
    expect(JSON.stringify(first)).not.toContain("req-");
  });

  it("the rendered card shows no reference when there is none", () => {
    const html = render({ detail: "Solver blew up", status: 500 }, { onRetry: () => {} });
    expect(html).not.toContain("Ref:");
    expect(html).not.toContain("req-");
  });

  it("shows the real reference and keeps Retry for a genuine server failure", async () => {
    const problem = await readProblem(500, {
      type: "https://api.suspensionlab.com/errors/http_500",
      status: 500,
      detail: "Solver timed out",
      request_id: "req-500real",
    });

    const html = render(problem, { onRetry: () => {} });
    expect(html).toContain("req-500real");
    expect(html).toContain("Retry Simulation");
    expect(html).not.toContain("Your session has ended");
  });
});

describe("a failure thrown by the API client keeps what it knew", () => {
  it("recovers the status and problem body from apiJson's message", () => {
    const thrown = new Error(
      'API 401 Unauthorized: {"type":"https://api.suspensionlab.com/errors/token_revoked","status":401,"detail":"Token has been revoked.","request_id":"req-thr0wn"}',
    );
    const problem = problemFromThrown(thrown, "Simulation failed");

    expect(problem.status).toBe(401);
    expect(problem.code).toBe("token_revoked");
    expect(problem.requestId).toBe("req-thr0wn");
    expect(isSessionProblem(problem)).toBe(true);
  });

  it("keeps the message of a plain thrown error", () => {
    const problem = problemFromThrown(new Error("network down"), "Simulation failed");
    expect(problem.message).toBe("network down");
    expect(problem.status).toBeUndefined();
    expect(isSessionProblem(problem)).toBe(false);
  });
});

describe("the shared notice stays out of the way of ordinary errors", () => {
  it("renders nothing for a solver failure", () => {
    const html = renderToStaticMarkup(
      React.createElement(SessionEndedNotice, { problem: { message: "Solver diverged", status: 500 } }),
    );
    expect(html).toBe("");
  });

  it("renders the sign-in card for a session problem", () => {
    const html = renderToStaticMarkup(
      React.createElement(SessionEndedNotice, {
        problem: { message: "Token has been revoked.", status: 401, requestId: "req-n1" },
      }),
    );
    expect(html).toContain("Your session has ended");
    expect(html).toContain('data-testid="session-ended-signin"');
    expect(html).toContain("req-n1");
  });
});
