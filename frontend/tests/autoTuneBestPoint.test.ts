/**
 * A run that did not converge is not an error.
 *
 * `POST /api/v1/auto-tune` has always answered a stopped search with the best point it reached,
 * the cost there, scipy's own stop message and the reason it stopped. The page treated every
 * status but `success` as a failure, so that answer was turned into an error toast and thrown
 * away in front of the person who paid a run for it.
 *
 * The fixture is the route's own response, captured by calling `auto_tune_suspension` with the
 * page's payload (DEFAULT_QCAR_PARAMS with the step amplitude set to 0.5, `max_travel` 0.08 -
 * what the page sends). Nothing here is a hand-written stand-in: if the route renames a field or
 * stops sending the point, these tests fail instead of the page quietly reverting to a toast.
 */
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import {
  autoTuneRefusalMessage,
  AUTO_TUNE_BEST_POINT_LABEL,
  boundHitLines,
  parseAutoTuneResult,
} from "../lib/autoTuneResult";

const FRONTEND = join(__dirname, "..");
const page = readFileSync(join(FRONTEND, "app", "quarter-car", "page.tsx"), "utf-8");

const fixture = JSON.parse(
  readFileSync(join(__dirname, "fixtures", "auto-tune-responses.json"), "utf-8"),
) as Record<string, { request: Record<string, unknown>; response: Record<string, unknown> }>;

const stopped = fixture.not_converged.response;
const converged = fixture.converged.response;

describe("the captured non-converged response", () => {
  it("carries the point it reached and refuses to call it optimal", () => {
    expect(stopped.status).toBe("failed");
    expect(stopped.failure_type).toBe("not_converged");
    // The four fields the page needs to show a best point honestly.
    expect(typeof stopped.best_ks_reached).toBe("number");
    expect(typeof stopped.best_c_reached).toBe("number");
    expect(typeof stopped.best_cost_reached).toBe("number");
    expect(typeof stopped.iterations).toBe("number");
    expect(stopped.bound_hits).toEqual({});
    // The route's own rule: a stopped search has no optimum to name.
    expect(stopped).not.toHaveProperty("optimal_ks");
    expect(stopped).not.toHaveProperty("optimal_c");
  });

  it("carries scipy's own stop message", () => {
    expect(String(stopped.message)).toContain("without converging");
    expect(String(stopped.message)).toContain("ABNORMAL");
  });
});

describe("parsing the route's answers", () => {
  it("reads a stopped search as a best point, not as an error", () => {
    const result = parseAutoTuneResult(stopped);
    expect(result.kind).toBe("best_point");
    if (result.kind !== "best_point") return;
    expect(result.ks).toBe(stopped.best_ks_reached);
    expect(result.c).toBe(stopped.best_c_reached);
    expect(result.cost).toBe(stopped.best_cost_reached);
    expect(result.iterations).toBe(stopped.iterations);
    expect(result.message).toBe(String(stopped.message));
    expect(result.boundHits).toEqual({});
  });

  it("reads a converged search as converged, with its point", () => {
    const result = parseAutoTuneResult(converged);
    expect(result.kind).toBe("converged");
    if (result.kind !== "converged") return;
    expect(result.ks).toBe(converged.optimal_ks);
    expect(result.c).toBe(converged.optimal_c);
  });

  it("does not show a point the route did not send", () => {
    const missing = { status: "failed", failure_type: "not_converged", message: "stopped" };
    expect(parseAutoTuneResult(missing).kind).toBe("error");

    const unevaluable = { status: "failed", failure_type: "evaluation_failed", message: "boom" };
    expect(parseAutoTuneResult(unevaluable).kind).toBe("error");

    expect(parseAutoTuneResult(null).kind).toBe("error");
  });

  it("names the bound a point sits on in the route's own words", () => {
    expect(boundHitLines({ k_s: "upper" })).toEqual(["k_s at its upper bound"]);
    expect(boundHitLines({ k_s: "lower", c: "upper" })).toEqual([
      "k_s at its lower bound",
      "c at its upper bound",
    ]);
    expect(boundHitLines({})).toEqual([]);
  });
});

describe("the page shows a best point instead of an error", () => {
  it("sends the stopped answer through the parser rather than testing for status success", () => {
    expect(page).toContain("parseAutoTuneResult(data)");
    expect(page).not.toContain('data?.status !== "success"');
  });

  it("renders it under the best-point label, with the stop reason and the objective", () => {
    expect(page).toContain("AUTO_TUNE_BEST_POINT_LABEL");
    expect(page).toContain('data-testid="ai-proposal-stopped"');
    expect(page).toContain("The search did not converge, so this is not an optimum");
    expect(page).toContain("Objective at that point:");
    expect(page).toContain("plus any suspension-travel penalty");
  });

  it("says which bound the point sits on, and does not apply a point that changes nothing", () => {
    expect(page).toContain("boundHitLines(tuneProposal.stopped.boundHits)");
    // Apply is only offered when there is something to apply: a best point equal to the setup
    // already on the page has nothing to write into the parameters.
    const applyBlock = page.slice(page.indexOf('data-testid="ai-proposal-apply"') - 400);
    expect(applyBlock.slice(0, 400)).toContain("tuneProposal.changes.length > 0");
  });

  it("keeps the label honest about what it is", () => {
    expect(AUTO_TUNE_BEST_POINT_LABEL).toBe("Best point from a run that did not converge");
  });
});

/**
 * The route answers three shapes, and the page must render each one in its own words.
 *
 * A refusal is the shape the panel had never seen: the profile is longer than the cap, so the
 * optimiser is never run. Reading that as "the search did not converge" is a cause the server
 * never gave, which is the fault #564 fixed one component over.
 */
const REFUSAL = {
  status: "failed",
  failure_type: "profile_too_long",
  message: "Road profile of 45.0 s is longer than the 20 s limit for a synchronous run. Shorten the profile to 20 s or less.",
  max_profile_duration_s: 20,
};

describe("the three shapes the route answers with", () => {
  it("a converged search renders its own sentence", () => {
    const parsed = parseAutoTuneResult(converged);
    expect(parsed.kind).toBe("converged");
    expect(parsed.message).toBe(converged.message);
    expect(parsed.message.length).toBeGreaterThan(0);
  });

  it("a stopped search renders the best point and its stop reason", () => {
    const parsed = parseAutoTuneResult(stopped);
    expect(parsed.kind).toBe("best_point");
    expect(parsed.message).toBe(stopped.message);
  });

  it("a refusal renders the server's sentence, and never claims a convergence failure", () => {
    expect(parseAutoTuneResult(REFUSAL).kind).toBe("error");
    const said = autoTuneRefusalMessage(REFUSAL);
    expect(said).toBe(REFUSAL.message);
    expect(said.toLowerCase()).not.toContain("did not converge");
    expect(said).toContain("20 s");
  });

  it("a refusal with no sentence still says what is known, and names no cause", () => {
    const said = autoTuneRefusalMessage({ status: "failed", failure_type: "profile_too_long" });
    expect(said).toBe("The optimiser refused this request");
    expect(said.toLowerCase()).not.toContain("converge");
  });

  it("the page asks for the refusal sentence instead of composing one", () => {
    expect(page).toContain("showToast(autoTuneRefusalMessage(data)");
    expect(page).not.toContain('formatApiError(data, "The optimiser did not converge")');
  });
});
