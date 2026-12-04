import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { buildLapSimVehicle, frontWeightShare, type LapSimVehicleCfg } from "../lib/lapSimVehicle";

/** The FSAE EV profile as /lap-sim defines it. */
const FSAE: LapSimVehicleCfg = {
  mass: 295, power_kw: 80, tire_mu: 1.45, brake_bias_front: 60, cl: 1.85, cd: 1.05, aero_balance_front: 48,
  front_spring_rate: 55, rear_spring_rate: 65, front_arb: 18, rear_arb: 14, front_rc_height: 25, rear_rc_height: 32,
  static_rh_front_mm: 35, static_rh_rear_mm: 42, wheelbase: 1.55, cog_dist_front: 0.8, h_cog: 0.28, frontal_area: 1.05,
  track_width_f: 1.22, track_width_r: 1.2,
};

describe("/lap-sim vehicle payload", () => {
  const v = buildLapSimVehicle(FSAE);

  it("carries geometry under the names the solver reads", () => {
    expect(v.wheelbase_m).toBe(1.55);
    expect(v.cg_height_m).toBe(0.28);
    expect(v.track_front_m).toBe(1.22);
    expect(v.track_rear_m).toBe(1.2);
    // CG is 0.80 m behind the front axle on a 1.55 m wheelbase: 0.75/1.55 of the weight is on the front
    expect(v.weight_dist_front).toBeCloseTo(0.75 / 1.55, 12);
  });

  it("does not send the names the solver silently drops", () => {
    for (const k of ["wheelbase", "h_cog", "cog_dist_front"]) expect(k in v).toBe(false);
  });

  it("front weight share is the rear-axle lever arm over the wheelbase", () => {
    expect(frontWeightShare(2.65, 1.35)).toBeCloseTo(1.3 / 2.65, 12);
  });

  it("matches the fixture the Python test feeds to LapSimVehicleParams", () => {
    const fixture = JSON.parse(readFileSync(path.join(__dirname, "fixtures", "lapSimFsaeVehicle.json"), "utf8"));
    expect(v).toEqual(fixture);
  });
});
