/**
 * A visitor who arrives to put their own car in must be able to reach the fields before they
 * have run anything.
 *
 * On /half-car, /yaw-dynamics and /durability the whole NUMBERS column was conditional on a
 * completed run (half-car `numbersColumn={r ? ... : undefined}` with r = hasResults ? results :
 * null; yaw-dynamics `hasRun ?`; durability `result ?`), and StudioShell renders that column
 * only when it is given one. So before the first solve there was no column, no "All inputs"
 * button, and no ParamInput on the page at all: the page was a demo of one default car at the
 * exact moment the reader was deciding whether it was their car.
 *
 * Measured on the live build f20b46d1: zero input, textarea and contenteditable elements on
 * all three pages in the state a user lands in.
 */
import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

(globalThis as any).React = React;

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
  usePathname: () => "/x",
}));
vi.mock("next/link", () => ({
  default: ({ href, children, prefetch: _p, ...props }: any) => React.createElement("a", { href, ...props }, children),
}));
vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({ user: { user_id: "u-1", email: "a@b.c", plan: "PRO" }, authHeader: () => ({}) }),
  AuthContext: { Provider: ({ children }: any) => children },
}));
vi.mock("react-plotly.js", () => ({ default: () => null }));
vi.mock("react-plotly.js/factory", () => ({ default: () => () => null }));
vi.mock("plotly-dist-min", () => ({ default: {} }));
vi.mock("plotly.js-dist-min", () => ({ default: {} }));

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("the inputs drawer exists before the first run", () => {
  it("half-car offers the drawer with nothing run yet", async () => {
    const { default: Page } = await import("../app/half-car/page");
    const html = renderToStaticMarkup(React.createElement(Page));
    expect(html).toContain('data-testid="studio-all-inputs"');
    // And the empty numbers card says why it is empty rather than looking broken.
    expect(html).toContain("The numbers appear after a solve");
  });

  it("durability offers the drawer with nothing run yet", async () => {
    const { default: Page } = await import("../app/durability/page");
    const html = renderToStaticMarkup(React.createElement(Page));
    expect(html).toContain('data-testid="studio-all-inputs"');
  });

  it("yaw-dynamics passes the column unconditionally", () => {
    // This page renders its "Loading environment" gate in a node render, so the drawer cannot be
    // asserted from static markup here; the live check is the screenshot on the branch. The gate
    // itself is what this pins: the column may not be conditional on a run again.
    const src = read("app/yaw-dynamics/page.tsx");
    expect(src).toContain("numbersColumn={{");
    expect(src).not.toContain("numbersColumn={hasRun ?");
  });

  it("no studio page hides its inputs drawer behind a completed run", () => {
    const offenders: string[] = [];
    for (const dir of fs.readdirSync(path.join(root, "app"), { withFileTypes: true })) {
      if (!dir.isDirectory()) continue;
      const file = path.join(root, "app", dir.name, "page.tsx");
      if (!fs.existsSync(file)) continue;
      const src = fs.readFileSync(file, "utf8");
      // A numbersColumn that carries an inputs drawer must not be conditional on results.
      const m = src.match(/numbersColumn=\{([A-Za-z0-9_.!() ]+)\?\s*\{/g);
      if (m && src.includes("allInputs:")) offenders.push(`${dir.name}: ${m.join(", ")}`);
    }
    expect(offenders).toEqual([]);
  });
});
