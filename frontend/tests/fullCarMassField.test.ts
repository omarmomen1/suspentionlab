import { describe, expect, it } from "vitest";
import { cornerLoadsAt, type FullCarLoadParams, type FullCarSeries } from "../lib/v2/phase4";
import {
  FULL_CAR_MASS_INPUT_LABEL,
  fullCarMassNote,
  fullCarTotalMassKg,
  sprungMassForTotal,
} from "../lib/fullCarMass";

const G = 9.81;
const series = (): FullCarSeries => {
  const z = () => [0, 0, 0];
  return { time: [0, 0.01, 0.02], z_ufl: z(), z_ufr: z(), z_url: z(), z_urr: z(), z_rfl: z(), z_rfr: z(), z_rrl: z(), z_rrr: z() };
};
const loads = (m_s: number): FullCarLoadParams => ({ m_s, m_uf: 40, m_ur: 40, a: 1.3, b: 1.3, k_tf: 250000, k_tr: 250000 });

describe("/full-car mass field says what the solver does with it", () => {
  it("is labelled sprung mass, not total", () => {
    expect(FULL_CAR_MASS_INPUT_LABEL.toLowerCase()).toContain("sprung");
    expect(FULL_CAR_MASS_INPUT_LABEL.toLowerCase()).not.toContain("total");
  });

  it("the value typed in the field is the sprung mass the solver loads (saved setups keep their meaning)", () => {
    const c = cornerLoadsAt(series(), loads(1200), 0)!;
    const solverTotal = (2 * c.staticFrontN + 2 * c.staticRearN) / G;
    expect(solverTotal).toBeCloseTo(fullCarTotalMassKg({ m_s: 1200, m_uf: 40, m_ur: 40 }), 6);
    expect(solverTotal).toBeCloseTo(1360, 6);
  });

  it("typing a real total of 1320 kg into the field runs a 1480 kg car (12.1% heavy)", () => {
    const c = cornerLoadsAt(series(), loads(1320), 0)!;
    const solverTotal = (2 * c.staticFrontN + 2 * c.staticRearN) / G;
    expect(solverTotal).toBeCloseTo(1480, 6);
    expect(solverTotal / 1320 - 1).toBeCloseTo(0.1212, 3);
  });

  it("the sprung mass to type for a measured 1320 kg total gives a 1320 kg car", () => {
    const m_s = sprungMassForTotal(1320, { m_uf: 40, m_ur: 40 });
    expect(m_s).toBe(1160);
    const c = cornerLoadsAt(series(), loads(m_s), 0)!;
    expect((2 * c.staticFrontN + 2 * c.staticRearN) / G).toBeCloseTo(1320, 6);
  });

  it("shows the total beside the field", () => {
    expect(fullCarMassNote({ m_s: 1200, m_uf: 40, m_ur: 40 })).toBe("Total with unsprung mass: 1360 kg");
  });
});
