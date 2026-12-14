import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

const auth = vi.hoisted(() => ({
  user: null as any,
  loading: false,
  entitlement: "ready" as "loading" | "ready" | "failed",
  retryEntitlement: vi.fn(async () => {}),
}));
const nav = vi.hoisted(() => ({ path: "/correlation" as string | null }));

vi.mock("../contexts/AuthContext", () => ({ useAuth: () => auth }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.path }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));

import PlanGate, { CheckingPanel } from "../components/PlanGate";
import { checkIsSlow, SLOW_CHECK_HINT_MS } from "../lib/planGate";
import { checkEntitlement, ENTITLEMENT_STEP_TIMEOUT_MS } from "../lib/entitlementCheck";
import { signInHref } from "../lib/signInHref";

const ME = "/api/v1/auth/me";
const json = (b: unknown, s: number) => new Response(JSON.stringify(b), { status: s });
const never = () => new Promise<never>(() => {});

function render(path: string) {
  nav.path = path;
  return renderToStaticMarkup(
    React.createElement(PlanGate, { required: "PRO" as const, feature: "x", children: React.createElement("div", null, "cockpit") }),  // eslint-disable-line react/no-children-prop -- PlanGateProps.children is required by the type; createElement's third argument cannot satisfy it
  );
}

beforeEach(() => {
  auth.user = null;
  auth.loading = false;
  auth.entitlement = "ready";
});

describe("the check never hangs and never rejects", () => {
  it("a /auth/me that never answers resolves as unanswered", async () => {
    expect((await checkEntitlement(true, never as any, ME, async () => true, 20)).kind).toBe("unanswered");
  });
  it("a refresh that never answers after a 401 resolves as session-expired, not a hang", async () => {
    const me = vi.fn(async () => json({}, 401));
    expect((await checkEntitlement(true, me, ME, never as any, 20)).kind).toBe("session-expired");
    expect((await checkEntitlement(false, me, ME, never as any, 20)).kind).toBe("anonymous");
  });
  it("a refresh that throws is a failed refresh", async () => {
    const me = vi.fn(async () => json({}, 401));
    const out = await checkEntitlement(true, me, ME, async () => { throw new Error("boom"); }, 20);
    expect(out.kind).toBe("session-expired");
  });
  it("a 200 with a body that is not JSON is unanswered, not an unhandled rejection", async () => {
    const me = vi.fn(async () => new Response("<html>gateway</html>", { status: 200 }));
    expect((await checkEntitlement(true, me, ME, async () => true, 20)).kind).toBe("unanswered");
  });
});

describe("timing: failures are immediate, slowness is calm", () => {
  it("a clean 401 pair resolves at once with the default timeout, never waiting on it", async () => {
    const me = vi.fn(async () => json({}, 401));
    const t0 = Date.now();
    const out = await checkEntitlement(true, me, ME, async () => false);
    expect(out.kind).toBe("session-expired");
    expect(Date.now() - t0).toBeLessThan(500);
  });
  it("the calm hint comes after the slowest healthy load (7 s) and well before the hard bound", () => {
    expect(SLOW_CHECK_HINT_MS).toBeGreaterThan(7000);
    expect(ENTITLEMENT_STEP_TIMEOUT_MS).toBeGreaterThanOrEqual(SLOW_CHECK_HINT_MS * 2);
    expect(checkIsSlow(SLOW_CHECK_HINT_MS - 1)).toBe(false);
    expect(checkIsSlow(SLOW_CHECK_HINT_MS)).toBe(true);
  });
  it("a fresh check shows only the spinner; a slow one adds a calm note and a sign-in link, not the retry alarm", () => {
    const fresh = renderToStaticMarkup(React.createElement(CheckingPanel, { signIn: "/auth/login?redirect=%2Fcorrelation" }));
    expect(fresh).toContain("Verifying workspace access");
    expect(fresh).not.toContain("plan-gate-slow");
    const slow = renderToStaticMarkup(React.createElement(CheckingPanel, { signIn: "/auth/login?redirect=%2Fcorrelation", initialElapsedMs: SLOW_CHECK_HINT_MS }));
    expect(slow).toContain("Verifying workspace access");
    expect(slow).toContain('data-testid="plan-gate-slow"');
    expect(slow).toContain("taking longer than usual");
    expect(slow).toContain('href="/auth/login?redirect=%2Fcorrelation"');
    expect(slow).not.toContain("could not confirm");
    expect(slow).not.toContain("plan-gate-retry");
  });
});

describe("the gate after a 401 offers a way back in", () => {
  it("failed entitlement (expired session) shows retry AND a sign-in link back to the page", () => {
    auth.entitlement = "failed";
    for (const page of ["/correlation", "/optimize", "/handling"]) {
      const html = render(page);
      expect(html).toContain('data-testid="plan-gate-retry"');
      expect(html).toContain('data-testid="plan-gate-signin"');
      expect(html).toContain(`href="/auth/login?redirect=${encodeURIComponent(page)}"`);
      expect(html).not.toContain("Verifying workspace access");
      expect(html).not.toContain("cockpit");
    }
  });
  it("signed-out paywall offers sign-in for an existing customer", () => {
    auth.entitlement = "ready";
    auth.user = null;
    const html = render("/optimize");
    expect(html).toContain("PRO REQUIRED");
    expect(html).toContain('href="/auth/login?redirect=%2Foptimize"');
  });
  it("a signed-in free user sees no sign-in link on the paywall", () => {
    auth.user = { plan: "FREE" };
    expect(render("/handling")).not.toContain("plan-gate-signin");
  });
  it("still-loading stays a spinner (the check is bounded now, so it ends)", () => {
    auth.entitlement = "loading";
    expect(render("/correlation")).toContain("Verifying workspace access");
  });
});

describe("signInHref", () => {
  it("carries same-site paths only", () => {
    expect(signInHref("/handling")).toBe("/auth/login?redirect=%2Fhandling");
    expect(signInHref(null)).toBe("/auth/login?redirect=%2F");
    expect(signInHref("//evil.example")).toBe("/auth/login?redirect=%2F");
    expect(signInHref("https://evil.example")).toBe("/auth/login?redirect=%2F");
  });
});
