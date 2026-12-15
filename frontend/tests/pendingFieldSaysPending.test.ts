/**
 * A field must not show a number the run will not use without saying so.
 *
 * ParameterInput commits on blur or Enter, so between the first keystroke and that commit the
 * cockpit, the validation badge and Run all still read the committed value. The audit of
 * f20b46d1 put it exactly: a real user is not shown a wrong number, but is shown a value the
 * run will not use with nothing saying so.
 *
 * The rule lives in one exported function so it can be checked without a browser, and the
 * field carries it visibly: an amber border, an amber unit, a dot, and the sentence "Not
 * applied yet. Press Enter or leave the field to apply it." read out with the field.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { parameterFieldIsPending } from "../components/sim/ParameterControls";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("a typed-but-uncommitted number", () => {
  it("counts as pending while it differs from the committed value", () => {
    expect(parameterFieldIsPending("250", 300)).toBe(true);
    expect(parameterFieldIsPending("300", 300)).toBe(false);
    expect(parameterFieldIsPending("300.0", 300)).toBe(false);
  });

  it("does not count an empty or half-typed field as a pending value", () => {
    // A cleared field is mid-edit, not a claim about the car, and must not go amber as if
    // it were about to be applied.
    expect(parameterFieldIsPending("", 300)).toBe(false);
    expect(parameterFieldIsPending("  ", 300)).toBe(false);
    expect(parameterFieldIsPending("2.5.1", 300)).toBe(false);
  });

  it("treats a real change as pending even when it is one digit", () => {
    expect(parameterFieldIsPending("3001", 300)).toBe(true);
    expect(parameterFieldIsPending("0", 300)).toBe(true);
  });

  it("the field says it, not just the colour", () => {
    const src = read("components/sim/ParameterControls.tsx");
    expect(src).toContain("Not applied yet. Press Enter or leave the field to apply it.");
    expect(src).toContain('data-pending={pending ? "true" : undefined}');
    expect(src).toContain("border-amber-400/70");
    expect(src).toContain("not applied yet: press Enter or leave the field");
  });
});
