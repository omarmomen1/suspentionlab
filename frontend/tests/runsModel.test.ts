import { describe, it, expect } from "vitest";
import { EMPTY_BUDGET, EMPTY_SEAL, explainRunError, parseBudget, parseSeal, SAMPLE_BUDGET, SAMPLE_SEAL } from "../lib/runsModel";

describe("runs model", () => {
  it("parses the budget sample and its terms add up", () => {
    const b = parseBudget(SAMPLE_BUDGET);
    expect(b.terms).toHaveLength(3);
    expect(b.terms.reduce((a, t) => a + t.delta_s, 0)).toBeCloseTo(b.delta_s, 6);
    expect(b.terms[0]).toEqual({ subsystem: "Aero", delta_s: -0.12, change: "rear wing +1 step", sensitivity_id: "sens-sample-1" });
  });
  it("leaves a missing sensitivity id missing so the service can refuse it", () => {
    const b = parseBudget({ ...SAMPLE_BUDGET, terms: "Aero | -0.25 | wing" });
    expect(b.terms[0]).not.toHaveProperty("sensitivity_id");
  });
  it("refuses empty or bad budget input", () => {
    expect(() => parseBudget(EMPTY_BUDGET)).toThrow(/run id/);
    expect(() => parseBudget({ ...SAMPLE_BUDGET, terms: "" })).toThrow(/at least one/);
    expect(() => parseBudget({ ...SAMPLE_BUDGET, delta: "x" })).toThrow(/number/);
  });
  it("parses the seal sample; no correlation fields means no correlation", () => {
    const s = parseSeal(SAMPLE_SEAL);
    expect(s.correlation).toBeNull();
    expect(s.tire_data_source).toMatch(/not a tyre/);
    expect(s.provenance).toEqual(["made-up sample entry"]);
  });
  it("refuses bad seal input", () => {
    expect(() => parseSeal(EMPTY_SEAL)).toThrow(/Run id/);
    expect(() => parseSeal({ ...SAMPLE_SEAL, car: "[1]" })).toThrow(/Car must be a JSON object/);
    expect(() => parseSeal({ ...SAMPLE_SEAL, setup: "{bad" })).toThrow(/Setup is not valid JSON/);
    expect(() => parseSeal({ ...SAMPLE_SEAL, logged: "L1" })).toThrow(/Tolerance/);
  });
  it("explains service refusals in plain words", () => {
    expect(explainRunError('API 422 Unprocessable Entity: {"detail":{"error":"ORPHAN_TERMS","terms_without_id":["Aero"]}}')).toMatch(/Missing on: Aero/);
    expect(explainRunError('API 422 X: {"detail":{"error":"CONSERVATION_FAILED","detail":"terms sum to 1 s"}}')).toMatch(/do not add up/);
    expect(explainRunError('API 422 X: {"detail":{"error":"NO_TIRE_DATA_SOURCE"}}')).toMatch(/tyre data source/);
    expect(explainRunError("API 500 Err: boom")).toBe("boom");
  });
});
