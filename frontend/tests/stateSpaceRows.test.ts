import { describe, expect, it } from "vitest";
import { stateSpaceRows } from "../lib/v2/stateSpaceRows";

/**
 * These payloads are the fields the solver actually returned for a quarter car
 * (m_s=300, k_t=200000, MR=0.85, iso8608 profile, amplitude 0.05, 2.5 s at
 * 20 m/s) through run_quarter_car_analysis_hd -> POST /api/v1/simulate,
 * recorded on master 40934740. They are not hand-written ratios: at 8 818 N s/m
 * the sprung mode is past zeta=1 and the solver reports both coupled damping
 * ratios as null, which is exactly the state the card crashed on.
 */
const AT_5000_KS_25000 = {
  f_n_s: 1.3285056867553973,
  f_n_u: 11.183715840731404,
  zeta_s: 0.7478584692758141 as number | null,
  zeta_u: 0.7312634868627329 as number | null,
  omega_n_s: 8.347247411526038,
  k_w: 18062.499999999996,
};

const AT_8818_KS_25000 = {
  f_n_s: 1.2349473266566628,
  f_n_u: 12.562515275898967,
  zeta_s: null as number | null,
  zeta_u: null as number | null,
  omega_n_s: 7.759402897989853,
  k_w: 18062.499999999996,
};

const AT_8818_KS_35000 = {
  f_n_s: 1.4612093824852799,
  f_n_u: 12.768934444810961,
  zeta_s: null as number | null,
  zeta_u: null as number | null,
  omega_n_s: 9.181049322744467,
  k_w: 25287.499999999996,
};

const row = (rows: ReturnType<typeof stateSpaceRows>, label: string) => {
  const found = rows.find((r) => r.label === label);
  if (!found) throw new Error(`no row labelled ${label}`);
  return found;
};

describe("stateSpaceRows", () => {
  it("renders the overdamped sprung ratio at 8 818 N s/m instead of throwing", () => {
    const rows = stateSpaceRows(AT_8818_KS_25000);
    expect(row(rows, "Sprung ζ (coupled)").val).toBe("Not available (overdamped)");
    expect(row(rows, "Sprung ωd (coupled)").val).toBe("Not available (overdamped)");
    // The frequencies are still real numbers at this damper and must still print.
    expect(row(rows, "Sprung ωₙ (coupled)").val).toBe("7.7594 rad/s");
    expect(row(rows, "Unsprung ωₙ (coupled)").val).toBe("78.9326 rad/s");
  });

  it("renders the overdamped unsprung ratio at 8 818 N s/m instead of throwing", () => {
    // This is the row that took the page down: it formatted zeta_u unconditionally.
    const rows = stateSpaceRows(AT_8818_KS_25000);
    expect(row(rows, "Unsprung ζ (coupled)").val).toBe("Not available (overdamped)");
  });

  it("renders both ratios at the second spring rate at 8 818 N s/m", () => {
    const rows = stateSpaceRows(AT_8818_KS_35000);
    expect(row(rows, "Sprung ζ (coupled)").val).toBe("Not available (overdamped)");
    expect(row(rows, "Unsprung ζ (coupled)").val).toBe("Not available (overdamped)");
    expect(row(rows, "Sprung ωₙ (coupled)").val).toBe("9.1810 rad/s");
  });

  it("still prints the ratios the solver returned at 5 000 N s/m", () => {
    const rows = stateSpaceRows(AT_5000_KS_25000);
    expect(row(rows, "Sprung ζ (coupled)").val).toBe("0.7479");
    expect(row(rows, "Unsprung ζ (coupled)").val).toBe("0.7313");
    // ωd = ωn * sqrt(1 - zeta^2) = 8.347247411526038 * sqrt(1 - 0.7478584692758141^2) = 5.5414
    expect(row(rows, "Sprung ωd (coupled)").val).toBe("5.5414 rad/s");
    expect(row(rows, "k_w").val).toBe("18062 N/m");
  });

  it("keeps the payload that broke the page shaped the way it broke it", () => {
    // If the solver ever stops reporting null here, the fixture no longer
    // reproduces the crash and this test has to be re-derived, not deleted.
    expect(() => (AT_8818_KS_25000.zeta_u as number).toFixed(4)).toThrow(TypeError);
    expect(() => (AT_8818_KS_35000.zeta_s as number).toFixed(4)).toThrow(TypeError);
  });
});
