/**
 * A page written for someone who is not signed in must not open with the workspace's own state:
 * vehicle, setup, track, the LOCAL / DEV badge and SIMULATION ONLY (UNCORRELATED). On a licensing
 * page that is our internals shown to a prospect before we have said what we sell.
 */
import { describe, expect, it, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

let pathname = "/";
vi.mock("next/navigation", () => ({
  usePathname: () => pathname,
}));

import PublicChromeGate from "../components/PublicChromeGate";

const chrome = () => React.createElement("div", null, "VEHICLE: GT3");

function render(path: string): string {
  pathname = path;
  return renderToStaticMarkup(React.createElement(PublicChromeGate, null, chrome()));
}

describe("workspace chrome stays off the pages written for visitors", () => {
  it("hides it on the paid listing and the licensing page", () => {
    expect(render("/setup-reports")).toBe("");
    expect(render("/licensing")).toBe("");
  });

  it("hides it on a deeper path under either", () => {
    expect(render("/licensing/terms")).toBe("");
  });

  it("keeps it on the studios, where the chrome is the point", () => {
    expect(render("/quarter-car")).toContain("VEHICLE: GT3");
    expect(render("/")).toContain("VEHICLE: GT3");
  });
});
