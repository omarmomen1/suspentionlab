import { describe, expect, it } from "vitest";
import {
  HANDLING_UNDERSTEER_LIMIT,
  INCOMPARABLE_READING,
  LINEAR_GRADIENT_NOTE,
  LOCAL_GRADIENT_LABEL,
  UNKNOWN,
  YAW_MODEL_LIMIT,
  provenanceLine,
  readingIsComparable,
} from "../lib/readingProvenance";

describe("a reading states what produced it", () => {
  it("names car, tyres and aero", () => {
    const line = provenanceLine({ car: "Giulia", tyres: "MF6.2 published", aero: "none" });
    expect(line).toContain("Giulia");
    expect(line).toContain("MF6.2 published");
    expect(line).toContain("none");
  });

  it("says not stated rather than leaving a component out", () => {
    const line = provenanceLine({ car: "generic 1200 kg page car", aero: "Cl 1.65, Cd 0.30, A 2.2 m2" });
    expect(line).toContain(UNKNOWN);
    expect(line).toMatch(/Tyres: not stated/);
  });

  it("refuses to call a reading comparable when a component is missing", () => {
    expect(readingIsComparable({ car: "a", tyres: "b", aero: "c" })).toBe(true);
    expect(readingIsComparable({ car: "a", tyres: "b" })).toBe(false);
    expect(readingIsComparable({ car: "a", tyres: "b", aero: UNKNOWN })).toBe(false);
    expect(INCOMPARABLE_READING).toMatch(/must not be compared/);
  });
});

describe("the two pages state their measured limit", () => {
  it("yaw page carries the frequency and limit-manoeuvre numbers", () => {
    expect(YAW_MODEL_LIMIT).toContain("1.2 Hz");
    expect(YAW_MODEL_LIMIT).toContain("2%");
    expect(YAW_MODEL_LIMIT).toContain("13 to 23%");
    expect(YAW_MODEL_LIMIT).toContain("50 deg");
    expect(YAW_MODEL_LIMIT).toContain("2.0 to 2.1x");
    expect(YAW_MODEL_LIMIT).toMatch(/no tyre saturation/);
    expect(YAW_MODEL_LIMIT).toMatch(/estimated rather than measured/);
  });

  it("handling page carries the measured gradient against the model's", () => {
    expect(HANDLING_UNDERSTEER_LIMIT).toContain("0.20 deg/g");
    expect(HANDLING_UNDERSTEER_LIMIT).toContain("2.22 deg/g");
    expect(HANDLING_UNDERSTEER_LIMIT).toMatch(/not validated for understeer/);
    expect(HANDLING_UNDERSTEER_LIMIT).toMatch(/estimated tyre set, not a measured tyre/);
  });
});

describe("the two understeer quantities are labelled as different", () => {
  it("names the local reading as local and at 1 G", () => {
    expect(LOCAL_GRADIENT_LABEL).toMatch(/local/);
    expect(LOCAL_GRADIENT_LABEL).toContain("1 G");
    expect(LOCAL_GRADIENT_LABEL).toContain("deg/G");
  });

  it("says the gradient is a band fit and gives the factor", () => {
    expect(LINEAR_GRADIENT_NOTE).toContain("0.08-0.35 G");
    expect(LINEAR_GRADIENT_NOTE).toContain("2.6x");
    expect(LINEAR_GRADIENT_NOTE).toMatch(/different quantities/);
  });
});
