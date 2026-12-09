import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Decision 6: one spring rate, one meaning, and both screens say which axis it is on.
 *
 * Two pages show a spring rate and an anti-roll bar rate, and the two pages do NOT mean the same
 * thing by "ARB rate":
 *
 *  - /handling sends K_wheel_f/K_wheel_r (a rate at the wheel, N/m) and its K_arb_f/K_arb_r enter
 *    the roll-stiffness term 0.5*K_spring*track^2 + K_arb, so they are N*m/rad. The page states
 *    that in the input hint and the summary quotes Nm/rad.
 *  - /setup-sensitivity feeds dynamic_lap_sim.py, which forms the corner force as
 *    k_spring_front_nm * wheel deflection and adds k_spring + k_arb in the same N/m before the
 *    track term. Both numbers there are rates at the wheel, and the screen has said so for the
 *    ARB since it was written - but its spring rate carried no axis at all, so a reader moving
 *    between the two pages could take the handling model's N*m/rad figure for the same quantity.
 *
 * The ruling is explicit: do not unify the schema, label the axis on both screens, in the same
 * words. The first two tests fail on the tree that lacked the setup-page labels; the third pins
 * the deliberate difference so a later "cleanup" cannot quietly make the two pages claim one
 * meaning.
 */

const read = (rel: string) => readFileSync(join(__dirname, "..", rel), "utf8");
const handlingPage = () => read("app/handling/page.tsx");
const setupPage = () => read("app/setup-sensitivity/page.tsx");

/** Every line on a page that puts a spring rate in front of the reader: a labelled spring rate
 *  with a kN/m or N/m unit on the same line. */
function springRateLabelLines(src: string): string[] {
  return src
    .split("\n")
    .filter((line) => /[Ss]pring/.test(line) && /label/.test(line) && /kN\/m|N\/m/.test(line));
}

describe("the spring rate's axis is stated wherever a screen shows the number", () => {
  it("the setup sensitivity page says every spring rate is a rate at the wheel", () => {
    const lines = springRateLabelLines(setupPage());
    // The page shows the rate four ways: a summary row, two sliders, and the panel summary.
    expect(lines.length).toBeGreaterThanOrEqual(4);
    for (const line of lines) {
      expect(line).toContain("at the wheel");
    }
  });

  it("both screens use the same words for it, so a reader moving between them is not guessing", () => {
    const handling = handlingPage();
    const setup = setupPage();
    // The handling page already names its axis; the setup page must name it the same way.
    expect(handling).toContain("Front Spring Rate (at the wheel)");
    expect(handling).toContain("Spring F (wheel)");
    const setupLines = springRateLabelLines(setup);
    expect(setupLines.length).toBeGreaterThan(0);
    for (const line of setupLines) {
      expect(line).toContain("at the wheel");
    }
  });

  it("keeps the two ARB meanings apart instead of unifying the schema", () => {
    const handling = handlingPage();
    const setup = setupPage();
    // /handling: the ARB number is a roll stiffness, N*m/rad, and says it is not a wheel rate.
    expect(handling).toContain("Nm/rad");
    expect(handling).toContain("not a rate measured at the wheel");
    // /setup-sensitivity: the ARB number is a wheel rate in kN/m.
    expect(setup).toContain("Anti-roll bars (kN/m at the wheel)");
  });
});
