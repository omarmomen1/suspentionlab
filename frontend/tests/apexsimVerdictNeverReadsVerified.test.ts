/**
 * A run whose solver did not converge never reads as verified.
 *
 * This is the "a failure never comes back looking like a result" rule on the surface the app
 * keeps. The ApexSim cockpit takes its words from `verdictLabelFor` and its pill colour from
 * `mapResultToV2`, so both have to agree: a completed lap whose cyclic boundary never closed is
 * a failed run, even when the endpoint reports a PASS alongside it.
 *
 * What this pins, and what it cannot: it drives the page's own label function and the real status
 * map, so a change to either that lets a non-converged run read as verified fails here. It does
 * not render the cockpit, so it cannot catch a JSX change that stops using these two.
 */
import { describe, expect, it } from "vitest";
import { mapResultToV2 } from "../lib/v2/status";
import { verdictLabelFor } from "../app/apexsim/page";

const VERIFIED_WORDING = /verif|converg|pass|ok\b|good|valid/i;

describe("a non-converged run never reads as verified", () => {
  it("labels a completed run with a failed solver as Failed, not Converged", () => {
    const label = verdictLabelFor(false, { solver_converged: false });
    expect(label).toBe("Failed");
    expect(label).not.toMatch(VERIFIED_WORDING);
  });

  it("does not map a completed, non-converged run to VERIFIED even when the endpoint says PASS", () => {
    // The case that used to slip through: lap_completed true, status PASS, solver never closed.
    expect(
      mapResultToV2({ lap_completed: true, solver_converged: false, status: "PASS" }),
    ).not.toBe("VERIFIED");
    expect(mapResultToV2({ lap_completed: true, solver_converged: false, status: "PASS" })).toBe("FAILED");
  });

  it("still says Converged and VERIFIED when the solver did converge", () => {
    expect(verdictLabelFor(false, { solver_converged: true })).toBe("Converged");
    expect(mapResultToV2({ lap_completed: true, solver_converged: true, status: "PASS" })).toBe("VERIFIED");
  });

  it("keeps the running and not-run words", () => {
    expect(verdictLabelFor(true, null)).toBe("Running");
    expect(verdictLabelFor(false, null)).toBe("Not run");
    expect(mapResultToV2(null)).toBe("NOT_RUN");
  });
});
