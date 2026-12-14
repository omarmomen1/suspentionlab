import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { AuthContext, type AuthUser } from "../contexts/AuthContext";

// The pages are written for the classic JSX runtime, so React has to be global
// when they are rendered outside Next.
(globalThis as any).React = React;

/**
 * The legal, status and pricing pages are the ones a customer reads before they
 * trust us with a card, so their claims are tested by rendering them and reading
 * what a visitor would see. These used to be asserted by opening the .tsx file
 * and matching strings, which broke whenever the page was reformatted even
 * though the page said exactly the same thing.
 */

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/",
}));

/** What the visitor reads: markup with the HTML entities decoded. */
function visibleText(markup: string): string {
  return markup
    .replace(/&#x27;/g, "'")
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

function render(node: React.ReactElement, plan: AuthUser["plan"] = "FREE"): string {
  const user: AuthUser = {
    user_id: "user-1",
    email: "reader@example.com",
    name: "Reader",
    plan,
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
  return visibleText(
    renderToStaticMarkup(React.createElement(AuthContext.Provider, { value: ctxValue }, node)),
  );
}

describe("data processing addendum", () => {
  it("says it is a template and not legal advice, and names the transfer mechanism", async () => {
    const { default: DpaPage } = await import("../app/legal/dpa/page");
    const text = render(React.createElement(DpaPage));
    expect(text).toContain("not legal advice");
    expect(text).toContain("Standard Contractual Clauses");
  });
});

describe("subprocessor list", () => {
  it("names every vendor that touches customer data", async () => {
    const { default: SubprocessorsPage } = await import("../app/legal/subprocessors/page");
    const text = render(React.createElement(SubprocessorsPage));
    for (const vendor of ["Vercel", "Neon", "Gumroad", "Stripe"]) {
      expect(text).toContain(vendor);
    }
  });
});

describe("security page", () => {
  it("claims no certification it does not hold and says what a pen test is not", async () => {
    const { default: SecurityPage } = await import("../app/legal/security/page");
    const text = render(React.createElement(SecurityPage));
    expect(text).toContain("Not certified");
    expect(text.toLowerCase()).toContain("penetration test");
  });
});

describe("status page", () => {
  it("shows the endpoint it probes and the support response targets", async () => {
    const { default: StatusPage } = await import("../app/status/page");
    const text = render(React.createElement(StatusPage));
    expect(text).toContain("/health");
    expect(text).toContain("First response");
  });
});

describe("pricing page", () => {
  it("offers a real purchase path for the paid tiers", async () => {
    const { default: PricingPage } = await import("../app/pricing/page");
    // A signed-out buyer sees the card as a buyer: the Pro card is the one with the
    // dead-link history, and a PRO user's own card is marked as their active plan.
    const text = render(React.createElement(PricingPage), "FREE");
    // The purchase path is a checkout that exists, not an invoice mailto to a domain that
    // does not resolve: suspensionlab.pro is NXDOMAIN on A, MX and NS.
    expect(text).toContain("Buy on Gumroad ($79)");
    expect(text).toContain("https://gumroad.com/l/suspensionlab-pro");
    expect(text).not.toContain("mailto:enterprise@suspensionlab.pro");
    // The page's own contact path is an address that resolves, and no address at the
    // dead domain survives anywhere on it.
    expect(text).toContain("mailto:omarmomen685@gmail.com");
    expect(text).not.toContain("@suspensionlab.pro");
    expect(text).toContain("the checkout figure is the one that applies");
    expect(text).toContain("FSAE50");
  });

  it("names the export tier the price includes", async () => {
    const { default: PricingPage } = await import("../app/pricing/page");
    const text = render(React.createElement(PricingPage), "PRO");
    expect(text).toContain("MSC Adams & MATLAB/Simulink export");
  });
});
