import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { LAP14_DEFAULT_MASS_KG, LAP14_VEHICLE } from "../lib/v2/lap14Vehicle";

const root = path.resolve(process.cwd(), "../src/suspensionlab");
const lapSim = readFileSync(path.join(root, "physics/lap_sim.py"), "utf8");
const dyn = readFileSync(path.join(root, "physics/dynamic_lap_sim.py"), "utf8");
const route = readFileSync(path.join(root, "backend/api/routes/lap_sim_routes.py"), "utf8");

function def(src: string, cls: string, field: string): number {
  const block = src.slice(src.indexOf(`class ${cls}`));
  const m = block.match(new RegExp(`^\\s*${field}:\\s*float\\s*=\\s*([0-9._]+)`, "m"));
  expect(m, `${cls}.${field} not found`).not.toBeNull();
  return Number(m![1].replace(/_/g, ""));
}

describe("14-DOF page vehicle label", () => {
  it("states the mass of the car the route builds (lap_sim.py MassProperties)", () => {
    expect(def(lapSim, "MassProperties", "total_mass")).toBe(LAP14_DEFAULT_MASS_KG);
    expect(LAP14_VEHICLE.version).toBe(`${LAP14_DEFAULT_MASS_KG} kg`);
  });

  it("the route builds the dynamic car from the lap-sim vehicle, not the dataclass defaults", () => {
    const fn = route.slice(route.indexOf("def _build_dynamic_vehicle_params"));
    expect(fn).toMatch(/mp = vehicle\.mass_props/);
    expect(fn).toMatch(/cl_base=ae\.cl_base/);
    expect(fn).toMatch(/k_spring_front_nm=k_sp_f/);
  });

  it("does not name the DynamicVehicleParams default car, which differs from what runs", () => {
    // The two defaults really differ, so a label claiming the dataclass car would be wrong.
    expect(def(dyn, "DynamicVehicleParams", "cl_base")).not.toBe(def(lapSim, "AeroMap", "cl_base"));
    expect(LAP14_VEHICLE.name).not.toMatch(/14-DOF solver/i);
  });

  it("says the values are set by the backend and not the workspace vehicle", () => {
    expect(LAP14_VEHICLE.note).toMatch(/set by the backend/);
    expect(LAP14_VEHICLE.note).toMatch(/not the workspace vehicle/);
  });
});
