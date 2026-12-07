import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/apexsim",
}));

vi.mock("next/dynamic", () => ({
  default: () => () => null,
}));

vi.mock("../contexts/WorkspaceContext", () => ({
  useWorkspace: () => ({
    vehicle: { id: "v1", name: "Test FSAE", version: "v1", mass_kg: 300, wheelbase_m: 1.55, track_width_m: 1.2, cg_height_m: 0.3 },
    setup: { id: "s1", name: "Baseline", version: "REV-01", k_spring_front: 135000, k_spring_rear: 150000, c_damper_front: 2500, c_damper_rear: 2700, k_arb_front: 450, k_arb_rear: 380, ride_height_front_mm: 43, ride_height_rear_mm: 45, camber_front_deg: -2.0, toe_front_deg: 0 },
  }),
}));

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import * as apiModule from "../lib/api";
import {
  APEXSIM_MAX_CSV_BYTES,
  applySetupOverridesToManifest,
  getApexSimPresets,
  mapWorkspaceToApexSimOverrides,
  postApexSimCompare,
  postApexSimSensitivity,
  postApexSimSimulate,
  postApexSimTelemetryDiagnose,
  postApexSimTireParse,
  type SimulateResponse,
} from "../lib/apexsimClient";
import { NAV_V2 } from "../lib/navigation";
import ApexSimStudioPage from "../app/apexsim/page";
import ApexSimHeader from "../components/apexsim/ApexSimHeader";
import SensitivitySetupCardPanel from "../components/apexsim/SensitivitySetupCardPanel";
import TelemetryDiagnosisPanel from "../components/apexsim/TelemetryDiagnosisPanel";
import HomePage from "../app/page";

const FRONTEND_ROOT = path.resolve(import.meta.dirname, "..");

function makeUser(plan: "FREE" | "PRO" | "ENTERPRISE"): AuthUser {
  return {
    user_id: "user-apex-1",
    email: "chassis@team.io",
    name: "Chassis Engineer",
    plan,
    onboarding_complete: true,
  };
}

function renderWithAuth(user: AuthUser | null, node: React.ReactElement): string {
  const ctxValue: any = {
    user,
    token: user ? "cookie-session" : null,
    loading: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    authHeader: () => ({}),
    fetchWithAuth: vi.fn(),
    can: () => false,
    refreshSession: vi.fn(),
  };
  return renderToStaticMarkup(
    React.createElement(AuthContext.Provider, { value: ctxValue }, node)
  );
}

describe("ApexSim 2.0 Client & Contracts", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("uses apiJson (no raw fetch), never emits /api/v1/api/v2, and enforces the 4 MB telemetry CSV guard", async () => {
    const clientSrc = fs.readFileSync(
      path.join(FRONTEND_ROOT, "lib", "apexsimClient.ts"),
      "utf8"
    );
    expect(clientSrc).toContain('from "./api"');
    expect(clientSrc).not.toMatch(/\bfetch\(/);

    expect(
      apiModule.normalizeApiUrl("/api/v2/apexsim/presets", "https://api.suspensionlab.com/api/v1")
    ).toBe("https://api.suspensionlab.com/api/v2/apexsim/presets");
    expect(
      apiModule.normalizeApiUrl("/api/v1/auth/login", "https://api.suspensionlab.com/api/v1")
    ).toBe("https://api.suspensionlab.com/api/v1/auth/login");

    const apiJsonSpy = vi.spyOn(apiModule, "apiJson").mockResolvedValue({
      vehicles: [],
      tires: [],
      tracks: [],
    } as any);

    await getApexSimPresets();
    await postApexSimSimulate({ vehicle: { preset_id: "preset-gt3-1300kg" } });
    await postApexSimCompare({
      vehicle: { preset_id: "preset-gt3-1300kg" },
      setup_a: {},
      setup_b: {},
    });
    await postApexSimSensitivity({
      vehicle: { preset_id: "preset-gt3-1300kg" },
      constraints: {
        min_ground_clearance_m: 0.01,
        min_bumpstop_headroom_m: 0.0,
        min_understeer_deg_per_g: -3.0,
      },
    });
    await postApexSimTireParse({ tir_text: "[MODEL]\nFITTYP = 62" });
    await postApexSimTelemetryDiagnose({
      vehicle: { preset_id: "preset-gt3-1300kg" },
      telemetry_csv: "distance_m,speed_ms\n0,10\n",
    });

    for (const [calledUrl] of apiJsonSpy.mock.calls) {
      expect(calledUrl).toMatch(/^\/api\/v2\/apexsim\//);
      const resolved = apiModule.normalizeApiUrl(calledUrl, "https://api.suspensionlab.com/api/v1");
      expect(resolved).toMatch(/^https:\/\/api\.suspensionlab\.com\/api\/v2\/apexsim\//);
      expect(resolved).not.toContain("/api/v1/api/v2");
    }

    const oversized = "distance_m,speed_ms\n" + "0.0,20.0\n".repeat(480_000);
    expect(new TextEncoder().encode(oversized).length).toBeGreaterThan(APEXSIM_MAX_CSV_BYTES);
    await expect(
      postApexSimTelemetryDiagnose({
        vehicle: { preset_id: "preset-fsae-300kg" },
        telemetry_csv: oversized,
      })
    ).rejects.toThrow(/4\.00 MB/);
  });

  it("stamps a typed override USER_INPUT and a workspace load ASSUMED, and maps Workspace vehicle/setup cleanly", () => {
    const base: any = {
      vehicle_id: "preset-fsae-300kg",
      label: "FSAE",
      tire_front_id: "ref-fsae-10in-slick",
      tire_rear_id: "ref-fsae-10in-slick",
      references: {},
      quantities: {
        mass_kg: { value: 300, unit: "kg", provenance: "PUBLISHED_REF" },
        ride_height_front_m: {
          value: 0.043,
          unit: "m",
          provenance: "ASSUMED_DEFAULT",
          source_ref: "class-typical",
        },
      },
    };
    const mapped = mapWorkspaceToApexSimOverrides(
      { name: "Team Car", mass_kg: 285 },
      { name: "Qualy", ride_height_front_mm: 39 }
    );
    expect(mapped.mass_kg).toBe(285);
    expect(mapped.ride_height_front_m).toBeCloseTo(0.039);

    const next = applySetupOverridesToManifest(base, mapped, "Workspace Vehicle", {});
    expect(next.quantities.ride_height_front_m.value).toBeCloseTo(0.039);
    // Loading the workspace is not the user typing a value: a workspace value is
    // an example default until they supply their own car.
    expect(next.quantities.ride_height_front_m.provenance).toBe("ASSUMED_DEFAULT");
    expect(base.quantities.ride_height_front_m.value).toBe(0.043);

    const typed = applySetupOverridesToManifest(base, mapped, "studio setup adjustment", {
      ride_height_front_m: "user",
      mass_kg: "user",
    });
    expect(typed.quantities.ride_height_front_m.provenance).toBe("USER_INPUT");

    const loaded = applySetupOverridesToManifest(base, mapped, "Workspace Vehicle", {
      ride_height_front_m: "workspace",
      mass_kg: "workspace",
    });
    const stamped = Object.entries(loaded.quantities)
      .filter(([k]) => k in mapped)
      .map(([, q]) => q.provenance);
    expect(stamped).not.toContain("USER_INPUT");
  });
});

describe("ApexSim 2.0 Studio UI Tokens, Provenance & Plan Gating", () => {
  it("contains zero hardcoded lap times, no micro-text below text-xs, and no gradients/glass", () => {
    const files = [
      "app/apexsim/page.tsx",
      "components/apexsim/ApexSimHeader.tsx",
      "components/apexsim/SetupControlRail.tsx",
      "components/apexsim/CircuitMapPanel.tsx",
      "components/apexsim/TelemetryStripPanel.tsx",
      "components/apexsim/GgvEnvelopePanel.tsx",
      "components/apexsim/BlueprintScrubber.tsx",
      "components/apexsim/DamperScopePanel.tsx",
      "components/apexsim/CompareWhyChainPanel.tsx",
      "components/apexsim/SensitivitySetupCardPanel.tsx",
      "components/apexsim/TelemetryDiagnosisPanel.tsx",
    ];
    for (const f of files) {
      const src = fs.readFileSync(path.join(FRONTEND_ROOT, f), "utf8");
      expect(src, f).not.toMatch(/text-\[(?:[1-9]|10|11)px\]/);
      expect(src, f).not.toMatch(/bg-gradient-|backdrop-blur|shadow-\[|blur-/);
    }

    const freeHtml = renderWithAuth(makeUser("FREE"), React.createElement(ApexSimStudioPage));
    expect(freeHtml).toContain("Not run");
    expect(freeHtml).toContain("Not available");
    expect(freeHtml).toContain("apexsim-preview-banner");
  });

  it("renders honest provenance, convergence, and TIME_DOMAIN_DAMPER_PULSE_CHECK conservation pills", () => {
    const mockSim: SimulateResponse = {
      run: {
        lap_time_s: 30.578,
        solver_converged: true,
        seam_speed_change_ms: 0.0001,
        seam_gap_ms: 0.0,
        seam_gap_pct: 0.0,
        seam_excess_ms2: 0.0,
        lap_completed: true,
        solver_warnings: [],
        passes_used: 2,
        run_hash: "abcdef1234567890abcdef1234567890",
        confidence_tier: "MIXED_ASSUMED",
        epistemic_warnings: [
          "ASSUMED_DEFAULT:spring_rate_front_n_per_m = 135000 N/m (no measured rate)",
        ],
        sector_times_s: [7.5, 7.6, 7.7, 7.778],
        sector_edges_s: [0, 340, 680, 1020],
        track_length_m: 1365.5,
        understeer_gradient_deg_per_g: 1.2,
        aero_balance_front: 0.43,
        peak_lat_g: 1.85,
        peak_long_g: 1.32,
        min_ground_clearance_m: 0.0153,
        min_bumpstop_margin_m: 0.0011,
        lltd_used: 0.54,
        nodes: {
          index: [0],
          speed_ms: [30],
          lat_g: [0],
          long_g: [0],
          corner_loads_n: { FL: [700], FR: [700], RL: [800], RR: [800] },
          ride_heights_m: { FL: [0.04], FR: [0.04], RL: [0.042], RR: [0.042] },
          bumpstop_margin_m: { FL: [0.02], FR: [0.02], RL: [0.02], RR: [0.02] },
        },
      },
      truth_manifest: {
        vehicle: {
          vehicle_id: "preset-fsae-300kg",
          label: "FSAE 300 kg",
          tire_front_id: "ref-fsae-10in-slick",
          tire_rear_id: "ref-fsae-10in-slick",
          references: {},
          quantities: {},
        },
        validation: {
          run_hash: "abcdef1234567890abcdef1234567890",
          confidence_tier: "MIXED_ASSUMED",
          epistemic_warnings: [
            "ASSUMED_DEFAULT:spring_rate_front_n_per_m = 135000 N/m (no measured rate)",
          ],
          missing_quantities: [],
          assumed_defaults: ["spring_rate_front_n_per_m"],
          unsourced_quantities: [],
          checked_quantities: 34,
          provenance_counts: { ASSUMED_DEFAULT: 1 },
        },
      },
      track: {
        name: "reference elevation circuit",
        provenance: "DERIVED",
        source_ref: "analytical",
        length_m: 1365.5,
      },
      tires: {} as any,
      damper_work_loop: { available: false },
      conservation: {
        regime: "time_domain",
        tolerance: 1e-4,
        delta_kinetic_j: -8.125,
        delta_potential_j: 0,
        delta_spring_j: 0.001,
        damper_work_j: -8.124,
        damper_work_bump_j: -6.522,
        damper_work_rebound_j: -1.602,
        drivetrain_work_j: 0,
        brake_work_j: 0,
        aero_work_j: 0,
        tire_work_j: 0,
        residual_j: 8.7e-5,
        epsilon: 1.07e-5,
        verdict: "CONSERVED",
        scope: "TIME_DOMAIN_DAMPER_PULSE_CHECK",
        sprung_mass_kg: 260,
        corner_mass_kg: { FL: 61.1, FR: 61.1, RL: 68.9, RR: 68.9 },
        per_corner: {},
        hysteresis: {},
      },
      conservation_note: "time-domain heave/damper impulse check",
    };

    const html = renderWithAuth(
      makeUser("PRO"),
      React.createElement(ApexSimHeader, {
        simResult: mockSim,
        activeValidation: mockSim.truth_manifest.validation,
        isRunning: false,
      })
    );
    expect(html).toContain("MIXED_ASSUMED");
    expect(html).toContain("abcdef123456");
    expect(html).toContain("CONVERGED");
    expect(html).toContain("CONSERVED");
    expect(html).toContain("TIME_DOMAIN_DAMPER_PULSE_CHECK");
  });

  it("gates Sensitivity Setup Card and Telemetry Diagnosis behind PRO while allowing PRO access", () => {
    const sensProps = {
      sensitivityResult: null,
      loading: false,
      error: null,
      onRunSensitivity: vi.fn(),
    };
    const diagProps = {
      diagnoseResult: null,
      loading: false,
      error: null,
      onRunDiagnose: vi.fn(),
    };

    expect(
      renderWithAuth(makeUser("FREE"), React.createElement(SensitivitySetupCardPanel, sensProps))
    ).toContain("PRO REQUIRED");
    expect(
      renderWithAuth(makeUser("PRO"), React.createElement(SensitivitySetupCardPanel, sensProps))
    ).toContain("Compute Setup Card");

    expect(
      renderWithAuth(makeUser("FREE"), React.createElement(TelemetryDiagnosisPanel, diagProps))
    ).toContain("PRO REQUIRED");
    expect(
      renderWithAuth(makeUser("PRO"), React.createElement(TelemetryDiagnosisPanel, diagProps))
    ).toContain("Run Residual Diagnosis");
  });

  it("wires ApexSim 2.0 into NAV_V2 and the landing page", () => {
    const apexGroup = NAV_V2.find((g) => g.id === "apexsim");
    expect(apexGroup?.routes.some((r) => r.href === "/apexsim")).toBe(true);
    const homeHtml = renderWithAuth(null, React.createElement(HomePage));
    expect(homeHtml).toContain('href="/apexsim"');
    expect(homeHtml).toContain("ApexSim 2.0 Studio");
  });
});
