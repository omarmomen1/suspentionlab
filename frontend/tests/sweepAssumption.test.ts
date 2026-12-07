import { describe, expect, it } from "vitest";
import { SWEEP_BASE_VEHICLE, sweepVehicleNote } from "../lib/sweepAssumption";

describe("the sweep names the car it solves", () => {
  it("the note states every value of the car it assumes", () => {
    const note = sweepVehicleNote();
    for (const [k, v] of Object.entries(SWEEP_BASE_VEHICLE)) {
      expect(note, `note must state ${k} = ${v}`).toContain(String(v));
    }
  });

  it("the assumed car is the quarter-car solver's own default, not a made-up one", () => {
    // src/suspensionlab/physics/quarter_car.py QuarterCarParams defaults.
    expect(SWEEP_BASE_VEHICLE).toEqual({
      m_s: 300, m_u: 35, k_s: 25000, c: 2050, k_t: 200000, MR: 0.85,
    });
  });

  it("says the sweep cannot take the user's vehicle, and gives the wheel rate the MR makes", () => {
    const note = sweepVehicleNote();
    expect(note).toMatch(/cannot take a vehicle of your own/);
    expect(note).toContain(String(Math.round(25000 * 0.85 ** 2))); // 18063 N/m
    expect(note).toMatch(/not yours/);
  });
});
