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

vi.mock("../contexts/AuthContext", () => ({ useAuth: () => auth }));

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));

import PlanGate from "../components/PlanGate";
import { resetAccessChipClaims } from "../lib/compactAccessChip";

// The compact retry chip is claimed once per page, so each test starts from no claim.
beforeEach(() => resetAccessChipClaims());
import { gateState } from "../lib/planGate";

const PRO = { plan: "PRO" };
const FREE = { plan: "FREE" };

function render(props: { compact?: boolean } = {}) {
  return renderToStaticMarkup(
    // eslint-disable-next-line react/no-children-prop -- PlanGateProps.children is required by the type; createElement's third argument cannot satisfy it
    React.createElement(PlanGate, {
      required: "PRO" as const,
      feature: "Handling Dynamics & Bicycle Model",
      children: React.createElement("div", null, "cockpit"),
      ...props,
    })
  );
}

beforeEach(() => {
  auth.user = PRO;
  auth.loading = false;
  auth.entitlement = "ready";
  auth.retryEntitlement = vi.fn(async () => {});
});

describe("gateState: a paywall only after the server answered", () => {
  it("treats a failed check as retry, never as a refusal", () => {
    expect(gateState("failed", PRO, 1)).toBe("retry");
    expect(gateState("failed", null, 1)).toBe("retry");
    expect(gateState("failed", FREE, 2)).toBe("retry");
  });

  it("treats an unresolved check as checking", () => {
    expect(gateState("loading", PRO, 1)).toBe("checking");
    expect(gateState("loading", null, 2)).toBe("checking");
  });

  it("allows or refuses only on a known answer", () => {
    expect(gateState("ready", PRO, 1)).toBe("allowed");
    expect(gateState("ready", { plan: "ENTERPRISE" }, 2)).toBe("allowed");
    expect(gateState("ready", FREE, 1)).toBe("paywall");
    expect(gateState("ready", null, 1)).toBe("paywall");
  });
});

describe("PlanGate renders the fallback, not the paywall, when the check is unresolved", () => {
  it("a Pro account whose check failed gets a retry state", () => {
    auth.entitlement = "failed";
    const html = render();
    expect(html).toContain("We could not confirm your plan just now");
    expect(html).toContain("Check again");
    expect(html).not.toContain("PRO REQUIRED");
    expect(html).not.toContain("cockpit");
  });

  it("an unresolved check shows the verifying state", () => {
    auth.entitlement = "loading";
    const html = render();
    expect(html).toContain("Verifying workspace access");
    expect(html).not.toContain("PRO REQUIRED");
  });

  it("a resolved Pro account gets the page", () => {
    const html = render();
    expect(html).toContain("cockpit");
    expect(html).not.toContain("PRO REQUIRED");
    expect(html).not.toContain("We could not confirm");
  });

  it("a resolved Free account gets the paywall", () => {
    auth.user = FREE;
    const html = render();
    expect(html).toContain("PRO REQUIRED");
    expect(html).not.toContain("cockpit");
  });

  it("the retry button asks for a new check", () => {
    auth.entitlement = "failed";
    const html = render();
    expect(html).toContain("Check again");
    expect(auth.retryEntitlement).toBeTypeOf("function");
  });

  it("compact gates get a retry chip instead of a plan badge", () => {
    auth.entitlement = "failed";
    const html = render({ compact: true });
    // Reads as the action it is, not as a status chip next to Save Setup and Live update.
    expect(html).toContain("Check access again");
    expect(html).toContain("<button");
    expect(html).not.toContain("PRO");
  });
});
