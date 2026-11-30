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
  usePathname: () => "/settings",
}));

vi.mock("../components/TeamSettings", () => ({ default: () => null }));
vi.mock("../components/WebhooksCard", () => ({ default: () => null }));

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import SettingsPage from "../app/settings/page";

function makeUser(overrides: Partial<AuthUser> = {}): AuthUser {
  return {
    user_id: "user-1",
    email: "omarmomen685@gmail.com",
    name: "omar momen",
    plan: "PRO",
    onboarding_complete: true,
    ...overrides,
  };
}

function renderSettings(loading: boolean, user: AuthUser | null): string {
  const ctxValue: any = {
    user,
    token: user ? "tok" : null,
    loading,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    authHeader: () => ({}),
    fetchWithAuth: vi.fn(),
    can: () => false,
    refreshSession: vi.fn(),
  };
  return renderToStaticMarkup(
    React.createElement(AuthContext.Provider, { value: ctxValue }, React.createElement(SettingsPage))
  );
}

describe("Settings page does not show a wrong plan before the session resolves", () => {
  it("renders a profile skeleton, not 'Free Sandbox', while loading", () => {
    const html = renderSettings(true, null);
    expect(html).toContain('data-testid="settings-profile-skeleton"');
    expect(html).toContain('aria-busy="true"');
    // The anonymous fallbacks must not reach first paint for a signed-in user.
    expect(html).not.toContain("Free Sandbox");
    expect(html).not.toContain("Pro Engineer ($79/mo)");
    expect(html).not.toContain(">—<");
  });

  it("shows the real Pro profile once the session resolves", () => {
    const html = renderSettings(false, makeUser({ plan: "PRO" }));
    expect(html).not.toContain('data-testid="settings-profile-skeleton"');
    expect(html).toContain("omar momen");
    expect(html).toContain("omarmomen685@gmail.com");
    expect(html).toContain("Pro Engineer ($79/mo)");
    expect(html).not.toContain("Free Sandbox");
  });

  it("still shows Free Sandbox for a genuinely free account after loading", () => {
    const html = renderSettings(false, makeUser({ plan: "FREE" }));
    expect(html).toContain("Free Sandbox");
    expect(html).not.toContain('data-testid="settings-profile-skeleton"');
  });
});
