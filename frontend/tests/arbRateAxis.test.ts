import { describe, expect, it } from "vitest";

import { ARB_RATE_BASIS_TEXT, arbRateLabel } from "../lib/arbRateAxis";
import { ARB_RATE_UNIT, ARB_WHEEL_RATE_UNIT } from "../lib/units";

describe("an anti-roll bar number says which quantity it is", () => {
  it("names the three bases physics/arb_units.py distinguishes", () => {
    expect(arbRateLabel("wheel")).toBe("Anti-roll bar (at the wheel)");
    expect(arbRateLabel("differential")).toBe("Anti-roll bar (wheel to wheel)");
    expect(arbRateLabel("roll")).toBe("Anti-roll bar (roll stiffness)");
    expect(Object.keys(ARB_RATE_BASIS_TEXT).sort()).toEqual(["differential", "roll", "wheel"]);
  });

  it("takes a name without inventing a fourth phrasing", () => {
    expect(arbRateLabel("roll", "F")).toBe("Anti-roll bar F (roll stiffness)");
    expect(arbRateLabel("wheel", "front")).toBe("Anti-roll bar front (at the wheel)");
  });

  it("full-car labels its bar on the wheel basis, which is the unit it is quoted in", async () => {
    const page: any = await import("../app/full-car/page");
    expect(page.fullCarArbLabel("Front")).toBe("Front Anti-roll bar (at the wheel)");
    expect(page.fullCarArbLabel("Rear")).toBe("Rear Anti-roll bar (at the wheel)");
    expect(ARB_WHEEL_RATE_UNIT).toBe("N/m");
  });

  it("handling labels its bar as roll stiffness, which is the unit it is quoted in", async () => {
    const page: any = await import("../app/handling/page");
    expect(page.HANDLING_ARB_F_LABEL).toBe("Anti-roll bar F (roll stiffness)");
    expect(page.HANDLING_ARB_R_LABEL).toBe("Anti-roll bar R (roll stiffness)");
    expect(page.HANDLING_ARB_FRONT_INPUT_LABEL).toBe("Anti-roll bar front (roll stiffness)");
    expect(page.HANDLING_ARB_REAR_INPUT_LABEL).toBe("Anti-roll bar rear (roll stiffness)");
    expect(ARB_RATE_UNIT).toBe("Nm/rad");
  });
});
