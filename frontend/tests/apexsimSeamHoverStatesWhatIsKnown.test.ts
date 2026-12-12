import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

import ApexSimHeader from "../components/apexsim/ApexSimHeader";

/**
 * The seam tooltip must say what the page actually knows. seam_excess_ms2 is a real computation
 * (lap_engine.py: max(0, |a_needed| - cap)), but no configuration the engine ships moves it off
 * zero, so the tooltip reported "inside the car's longitudinal limit" over a check that had never
 * evaluated anything: a constant presented as a finding.
 */

const VALIDATION = {
  run_hash: "preset-hash-0123456789",
  confidence_tier: "MIXED_ASSUMED",
  epistemic_warnings: ["ASSUMED_DEFAULT:mass_kg"],
  missing_quantities: [],
  assumed_defaults: ["mass_kg"],
  unsourced_quantities: [],
  checked_quantities: 34,
  provenance_counts: { ASSUMED_DEFAULT: 34 },
};

function solved(overrides: Record<string, unknown> = {}) {
  return {
    run: {
      lap_completed: true,
      solver_converged: true,
      seam_speed_change_ms: 0.0001,
      seam_gap_ms: 6.66,
      seam_gap_pct: 2.9,
      seam_excess_ms2: 0,
      passes_used: 7,
      epistemic_warnings: [],
      confidence_tier: "MIXED_ASSUMED",
      solver_warnings: [],
      run_hash: "abcdef1234567890",
      peak_lat_g: 2.0,
      lap_time_s: 30.5,
      ...overrides,
    },
    truth_manifest: { validation: VALIDATION },
    conservation: {
      verdict: "CONSERVED",
      scope: "TIME_DOMAIN_DAMPER_PULSE_CHECK",
      damper_work_j: -8.1,
      epsilon: 1.07e-5,
    },
  } as any;
}

function renderHeader(simResult: any) {
  return renderToStaticMarkup(
    React.createElement(ApexSimHeader, {
      simResult,
      activeValidation: VALIDATION as any,
      isRunning: false,
    })
  );
}

/** The rendered attribute is HTML-escaped, so read it the way a reader does. */
function renderedText(simResult: any): string {
  return renderHeader(simResult)
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

describe("the ApexSim seam tooltip says what is known", () => {
  const text = renderedText(solved());

  it("reports the seam gap it does know", () => {
    // The percentage is of entry speed; the branch that added the closure gate made that explicit.
    expect(text).toContain("Start/finish speeds differ by 6.66 m/s (2.9% of entry speed)");
  });

  it("says the seam's longitudinal consistency is not evaluated at this node spacing", () => {
    expect(text).toContain("not evaluated at this node spacing");
  });

  it("keeps the engine's thresholds out of the tooltip", () => {
    // 9.3 m and 14.8 m/s are the tightest shipped case, not a property of the visitor's lap: they
    // belong in the code comment and the PR body, where someone diagnosing the check will look.
    expect(text).not.toContain("9.3 m");
    expect(text).not.toContain("14.8 m/s");
  });

  it("says a lap whose seam did not close is not cyclic and does not report converged", () => {
    const open = renderedText(solved({ seam_closed: false }));
    expect(open).toContain("The lap is not cyclic, so it does not report converged.");
    expect(open).not.toContain("cyclic within the closure limit");
    // The closure fact does not replace the one about the longitudinal check: both are in the hover.
    expect(open).toContain("not evaluated at this node spacing");
  });

  it("says a closed seam is cyclic within the closure limit", () => {
    expect(renderedText(solved({ seam_closed: true }))).toContain("cyclic within the closure limit");
  });

  it("does not claim the seam is inside a limit nothing tested", () => {
    expect(text).not.toContain("inside the car's longitudinal limit");
  });
});
