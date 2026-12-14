import { describe, it, expect } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

import {
  mapWorkspaceToApexSimOverrides,
  WORKSPACE_DAMPER_RATE_REFERENCE,
} from "../lib/apexsimClient";
import DamperScopePanel from "../components/apexsim/DamperScopePanel";

const SETUP = { c_damper_front: 2500, c_damper_rear: 2700 };

function solved() {
  const loop = { velocity_m_per_s: [0, 0.1, 0.2, 0.1, 0], force_n: [0, 90, 140, 60, 0] };
  return {
    run: { run_hash: "abc", confidence_tier: "MIXED_ASSUMED", solver_warnings: [], epistemic_warnings: [] },
    conservation: {
      scope: "TIME_DOMAIN_DAMPER_PULSE_CHECK",
      verdict: "CONSERVED",
      damper_work_bump_j: -6.5,
      damper_work_rebound_j: -1.6,
      residual_j: 8.7e-5,
      epsilon: 1.07e-5,
      hysteresis: { FL: loop, FR: loop, RL: loop, RR: loop },
      per_corner: {
        FL: { peak_damper_velocity_m_per_s: 0.2, peak_damper_force_n: 140 },
        FR: { peak_damper_velocity_m_per_s: 0.2, peak_damper_force_n: 140 },
        RL: { peak_damper_velocity_m_per_s: 0.2, peak_damper_force_n: 140 },
        RR: { peak_damper_velocity_m_per_s: 0.2, peak_damper_force_n: 140 },
      },
    },
    conservation_note: "time-domain heave/damper impulse check",
  } as any;
}

describe("workspace damper rate: the axis is unresolved and the surface says so", () => {
  it("passes the workspace damper rate through unconverted, bump and rebound alike", () => {
    const out = mapWorkspaceToApexSimOverrides(null, SETUP as any);
    expect(out.damper_bump_front_n_s_per_m).toBe(2500);
    expect(out.damper_rebound_front_n_s_per_m).toBe(2500);
    expect(out.damper_bump_rear_n_s_per_m).toBe(2700);
    expect(out.damper_rebound_rear_n_s_per_m).toBe(2700);
    // no 1.35 rebound ratio and no motion ratio: every mapped value is a number the user typed
    expect(Object.values(out).every((v) => v === 2500 || v === 2700)).toBe(true);
  });

  it("declares the reference axis unresolved", () => {
    expect(WORKSPACE_DAMPER_RATE_REFERENCE).toBe("unresolved");
  });

  it("labels the damper surface before a run", () => {
    const html = renderToStaticMarkup(React.createElement(DamperScopePanel, { simResult: null }));
    expect(html).toContain("Damper rate: reference axis unresolved");
  });

  it("labels the damper surface after a run, when the damper work is on screen", () => {
    const html = renderToStaticMarkup(React.createElement(DamperScopePanel, { simResult: solved() }));
    expect(html).toContain("Damper rate: reference axis unresolved");
    expect(html).toContain("TIME_DOMAIN_DAMPER_PULSE_CHECK");
  });
});
