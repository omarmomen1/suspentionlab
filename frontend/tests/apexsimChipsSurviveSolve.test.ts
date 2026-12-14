import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

import ApexSimHeader from "../components/apexsim/ApexSimHeader";
import WorkspaceStatusBar from "../components/WorkspaceStatusBar";
import { WorkspaceProvider } from "../contexts/WorkspaceContext";
import { AuthContext } from "../contexts/AuthContext";

/** Rule 4's chip requirement: SIMULATION ONLY (UNCORRELATED) and the unmeasured aero chip
 *  must be on every ApexSim surface, in the solved state as well as the default one. */

const AERO_UNMEASURED = "Aero: unmeasured reference estimate";

const PRESET_VALIDATION = {
  run_hash: "preset-hash-0123456789",
  confidence_tier: "MIXED_ASSUMED",
  epistemic_warnings: ["ASSUMED_DEFAULT:mass_kg"],
  missing_quantities: [],
  assumed_defaults: ["mass_kg"],
  unsourced_quantities: [],
  checked_quantities: 34,
  provenance_counts: { ASSUMED_DEFAULT: 34 },
  aero_basis: {
    basis: "SCALAR_COEFFICIENTS",
    provenance: ["ASSUMED_DEFAULT"],
    source_ref: null,
    ride_height_dependence: false,
    badge: "UNMEASURED_REFERENCE_ESTIMATE",
    note: "single static ClA and CdA with no ride-height dependence; an unmeasured reference estimate",
  },
};

function solved(aeroBasis: any = PRESET_VALIDATION.aero_basis) {
  return {
    run: {
      lap_completed: true,
      solver_converged: true,
      seam_speed_change_ms: 0.0001,
      seam_gap_ms: 0.41,
      seam_gap_pct: 0.1,
      seam_excess_ms2: 0,
      passes_used: 7,
      epistemic_warnings: [],
      confidence_tier: "MIXED_ASSUMED",
      solver_warnings: [],
      run_hash: "abcdef1234567890",
      peak_lat_g: 2.0,
      lap_time_s: 30.5,
    },
    truth_manifest: { validation: { ...PRESET_VALIDATION, aero_basis: aeroBasis } },
    conservation: { verdict: "CONSERVED", scope: "TIME_DOMAIN_DAMPER_PULSE_CHECK", damper_work_j: -8.1, epsilon: 1.07e-5 },
  } as any;
}

function renderHeader(simResult: any, activeValidation: any) {
  return renderToStaticMarkup(
    React.createElement(ApexSimHeader, { simResult, activeValidation, isRunning: false })
  );
}

describe("the ApexSim chips survive a solve", () => {
  it("shows the unmeasured aero chip on the loaded page, before any run", () => {
    const html = renderHeader(null, PRESET_VALIDATION as any);
    expect(html).toContain("aero-basis-pill");
    expect(html).toContain(AERO_UNMEASURED);
  });

  it("still shows it once a run is loaded", () => {
    const html = renderHeader(solved(), null);
    expect(html).toContain("aero-basis-pill");
    expect(html).toContain(AERO_UNMEASURED);
  });

  it("shows it even when a run reports no aerodynamics basis at all", () => {
    const html = renderHeader(solved(null), null);
    expect(html).toContain("aero-basis-pill");
    expect(html).toContain(AERO_UNMEASURED);
  });

  it("keeps SIMULATION ONLY (UNCORRELATED) on screen while a run is loaded", () => {
    const auth: any = {
      user: null,
      token: null,
      loading: false,
      login: vi.fn(),
      register: vi.fn(),
      logout: vi.fn(),
      authHeader: () => ({}),
      fetchWithAuth: vi.fn(),
      can: () => false,
      refreshSession: vi.fn(),
    };
    const html = renderToStaticMarkup(
      React.createElement(
        AuthContext.Provider,
        { value: auth },
        React.createElement(WorkspaceProvider, null, React.createElement(WorkspaceStatusBar))
      )
    );
    expect(html).toContain("SIMULATION ONLY (UNCORRELATED)");
  });
});
