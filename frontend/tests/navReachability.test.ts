import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

vi.mock("next/navigation", () => ({
  usePathname: () => "/14dof",
}));

vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _prefetch, ...props }: any) =>
    React.createElement("a", { href, ...props }, children),
}));

vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({
    user: null,
    loading: false,
    logout: vi.fn(),
    fetchWithAuth: vi.fn(),
  }),
}));

import Navbar from "../components/Navbar";
import MobileNav from "../components/MobileNav";
import { NAV_V2, STUDIO_TOOLS } from "../lib/navigation";

const FRONTEND_ROOT = path.join(__dirname, "..");

/** The ApexSim 2.0 lap-weekend pages: the studio page plus the seven that shipped with it. */
const LAP_PAGES = ["/apexsim", "/prerace", "/14dof", "/stint", "/aero", "/tire-load", "/weekend", "/runs"];

describe("every page the route config knows about is reachable from the nav", () => {
  it("carries every STUDIO_TOOLS route into NAV_V2", () => {
    const navRoutes = new Set(NAV_V2.flatMap((g) => g.routes.map((r) => r.href)));
    const missing = STUDIO_TOOLS.flatMap((g) => g.routes.map((r) => r.href)).filter((href) => !navRoutes.has(href));
    expect(missing, `routes declared in STUDIO_TOOLS but never rendered by the nav: ${missing.join(", ")}`).toEqual([]);
  });

  it("lists the eight ApexSim 2.0 lap pages under ApexSim 2.0", () => {
    const group = NAV_V2.find((g) => g.id === "apexsim");
    expect(group).toBeTruthy();
    const hrefs = group!.routes.map((r) => r.href);
    for (const href of LAP_PAGES) expect(hrefs, href).toContain(href);
  });

  it("has a real page file behind each lap page", () => {
    for (const href of LAP_PAGES) {
      const page = path.join(FRONTEND_ROOT, "app", ...href.split("/").filter(Boolean), "page.tsx");
      expect(fs.existsSync(page), `${href} has no app page`).toBe(true);
    }
  });

  it("renders ApexSim 2.0 as a dropdown, not a single plain link", () => {
    const html = renderToStaticMarkup(React.createElement(Navbar));
    // The chevron button is only rendered for groups with more than one route, so its
    // presence is the difference between a menu and the plain link that hid these pages.
    expect(html).toContain('id="studio-apexsim-dropdown-btn"');
    expect(html).toContain('href="/apexsim"');
    const group = NAV_V2.find((g) => g.id === "apexsim")!;
    expect(group.routes.length).toBeGreaterThan(1);
  });

  it("renders the lap pages in the mobile drawer too", () => {
    const html = renderToStaticMarkup(React.createElement(MobileNav, { defaultOpen: true }));
    for (const href of LAP_PAGES) expect(html, href).toContain(`href="${href}"`);
  });
});

describe("the paid setup-report listing is reachable", () => {
  /**
   * The page was built, its buttons reach live checkouts, and it was in no menu: a shop with no sign
   * on the door. These assertions are about reachability, not about the page's content.
   */
  it("is carried by NAV_V2, which feeds the desktop dropdowns and the mobile menu", () => {
    const navRoutes = NAV_V2.flatMap((g) => g.routes.map((r) => r.href));
    expect(navRoutes).toContain("/setup-reports");
    const group = NAV_V2.find((g) => g.routes.some((r) => r.href === "/setup-reports"));
    // Next to the other commercial link, in the group that holds the workspace entry points.
    expect(group?.id).toBe("overview");
  });

  it("is rendered in the header's utility cluster, in the same quiet weight as Docs", () => {
    const html = renderToStaticMarkup(React.createElement(Navbar));
    const at = [...html.matchAll(/href="\/setup-reports"/g)].map((m) => m.index ?? -1);
    expect(at.length).toBeGreaterThan(0);
    // The right-hand cluster hides these links below xl and styles them like Docs; the menu entries
    // built from NAV_V2 do not carry that class. This separates "a second way in for a visitor who
    // is looking for the price" from "the same entry rendered twice".
    const inUtilityCluster = at.some((i) => html.slice(i, i + 320).includes("hidden xl:inline-flex"));
    expect(inUtilityCluster).toBe(true);
    expect(html).toContain('href="/pricing"');
  });

  it("sits before Pricing in the menu, as it does in the header", () => {
    // Two views, one order: the paid deliverable leads into the price rather than trailing it, so a
    // reader moving between the header and the drawer does not see the nav reorder itself.
    const group = NAV_V2.find((g) => g.id === "overview")!;
    const hrefs = group.routes.map((r) => r.href);
    expect(hrefs.indexOf("/setup-reports")).toBeLessThan(hrefs.indexOf("/pricing"));
  });

  it("is in the mobile menu", () => {
    const html = renderToStaticMarkup(React.createElement(MobileNav));
    expect(html).toContain('href="/setup-reports"');
  });

  it("has a real page file behind it", () => {
    expect(fs.existsSync(path.join(FRONTEND_ROOT, "app", "setup-reports", "page.tsx"))).toBe(true);
  });
});
