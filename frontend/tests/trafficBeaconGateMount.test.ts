import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

/**
 * The telemetry page's argument is that nothing leaves the browser, so the
 * beacon must not merely refuse that path: it must never be mounted there.
 * These tests render the gate and watch whether the beacon component is
 * rendered at all.
 */

const state = vi.hoisted(() => ({ path: "/" }));
const beaconRendered = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({ usePathname: () => state.path }));
vi.mock("../components/TrafficBeacon", () => ({
  default: () => {
    beaconRendered();
    return null;
  },
}));

import TrafficBeaconGate from "../components/TrafficBeaconGate";

describe("the page-view beacon is not mounted on an excluded page", () => {
  beforeEach(() => {
    beaconRendered.mockClear();
  });

  it("mounts nothing on /telemetry, so no request is ever made there", () => {
    state.path = "/telemetry";
    expect(renderToStaticMarkup(React.createElement(TrafficBeaconGate))).toBe("");
    expect(beaconRendered).not.toHaveBeenCalled();
  });

  it("mounts nothing on a telemetry sub-page either", () => {
    state.path = "/telemetry/correlation";
    renderToStaticMarkup(React.createElement(TrafficBeaconGate));
    expect(beaconRendered).not.toHaveBeenCalled();
  });

  it("mounts nothing on the dashboard, an API path or a page that is not site-relative", () => {
    for (const path of ["/admin/traffic", "/api/v1/simulate", ""]) {
      state.path = path;
      renderToStaticMarkup(React.createElement(TrafficBeaconGate));
    }
    expect(beaconRendered).not.toHaveBeenCalled();
  });

  it("mounts the beacon on a counted page", () => {
    state.path = "/quarter-car";
    renderToStaticMarkup(React.createElement(TrafficBeaconGate));
    expect(beaconRendered).toHaveBeenCalledTimes(1);
  });

  it("does not treat a page whose name starts with the excluded word as excluded", () => {
    state.path = "/telemetry-docs";
    renderToStaticMarkup(React.createElement(TrafficBeaconGate));
    expect(beaconRendered).toHaveBeenCalledTimes(1);
  });
});
