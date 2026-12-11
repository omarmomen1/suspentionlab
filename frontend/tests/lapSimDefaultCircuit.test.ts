/**
 * The Lap Sim page opens on Silverstone, the same circuit the studio and the workspace strip do.
 *
 * The page had its own opening circuit, set independently of the studio's, so a visitor who moved from
 * /apexsim to /lap-sim was moved back to Spa without touching anything. One default, one meaning: the
 * circuit the product opens on is Silverstone everywhere it is set.
 *
 * This renders the real page with a signed-in user and reads the selected circuit chip out of the
 * markup, because that is what the visitor sees. The chip carries its own selected styling, so the
 * assertion is on the chip the page marks as chosen rather than on the circuit list, which holds both
 * circuits either way.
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
  usePathname: () => "/lap-sim",
}));

vi.mock("next/dynamic", () => ({
  default: () => () => null,
}));

vi.mock("../contexts/WorkspaceContext", () => ({
  useWorkspace: () => ({
    vehicle: null,
    setup: null,
    track: null,
    telemetry: null,
    mode: "PRODUCTION",
    pageVehicle: null,
    setVehicle: vi.fn(),
    setSetup: vi.fn(),
    setTrack: vi.fn(),
    setTelemetry: vi.fn(),
    setMode: vi.fn(),
    setPageVehicle: vi.fn(),
  }),
}));

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import LapSimPage from "../app/lap-sim/page";

function renderPage(): string {
  const user: AuthUser = {
    user_id: "user-lapsim-default-1",
    email: "chassis@team.io",
    name: "Chassis Engineer",
    plan: "PRO",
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
    React.createElement(AuthContext.Provider, { value: ctxValue }, React.createElement(LapSimPage))
  );
}

/** The circuit chip the page marks as chosen: the selected chip carries bg-signal/15. */
function selectedCircuitChip(markup: string): string {
  const chips = [
    ...markup.matchAll(/<button[^>]*class="([^"]*)"[^>]*>([^<]*\(\s?[\d,]+m\))<\/button>/g),
  ].filter(([, cls]) => cls.includes("bg-signal/15"));

  expect(chips, "the page marks exactly one circuit chip as selected").toHaveLength(1);
  return chips[0][2].trim();
}

describe("Lap Sim opening circuit", () => {
  it("opens on Silverstone", () => {
    expect(selectedCircuitChip(renderPage())).toContain("Silverstone");
  });
});
