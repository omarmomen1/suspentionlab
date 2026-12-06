import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { AuthContext, type AuthUser } from "../contexts/AuthContext";

(globalThis as any).React = React;

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/setup-engineering",
}));

vi.mock("next/dynamic", () => ({
  default: () => () => null,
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

function render(node: React.ReactElement): string {
  const user: AuthUser = {
    user_id: "user-1",
    email: "engineer@example.com",
    name: "Engineer",
    plan: "PRO",
    onboarding_complete: true,
  };
  const auth: any = {
    user,
    token: null,
    loading: false,
    entitlement: "ready",
    retryEntitlement: vi.fn(async () => {}),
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

/**
 * CC BY-SA 4.0 requires the dataset to be credited to whoever reads the numbers computed
 * from it. The setup-engineering page is where those numbers appear, so the credit has to
 * be on screen there, in the state the page opens in, without the reader doing anything.
 */
describe("setup engineering dataset credit", () => {
  it("names the dataset, its authors, the DOI and the licence on the results page", async () => {
    const { default: SetupEngineeringPage } = await import("../app/setup-engineering/page");
    const text = render(React.createElement(SetupEngineeringPage));

    expect(text).toContain("METHOD VALIDATION ON A ROAD CAR, NOT GT3 VALIDATION");
    expect(text).toContain("Stanford 'Vehicle Dynamics Dataset for Highly Dynamic Automated Driving'");
    expect(text).toContain("Mori, Aggarwal, Broadbent, Kobayashi, Gerdes");
    expect(text).toContain("DOI 10.25740/hh613qz0317");
    expect(text).toContain("CC BY-SA 4.0");
    expect(text).toContain("Thunderhill Raceway Park");
  });

  it("is part of the results surface, not a separate page or a hidden footer", async () => {
    const { default: SetupEngineeringPage } = await import("../app/setup-engineering/page");
    const markup = render(React.createElement(SetupEngineeringPage));
    expect(markup).toContain('data-testid="dataset-attribution"');
  });
});
