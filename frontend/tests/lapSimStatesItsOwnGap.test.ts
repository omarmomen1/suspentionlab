/**
 * The lap-sim page must not present its baseline's times as realistic.
 *
 * The default profile laps Spa in 130.53 s against an outright GT3 record of 2:13.718 - the
 * app's own default car beats the best a real GT3 has ever done there. Some of that is expected
 * of a quasi-steady model with no tyre thermal and no wear, but "expected" is not the same as
 * "unstated": a buyer who knows GT3 times sees the app beating a record with nothing on the page
 * saying which way the comparison falls.
 *
 * So the card says it: this run's time, the published reference, the difference and its
 * direction, and - when the simulation is the quicker one - that a simulated lap beating an
 * outright record is the model being optimistic rather than the car being better.
 */
import { describe, it, expect } from "vitest";
import fs from "node:fs";
import path from "node:path";

import { comparisonFor, OPTIMISM_NOTE, REFERENCE_NOTE, referenceFor } from "../lib/lapSimReference";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf8");

const SPA_REFERENCE = 133.718;

describe("the lap-sim page says what its own number is", () => {
  it("states the gap and its direction when the model is quicker than the record", () => {
    const text = comparisonFor(130.53, "spa");
    expect(text).toContain("2:10.530");
    expect(text).toContain("3.19 s faster than");
    expect(text).toContain(OPTIMISM_NOTE);
    expect(text).toContain("the model being optimistic, not the car being better");
    // Still not an error bar.
    expect(text).toContain("not a measured error bar");
  });

  it("says slower, and does not claim optimism, when the model is behind the reference", () => {
    const text = comparisonFor(140.0, "spa");
    expect(text).toContain("6.28 s slower than");
    expect(text).not.toContain("the model being optimistic, not the car being better");
  });

  it("says nothing at all when there is nothing honest to compare", () => {
    expect(comparisonFor(null, "spa")).toBe("");
    expect(comparisonFor(120.0, "fsae_michigan")).toBe("");
    expect(comparisonFor(120.0, "some_custom_track")).toBe("");
    expect(comparisonFor(120.0, "spa", true)).toBe("");
  });

  it("uses the published reference, not a remembered one", () => {
    expect(referenceFor("spa").seconds).toBeCloseTo(SPA_REFERENCE, 3);
  });

  it("leaves the old net-of-two-errors note intact: a comparison is not an error bar", () => {
    expect(REFERENCE_NOTE).toContain("net of two known errors pulling in opposite directions");
    expect(REFERENCE_NOTE).not.toMatch(/\d+(\.\d+)?\s*(s|sec|seconds)\b/);
  });
});

describe("no surface calls the baseline's times realistic", () => {
  const surfaces = ["app/lap-sim/page.tsx", "components/lapSim/ReferenceLapCard.tsx", "lib/lapSimReference.ts"];

  it("names no realism claim on the lap-sim surfaces", () => {
    for (const rel of surfaces) {
      const source = read(rel);
      expect(source, rel).not.toMatch(/realistic\s+GT3/i);
      expect(source, rel).not.toMatch(/realistic\s+lap/i);
    }
  });

  it("renders the comparison from the card, next to the number it qualifies", () => {
    const card = read("components/lapSim/ReferenceLapCard.tsx");
    expect(card).toContain('data-testid="lap-sim-reference-comparison"');
    expect(card).toContain("card.comparison");
  });

  it("passes this run's lap into the card rather than comparing against nothing", () => {
    expect(read("app/lap-sim/page.tsx")).toContain("simulatedSeconds={result?.lap_time_s ?? null}");
  });
});
