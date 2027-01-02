import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import { EVIDENCE_ROWS, WIRING_GUARDS, WRONG_ITEMS } from "../lib/validation/measuredValidation";
import runFile from "../lib/apexsimLandingRun.json";
import HomePage from "../app/page";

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

function renderPage(): string {
  const ctxValue: any = {
    user: null,
    token: null,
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
    React.createElement(AuthContext.Provider, { value: ctxValue }, React.createElement(HomePage)),
  )
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

const html = renderPage();

describe("the landing page sells two flagships and does not blur their state", () => {
  it("presents ApexSim as shipping and Twin as not built", () => {
    expect(html).toContain("ApexSim 2.0");
    expect(html).toContain("Ships today");
    expect(html).toContain("Not built");
    expect(html).toContain("No price, no date, no waitlist");
  });

  it("stamps the Twin screen as an illustration rather than a result", () => {
    expect(html).toContain("Illustration");
    expect(html).toContain("design study, not from a customer");
  });

  it("puts no price on Twin", () => {
    const start = html.indexOf('data-testid="flagship-twin"');
    const twin = html.slice(start, html.indexOf("</article>", start));
    expect(twin.length).toBeGreaterThan(500);
    expect(twin).not.toMatch(/\$\d/);
  });
});

describe("the measured block is three statements about one car, not a tick list", () => {
  // The panel was trimmed to the height budget: the evidence table, the wiring-guard block and the
  // prose around them became two compact lines. Every figure and every claim is still on the page -
  // what went is the layout, not the evidence.
  it("carries exactly two evidence rows, and says so", () => {
    expect(EVIDENCE_ROWS.length).toBe(2);
    expect(html).toContain("The only two rows that read as a check");
    for (const row of EVIDENCE_ROWS) {
      expect(html).toContain(row.quantity);
      expect(html).toContain(row.model);
      expect(html).toContain(row.reference);
      expect(html).toContain(row.difference);
    }
  });

  it("never calls a closed form on measured inputs a measurement", () => {
    for (const row of EVIDENCE_ROWS) {
      expect(row.referenceKind).toContain("CLOSED FORM");
      expect(row.referenceKind).not.toMatch(/^MEASURED$/);
    }
    // The reference kind is still stated on the page, in lower case inside the line.
    expect(html.toLowerCase()).toContain("closed form on measured inputs");
    // The harness's internal dependence label must not reach the page.
    expect(html).not.toContain("MEASURED_ONLY");
    expect(html).not.toContain("MEASURED ONLY");
  });

  it("keeps the three zero-delta rows out of the evidence block and labels them as wiring", () => {
    expect(WIRING_GUARDS.length).toBe(3);
    for (const guard of WIRING_GUARDS) {
      expect(guard.reference).toBe(guard.model);
      expect(html).toContain(guard.quantity);
    }
    expect(html).toContain("wiring guards");
    expect(html).toContain("0.00%");
    expect(html).toContain("nothing more");
  });

  it("drops the seven input rows from the panel entirely", () => {
    expect(html).not.toContain("7 of 7");
    expect(html).not.toContain("evidence-row-IN.");
    // They survive as one sentence about the car, which is what they are.
    expect(html).toContain("representative car of its class");
  });

  it("shows what the engine gets wrong, with a status and a reason", () => {
    expect(WRONG_ITEMS.some((i) => i.status === "DEFECT")).toBe(true);
    expect(WRONG_ITEMS.some((i) => i.status === "CANNOT_RUN")).toBe(true);
    for (const item of WRONG_ITEMS) {
      expect(html).toContain(`wrong-item-${item.id}`);
    }
    expect(html).toContain("calls an understeering car neutral");
    expect(html).toContain("cannot appear as a validation at all");
  });

  it("claims no total, because adding those kinds of evidence together is the failure", () => {
    expect(html).not.toMatch(/in total|overall score|validation score/i);
  });
});

describe("the ApexSim panel shows a real run and its own record", () => {
  it("carries the run record, not just a shape", () => {
    expect(runFile.solver_converged).toBe(true);
    expect(runFile.git_sha).toMatch(/^[0-9a-f]{7,40}$/);
    expect(runFile.run_hash).toMatch(/^[0-9a-f]{64}$/);
    expect(html).toContain("Input manifest hash");
    expect(html).toContain("Confidence tier");
  });

  it("does not present the preset lap as a measured-car result", () => {
    expect(html).toContain("none is measured");
    expect(runFile.measured_input_count).toBe(0);
  });
});
