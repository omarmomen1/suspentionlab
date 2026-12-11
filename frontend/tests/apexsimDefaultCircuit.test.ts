/**
 * The ApexSim page opens on Silverstone, and the circuit selector shows it as the chosen circuit.
 *
 * The opening circuit is load-bearing: it is the circuit a visitor's first Run is solved on, and the
 * one every panel on the page describes until they change it. The page used to open on
 * Spa-Francorchamps, the circuit with the largest seam gap in the reference set (18.6 % of v0 on
 * GT3, 13.5 % on FSAE, against a 2 % closure gate), so a first-time visitor's first lap was the one
 * the gate refuses. Silverstone GP is a closed, non-self-intersecting 5891 m reference layout with
 * named corners, guarded by tests/apexsim/test_reference_circuits_and_ggv.py.
 *
 * This renders the real page and reads the selected option out of the markup. A search of page.tsx
 * for "ref-silverstone-gp" would pass even if the value never reached the selector, which is the
 * thing that decides what the visitor is actually looking at.
 *
 * The circuit selector sits behind the "All inputs" disclosure, which is collapsed on first paint, so
 * NumbersColumn is replaced here with a version that shows its inputs immediately. Everything else is
 * the real page: the real SetupControlRail receives whatever circuit the page selected.
 */

import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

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

// The inputs card is collapsed until the user opens it; show it, so the selector the user would
// reach is in the markup. Nothing about the page's choice of circuit is stubbed.
vi.mock("../components/studio/NumbersColumn", () => ({
  default: ({ rows, allInputs }: any) =>
    React.createElement(
      "div",
      null,
      React.createElement(
        "dl",
        null,
        (rows ?? []).map((r: any) =>
          React.createElement("div", { key: r.label }, `${r.label}: ${r.value}`)
        )
      ),
      allInputs
    ),
}));

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import ApexSimStudioPage from "../app/apexsim/page";

const TRACK_SELECT_ID = "apexsim-track-select";

function renderPage(): string {
  const user: AuthUser = {
    user_id: "user-apex-default-1",
    email: "chassis@team.io",
    name: "Chassis Engineer",
    plan: "FREE",
    onboarding_complete: true,
  };
  const ctxValue: any = {
    user,
    token: "cookie-session",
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
    React.createElement(
      AuthContext.Provider,
      { value: ctxValue },
      React.createElement(ApexSimStudioPage)
    )
  );
}

/** The circuit selector's options, as the browser receives them. */
function trackOptions(markup: string): { value: string; label: string; selected: boolean }[] {
  const select = markup.match(
    new RegExp(`<select id="${TRACK_SELECT_ID}"[\\s\\S]*?</select>`)
  );
  expect(select, `no #${TRACK_SELECT_ID} in the rendered page`).not.toBeNull();
  const options = [...select![0].matchAll(/<option value="([^"]*)"([^>]*)>([\s\S]*?)<\/option>/g)];
  return options.map(([, value, attrs, label]) => ({
    value,
    label: label.trim(),
    selected: attrs.includes("selected"),
  }));
}

describe("ApexSim opening circuit", () => {
  it("opens on Silverstone, and the selector shows Silverstone as the chosen circuit", () => {
    const options = trackOptions(renderPage());

    const selected = options.filter((option) => option.selected);
    expect(selected, "exactly one circuit is selected").toHaveLength(1);
    expect(selected[0].value).toBe("ref-silverstone-gp");
    expect(selected[0].label).toContain("Silverstone GP");
  });

  it("offers the opening circuit as a real entry in the list, so the default is one the user can see", () => {
    const options = trackOptions(renderPage());
    const silverstone = options.find((option) => option.value === "ref-silverstone-gp");

    expect(silverstone, "Silverstone is not in the circuit list").toBeDefined();
    expect(silverstone!.label).toContain("5891 m");
  });
});
