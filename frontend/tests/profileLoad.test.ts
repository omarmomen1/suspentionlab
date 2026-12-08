import { describe, expect, it } from "vitest";

import { decideProfileLoad, PAGE_VEHICLE_TYPE } from "../lib/profileLoad";

/**
 * A saved setup may only be merged into the page whose model gives its fields the same
 * meaning. The shapes below are the ones the pages actually save: /half-car posts
 * {name, vehicle_type: "HALF_CAR", params} (frontend/app/half-car/page.tsx:155) and
 * /full-car posts the same shape with FULL_CAR.
 */
const halfCarProfile = {
  name: "FS EV Baseline",
  vehicle_type: "HALF_CAR",
  params: { m_s: 200.0, m_uf: 37.5, m_ur: 37.5, k_sf: 35000.0, k_sr: 40000.0 },
};

const fullCarProfile = {
  name: "GT3 Corner Car",
  vehicle_type: "FULL_CAR",
  params: { m_s: 1250.0, m_uf: 45.0, m_ur: 48.0, k_sf: 90000.0, k_sr: 120000.0 },
};

describe("decideProfileLoad", () => {
  it("loads a setup into the page that saved it", () => {
    expect(decideProfileLoad("half-car", halfCarProfile)).toEqual({ load: true });
    expect(decideProfileLoad("full-car", fullCarProfile)).toEqual({ load: true });
    expect(decideProfileLoad("quarter-car", { name: "Corner", vehicle_type: "QUARTER_CAR" })).toEqual({
      load: true,
    });
  });

  it("refuses a half-car setup on the full-car page and says why", () => {
    const verdict = decideProfileLoad("full-car", halfCarProfile);

    expect(verdict.load).toBe(false);
    if (verdict.load) return;
    expect(verdict.message).toContain("FS EV Baseline");
    expect(verdict.message).toContain("half car");
    // The reason is the point: the same 37.5 kg is one axle there and one corner here.
    expect(verdict.message).toContain("totals for the axle");
  });

  it("refuses a full-car setup on the half-car page", () => {
    const verdict = decideProfileLoad("half-car", fullCarProfile);

    expect(verdict.load).toBe(false);
    if (verdict.load) return;
    expect(verdict.message).toContain("per corner");
  });

  it("refuses a profile with no vehicle type instead of merging it", () => {
    const verdict = decideProfileLoad("full-car", { name: "Untyped", vehicle_type: null });

    expect(verdict.load).toBe(false);
    if (verdict.load) return;
    expect(verdict.message).toContain("no vehicle type");
  });

  it("compares types without caring about case or stray whitespace", () => {
    expect(decideProfileLoad("full-car", { vehicle_type: " full_car " })).toEqual({ load: true });
  });

  it("refuses an unrecognised vehicle type and names it once", () => {
    const verdict = decideProfileLoad("half-car", { name: "Rig", vehicle_type: "TRUCK" });

    expect(verdict.load).toBe(false);
    if (verdict.load) return;
    expect(verdict.message).toContain("a TRUCK setup");
    expect(verdict.message).not.toContain("a a");
  });

  it("covers every page that loads a setup", () => {
    expect(Object.keys(PAGE_VEHICLE_TYPE).sort()).toEqual(["full-car", "half-car", "quarter-car"]);
  });
});
