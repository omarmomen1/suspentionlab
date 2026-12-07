/**
 * An ended session must not read as a failed run, and must not offer two ways back in.
 *
 * Observed on production: with the session cleared, Run Solver raised the re-auth modal,
 * and behind it the cockpit flipped NOT RUN to a red FAILED pill with four "Not available"
 * verdict rows, plus an inline card carrying its own Cancel and "Sign in again". Nothing
 * ran, so nothing failed; and one event produced two competing sign-in instructions.
 */
import { describe, it, expect } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as fs from "fs";
import * as path from "path";

import { verdictStatus } from "../lib/v2/status";
import { countSignInSurfaces, sessionSignInSurfaces } from "../lib/sessionSurface";
import { networkProblem, plainRunFailure, SESSION_ENDED_MESSAGE, NETWORK_FAILURE_MESSAGE } from "../lib/apiProblem";
import { claimAccessChip, releaseAccessChip, resetAccessChipClaims } from "../lib/compactAccessChip";
import VerdictRail from "../components/v2/VerdictRail";

const sessionProblem = {
  message: "Your session has ended. Sign in again, then run the simulation.",
  status: 401,
  type: "https://api.suspensionlab.com/errors/http_401",
  requestId: "0f4c1d6e-3a0e-4a5f-9d1a-2b6c8e7f0a11",
};

const accessProblem = { message: "This plan does not include this run.", status: 403 };
// The API always reports its own failures as problem+json with a request id and a code.
const solverProblem = { message: "The solver diverged.", status: 500, requestId: "req-9", code: "solver_failed" };

describe("verdictStatus", () => {
  it("a 401 during a run is NOT_RUN with the reason in the label, never FAILED", () => {
    const v = verdictStatus({ error: sessionProblem, hasResults: false, hasBaseline: false });
    expect(v.status).toBe("NOT_RUN");
    expect(v.label).toBe("Session ended");
  });

  it("reads a thrown 'API 401' error the same way", () => {
    const v = verdictStatus({
      error: new Error('API 401 Unauthorized: {"detail":"Token has been revoked"}'),
      hasResults: false,
      hasBaseline: false,
    });
    expect(v.status).toBe("NOT_RUN");
    expect(v.label).toBe("Session ended");
  });

  it("an access refusal is also not a failed run", () => {
    const v = verdictStatus({ error: accessProblem, hasResults: false, hasBaseline: false });
    expect(v.status).toBe("NOT_RUN");
    expect(v.label).toBe("No access");
  });

  it("a real solver failure is still FAILED", () => {
    expect(verdictStatus({ error: solverProblem, hasResults: false }).status).toBe("FAILED");
  });

  it("a request that never got an answer is NOT_RUN too, in its own words", () => {
    const v = verdictStatus({ error: networkProblem(), hasResults: false });
    expect(v.status).toBe("NOT_RUN");
    expect(v.label).toBe("No answer");
  });

  it("reads a thrown fetch rejection the same way", () => {
    const v = verdictStatus({ error: new TypeError("Failed to fetch"), hasResults: false });
    expect(v.status).toBe("NOT_RUN");
    expect(v.label).toBe("No answer");
  });

  it("keeps the two reasons apart: a dead connection is not an ended session", () => {
    const network = verdictStatus({ error: networkProblem(), hasResults: false });
    const session = verdictStatus({ error: sessionProblem, hasResults: false });
    expect(network.status).toBe(session.status);
    expect(network.label).not.toBe(session.label);
  });

  it("a deliberate cancel is not a network failure", () => {
    const abort = new Error("The operation was aborted.");
    abort.name = "AbortError";
    expect(verdictStatus({ error: abort, hasResults: false }).status).toBe("FAILED");
  });

  it("a bare 5xx from a proxy is the server not answering, not a solver failure", () => {
    const v = verdictStatus({ error: { message: "Simulation failed", status: 500 }, hasResults: false });
    expect(v.status).toBe("NOT_RUN");
    expect(v.label).toBe("No answer");
  });

  it("a 500 the API itself reported keeps FAILED", () => {
    const v = verdictStatus({
      error: { message: "The solver diverged.", status: 500, requestId: "req-1", code: "solver_failed" },
      hasResults: false,
    });
    expect(v.status).toBe("FAILED");
  });

  it("the toast never shows the API's developer sentence for these three cases", () => {
    expect(plainRunFailure({ message: "Authentication required. Provide a Bearer token or X-API-Key header.", status: 401 })).toBe(SESSION_ENDED_MESSAGE);
    expect(plainRunFailure({ message: "Simulation failed", status: 502 })).toBe(NETWORK_FAILURE_MESSAGE);
    expect(plainRunFailure({ message: "This plan does not include this run.", status: 403 })).toContain("does not have access");
    // A refusal that names something the person must fix keeps the server's words.
    expect(plainRunFailure({ message: "damping must be positive", status: 422 })).toBeNull();
  });

  it("nothing ran and no error is still NOT_RUN", () => {
    expect(verdictStatus({ hasResults: false }).status).toBe("NOT_RUN");
  });
});

describe("one access chip per page", () => {
  it("the first gated control on a page owns the chip and the rest stay quiet", () => {
    resetAccessChipClaims();
    const a = Symbol("a");
    const b = Symbol("b");
    const c = Symbol("c");
    expect(claimAccessChip("/quarter-car", a)).toBe(true);
    expect(claimAccessChip("/quarter-car", b)).toBe(false);
    expect(claimAccessChip("/quarter-car", c)).toBe(false);
    // A re-render of the owner keeps its claim.
    expect(claimAccessChip("/quarter-car", a)).toBe(true);
    // A different page is its own state.
    expect(claimAccessChip("/kinematics", b)).toBe(true);
    // When the owner goes away, the next one takes over.
    releaseAccessChip("/quarter-car", a);
    expect(claimAccessChip("/quarter-car", b)).toBe(true);
  });
});

describe("one sign-in surface per ended session", () => {
  it("when the re-auth modal is up, the card offers nothing to click", () => {
    const surfaces = sessionSignInSurfaces({ sessionProblem: true, modalOpen: true });
    expect(surfaces).toEqual({ modal: true, cardSignIn: false, cardDismiss: false });
    expect(countSignInSurfaces(surfaces)).toBe(1);
  });

  it("when the modal is not up, the card is the one surface", () => {
    const surfaces = sessionSignInSurfaces({ sessionProblem: true, modalOpen: false });
    expect(countSignInSurfaces(surfaces)).toBe(1);
    expect(surfaces.cardSignIn).toBe(true);
    expect(surfaces.cardDismiss).toBe(false);
  });

  it("an access refusal keeps the card's action and its dismiss", () => {
    const surfaces = sessionSignInSurfaces({ sessionProblem: false, modalOpen: false });
    expect(countSignInSurfaces(surfaces)).toBe(1);
    expect(surfaces.cardDismiss).toBe(true);
  });

  it("no combination ever produces two sign-in surfaces", () => {
    for (const sessionProblemFlag of [true, false]) {
      for (const modalOpen of [true, false]) {
        expect(countSignInSurfaces(sessionSignInSurfaces({ sessionProblem: sessionProblemFlag, modalOpen }))).toBe(1);
      }
    }
  });
});

describe("the cockpit card behind the dialog", () => {
  const heroes = [
    { label: "Sprung ƒₙ (coupled)", value: null, unit: "Hz" },
    { label: "Sprung ζ (coupled)", value: null },
    { label: "RMS body accel (Wk)", value: null, unit: "m/s2" },
    { label: "Peak suspension travel", value: null, unit: "mm" },
  ];

  it("a run that never started says Not run, not Not available", () => {
    const html = renderToStaticMarkup(
      React.createElement(VerdictRail, { status: "NOT_RUN", statusLabel: "Session ended", heroes }),
    );
    expect(html).toContain("Not run");
    expect(html).not.toContain("Not available");
    expect(html).toContain("Session ended");
  });

  it("with results on screen, one genuinely missing value still says Not available", () => {
    const html = renderToStaticMarkup(
      React.createElement(VerdictRail, {
        status: "WARNING",
        heroes: [
          { label: "Sprung ƒₙ (coupled)", value: 1.42, unit: "Hz", decimals: 2 },
          { label: "Sprung ζ (coupled)", value: null },
        ],
      }),
    );
    expect(html).toContain("Not available");
    expect(html).toContain("1.42");
  });
});

describe("the inline card does not carry a second sign-in when the modal is up", () => {
  const source = fs.readFileSync(
    path.resolve(__dirname, "..", "components/sim/EngineeringErrorDisplay.tsx"),
    "utf8",
  );

  it("decides from the shared surface helper", () => {
    expect(source).toContain("sessionSignInSurfaces(");
    expect(source).toContain("surfaces.cardSignIn");
    expect(source).toContain("surfaces.cardDismiss");
  });

  it("renders the sign-in link only behind that decision", () => {
    const linkIndex = source.indexOf('data-testid="engineering-error-signin"');
    expect(linkIndex).toBeGreaterThan(-1);
    const gateIndex = source.lastIndexOf("{surfaces.cardSignIn && (", linkIndex);
    expect(gateIndex).toBeGreaterThan(-1);
  });
});
