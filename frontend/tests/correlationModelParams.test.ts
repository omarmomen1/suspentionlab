import { describe, expect, it } from "vitest";
import { correlationModelInputs, BACKEND_QUARTER_CAR_DEFAULTS } from "../lib/correlationModelParams";

const gt3 = { name: "GT3", mass_kg: 1320, wheelbase_m: 2.65, track_width_m: 1.6, cg_height_m: 0.42 };

describe("/correlation model inputs", () => {
  it("quarter car: sends the workspace car instead of the generic 320 kg corner", () => {
    const r = correlationModelInputs("quarter_car", gt3);
    expect(r.modelParams).toBeDefined();
    expect(r.modelParams!.m_s).toBeCloseTo(1320 / 4 - 45, 9);
    expect(r.modelParams!.m_s).not.toBe(BACKEND_QUARTER_CAR_DEFAULTS.m_s);
    expect(r.modelParams!.track).toBe(1.6);
    expect(r.modelParams!.h_cg).toBe(0.42);
  });

  it("says where each value came from and flags the defaults and the backend scaling", () => {
    const rows = correlationModelInputs("quarter_car", gt3).rows;
    const by = (k: string) => rows.find((r) => r.key === k)!;
    expect(by("m_s").source).toBe("derived");
    expect(by("m_u").source).toBe("backend_default");
    expect(by("k_s").source).toBe("backend_default");
    expect(by("MR").source).toBe("backend_default");
    expect(by("track").source).toBe("workspace");
    expect(by("fudge").source).toBe("backend_fixed");
  });

  it("does not send spring or damper values (axis is an open convention question)", () => {
    const p = correlationModelInputs("quarter_car", gt3).modelParams!;
    for (const k of ["k_s", "c", "k_t", "MR", "m_u"]) expect(k in p).toBe(false);
  });

  it("with no vehicle, sends nothing and says it is the backend default car", () => {
    const r = correlationModelInputs("quarter_car", null);
    expect(r.modelParams).toBeUndefined();
    expect(r.summary).toMatch(/default 320 kg/);
  });

  it("a vehicle too light to carry the default unsprung mass falls back and says so", () => {
    const r = correlationModelInputs("quarter_car", { mass_kg: 150 });
    expect(r.modelParams).toBeUndefined();
    expect(r.rows.find((x) => x.key === "m_s")!.source).toBe("backend_default");
  });

  it("lap sim: sends mass and geometry under the names LapSimVehicleParams reads", () => {
    const p = correlationModelInputs("lap_sim", gt3).modelParams!;
    expect(p).toEqual({ mass_kg: 1320, wheelbase_m: 2.65, cg_height_m: 0.42, track_front_m: 1.6, track_rear_m: 1.6 });
  });

  it("half car, full car, handling and digital twin: sends nothing and says the vehicle is not used", () => {
    for (const m of ["half_car", "full_car", "handling", "digital_twin"]) {
      const r = correlationModelInputs(m, gt3);
      expect(r.modelParams).toBeUndefined();
      expect(r.rows[0].value).toBe("not used");
      expect(r.summary).toMatch(/does not use your vehicle/);
    }
  });
});
