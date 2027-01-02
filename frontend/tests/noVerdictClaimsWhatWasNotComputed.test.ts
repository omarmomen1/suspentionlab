/**
 * Two verdicts that overstated what the build computed.
 *
 * The apexsim header's pill put the per-pass speed change on its face, so beside "SEAM NOT CLOSED"
 * the only number a reader saw was a delta of zero, while the 6.66 m/s gap that makes the lap
 * non-cyclic lived in a hover. And the lap-sim page invented a model version, "ApexSim-Contract",
 * whenever the server sent none, which put a badge naming a contract no document defines beside the
 * word CONVERGED.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { modelVersionLabel } from "../lib/lapSimModelVersion";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

import ApexSimHeader from "../components/apexsim/ApexSimHeader";

const VALIDATION = {
  run_hash: "preset-hash-0123456789",
  confidence_tier: "MIXED_ASSUMED",
  epistemic_warnings: [],
  missing_quantities: [],
  assumed_defaults: [],
  unsourced_quantities: [],
  checked_quantities: 34,
  provenance_counts: { ASSUMED_DEFAULT: 34 },
};

function openSeam(overrides: Record<string, unknown> = {}) {
  return {
    run: {
      lap_completed: false,
      solver_converged: false,
      seam_closed: false,
      seam_speed_change_ms: 0.0,
      seam_gap_ms: 6.66,
      seam_gap_pct: 18.6,
      seam_excess_ms2: 0,
      passes_used: 1,
      epistemic_warnings: [],
      confidence_tier: "MIXED_ASSUMED",
      solver_warnings: ["start/finish seam does not close"],
      run_hash: "abcdef1234567890",
      peak_lat_g: 2.0,
      lap_time_s: 30.5,
      ...overrides,
    },
    truth_manifest: { validation: VALIDATION },
    conservation: null,
  } as any;
}

/** The text a reader sees, with every attribute stripped: a hover is not the face of the page. */
function faceText(simResult: any): string {
  return rendered(simResult).replace(/\s(title|aria-label|data-[a-z-]+)="[^"]*"/g, "");
}

function rendered(simResult: any): string {
  return renderToStaticMarkup(
    React.createElement(ApexSimHeader, { simResult, activeValidation: VALIDATION as any, isRunning: false })
  )
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

describe("the seam pill shows the figure that decides the lap is not cyclic", () => {
  it("puts the excess over the longitudinal limit on the face, beside the words", () => {
    // The end-speed gap moved into the hover: beside the word CONVERGED a bare percentage read as
    // the page contradicting itself. What decides closure is the excess, so that is the number on
    // the face, and it is still reported there on a lap the engine refuses.
    const face = faceText(openSeam({ seam_excess_ms2: 2.5 }));
    expect(face).toContain("SEAM NOT CLOSED");
    expect(face).toContain("seam excess 2.50 m/s²");
  });

  it("does not let a zero per-pass delta be the only number beside the warning", () => {
    const face = faceText(openSeam({ seam_excess_ms2: 2.5 }));
    const pill = face.slice(face.indexOf("SEAM NOT CLOSED"));
    // the face carries the excess before it carries the per-pass delta
    expect(pill.indexOf("seam excess")).toBeLessThan(
      pill.indexOf("per pass") === -1 ? Infinity : pill.indexOf("per pass")
    );
  });
});

describe("the lap-sim page does not invent a model version", () => {
  it("returns nothing when the server sent nothing", () => {
    expect(modelVersionLabel(undefined)).toBeNull();
    expect(modelVersionLabel(null)).toBeNull();
    expect(modelVersionLabel("   ")).toBeNull();
  });

  it("never names a contract no document defines", () => {
    expect(modelVersionLabel(undefined)).not.toBe("ApexSim-Contract");
  });

  it("passes through the version the server did send", () => {
    expect(modelVersionLabel("ApexSim-QSS-MultiBody-v3.0")).toBe("ApexSim-QSS-MultiBody-v3.0");
  });
});
