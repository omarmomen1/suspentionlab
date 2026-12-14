/**
 * A lap-sim run that did not converge, or did not finish, says so in the lap-time cell and in the
 * banner, and the Numbers column directly beneath them still prints a top speed, an average speed
 * and a peak lateral g. Those numbers describe the run, not a lap, and nothing on the page said so.
 *
 * The fix labels rather than withholds: the column keeps the rows and gains one sentence. These tests
 * pin the sentence for every combination of the two ways a run fails to be a lap, that it reaches the
 * card above the rows, and that a page with nothing to caveat renders exactly as it did.
 *
 * The case that used to be bare is the worst one: a run that failed to converge AND failed to
 * finish printed the figures with no note at all, because the note was suppressed whenever the lap
 * was incomplete.
 */
import { describe, expect, it } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

import NumbersColumn from "../components/studio/NumbersColumn";
import { aeroAssumptionNote } from "../lib/lapSimNumbersNote";
import { numbersNote } from "../lib/lapSimNumbersNote";

const root = path.resolve(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(root, rel), "utf-8");

function text(html: string): string {
  return html
    .replace(/<[^>]*>/g, "")
    .replace(/&#x27;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

const ROWS = [
  { label: "Closure residual", value: "0.0031", unit: "m/s" },
  { label: "Cyclic passes", value: "7" },
  { label: "Top speed", value: "248", unit: "km/h" },
  { label: "Max cornering", value: "1.94", unit: "g" },
];

const FACTS = { closure_residual_ms: 0.0031, cyclic_passes_used: 7 };

describe("what the Numbers column says about figures that are not a lap's", () => {
  it("says nothing for a run that converged and finished", () => {
    expect(numbersNote({ converged: true, completed: true, ...FACTS })).toBeUndefined();
  });

  it("says the figures are not a completed lap's when the boundary never closed", () => {
    const note = numbersNote({ converged: false, completed: true, ...FACTS })!;
    expect(note).toContain("Not a lap.");
    expect(note).toContain("The loop did not close");
    expect(note).toContain("not a completed lap's");
  });

  it("covers a lap that did not finish, which used to carry no note at all", () => {
    const note = numbersNote({ converged: true, completed: false, ...FACTS })!;
    expect(note).toContain("Not a lap.");
    expect(note).toContain("The lap never finished");
    expect(note).toContain("not a completed lap's");
  });

  it("says both things once, rather than one sentence replacing the other", () => {
    const note = numbersNote({ converged: false, completed: false, ...FACTS })!;
    // One statement of what the numbers are worth, not two paragraphs of "not a lap".
    expect(note.match(/Not a lap\./g)).toHaveLength(1);
    expect(note).toContain("The loop did not close");
    expect(note).toContain("and the lap never finished");
  });

  it("quotes how badly the loop missed, in the sentence, not in a row below it", () => {
    const note = numbersNote({ converged: false, completed: true, ...FACTS })!;
    // 0.0031 m/s after 7 passes: the reader can weigh that without scrolling.
    expect(note).toContain("The loop did not close: 0.0031 m/s gap after 7 passes.");
    expect(note).not.toContain("below");
  });

  it("keeps the sentence honest when the run carries only one of the two facts", () => {
    const onlyResidual = numbersNote({
      converged: false,
      completed: true,
      closure_residual_ms: 6.7741,
    })!;
    // Three significant figures: 6.7741 reads as 6.77.
    expect(onlyResidual).toContain("The loop did not close: 6.77 m/s gap.");
    expect(onlyResidual).not.toContain("passes");

    const onlyPasses = numbersNote({ converged: false, completed: true, cyclic_passes_used: 4 })!;
    expect(onlyPasses).toContain("The loop did not close: still open after 4 passes.");

    const nothing = numbersNote({ converged: false, completed: true })!;
    expect(nothing).toBe(
      "Not a lap. The loop did not close. These figures are the solver's numbers, not a completed lap's.",
    );
  });

  it("does not claim a convergence miss on a run whose boundary closed", () => {
    const note = numbersNote({ converged: true, completed: false, ...FACTS })!;
    expect(note).not.toContain("did not close");
    expect(note).not.toContain("m/s");
  });

  it("carries both facts and the size of the miss when the run did neither", () => {
    const note = numbersNote({ converged: false, completed: false, ...FACTS })!;
    expect(note).toContain("The loop did not close: 0.0031 m/s gap after 7 passes, and the lap never finished.");
  });

  it("does not explain why", () => {
    // The page knows the residual and the pass count, not the cause. A note that names one is
    // guessing at the solver's behalf.
    for (const run of [
      { converged: false, completed: true, ...FACTS },
      { converged: false, completed: false, ...FACTS },
      { converged: true, completed: false, ...FACTS },
    ]) {
      const note = numbersNote(run)!.toLowerCase();
      expect(note).not.toMatch(/because|due to|caused by|too stiff|too soft/);
    }
  });

  it("reaches the card, above the rows it describes", () => {
    const html = renderToStaticMarkup(
      React.createElement(NumbersColumn, {
        rows: ROWS,
        note: numbersNote({ converged: false, completed: false, ...FACTS }),
      })
    );
    const shown = text(html);
    expect(shown).toContain("Not a lap.");
    expect(shown).toContain("Top speed");
    // Above the rows: the note's index in the markup comes before the first row label.
    expect(shown.indexOf("Not a lap.")).toBeLessThan(shown.indexOf("Closure residual"));
  });

  it("leaves a page without a note exactly as it was", () => {
    const html = renderToStaticMarkup(React.createElement(NumbersColumn, { rows: ROWS }));
    expect(html).not.toContain("studio-numbers-note");
    expect(text(html)).toContain("Top speed");
  });


  it("claims nothing about the loop when the server reported no convergence verdict", () => {
    // null is not false. A note that says "the loop did not close" on a run nobody judged is the
    // same class of lie as a fabricated zero.
    expect(numbersNote({ converged: null, completed: true, ...FACTS })).toBeUndefined();
    const incomplete = numbersNote({ converged: null, completed: false, ...FACTS })!;
    expect(incomplete).toContain("The lap never finished");
    expect(incomplete).not.toContain("did not close");
    expect(incomplete).not.toContain("m/s");
  });


  it("says a run is not a cyclic lap when the wire says so and nobody judged convergence", () => {
    // Lane B's lap_is_cyclic flag: a non-cyclic run is a different claim from a failed loop.
    const note = numbersNote({ converged: null, completed: true, cyclic: false, ...FACTS })!;
    expect(note).toContain("The run is not a cyclic lap");
    expect(note).not.toContain("did not close");
  });

  it("keeps a failed loop and a non-cyclic run as separate claims", () => {
    const note = numbersNote({ converged: false, completed: true, cyclic: false, ...FACTS })!;
    expect(note).toContain("The loop did not close");
    expect(note).not.toContain("is not a cyclic lap");
  });

  it("says nothing for a run that converged, finished and is cyclic", () => {
    expect(numbersNote({ converged: true, completed: true, cyclic: true, ...FACTS })).toBeUndefined();
  });

  it("labels the numbers once, not twice", () => {
    // Lane B's branch added a "Numbers describe: a non-cyclic run, not a lap" row. The sentence
    // above the rows already says it, so the row is gone rather than stacked under a second label.
    const page = read("app/lap-sim/page.tsx");
    expect(page).not.toContain("Numbers describe");
    expect(page).toContain("cyclic: result.lap_is_cyclic");
  });

  it("is wired to the run's own verdicts, not to the banner's conditions", () => {
    const page = read("app/lap-sim/page.tsx");
    // The note used to be gated on `lapNotConverged && !lapIncomplete`, which is why the worst run
    // was the bare one. It now takes both verdicts and decides for itself.
    expect(page).toContain("numbersNote({");
    // A boolean verdict or null: the page must not turn "no verdict" into "did not converge".
    expect(page).toContain('typeof result.solver_converged === "boolean" ? result.solver_converged : null');
    expect(page).toContain("completed: result.lap_completed !== false");
    expect(page).not.toMatch(/note:\s*\n?\s*result && lapNotConverged && !lapIncomplete/);
  });
});

describe("the aero figures say they are assumptions", () => {
  it("names the estimate and the dimensionless Cd, and does not imply the published CdA", () => {
    const note = aeroAssumptionNote({ cl: 1.65, cd: 0.7, frontal_area: 2.02 });
    expect(note).toContain("unmeasured reference estimate");
    expect(note).toContain("Cl 1.65");
    expect(note).toContain("Cd 0.70");
    // Cd is dimensionless here, so the drag area is Cd x area; 0.70 x 2.02 is about 1.41 m2.
    expect(note).toContain("Cd x 2.02 m2 = 1.41 m2");
    // The published 0.70 for this car is a CdA in m2: the sentence must not let a reader think the
    // page is already using it.
    expect(note).toContain("different quantity");
    expect(note).toContain("does not use it");
  });
});
