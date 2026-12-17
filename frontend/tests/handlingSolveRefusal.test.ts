/**
 * A trial account that has spent its runs gets a 403 whose detail document names the refusal:
 * error TRIAL_LIMIT_EXCEEDED, limit_type SIMULATION_LIMIT, message "Trial simulation limit reached
 * (50/50 runs used)." The handling page printed the API client's own string instead, `API 403
 * Forbidden: <body>` cut at 300 characters, so the banner showed a truncated JSON object where a
 * person needed a sentence, and the page had no quota branch at all.
 *
 * These tests read the sentence the page would show, not the source that builds it.
 */
import { describe, expect, it, vi, afterEach } from "vitest";
import { refusalCopy, problemOf, staleResultsSentence } from "../lib/solveRefusal";
import { HandlingApi } from "../lib/api_client";

const TRIAL_BODY = {
  detail: {
    error: "TRIAL_LIMIT_EXCEEDED",
    limit_type: "SIMULATION_LIMIT",
    message: "Trial simulation limit reached (50/50 runs used).",
    what_limit_was_reached: "simulation runs",
    current_usage: { simulation_run_count: 50, simulation_run_limit: 50, simulations_remaining: 0 },
    what_remains_available: ["exports"],
    how_to_request_continuation: "Ask your team admin for a continuation.",
  },
};

/**
 * The string the old client built, which the page printed as-is: `API <status> <text>: <body>`,
 * sliced at 300 characters. A body that fits is recoverable from that string; the real one does
 * not fit, which is why the fix parses the full body in the client instead.
 */
function legacyThrown(status = 403, body: unknown = TRIAL_BODY): Error {
  return new Error(`API ${status} Forbidden: ${JSON.stringify(body)}`);
}

function truncatedThrown(): Error {
  return new Error(`API 403 Forbidden: ${JSON.stringify(TRIAL_BODY).slice(0, 300)}`);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("a spent trial is recognised by the refusal, not by the status code", () => {
  it("reads the trial budget out of the 403 detail document", () => {
    const problem = problemOf(legacyThrown(), "Failed to solve handling dynamics");
    expect(problem.status).toBe(403);
    expect(problem.trialBudget?.limitType).toBe("SIMULATION_LIMIT");
  });

  it("shows the budget's own heading and sentence", () => {
    const copy = refusalCopy(legacyThrown());
    expect(copy.heading).toBe("Your trial has no runs left");
    expect(copy.sentence).toContain("Trial simulation limit reached (50/50 runs used).");
    expect(copy.sentence).toContain("Signing in again will not add runs or time");
  });

  it("never shows the raw document", () => {
    const copy = refusalCopy(legacyThrown());
    expect(copy.sentence).not.toContain('"detail"');
    expect(copy.sentence).not.toContain("API 403");
    expect(copy.sentence).not.toContain("{");
  });

  it("keeps an ordinary refusal readable, without the transport prefix", () => {
    const copy = refusalCopy(legacyThrown(403, { detail: "This setup belongs to another account." }));
    expect(copy.heading).toBe("The solve did not run");
    expect(copy.sentence).toBe("This setup belongs to another account.");
  });

  it("falls back to the caller's sentence when the body is not a sentence at all", () => {
    const copy = refusalCopy(new Error("API 500 Internal Server Error: <html>oops"), "Failed to solve handling dynamics");
    expect(copy.sentence).toBe("Failed to solve handling dynamics");
  });

  it("does not print a body that the old client had already cut in half", () => {
    // The old message sliced the body at 300 characters, so the real trial document arrived
    // unparseable. A fragment must not reach the banner as though it were an answer.
    const copy = refusalCopy(truncatedThrown(), "Failed to solve handling dynamics");
    expect(copy.sentence).toBe("Failed to solve handling dynamics");
    expect(copy.sentence).not.toContain('"detail"');
  });
});

describe("the handling client hands the page a problem, not a body slice", () => {
  it("throws the server's sentence and keeps the document", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(TRIAL_BODY), { status: 403, statusText: "Forbidden" })));
    let thrown: any = null;
    try {
      await HandlingApi.getHandlingDiagram({ params: {}, speed_kph: 100 });
    } catch (err) {
      thrown = err;
    }
    expect(thrown).not.toBeNull();
    expect(thrown.message).toBe("Trial simulation limit reached (50/50 runs used).");
    expect(thrown.message).not.toContain('"detail"');
    expect(thrown.problem?.trialBudget?.used).toBe(50);
    expect(thrown.problem?.trialBudget?.limit).toBe(50);
  });
});

describe("the numbers left on screen after a refusal", () => {
  it("says they are the last run's, not this attempt's", () => {
    expect(staleResultsSentence(true)).toBe("The values on this page are from the last run, not a new one.");
  });

  it("says so when there was nothing to leave", () => {
    expect(staleResultsSentence(false)).toBe("Nothing on this page came from this attempt.");
  });
});
