import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { AuthContext, type AuthUser } from "../contexts/AuthContext";
import { SPRING_RATE_AXIS_TEXT, springRateLabel } from "../lib/springRateAxis";

(globalThis as any).React = React;

/**
 * Every page that prints a spring rate has to say which end of the motion ratio it is measured at,
 * because the product holds two different numbers for the same car: a rate at the spring seat, which
 * the solver turns into a wheel rate with k_s * MR^2, and a rate already at the wheel, which it uses
 * as it stands. These tests read the labels the pages actually print, not the page source.
 */

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _p, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/",
}));
vi.mock("../contexts/WorkspaceContext", () => ({
  useWorkspace: () => ({
    vehicle: null,
    activeVehicleContext: null,
    setVehicle: vi.fn(),
    setup: {
      id: "x", k_spring_front: 32000, k_spring_rear: 38000, c_damper_front: 2400, c_damper_rear: 2800,
      k_arb_front: 45000, k_arb_rear: 22000, ride_height_front_mm: 28, ride_height_rear_mm: 42,
      camber_front_deg: -3.2, toe_front_deg: 0.1,
    },
    setSetup: vi.fn(),
    track: null,
    setTrack: vi.fn(),
  }),
  WorkspaceProvider: ({ children }: any) => children,
}));

const auth: any = {
  user: { user_id: "u", email: "e@x.com", name: "R", plan: "PRO", onboarding_complete: true } as AuthUser,
  token: "cookie-session",
  loading: false,
  login: vi.fn(), register: vi.fn(), logout: vi.fn(),
  authHeader: () => ({}),
  fetchWithAuth: vi.fn(async () => new Response("{}", { status: 500 })),
  can: () => true,
  refreshSession: vi.fn(),
};

function visibleText(markup: string): string {
  return markup
    .replace(/&#x27;/g, "'").replace(/&#39;/g, "'").replace(/&quot;/g, '"')
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
}

async function renderPage(path: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ path);
  return visibleText(renderToStaticMarkup(
    React.createElement(AuthContext.Provider, { value: auth }, React.createElement(mod.default)),
  ));
}

describe("one wording per axis", () => {
  it("says the same words everywhere", () => {
    expect(springRateLabel("seat")).toBe("Spring rate (at the spring seat)");
    expect(springRateLabel("wheel")).toBe("Spring rate (at the wheel)");
    expect(springRateLabel("unresolved")).toBe("Spring rate (used as a wheel rate, no motion ratio applied)");
    // The half-car page's axle-total qualifier shares the parenthesis rather than stacking two.
    expect(springRateLabel("wheel", "axle total, both wheels"))
      .toBe("Spring rate (axle total, both wheels, at the wheel)");
  });
});

describe("pages whose model converts through the motion ratio say so", () => {
  it("durability", async () => {
    const m: any = await import("../app/durability/page");
    expect(m.DURABILITY_SPRING_RATE_LABEL).toBe("Spring rate (at the spring seat)");
  });

  it("experiment builder", async () => {
    const m: any = await import("../app/experiment/page");
    expect(m.EXPERIMENT_SPRING_RATE_LABEL).toBe("Spring rate (at the spring seat)");
  });

  it("optimizer", async () => {
    const m: any = await import("../app/optimize/page");
    // The KPI keeps its own name and takes only the axis words from the shared constant.
    expect(m.OPTIMIZE_SPRING_RATE_LABEL).toBe("Best compromise spring rate (at the spring seat)");
  });

  it("quarter car", async () => {
    const m: any = await import("../app/quarter-car/page");
    expect(m.QUARTER_CAR_SPRING_RATE_LABEL).toBe("Spring rate (at the spring seat)");
  });

  it("lap sim", async () => {
    const m: any = await import("../app/lap-sim/page");
    expect(m.lapSimSpringRateLabel("Front")).toBe("Front Spring Rate (at the spring seat)");
    expect(m.lapSimSpringRateLabel("Rear")).toBe("Rear Spring Rate (at the spring seat)");
  });

  it("full car", async () => {
    const m: any = await import("../app/full-car/page");
    expect(m.fullCarSpringRateLabel("Front")).toBe("Front Spring Rate (per corner, at the spring seat)");
    expect(m.fullCarSpringRateLabel("Rear")).toBe("Rear Spring Rate (per corner, at the spring seat)");
  });
});

describe("pages whose model takes the rate at the wheel say so", () => {
  it("half car", async () => {
    const m: any = await import("../app/half-car/page");
    expect(m.halfCarSpringRateLabel("Front")).toBe("Front Spring rate (axle total, both wheels, at the wheel)");
    expect(m.halfCarSpringRateLabel("Rear")).toBe("Rear Spring rate (axle total, both wheels, at the wheel)");
  });
});

describe("a page that applies no motion ratio states the gap instead of picking an axis", () => {
  it("nvh label", async () => {
    const m: any = await import("../app/nvh/page");
    expect(m.NVH_SPRING_RATE_LABEL).toBe(`Spring rate (${SPRING_RATE_AXIS_TEXT.unresolved})`);
  });

  it("nvh prints it where the number is", async () => {
    const text = await renderPage("../app/nvh/page");
    expect(text).toContain("Spring rate (used as a wheel rate, no motion ratio applied)");
    expect(text).not.toMatch(/Spring rate\s+25,000/); // the bare label is gone
  });
});

describe("the pages that already stated their axis keep stating it, in the same words", () => {
  it("active suspension page prints the seat wording", async () => {
    const text = await renderPage("../app/active/page");
    expect(text).toContain("Spring rate (at the spring seat)");
  });
});
