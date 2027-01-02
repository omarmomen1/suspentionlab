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
 * The seam tooltip has to say what the page actually knows, and the page's knowledge changed.
 *
 * It used to read "the seam's longitudinal consistency is not evaluated at this node spacing",
 * because no shipped configuration moved seam_excess_ms2 off zero and a constant was not a finding.
 * That was the wrong reading of the zero: the excess is the physical closure test - how far the
 * start/finish segment asks for more longitudinal acceleration than the limit the rest of the lap
 * obeys - and zero means the segment is inside it. The closure gate now rests on it.
 *
 * The end-speed gap stays reported, in the same sentence, because it is large on a lap that is
 * perfectly closed and reads as a contradiction when it sits unexplained beside the word converged.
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
      seam_closed: true,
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

  it("reports the seam gap and says why the two ends differ", () => {
    expect(text).toContain("The start and end speeds differ by 6.66 m/s (2.9 % of entry speed)");
    expect(text).toContain("one segment apart");
  });

  it("says a zero excess means the segment is inside the limit, not that nothing was checked", () => {
    expect(text).toContain("it asks for no more than the car's longitudinal limit");
    expect(text).not.toContain("not evaluated at this node spacing");
  });

  it("puts the figure that decides closure beside the words, not the end-speed gap", () => {
    // Beside the word CONVERGED a bare 23 per cent reads as the page contradicting itself.
    expect(text).toContain("seam excess 0.00 m/s²");
    expect(text).not.toContain("· gap 6.66 m/s");
  });

  it("keeps the engine's thresholds out of the tooltip", () => {
    // The tightest shipped case is not a property of the visitor's lap: it belongs in the code
    // comment and the PR body, where someone diagnosing the check will look.
    expect(text).not.toContain("9.3 m");
    expect(text).not.toContain("14.8 m/s");
  });

  it("says a lap whose seam is outside the limit is not cyclic", () => {
    const open = renderedText(solved({ seam_closed: false, solver_converged: false, seam_excess_ms2: 2.5 }));
    expect(open).toContain("2.50 m/s² more than the car can deliver");
    expect(open).toContain("so the lap is not cyclic");
    expect(open).toContain("SEAM NOT CLOSED");
  });

  it("says a closed seam is cyclic", () => {
    expect(renderedText(solved({ seam_closed: true }))).toContain("so the lap is cyclic");
  });
});
