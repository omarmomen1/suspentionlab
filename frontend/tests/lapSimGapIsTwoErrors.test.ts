/**
 * The gap between the simulated lap and the published reference is the net of two errors.
 *
 * The lap-sim page prints both numbers, and the honest thing to say about the difference is
 * that it is the net of two known errors pulling opposite ways: the friction-ellipse basis
 * makes the model optimistic, and the conditions the reference was set in make the comparison
 * pessimistic. It is not a measured error bar and it is not the sum of the two.
 *
 * No figure is added to the sentence, deliberately. Writing a number there would be arithmetic
 * on two unknowns and would read as a measurement.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { MODEL_NOTE, REFERENCE_NOTE, noteFor } from "../lib/lapSimReference";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

describe("the reference-lap disclosure", () => {
  it("says the gap is the net of two errors pulling opposite ways", () => {
    expect(REFERENCE_NOTE).toContain("net of two known errors pulling in opposite directions");
    expect(REFERENCE_NOTE).toContain("re-measured once the friction-ellipse basis is corrected");
  });

  it("keeps the sentence it already had, and adds to it", () => {
    expect(REFERENCE_NOTE).toContain("set by a driver on the real circuit");
    expect(noteFor(true)).toBe(`${MODEL_NOTE} ${REFERENCE_NOTE}`);
    expect(noteFor(false)).toBe(MODEL_NOTE);
  });

  it("quotes no figure for the gap", () => {
    // A number in this sentence would be arithmetic on two unknowns.
    expect(REFERENCE_NOTE).not.toMatch(/\d+(\.\d+)?\s*(s|sec|seconds)\b/);
    expect(read("lib/lapSimReference.ts")).not.toContain("13.2");
  });
});
