import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  CIRCUIT_REFERENCES,
  MODEL_NOTE,
  NO_REFERENCE_COPY,
  REFERENCE_NOTE,
  formatReferenceTime,
  noteFor,
  referenceCardFor,
  referenceFor,
} from "../lib/lapSimReference";

const root = join(__dirname, "..");
const read = (p: string) => readFileSync(join(root, p), "utf8");

describe("reference lap times", () => {
  it("formats the published laps the way the page formats a simulated lap", () => {
    expect(formatReferenceTime(133.718)).toBe("2:13.718");
    expect(formatReferenceTime(116.569)).toBe("1:56.569");
    expect(formatReferenceTime(105.0)).toBe("1:45.000");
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

  it("gives FSAE Michigan the honest empty state, not a remembered number", () => {
    const ref = referenceFor("fsae_michigan");
    expect(ref.seconds).toBeNull();
    expect(ref.label).toBe("");
    expect(ref.source).toBe("");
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

  it("carries the Monza individual qualifying lap, not the three-driver pole average", () => {
    // The official GTWC Monza 2025 classification lists car 17 with a 1:45.235 average and
    // a fastest individual lap of 1:45.000 in Q2. The other two circuits are single laps, so
    // the average must not be the figure here: it would understate the gap.
    expect(referenceFor("monza").seconds).toBeCloseTo(105.0, 3);
    expect(referenceFor("monza").label).toContain("2025");
    expect(referenceFor("monza").label).not.toMatch(/average/i);
    expect(referenceFor("monza").source).not.toBe("");
  });
});

describe("the note beside the reference time", () => {
  it("says what the simulated number comes from", () => {
    expect(MODEL_NOTE).toContain("quasi-steady");
  });

  // The mechanism (no thermal, wear, fuel-burn or driver modelling, and which way that errs)
  // is stated once on the page, in the test-conditions card. This card does not repeat it.
  it("does not repeat the mechanism the page states once elsewhere", () => {
    expect(noteFor(false)).not.toMatch(/tyre wear|thermal|fuel|driver modelling|optimistic/i);
  });

  it("names the reference time's own nature when there is one to name", () => {
    expect(REFERENCE_NOTE).toContain("set by a driver on the real circuit");
  });

  // The case that slipped through: the note told a reader that "the reference time beside it"
  // was set by a driver, on a card where no reference time exists.
  it("never mentions a reference time on a card that has none", () => {
    const note = noteFor(false);
    expect(note).not.toMatch(/reference/i);
    expect(note).not.toMatch(/beside it/i);
    expect(note).not.toMatch(/driver on the real circuit/i);
  });

  it("does carry the reference caveat when a reference exists", () => {
    expect(noteFor(true)).toContain(REFERENCE_NOTE);
    expect(noteFor(true)).toContain(MODEL_NOTE);
  });

  it("claims nothing about accuracy or about how far off the reference it lands", () => {
    for (const note of [MODEL_NOTE, noteFor(true)]) {
      expect(note).not.toMatch(/accura/i);
      expect(note).not.toMatch(/\bwithin\b/i);
      expect(note).not.toMatch(/\bpercent\b|%/i);
      expect(note).not.toMatch(/\bclose to\b|\brealistic\b|\bvalidat/i);
    }
  });
});

describe("what the card renders, per circuit", () => {
  it("renders no reference sentence for a circuit without a published lap", () => {
    const card = referenceCardFor("fsae_michigan");
    expect(card.hasReference).toBe(false);
    expect(card.timeText).toBe(NO_REFERENCE_COPY);
    expect(card.label).toBe("");
    expect(card.source).toBe("");
    expect(card.note, "fsae_michigan must not talk about a reference it does not have").not.toMatch(/reference/i);
  });

  it("renders no reference sentence on a custom circuit either", () => {
    const card = referenceCardFor("spa", true);
    expect(card.hasReference).toBe(false);
    expect(card.note).not.toMatch(/reference/i);
  });

  it("renders the full note, reference caveat included, on every circuit that has a lap", () => {
    for (const id of ["spa", "silverstone", "monza"]) {
      const card = referenceCardFor(id);
      expect(card.hasReference).toBe(true);
      expect(card.label.trim()).not.toBe("");
      expect(card.source.trim()).not.toBe("");
      expect(card.note).toContain(REFERENCE_NOTE);
    }
  });

  it("keeps the model caveat on every card, reference or not", () => {
    for (const id of ["spa", "silverstone", "monza", "fsae_michigan"]) {
      expect(referenceCardFor(id).note).toContain("quasi-steady");
    }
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
    // The table moved out of the page and into lib/championshipCircuits. The intent is
    // unchanged: the page must offer these four circuits, so it must use that table.
    const page = read("app/lap-sim/page.tsx");
    const circuits = read("lib/championshipCircuits.ts");
    expect(page).toContain("CHAMPIONSHIP_CIRCUITS");
    for (const id of ["spa", "silverstone", "monza", "fsae_michigan"]) {
      expect(circuits).toContain(`id: "${id}"`);
    }
  });

  it("renders the note from the card model, inside the card, beside the time", () => {
    const card = read("components/lapSim/ReferenceLapCard.tsx");
    expect(card).toContain("referenceCardFor");
    expect(card).toContain("{card.note}");
    expect(card).toContain('data-testid="lap-sim-reference-note"');
    expect(card).toContain('data-testid="lap-sim-reference-time"');
  });
});
