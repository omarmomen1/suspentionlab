import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  CIRCUIT_REFERENCES,
  NO_REFERENCE_COPY,
  QUASI_STEADY_NOTE,
  formatReferenceTime,
  referenceFor,
} from "../lib/lapSimReference";

const root = join(__dirname, "..");
const read = (p: string) => readFileSync(join(root, p), "utf8");

describe("reference lap times", () => {
  it("formats the published laps the way the page formats a simulated lap", () => {
    expect(formatReferenceTime(133.718)).toBe("2:13.718");
    expect(formatReferenceTime(116.569)).toBe("1:56.569");
  });

  it("says so in words when there is no published time, rather than showing a blank or a zero", () => {
    expect(formatReferenceTime(null)).toBe(NO_REFERENCE_COPY);
    expect(formatReferenceTime(0)).toBe(NO_REFERENCE_COPY);
    expect(formatReferenceTime(Number.NaN)).toBe(NO_REFERENCE_COPY);
  });

  it("never carries a time without the label and source that say what it is", () => {
    for (const [id, ref] of Object.entries(CIRCUIT_REFERENCES)) {
      if (ref.seconds == null) continue;
      expect(ref.label.trim(), `${id} has a time but no label`).not.toBe("");
      expect(ref.source.trim(), `${id} has a time but no source`).not.toBe("");
    }
  });

  it("gives Monza and FSAE Michigan the honest empty state, not a remembered number", () => {
    for (const id of ["monza", "fsae_michigan"]) {
      const ref = referenceFor(id);
      expect(ref.seconds).toBeNull();
      expect(ref.label).toBe("");
      expect(ref.source).toBe("");
    }
  });

  it("does not invent a time for a circuit it does not know", () => {
    const ref = referenceFor("some_custom_track");
    expect(ref.seconds).toBeNull();
    expect(ref.label).toBe("");
  });

  it("carries the Silverstone lap that is actually the fastest GT3 qualifying lap, not the superseded one", () => {
    // Sandy Mitchell's 1:56.765 (2022) was beaten by Kirchhöfer's 1:56.569 at the 2025
    // British GT Silverstone 500, so the older figure must not be the one on the page.
    expect(referenceFor("silverstone").seconds).toBeCloseTo(116.569, 3);
    expect(referenceFor("silverstone").label).toContain("2025");
  });
});

describe("the quasi-steady note", () => {
  it("says what the number is not: quasi-steady, no wear, no thermals, no variation, no driver judgement", () => {
    expect(QUASI_STEADY_NOTE).toContain("quasi-steady");
    expect(QUASI_STEADY_NOTE).toContain("no tyre wear");
    expect(QUASI_STEADY_NOTE).toContain("no tyre thermals");
    expect(QUASI_STEADY_NOTE).toContain("no lap-to-lap variation");
    expect(QUASI_STEADY_NOTE).toContain("What is missing is the driver");
  });

  it("does not say the sim has no driver at all, which reads as a missing model rather than missing judgement", () => {
    expect(QUASI_STEADY_NOTE).not.toMatch(/\bno driver\b/);
  });

  it("claims nothing about accuracy or about how far off the reference it lands", () => {
    expect(QUASI_STEADY_NOTE).not.toMatch(/accura/i);
    expect(QUASI_STEADY_NOTE).not.toMatch(/\bwithin\b/i);
    expect(QUASI_STEADY_NOTE).not.toMatch(/\bpercent\b|%/i);
    expect(QUASI_STEADY_NOTE).not.toMatch(/\bclose to\b|\brealistic\b|\bvalidat/i);
  });

  it("names the reference time's own nature, so the two numbers are never read as like for like", () => {
    expect(QUASI_STEADY_NOTE).toContain("set by a driver on the real circuit");
  });
});

describe("the lap-sim page renders the reference card", () => {
  it("mounts the card with the selected circuit, and in custom mode with no published time", () => {
    const page = read("app/lap-sim/page.tsx");
    expect(page).toContain("<ReferenceLapCard");
    expect(page).toContain("circuitId={selectedCircuitId}");
    expect(page).toContain('custom={trackInputTab !== "preset"}');
  });

  it("keeps the four circuits the reference table covers", () => {
    const page = read("app/lap-sim/page.tsx");
    for (const id of ["spa", "silverstone", "monza", "fsae_michigan"]) {
      expect(page).toContain(`id: "${id}"`);
    }
  });

  it("renders the note inside the reference card, beside the time rather than at the foot of the page", () => {
    const card = read("components/lapSim/ReferenceLapCard.tsx");
    expect(card).toContain("QUASI_STEADY_NOTE");
    expect(card).toContain('data-testid="lap-sim-reference-note"');
    expect(card).toContain('data-testid="lap-sim-reference-time"');
  });
});
