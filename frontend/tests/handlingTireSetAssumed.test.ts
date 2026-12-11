/**
 * The handling page's understeer gradient comes from the app's built-in Pacejka tire
 * coefficients until a .tir file is uploaded. Those coefficients are not measured tire data, so
 * the page has to say so at the number: a reader who sees 0.52 deg/G cannot tell from the number
 * itself that it came from a placeholder tire, and the same page prints that gradient in more
 * than one place.
 *
 * The page is rendered here rather than read as source, because the claim is about what a reader
 * sees. The badge is on the label of each Kus cell, and the sentence sits beside the numbers in
 * the same column, as visible text rather than a hover title.
 */
import { describe, expect, it, vi } from "vitest";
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
  usePathname: () => "/handling",
}));

vi.mock("next/dynamic", () => ({
  default: () => () => null,
}));

vi.mock("../components/sim/Plot", () => ({
  default: () => null,
}));

vi.mock("../contexts/WorkspaceContext", () => ({
  useWorkspace: () => ({
    mode: "DEMO",
    setMode: vi.fn(),
    vehicle: null,
    setup: null,
    track: null,
    tire: null,
    simulation: {},
    validation: {},
    telemetry: {},
    sessionName: "",
    modelVersion: "",
    activeVehicleContext: {},
    resetToDefaults: vi.fn(),
  }),
}));

import { AuthContext } from "../contexts/AuthContext";
import HandlingPage from "../app/handling/page";
import { HANDLING_TIRE_SET_ASSUMED_REASON, HANDLING_TIRE_SET_ASSUMED_SENTENCE, tireSetOrigin } from "../lib/handlingTireProvenance";
import { verdictPillLabel } from "../lib/v2/status";

function renderPage(): string {
  const ctx: any = {
    user: { user_id: "user-1", email: "eng@team.io", name: "Test Engineer", plan: "PRO", onboarding_complete: true },
    token: "tok",
    loading: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    authHeader: () => ({}),
    fetchWithAuth: vi.fn(),
    can: () => true,
    refreshSession: vi.fn(),
  };
  return renderToStaticMarkup(
    React.createElement(AuthContext.Provider, { value: ctx }, React.createElement(HandlingPage)),
  );
}

/** The note's own block, so a sentence somewhere else on the page cannot stand in for it. */
function blockWith(html: string, testId: string): string {
  const start = html.indexOf(`data-testid="${testId}"`);
  if (start < 0) return "";
  const end = html.indexOf("</div>", start);
  return html.slice(start, end < 0 ? html.length : end);
}

/** Text a reader sees: tags and their attributes are gone, entities are left as they are. */
function visibleText(html: string): string {
  return html.replace(/<[^>]*>/g, "");
}

describe("the handling page names the tire set behind its understeer gradient", () => {
  const html = renderPage();

  it("badges the cockpit numbers the product's own notice says are tire-derived", () => {
    // The scope is the notice's inventory: the understeer gradient, the peak lateral acceleration,
    // the tire envelopes and the axle that limits first. Peak grip is not left beside a badged
    // gradient as if it were measured, and the axle conclusion does not outlive the caveat.
    for (const id of [
      "handling.number.understeer_gradient",
      "handling.number.peak_lat_g",
      "handling.number.limiting_axle",
    ]) {
      expect(html).toContain(`data-testid="provenance-${id}"`);
    }
  });

  it("does not badge the number that is not a tire-set output", () => {
    // Yaw time constant is a vehicle transient property: yaw inertia, mass and wheelbase set it,
    // with the tire set as one input among several. A tire badge would attribute the whole number
    // to the tires, so it stays plain.
    expect(html).not.toContain('data-testid="provenance-handling.number.yaw_time_constant"');
  });

  it("badges both Kus readings, the peak lateral acceleration and the limiting axle in the rail", () => {
    for (const id of ["kus_mean", "kus_at_limit", "peak_lat_g", "limiting_axle"]) {
      expect(html).toContain(`data-testid="verdict-provenance-${id}"`);
    }
  });

  it("says it in words beside the numbers, as visible text", () => {
    const note = blockWith(html, "handling-tire-set-assumed");
    expect(note).not.toBe("");
    expect(visibleText(note)).toContain("not a measurement of this car");
    expect(visibleText(note)).toContain("Upload a .tir to replace them.");
  });

  it("names the tire set rather than leaving a bare ASSUMED chip to be decoded", () => {
    expect(HANDLING_TIRE_SET_ASSUMED_SENTENCE).toContain("model's default Pacejka MF 5.2 set");
    expect(visibleText(blockWith(html, "handling-tire-set-assumed-badge"))).toContain("ASSUMED");
  });

  it("says what the verdict pill is checking, so it cannot be read as verified data", () => {
    // The pill reports the model's own checks. On this page it is never VERIFIED (a VALIDATED
    // tier is gated down to PROVISIONAL without measured data), and naming the subject keeps the
    // card consistent with the badges under it.
    expect(verdictPillLabel({ status: "WARNING" }, false)).toBe("Model checks: Warning");
    expect(verdictPillLabel({ status: "VERIFIED" }, false)).toBe("Model checks: Verified");
    expect(verdictPillLabel({ status: "NOT_RUN", label: "No baseline" }, false)).toBe("No baseline");
    expect(verdictPillLabel({ status: "WARNING" }, true)).toBe("Solving");
  });

  it("claims nothing about a tire set the visitor supplied", () => {
    expect(tireSetOrigin(null)).toEqual({
      provenance: "ASSUMED_DEFAULT",
      provenanceReason: HANDLING_TIRE_SET_ASSUMED_REASON,
    });
    // The route reads an empty object as "not supplied" (`if p_copy.get("tire_coeffs")`), so the
    // page must not treat it as the visitor's own coefficients.
    expect(tireSetOrigin({})?.provenance).toBe("ASSUMED_DEFAULT");
    expect(tireSetOrigin({ pDx1: 1.5 })).toBeNull();
  });
});
