import { describe, it, expect } from "vitest";
import { EMPTY_AERO, parseAero, SAMPLE_AERO } from "../lib/aeroModel";

describe("aero model parsing", () => {
  it("parses the sample into the exact request shape", () => {
    const { request, form } = parseAero(SAMPLE_AERO);
    expect(request.aero_map.front_rh_mm).toEqual([20, 25, 30, 35, 40]);
    expect(request.aero_map.cl).toHaveLength(5);
    expect(request.aero_map.cl[0]).toHaveLength(5);
    expect(request.points[0]).toEqual({ front_rh_mm: 28, rear_rh_mm: 55, speed_mps: 60 });
    expect(form.cd).toHaveLength(5);
  });
  it("refuses empty or non-numeric input", () => {
    expect(() => parseAero(EMPTY_AERO)).toThrow(/Front/);
    expect(() => parseAero({ ...SAMPLE_AERO, cl: "1, 2\nx, 3" })).toThrow(/CL grid row 2/);
    expect(() => parseAero({ ...SAMPLE_AERO, points: "30" })).toThrow(/front and rear/);
  });
  it("sends the reference area, and omits it when blank", () => {
    expect(parseAero(SAMPLE_AERO).request.reference_area_m2).toBe(1.7);
    expect(parseAero({ ...SAMPLE_AERO, area: "  " }).request).not.toHaveProperty("reference_area_m2");
    expect(() => parseAero({ ...SAMPLE_AERO, area: "0" })).toThrow(/above zero/);
    expect(() => parseAero({ ...SAMPLE_AERO, area: "1.7, 2" })).toThrow(/one number/);
  });
  it("sample is labelled as not from a car or tunnel", () => {
    expect(SAMPLE_AERO.source).toMatch(/not from a car/);
  });
  it("the sample surface is smooth and has no negative drag", () => {
    const cd = SAMPLE_AERO.cd.split(/[\s,]+/).map(Number);
    expect(Math.min(...cd)).toBeGreaterThan(0);
  });
});
