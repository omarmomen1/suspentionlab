import { describe, it, expect } from "vitest";
import { EMPTY_TIRE, parseTire, SAMPLE_TIRE } from "../lib/tireModel";

describe("tyre model parsing", () => {
  it("parses the sample into the exact request shape", () => {
    const { request } = parseTire(SAMPLE_TIRE);
    expect(request.curve[0]).toEqual({ fz_n: 1000, mu: 1.9 });
    expect(request.static_wheel_load_n).toBe(3500);
    expect(request.load_transfers_n).toEqual([0, 250, 500, 750, 1000, 1500]);
    expect(request.source_kind).toBe("USER_SUPPLIED");
  });
  it("refuses bad input", () => {
    expect(() => parseTire(EMPTY_TIRE)).toThrow(/at least two/);
    expect(() => parseTire({ ...SAMPLE_TIRE, curve: "1000, 1.9\n900, 1.8" })).toThrow(/increase/);
    expect(() => parseTire({ ...SAMPLE_TIRE, curve: "1000, 1.9, 3\n2000, 1.8" })).toThrow(/exactly/);
    expect(() => parseTire({ ...SAMPLE_TIRE, staticLoad: "3000, 4000" })).toThrow(/one number/);
  });
  it("the sample mu falls with load and is labelled as not a tyre", () => {
    const mus = SAMPLE_TIRE.curve.split("\n").map((l) => Number(l.split(",")[1]));
    expect(mus.every((m, i) => i === 0 || m < mus[i - 1])).toBe(true);
    expect(SAMPLE_TIRE.source).toMatch(/not a real tyre/);
  });
});
