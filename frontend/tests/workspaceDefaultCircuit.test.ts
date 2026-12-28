/**
 * The workspace opens on Silverstone, so the status strip and the ApexSim studio agree.
 *
 * The strip sits directly above the studio and names the circuit the workspace holds. When the
 * studio opened on Silverstone and the strip still said "Circuit de Spa-Francorchamps", the first
 * screen contradicted itself: one page, two answers to "which circuit am I on". The workspace default
 * is now the same circuit the studio opens on.
 *
 * This renders the real strip against the real workspace provider, whose initial state is the default
 * workspace, so it reads the name a visitor actually sees rather than the constant behind it.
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

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import { DEFAULT_TRACK_ID, WorkspaceProvider } from "../contexts/WorkspaceContext";
import WorkspaceStatusBar from "../components/WorkspaceStatusBar";

function renderStrip(): string {
  const user: AuthUser = {
    user_id: "user-workspace-default-1",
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
      React.createElement(
        WorkspaceProvider,
        null,
        React.createElement(WorkspaceStatusBar)
      )
    )
  );
}

describe("workspace default circuit", () => {
  it("names Silverstone in the status strip a visitor sees above the studio", () => {
    const strip = renderStrip();

    expect(strip).toContain("Silverstone GP");
    expect(strip).not.toContain("Spa-Francorchamps");
  });

  it("is the same circuit the studio opens on", () => {
    expect(DEFAULT_TRACK_ID).toBe("silverstone-gp");
  });
});
