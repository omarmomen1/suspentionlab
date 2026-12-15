/**
 * A Team Pass upsell must not tell a Pro buyer that Pro is missing Pro.
 *
 * Measured on the live build on 15 December: /settings showed "TEAM PASS REQUIRED - $499 / yr"
 * over a list of four capabilities - the 7-DOF full-car solvers, telemetry correlation, the
 * Pareto optimiser and PDF/MATLAB export - every one of which Pro Engineer includes at $79.
 * The panel rendered the Pro deliverables for both gates, so the one place a buyer goes to
 * find out what the next tier adds told them the tier they were on had less than it does.
 *
 * The gates, read from the backend rather than from the copy:
 *   full car        api/routes/simulate/full_car.py:27   require_plan(PRO)
 *   correlation     api/routes/correlation_routes.py:36  require_plan(PRO)
 *   Pareto          api/routes/optimize.py:41            require_plan(PRO)
 *   PDF report      api/routes/report_routes.py:302      require_plan(PRO)
 *   MATLAB export   components/DataExport.tsx:79         PlanGate required="PRO"
 * and what the next tier actually gates:
 *   teams/seats     api/routes/teams_routes.py:68        plan == ENTERPRISE
 *   approvals       api/routes/decision_routes.py:36     require_plan(ENTERPRISE)
 *   CAE interop     api/routes/export_routes.py:49/96/151 require_plan(ENTERPRISE)
 */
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

beforeEach(() => {
  resetAccessChipClaims();
  auth.user = { plan: "PRO" };
  auth.loading = false;
  auth.entitlement = "ready";
  auth.retryEntitlement = vi.fn(async () => {});
});

const PRO_ONLY_TITLES = [
  "7-DOF Full-Car & Bicycle Solvers",
  "MoTeC / AiM CSV Telemetry Correlation",
  "Multi-Objective Pareto Optimizer",
  "PDF Report & MATLAB Exports",
];

/** React escapes ampersands, so the titles are compared as they appear in the markup. */
const escaped = (title: string) => title.replace(/&/g, "&amp;");

function render(required: "PRO" | "ENTERPRISE", feature: string) {
  return renderToStaticMarkup(
    // eslint-disable-next-line react/no-children-prop -- children is required by PlanGateProps
    React.createElement(PlanGate, {
      required,
      feature,
      children: React.createElement("div", null, "cockpit"),
    })
  );
}

describe("the Team Pass gate sells the Team Pass", () => {
  it("does not list a single capability Pro Engineer already includes", () => {
    // A PRO user hitting a Team-Pass-only feature: the panel they see must not repeat Pro back.
    const html = render("ENTERPRISE", "Signed approvals");
    for (const title of PRO_ONLY_TITLES) {
      expect(html, title).not.toContain(escaped(title));
    }
  });

  it("says what the tier actually adds, in terms the code gates", () => {
    const html = render("ENTERPRISE", "Signed approvals");
    expect(html).toMatch(/seat/i);
    expect(html).toMatch(/shared workspace/i);
    expect(html).toMatch(/approval/i);
    expect(html).toMatch(/FMU|Simulink|Adams/);
  });

  it("still carries the price it charges, unchanged", () => {
    const html = render("ENTERPRISE", "Signed approvals");
    expect(html).toContain("$499");
    expect(html).toContain("TEAM PASS");
  });
});

describe("the Pro gate still sells Pro", () => {
  it("lists the four Pro deliverables to a buyer without Pro", () => {
    auth.user = { plan: "FREE" };
    const html = render("PRO", "Full-car solvers");
    for (const title of PRO_ONLY_TITLES) {
      expect(html, title).toContain(escaped(title));
    }
    expect(html).toContain("$79");
  });

  it("does not advertise team seats to someone who is not in a team", () => {
    auth.user = { plan: "FREE" };
    const html = render("PRO", "Full-car solvers");
    expect(html).not.toMatch(/shared workspace/i);
  });
});
