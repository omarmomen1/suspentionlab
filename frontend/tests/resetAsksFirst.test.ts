/**
 * Reset on /handling is one click, has no undo, and replaces the user's car with the page's
 * generic example. It used to do that silently: the audit saw mass go 1320 -> 1200 and CG
 * 0.42 -> 0.40 with nothing on screen saying so.
 *
 * The sentence comes before the act and names both sides - what it takes away first, because
 * that is the part the reader cares about - and both numbers come from the page's own generic
 * car rather than being typed into the sentence twice.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { HANDLING_GENERIC_CAR, resetConfirmSentence } from "../lib/handlingReset";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("reset asks before it replaces the car", () => {
  it("names what is lost and what replaces it", () => {
    const sentence = resetConfirmSentence(1320, 0.42);
    expect(sentence).toContain("Reset the car to the generic example?");
    expect(sentence).toContain("replaces 1320 kg and 0.42 m CG");
    expect(sentence).toContain("with the generic 1200 kg and 0.40 m CG");
  });

  it("reads the generic numbers from the constant, not from the sentence", () => {
    expect(HANDLING_GENERIC_CAR).toEqual({ massKg: 1200, cgM: 0.4 });
    expect(resetConfirmSentence(1000, 0.3)).toContain(`with the generic ${HANDLING_GENERIC_CAR.massKg} kg`);
  });

  it("the page opens the dialog instead of resetting straight away", () => {
    const src = read("app/handling/page.tsx");
    expect(src).toContain("onReset={() => setResetConfirmOpen(true)}");
    expect(src).toContain('data-testid="handling-reset-confirm"');
    // The only place reset() is called is the dialog's confirm button.
    const resetCalls = src.match(/reset\(\)/g) ?? [];
    expect(resetCalls.length).toBe(1);
    expect(src).toContain("onClick={() => { reset(); setResetConfirmOpen(false); }}");
  });
});
