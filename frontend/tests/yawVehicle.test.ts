import { describe, expect, it } from "vitest";
import {
  YAW_ESTIMATE_WARNING, YAW_GENERIC_C_ALPHA_WARNING, applyAssumedStiffness, applyYawEdit, estimateYawFields,
  seedYawFromVehicle, yawProvenance, yawRequestEstimated, yawRequestParams, yawStiffnessWarning,
  type YawPageParams,
} from "../lib/yawVehicle";

const DEFAULT: YawPageParams = {
  entered: [], mass: 800, Iz: 1200, wheelbase: 2.7, cog_dist_front: 1.35, C_alpha_front: 120_000, C_alpha_rear: 140_000,
};
const seeded = (mass_kg: number, wheelbase_m: number) => seedYawFromVehicle(DEFAULT, { mass_kg, wheelbase_m });

describe("/yaw-dynamics seeds a car, not just a mass", () => {
  it("the generic car is unchanged at 800 kg / 2.70 m", () => {
    const p = seeded(800, 2.7);
    expect(p.Iz).toBeCloseTo(1200, 9);
    expect(p.C_alpha_front).toBeCloseTo(120_000, 6);
    expect(p.C_alpha_rear).toBeCloseTo(140_000, 6);
    expect(p.cog_dist_front).toBe(1.35);
  });

  it("Iz/m stays 1.5 m2 at 1320 kg (was 0.91 with Iz left at 1200)", () => {
    const p = seeded(1320, 2.7);
    expect(p.Iz / p.mass).toBeCloseTo(1.5, 9);
    expect(p.Iz).toBeCloseTo(1980, 6);
  });

  it("Ca per kg is kept, so the mass-only understeer change goes away", () => {
    const p = seeded(1320, 2.7);
    expect(p.C_alpha_front / p.mass).toBeCloseTo(150, 9);
    expect(p.C_alpha_rear / p.mass).toBeCloseTo(175, 9);
  });

  it("radius of gyration follows the wheelbase", () => {
    const a = seeded(1000, 2.5), b = seeded(1000, 3.0);
    expect(b.Iz / a.Iz).toBeCloseTo((3.0 / 2.5) ** 2, 9);
  });

  it("a missing or non-positive workspace value keeps the page value", () => {
    const p = seedYawFromVehicle(DEFAULT, { mass_kg: undefined, wheelbase_m: 0 });
    expect(p.mass).toBe(800);
    expect(p.wheelbase).toBe(2.7);
  });

  it("values the user typed are never re-derived", () => {
    let p = applyYawEdit(seeded(1320, 2.7), { Iz: 2500, C_alpha_front: 180_000 });
    p = seedYawFromVehicle(p, { mass_kg: 1000, wheelbase_m: 2.6 });
    expect(p.Iz).toBe(2500);
    expect(p.C_alpha_front).toBe(180_000);
    expect(p.C_alpha_rear).toBeCloseTo(140_000 * 1000 / 800, 6);
    expect(yawProvenance(p, "Iz")).toBe("entered");
    expect(yawProvenance(p, "C_alpha_rear")).toBe("estimate");
  });

  it("editing mass re-derives the estimates, editing Iz does not touch mass", () => {
    const p = applyYawEdit(seeded(1320, 2.7), { mass: 1500 });
    expect(p.Iz / 1500).toBeCloseTo(1.5, 9);
    expect(p.entered).toEqual([]);
    expect(applyYawEdit(p, { Iz: 2000 }).mass).toBe(1500);
  });

  it("labels the generic car generic and a scaled car an estimate", () => {
    expect(yawProvenance(seeded(800, 2.7), "Iz")).toBe("generic");
    expect(yawProvenance(seeded(1320, 2.7), "Iz")).toBe("estimate");
  });

  it("an estimated stiffness is not sent: the backend owns that assumption", () => {
    const body = yawRequestParams(applyYawEdit(seeded(1320, 2.7), { Iz: 2000 }));
    expect(Object.keys(body).sort()).toEqual(["Iz", "cog_dist_front", "mass", "wheelbase"]);
    expect(estimateYawFields(1320, 2.7).Iz).toBeCloseTo(1980, 6);
  });

  it("a stiffness the user typed is sent", () => {
    const body = yawRequestParams(applyYawEdit(seeded(1320, 2.7), { C_alpha_front: 90000 }));
    expect(body.C_alpha_front).toBe(90000);
    expect(body.C_alpha_rear).toBeUndefined();
  });

  it("the fields show the stiffness the model actually used, not the page's estimate", () => {
    const p = applyAssumedStiffness(seeded(1320, 2.7), 101519, 77763);
    expect(p.C_alpha_front).toBeCloseTo(101519, 6);
    expect(p.C_alpha_rear).toBeCloseTo(77763, 6);
    expect(p.entered).toEqual([]);
  });

  it("a typed stiffness is never overwritten by what the model used", () => {
    const typed = applyYawEdit(seeded(1320, 2.7), { C_alpha_front: 90000 });
    const p = applyAssumedStiffness(typed, 101519, 77763);
    expect(p.C_alpha_front).toBe(90000);
    expect(p.C_alpha_rear).toBeCloseTo(77763, 6);
  });

  it("a weight distribution the vehicle carries sets the CoG", () => {
    const p = seedYawFromVehicle(DEFAULT, { mass_kg: 1500, wheelbase_m: 2.7, weight_dist_front: 0.6 });
    expect(p.cog_dist_front).toBeCloseTo(1.08, 6);
    const typed = applyYawEdit(seeded(1500, 2.7), { cog_dist_front: 1.2 });
    expect(seedYawFromVehicle(typed, { mass_kg: 1500, wheelbase_m: 2.7, weight_dist_front: 0.6 }).cog_dist_front).toBe(1.2);
  });
});

describe("/yaw-dynamics says what the stiffnesses are until the user types both", () => {
  // The sentence the backend returns for the same case, verbatim
  // (GENERIC_C_ALPHA_WARNING, src/suspensionlab/physics/yaw_dynamics.py).
  const BACKEND_SENTENCE =
    "Cornering stiffness is assumed - the model evaluates the default tyre coefficients at this vehicle's static axle loads. Enter your tire data to replace it.";

  it("the untouched generic car is flagged as generic, with the backend's sentence", () => {
    const w = yawStiffnessWarning(DEFAULT);
    expect(w).not.toBeNull();
    expect(w!.estimated).toBe(false);
    expect(w!.text).toBe(BACKEND_SENTENCE);
    expect(w!.text).toBe(YAW_GENERIC_C_ALPHA_WARNING);
  });

  it("a car scaled to 1320 kg says the stiffness is assumed at this car's axle loads", () => {
    const w = yawStiffnessWarning(seeded(1320, 2.7));
    expect(w).not.toBeNull();
    expect(w!.estimated).toBe(true);
    expect(w!.text).toBe(YAW_ESTIMATE_WARNING);
    expect(w!.text).not.toBe(BACKEND_SENTENCE);
  });

  it("typing both stiffnesses clears it on the generic car and on a scaled car", () => {
    const typed = { C_alpha_front: 130_000, C_alpha_rear: 145_000 };
    expect(yawStiffnessWarning(applyYawEdit(DEFAULT, typed))).toBeNull();
    expect(yawStiffnessWarning(applyYawEdit(seeded(1320, 2.7), typed))).toBeNull();
  });

  it("typing one stiffness keeps the flag: the other axle is still not the user's", () => {
    const generic = yawStiffnessWarning(applyYawEdit(DEFAULT, { C_alpha_front: 130_000 }));
    expect(generic).not.toBeNull();
    expect(generic!.estimated).toBe(false);
    expect(generic!.text).toBe(BACKEND_SENTENCE);

    const scaled = yawStiffnessWarning(applyYawEdit(seeded(1320, 2.7), { C_alpha_front: 130_000 }));
    expect(scaled).not.toBeNull();
    expect(scaled!.estimated).toBe(true);
  });

  it("editing mass after typing both re-derives nothing, so the flag stays clear", () => {
    const typed = applyYawEdit(DEFAULT, { C_alpha_front: 130_000, C_alpha_rear: 145_000 });
    expect(yawStiffnessWarning(applyYawEdit(typed, { mass: 1320 }))).toBeNull();
  });
});

describe("/yaw-dynamics tells the backend when its numbers are estimates", () => {
  it("is estimated until the user types both stiffnesses", () => {
    expect(yawRequestEstimated(DEFAULT)).toBe(true);
    expect(yawRequestEstimated(seeded(1320, 2.7))).toBe(true);
    expect(yawRequestEstimated(applyYawEdit(seeded(1320, 2.7), { C_alpha_front: 130_000 }))).toBe(true);
  });

  it("is not estimated once both stiffnesses are the user's", () => {
    const typed = applyYawEdit(DEFAULT, { C_alpha_front: 130_000, C_alpha_rear: 145_000 });
    expect(yawRequestEstimated(typed)).toBe(false);
  });
});
