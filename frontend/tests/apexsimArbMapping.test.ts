import { describe, expect, it } from "vitest";
import {
  WORKSPACE_SPRING_RATE_REFERENCE,
  arbWheelRateToRollStiffnessNmPerRad,
  mapWorkspaceToApexSimOverrides,
} from "../lib/apexsimClient";

const VEHICLE = { name: "GT3", mass_kg: 1320, wheelbase_m: 2.65, track_width_m: 1.62, cg_height_m: 0.42 };
const SETUP = { name: "Rev 28", k_arb_front: 45000, k_arb_rear: 22000 };

/** Roll the body by phi and sum the torque of two wheel-rate springs: the definition of roll stiffness. */
function rollTorquePerRadian(kWheelNPerM: number, track: number): number {
  const phi = 1e-4;
  const dz = (phi * track) / 2;          // wheel travel at each side
  const force = kWheelNPerM * dz;        // spring force each side
  return (2 * force * (track / 2)) / phi;
}

describe("/apexsim workspace ARB rate reaches the solver in the solver's unit", () => {
  it("N/m at the wheel becomes N*m/rad: the mapped value is the torque per radian of that wheel rate", () => {
    const m = mapWorkspaceToApexSimOverrides(VEHICLE, SETUP);
    expect(m.roll_stiffness_front_nm_per_rad).toBeCloseTo(rollTorquePerRadian(45000, 1.62), 3);
    expect(m.roll_stiffness_rear_nm_per_rad).toBeCloseTo(rollTorquePerRadian(22000, 1.62), 3);
  });

  it("is not the N/m number passed through (45000 N/m at 1.62 m track is 59049 N*m/rad)", () => {
    const m = mapWorkspaceToApexSimOverrides(VEHICLE, SETUP);
    expect(m.roll_stiffness_front_nm_per_rad).not.toBe(45000);
    expect(m.roll_stiffness_front_nm_per_rad).toBeCloseTo(59049, 3);
  });

  it("scales with the square of the track", () => {
    const wide = arbWheelRateToRollStiffnessNmPerRad(30000, 1.8);
    const narrow = arbWheelRateToRollStiffnessNmPerRad(30000, 1.2);
    expect(wide / narrow).toBeCloseTo((1.8 / 1.2) ** 2, 9);
  });

  it("without a track it leaves the solver field alone instead of guessing a unit", () => {
    const m = mapWorkspaceToApexSimOverrides({ mass_kg: 1320 }, SETUP);
    expect("roll_stiffness_front_nm_per_rad" in m).toBe(false);
    expect("roll_stiffness_rear_nm_per_rad" in m).toBe(false);
  });

  it("without a vehicle it leaves the solver field alone", () => {
    expect(mapWorkspaceToApexSimOverrides(null, SETUP).roll_stiffness_front_nm_per_rad).toBeUndefined();
  });

  it("a zero or missing bar rate maps nothing", () => {
    const m = mapWorkspaceToApexSimOverrides(VEHICLE, { k_arb_front: 0 });
    expect(m.roll_stiffness_front_nm_per_rad).toBeUndefined();
  });
});

describe("/apexsim carries the workspace spring rate as a spring-seat rate", () => {
  // The lap engine multiplies spring_rate_* by the motion ratio squared itself
  // (apexsim/lap_engine.py L290-292), so a mapper that also applied one would
  // apply it twice. These tests fail if anyone "fixes" the pass-through.

  it("passes the spring rate through untouched, no motion ratio applied", () => {
    const m = mapWorkspaceToApexSimOverrides(VEHICLE, { k_spring_front: 32000, k_spring_rear: 38000 });
    expect(m.spring_rate_front_n_per_m).toBe(32000);
    expect(m.spring_rate_rear_n_per_m).toBe(38000);
  });

  it("declares which end of the motion ratio the number is quoted at", () => {
    expect(WORKSPACE_SPRING_RATE_REFERENCE).toBe("spring_seat");
  });

  it("would be 2.78x too soft at MR 0.6 if the wheel rate were sent instead", () => {
    // Guard on the size of the mistake this convention prevents.
    const seat = 32000;
    const asIfWheelRate = seat * 0.6 * 0.6;
    expect(seat / asIfWheelRate).toBeCloseTo(1 / 0.36, 6);
  });
});
