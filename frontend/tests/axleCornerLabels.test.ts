import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { FULL_CAR_BASIS_NOTE, HALF_CAR_BASIS_NOTE, fullCarCornerLabel, halfCarAxleLabel } from "../lib/axleCornerLabels";

const phys = path.resolve(process.cwd(), "../src/suspensionlab/physics");
const half = readFileSync(path.join(phys, "half_car.py"), "utf8");
const full = readFileSync(path.join(phys, "full_car.py"), "utf8");
const app = (p: string) => readFileSync(path.resolve(process.cwd(), "app", p, "page.tsx"), "utf8");

describe("axle total vs per corner labels", () => {
  it("the half-car solver really uses k_sf and k_sr as axle totals in heave", () => {
    expect(half).toMatch(/A\[1, 0\] = -\(k_sf \+ k_sr\) \/ m_s/);
  });
  it("the full-car solver really applies each spring to one corner", () => {
    expect(full).toMatch(/F_s_fl = k_sf \*/);
    expect(full).toMatch(/F_s_fr = k_sf \*/);
  });
  it("labels name the basis", () => {
    expect(halfCarAxleLabel("Spring rate")).toBe("Spring rate (axle total, both wheels)");
    expect(fullCarCornerLabel("Spring Rate")).toBe("Spring Rate (per corner)");
  });
  it("both pages render the labelled fields and a note", async () => {
    // The spring field is asserted through the label the page exports, not through the source
    // text that happens to spell it: since the axis work it is built by springRateLabel with a
    // basis, and a pin on `halfCarAxleLabel("Spring rate")` only tested the spelling.
    const h = app("half-car");
    for (const n of ["Unsprung mass", "Damping", "Tire stiffness"]) expect(h).toContain(`halfCarAxleLabel("${n}")`);
    expect(h).toContain("HALF_CAR_BASIS_NOTE");
    expect(h).not.toMatch(/label="Spring rate"/);
    const halfPage: any = await import("../app/half-car/page");
    expect(halfPage.halfCarSpringRateLabel("Front")).toBe("Front Spring rate (axle total, both wheels, at the wheel)");
    expect(halfPage.halfCarSpringRateLabel("Rear")).toBe("Rear Spring rate (axle total, both wheels, at the wheel)");
    const f = app("full-car");
    for (const n of ["Unsprung Mass", "Damping"]) expect(f).toContain(`fullCarCornerLabel("${n}")`);
    expect(f).toContain("FULL_CAR_BASIS_NOTE");
    expect(f).not.toMatch(/label="Spring Rate"/);
    const fullPage: any = await import("../app/full-car/page");
    expect(fullPage.fullCarSpringRateLabel("Front")).toBe("Front Spring Rate (per corner, at the spring seat)");
    expect(fullPage.fullCarSpringRateLabel("Rear")).toBe("Rear Spring Rate (per corner, at the spring seat)");
  });
  it("each note points at the other page", () => {
    expect(HALF_CAR_BASIS_NOTE).toMatch(/full-car/);
    expect(FULL_CAR_BASIS_NOTE).toMatch(/half-car/);
  });
});
