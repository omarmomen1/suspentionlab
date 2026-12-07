import { describe, it, expect } from "vitest";
import {
  rankByMagnitude,
  sensitivityColor,
  SENSITIVITY_POSITIVE,
  SENSITIVITY_NEGATIVE,
} from "../components/SensitivityTornado";

const KPI = "rms_body_accel_wk";
const rows = [
  ["MR", 0.9957],
  ["m_s", -1.0067],
  ["c", 0.4145],
  ["k_t", 0.3646],
  ["k_s", 0.0828],
  ["m_u", 0.1355],
].map(([key, v]) => ({ key: key as string, sensitivity: { [KPI]: v as number } }));

describe("tornado ranks by magnitude and colours by sign only", () => {
  it("orders by absolute value, largest first, and keeps the sign", () => {
    const ranked = rankByMagnitude(rows, KPI);
    expect(ranked.map((r) => r.key)).toEqual(["m_s", "MR", "c", "k_t", "m_u", "k_s"]);
    expect(ranked[0].sensitivity[KPI]).toBeLessThan(0);
  });
  it("does not mutate its input", () => {
    const before = rows.map((r) => r.key);
    rankByMagnitude(rows, KPI);
    expect(rows.map((r) => r.key)).toEqual(before);
  });
  it("uses exactly two colours, by sign", () => {
    const colours = new Set([-1.0067, -0.05, 0, 0.05, 0.4, 0.9957].map(sensitivityColor));
    expect(colours).toEqual(new Set([SENSITIVITY_POSITIVE, SENSITIVITY_NEGATIVE]));
    expect(sensitivityColor(-0.01)).toBe(SENSITIVITY_NEGATIVE);
    expect(sensitivityColor(0.9)).toBe(sensitivityColor(0.02));
  });
});
