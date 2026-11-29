import { describe, it, expect } from "vitest";
import { buildRequest, cumulative, EMPTY_FORM, mmss, SAMPLE_FORM } from "../lib/stintModel";

describe("stint model helpers", () => {
  it("builds the exact API request from the form", () => {
    const r = buildRequest(SAMPLE_FORM) as any;
    expect(r.laps).toBe(30);
    expect(r.compounds[0]).toMatchObject({ name: "Soft", deg_s_per_lap: 0.09, deg_s_per_lap_low: 0.07, deg_s_per_lap_high: 0.115 });
    expect(r.fuel_source_kind).toBe("SPEC_HYPOTHESIS");
  });
  it("refuses empty or non-numeric fields instead of sending zeros", () => {
    expect(() => buildRequest(EMPTY_FORM)).toThrow(/Laps/);
    expect(() => buildRequest({ ...SAMPLE_FORM, burn: "abc" })).toThrow(/Burn/);
  });
  it("band needs both low and high", () => {
    const f = { ...SAMPLE_FORM, compounds: [{ ...SAMPLE_FORM.compounds[0], high: "" }] };
    expect(() => buildRequest(f)).toThrow(/high/i);
  });
  it("the sample is labelled a hypothesis in every source field", () => {
    expect(SAMPLE_FORM.fuelSource).toMatch(/not from a car/);
    for (const c of SAMPLE_FORM.compounds) { expect(c.kind).toBe("SPEC_HYPOTHESIS"); expect(c.source).toMatch(/not from a car/); }
  });
  it("cumulative is a plain running sum and mmss formats", () => {
    expect(cumulative({ compound: "x", label: "", no_stop_total_s: 0, fastest_lap_s: 0, laps: [{ lap: 1, fuel_kg: 1, lap_s: 90 }, { lap: 2, fuel_kg: 1, lap_s: 91.5 }] })).toEqual([90, 181.5]);
    expect(mmss(92.5)).toBe("1:32.500");
  });
});
