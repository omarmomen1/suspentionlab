import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { AuthContext, type AuthUser } from "../contexts/AuthContext";

/**
 * Studio pages used to be checked by opening their .tsx and matching strings.
 * This renders the page and reads what it says, so moving a heading or renaming
 * a local constant no longer fails a test that has nothing to do with behaviour.
 *
 * Only copy that is on screen without interaction can be checked this way. The
 * durability and NVH disclaimers live inside panels that render only when they
 * are pinned, and there is no DOM harness here to pin one, so those stay as
 * static checks in the Python suite and are listed as such in that PR.
 */

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/",
}));

vi.mock("next/dynamic", () => ({
  default: () => () => null,
}));

vi.mock("../contexts/WorkspaceContext", () => ({
  useWorkspace: () => ({
    vehicle: {
      id: "veh-1",
      name: "Test GT3",
      version: "v1",
      mass_kg: 1300,
      wheelbase_m: 2.7,
      track_width_m: 1.6,
      cg_height_m: 0.45,
    },
    setup: {
      id: "set-1",
      name: "Baseline",
      version: "REV-01",
      k_spring_front: 135000,
      k_spring_rear: 150000,
      c_damper_front: 2500,
      c_damper_rear: 2700,
      k_arb_front: 450,
      k_arb_rear: 380,
      ride_height_front_mm: 43,
      ride_height_rear_mm: 45,
      camber_front_deg: -2,
      toe_front_deg: 0,
    },
    track: null,
    vehicles: [],
    setups: [],
    loading: false,
    error: null,
  }),
  DEFAULT_VEHICLE_ID: "veh-1",
  DEFAULT_SETUP_ID: "set-1",
  DEFAULT_TRACK_ID: "trk-1",
}));

vi.mock("../components/sim/Plot", () => ({
  default: () => React.createElement("div", { "data-testid": "plot-stub" }),
}));

function visibleText(markup: string): string {
  return markup
    .replace(/&#x27;/g, "'")
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

function render(node: React.ReactElement, plan: AuthUser["plan"] = "PRO"): string {
  const user: AuthUser = {
    user_id: "user-1",
    email: "engineer@example.com",
    name: "Engineer",
    plan,
    onboarding_complete: true,
  };
  const auth: any = {
    user,
    token: "cookie-session",
    loading: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    authHeader: () => ({}),
    fetchWithAuth: vi.fn(),
    can: () => true,
    refreshSession: vi.fn(),
  };
  return visibleText(
    renderToStaticMarkup(React.createElement(AuthContext.Provider, { value: auth }, node)),
  );
}

describe("experiment builder", () => {
  it("starts from a concrete hypothesis instead of an empty form", async () => {
    const { default: ExperimentPage } = await import("../app/experiment/page");
    const text = render(React.createElement(ExperimentPage));
    expect(text).toContain("What happens if I increase front spring rate (k_s) by 10%?");
  });
});
