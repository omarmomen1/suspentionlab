import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { fullCarTotalMassKg, fullCarVehicleLabel, handlingVehicleLabel } from "../lib/v2/studioVehicleLabel";

/**
 * The status bar used to name one vehicle for every studio while each studio
 * loaded a different parameter set. Each studio now names the set it loads,
 * built from the same values it sends to its solver, and these tests keep the
 * two from drifting apart.
 */
const read = (rel: string) => readFileSync(path.resolve(process.cwd(), rel), "utf8");

describe("studio vehicle labels", () => {
  it("states the 7-DOF total mass the corner loads are computed from", () => {
    const p = { m_s: 1200, m_uf: 40, m_ur: 40, weight_dist: 50 };
    expect(fullCarTotalMassKg(p)).toBe(1360);
    const label = fullCarVehicleLabel(p);
    expect(label.version).toContain("1360 kg total");
    expect(label.version).toContain("1200 kg sprung");
    expect(label.version).toContain("50% front");
    expect(label.name).not.toBe("GT3 Spec Baseline");
  });

  it("follows a changed preset rather than a hardcoded mass", () => {
    const label = fullCarVehicleLabel({ m_s: 1120, m_uf: 32, m_ur: 30, weight_dist: 55 });
    expect(label.version).toContain(`${1120 + 2 * 32 + 2 * 30} kg total`);
    expect(label.version).toContain("55% front");
  });

  it("names the handling model's own mass, CG height and track", () => {
    const label = handlingVehicleLabel({ m: 1320, h_cg: 0.42, tw_f: 1.62 });
    expect(label.version).toContain("1320 kg");
    expect(label.version).toContain("CG 0.42 m");
    expect(label.version).toContain("track 1.62 m");
    expect(label.note).toContain("springs and anti-roll bars are the handling model's own defaults");
  });

  it("wires /full-car's header to the same params it sends to the solver", () => {
    const src = read("app/full-car/page.tsx");
    expect(src).toContain("fullCarVehicleLabel({ m_s: params.m_s, m_uf: params.m_uf, m_ur: params.m_ur, weight_dist: params.weight_dist })");
    // the run payload builds from the same params object
    expect(src).toContain("params: { m_s: params.m_s, I_x: params.I_x, I_y: params.I_y, m_uf: params.m_uf, m_ur: params.m_ur");
    expect(src).toContain("setPageVehicle(pageVehicleLabel)");
  });

  it("wires /handling's header to the mass, CG and track it runs", () => {
    const src = read("app/handling/page.tsx");
    // The strip carries the workspace vehicle's own name, which is where "(not measured)" lives.
    expect(src).toContain("vehicleName: workspaceVehicle?.name");
    expect(src).toContain("setPageVehicle(pageVehicleLabel)");
  });

  it("leaves /14dof naming the solver default it runs", () => {
    const src = read("app/14dof/page.tsx");
    expect(src).toContain("LAP14_VEHICLE");
    expect(src).toContain("setPageVehicle({ name: LAP14_VEHICLE.name");
  });

  it("carries the vehicle's own qualifier, which the assumption notice already states", () => {
    // The defect: the strip said "Handling model" while the notice three lines below said the
    // vehicle was "GT3 class-typical baseline (not measured)". Same page, one qualifier, missing
    // from the label a reader meets first.
    const label = handlingVehicleLabel({
      m: 1320,
      h_cg: 0.42,
      tw_f: 1.62,
      vehicleName: "GT3 class-typical baseline (not measured)",
    });
    expect(label.name).toContain("not measured");
    expect(label.name).toContain("GT3 class-typical baseline");
    expect(label.name).toContain("Handling model");
    expect(label.version).toContain("1320 kg");
  });

  it("says only what it knows when there is no vehicle name", () => {
    const label = handlingVehicleLabel({ m: 1320, h_cg: 0.42, tw_f: 1.62 });
    expect(label.name).toBe("Handling model");
  });

  it("does not invent a qualifier for a vehicle that has one of its own", () => {
    const label = handlingVehicleLabel({ m: 900, h_cg: 0.3, tw_f: 1.4, vehicleName: "My FSAE car" });
    expect(label.name).toBe("Handling model - My FSAE car");
    expect(label.name).not.toContain("not measured");
  });
});
