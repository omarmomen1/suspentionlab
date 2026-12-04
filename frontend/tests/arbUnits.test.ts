/**
 * The anti-roll bar rate is quoted in two conventions across this app, and both
 * are correct where they are used. These tests pin each surface to the one its
 * backend field belongs to, so a later "unify the labels" edit fails the build
 * instead of quietly relabelling a number as the wrong physical quantity.
 *
 *   handling model      roll stiffness term   0.5*K_spring*track^2 + K_arb
 *                       -> Nm/rad             (physics/handling_model.py)
 *   canonical spec      wheel rate            K_phi = ... + k_arb*track^2
 *                       -> N/m, kN/m, N/mm    (physics/suspension_aero_coupling.py)
 */
import { describe, expect, it } from "vitest";
import fs from "fs";

const read = (path: string) => fs.readFileSync(new URL(path, import.meta.url), "utf8");

describe("ARB rate labels", () => {
  it("setup diff quotes the wheel rate in N/m", () => {
    const src = read("../components/sim/SetupDiffViewer.tsx");
    expect(src).toContain("ARB_WHEEL_RATE_UNIT");
    expect(src).not.toMatch(/k_arb_(front|rear)".*unit: "/);
  });

  it("sensitivity page quotes the wheel rate in kN/m", () => {
    const src = read("../app/setup-sensitivity/page.tsx");
    expect(src).toContain("KN_PER_M");
    expect(src).not.toMatch(/"Front ARB rate".*unit: "/);
    expect(src).not.toMatch(/"Rear ARB rate".*unit: "/);
  });

  it("lap-sim setup panel quotes the wheel rate in N/mm", () => {
    const src = read("../components/sim/LapDeltaView.tsx");
    expect(src).toContain("N_PER_MM");
    expect(src).not.toMatch(/(Front|Rear) ARB", key: "(front|rear)_arb", unit: "/);
  });

  it("the handling report keeps the roll stiffness term apart from the wheel rate", () => {
    const report = read("../lib/report/handling.ts");
    expect(report).toContain("ARB_RATE_UNIT");
    expect(report).not.toContain("ARB_WHEEL_RATE_UNIT");
  });

  it("no file carries a literal ARB unit of its own", () => {
    const files = [
      "../lib/report/handling.ts",
      "../components/sim/SetupDiffViewer.tsx",
      "../app/setup-sensitivity/page.tsx",
      "../components/sim/LapDeltaView.tsx",
    ];
    for (const file of files) {
      const src = read(file);
      expect(src, file).not.toMatch(/ARB[^\n]*unit: "(N\/m|kN\/m|N\/mm|Nm\/rad)"/);
    }
  });
});
