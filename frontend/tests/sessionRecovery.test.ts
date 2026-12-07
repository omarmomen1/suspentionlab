/**
 * A successful re-auth clears the ended state at that moment, not at the next run.
 *
 * Observed on production at 69ce654b: signed in, session cookie cleared, Run Solver raised
 * the SESSION ENDED card behind the sign-in dialog; the password and Continue answered
 * /auth/me 200 and closed the dialog, but the status chip and the verdict card kept
 * reading SESSION ENDED until a run completed.
 *
 * Nothing here reads a source file: each assertion renders what the studio renders and
 * asks what a person would see.
 */
import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("next/navigation", () => ({ usePathname: () => "/quarter-car" }));

import { stateAfterSessionRestored } from "../lib/sessionRecovery";
import { verdictStatus } from "../lib/v2/status";
import { countSignInSurfaces, sessionSignInSurfaces } from "../lib/sessionSurface";
import EngineeringErrorDisplay from "../components/sim/EngineeringErrorDisplay";

const sessionProblem = {
  message: "Your session has ended. Sign in again, then run the simulation.",
  status: 401,
  type: "https://api.suspensionlab.com/errors/http_401",
  requestId: "0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11",
};

const solverProblem = { message: "The solver diverged.", status: 500, requestId: "req-9", code: "solver_failed" };
const accessProblem = { message: "This plan does not include this run.", status: 403 };
const networkFailure = { message: "The server could not be reached.", network: true };

/** What the quarter-car studio shows for one stored error. */
function studio(problem: ReturnType<typeof stateAfterSessionRestored>) {
  const verdict = verdictStatus({ error: problem, hasResults: false, hasBaseline: false });
  const card = renderToStaticMarkup(
    React.createElement(EngineeringErrorDisplay, { error: problem, onRetry: () => {}, onDismiss: () => {} }),
  );
  return { verdict, card };
}

describe("stateAfterSessionRestored", () => {
  it("clears an ended session", () => {
    expect(stateAfterSessionRestored(sessionProblem)).toBeNull();
  });

  it("reads a thrown 'API 401' as an ended session too", () => {
    expect(stateAfterSessionRestored({ message: "API 401 Unauthorized: {}" , status: 401 })).toBeNull();
  });

  it("keeps a solver failure: a new session does not undo a run that really failed", () => {
    expect(stateAfterSessionRestored(solverProblem)).toBe(solverProblem);
  });

  it("keeps an access refusal and a network failure: neither was about the session", () => {
    expect(stateAfterSessionRestored(accessProblem)).toBe(accessProblem);
    expect(stateAfterSessionRestored(networkFailure)).toBe(networkFailure);
  });

  it("has nothing to clear when there is no error", () => {
    expect(stateAfterSessionRestored(null)).toBeNull();
  });
});

describe("the studio after a successful re-auth", () => {
  it("reads SESSION ENDED while the session is gone", () => {
    const before = studio(sessionProblem);
    expect(before.verdict.status).toBe("NOT_RUN");
    expect(before.verdict.label).toBe("Session ended");
    expect(before.card).toContain('data-testid="engineering-error-session"');
    expect(countSignInSurfaces(sessionSignInSurfaces({ sessionProblem: true, modalOpen: true }))).toBe(1);
  });

  it("stops reading SESSION ENDED at the moment the session comes back", () => {
    const after = studio(stateAfterSessionRestored(sessionProblem));
    expect(after.verdict.status).toBe("NOT_RUN");
    expect(after.verdict.label).toBeUndefined();
    expect(after.card).toBe("");
  });
});
