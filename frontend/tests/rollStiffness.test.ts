import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { axleRollStiffness, cornerRollStiffness, rollStiffnessFrom } from "../lib/rollStiffness";

/** The handling page's default car: 30000 N/m springs, 20000/10000 N/m bars, 1.62 m track. */
const DEFAULT_CAR = {
  kSpringFront: 30000,
  kSpringRear: 30000,
  kArbFront: 20000,
  kArbRear: 10000,
  trackFront: 1.62,
  trackRear: 1.62,
};

describe("cornerRollStiffness", () => {
  it("turns a wheel rate into roll stiffness with 0.5 * track^2", () => {
    expect(cornerRollStiffness(30000, 1.62)).toBeCloseTo(39366, 6);
    expect(cornerRollStiffness(20000, 1.62)).toBeCloseTo(26244, 6);
  });

  it("scales with track squared, not linearly", () => {
    expect(cornerRollStiffness(20000, 3.24)).toBeCloseTo(4 * cornerRollStiffness(20000, 1.62), 6);
  });

  it("returns 0 for a non-positive or non-finite track", () => {
    expect(cornerRollStiffness(20000, 0)).toBe(0);
    expect(cornerRollStiffness(20000, Number.NaN)).toBe(0);
  });
});

describe("axleRollStiffness", () => {
  it("adds spring and bar each with its own 0.5 * track^2 term", () => {
    expect(axleRollStiffness(30000, 20000, 1.62)).toBeCloseTo(65610, 6);
  });
});

describe("rollStiffnessFrom on the handling page default car", () => {
  const r = rollStiffnessFrom(DEFAULT_CAR);

  it("gives 65610 Nm/rad front and 52488 Nm/rad rear", () => {
    expect(r.frontNmPerRad).toBeCloseTo(65610, 6);
    expect(r.rearNmPerRad).toBeCloseTo(52488, 6);
  });

  it("puts 55.6% of the roll stiffness on the front axle", () => {
    expect(r.frontShare).not.toBeNull();
    expect((r.frontShare as number) * 100).toBeCloseTo(55.56, 2);
  });

  it("does not reproduce the 1:1 bar convention that read 54.6%", () => {
    // The defect this replaces: the bar rate added to the spring roll stiffness with no track term.
    const buggyFront = 0.5 * 30000 * 1.62 * 1.62 + 20000;
    const buggyRear = 0.5 * 30000 * 1.62 * 1.62 + 10000;
    expect((buggyFront / (buggyFront + buggyRear)) * 100).toBeCloseTo(54.6, 2);
    expect((r.frontShare as number) * 100).toBeGreaterThan(55.0);
    expect(r.frontNmPerRad).toBeGreaterThan(buggyFront);
  });

  it("reduces to the spring-only share when both bars are zero", () => {
    const noBars = rollStiffnessFrom({ ...DEFAULT_CAR, kArbFront: 0, kArbRear: 0 });
    expect(noBars.frontShare as number).toBeCloseTo(0.5, 6);
  });

  it("moves the share toward the front when only the front bar stiffens", () => {
    const base = r.frontShare as number;
    const stiffer = rollStiffnessFrom({ ...DEFAULT_CAR, kArbFront: 30000 }).frontShare as number;
    expect(stiffer).toBeGreaterThan(base);
  });

  it("moves the share toward the front as the springs soften, because the bars are a larger part of the total", () => {
    const soft = rollStiffnessFrom({ ...DEFAULT_CAR, kSpringFront: 15000, kSpringRear: 15000 });
    const stiff = rollStiffnessFrom({ ...DEFAULT_CAR, kSpringFront: 60000, kSpringRear: 60000 });
    expect((soft.frontShare as number) * 100).toBeGreaterThan(55.56);
    expect((stiff.frontShare as number) * 100).toBeLessThan(55.56);
  });

  it("returns a null share when every rate is zero", () => {
    const empty = rollStiffnessFrom({
      kSpringFront: 0,
      kSpringRear: 0,
      kArbFront: 0,
      kArbRear: 0,
      trackFront: 1.62,
      trackRear: 1.62,
    });
    expect(empty.frontShare).toBeNull();
  });
});

describe("handling page wiring", () => {
  const src = readFileSync(join(__dirname, "../app/handling/page.tsx"), "utf8");

  it("derives roll stiffness through the shared helper", () => {
    expect(src).toContain("rollStiffnessFrom(");
  });

  it("does not add a bar wheel rate to a roll stiffness without the track term", () => {
    expect(src).not.toContain("+ params.K_arb_f");
    expect(src).not.toContain("+ params.K_arb_r");
  });

  it("shows one roll distribution, labelled with its derivation", () => {
    expect(src).toContain("Roll distribution (Kφ,f / Kφ,total)");
    expect(src).not.toContain("Roll distribution in");
  });
});
