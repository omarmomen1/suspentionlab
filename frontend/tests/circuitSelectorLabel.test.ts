/**
 * The circuit selector states each circuit's length once.
 *
 * The presets endpoint names its tracks with the length already in the name ("Silverstone GP
 * (5891 m)") and also carries length_m, so the selector appended a second one and painted
 * "Silverstone GP (5891 m) (5891 m)". That was survivable while Spa was the opening circuit; the
 * opening circuit is now the one that shows, so the first thing the selector painted was a doubled
 * length.
 *
 * This renders the real rail with the shape the endpoint actually returns and with a name that has no
 * length in it, so the rule is pinned in both directions rather than special-cased for one circuit.
 */

import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("../contexts/WorkspaceContext", () => ({
  useWorkspace: () => ({
    vehicle: { id: "v1", name: "Test FSAE", version: "v1", mass_kg: 300, wheelbase_m: 1.55, track_width_m: 1.2, cg_height_m: 0.3 },
    setup: { id: "s1", name: "Baseline", version: "REV-01", k_spring_front: 135000, k_spring_rear: 150000, c_damper_front: 2500, c_damper_rear: 2700, k_arb_front: 450, k_arb_rear: 380, ride_height_front_mm: 43, ride_height_rear_mm: 45, camber_front_deg: -2.0, toe_front_deg: 0 },
  }),
}));

import { AuthContext } from "../contexts/AuthContext";
import SetupControlRail from "../components/apexsim/SetupControlRail";

const AUTH_VALUE: any = {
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

const noop = () => {};

function renderRail(tracks: any[]): string {
  const rail = React.createElement(SetupControlRail, {
      presets: { vehicles: [], tires: [], tracks } as any,
      selectedVehicleId: "preset-gt3-1300kg",
      selectedTrackId: tracks[0]?.track_id ?? "",
      overrides: {},
      activeManifest: null,
      tireParseResult: null,
      tirText: "",
      tirError: null,
      tirLoading: false,
      simLoading: false,
      canRunSolver: false,
      onSelectVehicle: noop,
      onSelectTrack: noop,
      onChangeOverride: noop,
      onApplyBatchOverrides: noop,
      onResetOverrides: noop,
      onTirTextChange: noop,
      onParseTir: noop,
      onClearCustomTir: noop,
      onRunSimulation: noop,
    } as any);
  return renderToStaticMarkup(
    React.createElement(AuthContext.Provider, { value: AUTH_VALUE }, rail)
  );
}

function optionLabels(markup: string): string[] {
  const select = markup.match(/<select id="apexsim-track-select"[\s\S]*?<\/select>/);
  expect(select, "no circuit selector in the rendered rail").not.toBeNull();
  return [...select![0].matchAll(/<option value="[^"]*"[^>]*>([\s\S]*?)<\/option>/g)].map(([, label]) =>
    label.trim()
  );
}

describe("circuit selector labels", () => {
  it("does not repeat a length the circuit name already carries", () => {
    const labels = optionLabels(
      renderRail([
        { track_id: "ref-silverstone-gp", name: "Silverstone GP (5891 m)", length_m: 5891 },
      ])
    );

    expect(labels).toEqual(["Silverstone GP (5891 m)"]);
    expect(labels[0]).not.toContain("(5891 m) (5891 m)");
  });

  it("adds the length when the circuit name does not carry one", () => {
    const labels = optionLabels(
      renderRail([{ track_id: "ref-plain", name: "Plain Circuit", length_m: 1234 }])
    );

    expect(labels).toEqual(["Plain Circuit (1234 m)"]);
  });
});
