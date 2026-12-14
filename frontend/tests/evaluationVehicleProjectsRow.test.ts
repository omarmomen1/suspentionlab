/**
 * The evaluation cockpit told a brand-new user "Vehicle Projects: Not available" while the
 * account held seeded setups they could open and edit. The row now reports what the trial
 * actually includes, with a note written for this screen. The note is new frontend copy; it
 * does not mirror a backend string, and nothing in the backend says this sentence.
 *
 * The row is built inside the page component, so this reads the source rather than rendering
 * the page: nothing in this suite renders app/evaluation/page.tsx.
 */
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import CockpitCard from "../components/studio/CockpitCard";

(globalThis as any).React = React;

const page = readFileSync(join(__dirname, "..", "app", "evaluation", "page.tsx"), "utf8");

// The sentence is no longer one fixed line: it follows whether the included vehicle has
// already been counted, so a new user with a slot of their own is told they can add their car
// and a user whose slot is spent is not promised one they cannot add.
const NOTE_FREE =
  "One vehicle on your evaluation, and it can be yours: add your own car, or open a seeded setup and start from its numbers.";
const NOTE_USED =
  "Your evaluation includes one vehicle, and a seeded setup is using it. Enter your own numbers in that setup.";

describe("the evaluation cockpit says the vehicle is included", () => {
  it("no longer reports vehicle projects as unavailable", () => {
    expect(page).not.toContain('label: "Vehicle Projects", value: "Not available"');
  });

  it("takes the row from the trial's own vehicle project limit", () => {
    expect(page).toContain("trial?.vehicle_project_limit");
    expect(page).toContain("${vehicleProjectLimit} included");
  });

  it("carries both notes, which are frontend copy rather than backend strings", () => {
    expect(page).toContain(NOTE_FREE);
    expect(page).toContain(NOTE_USED);
  });

  it("picks the note from the slot the backend says is left, not from an assumption", () => {
    // Trial.to_dict's own arithmetic: limit minus the projects already counted.
    expect(page).toContain("vehicleSlotsFree");
    expect(page).toContain("trial?.vehicle_project_count");
    expect(page).toContain("Math.max(0, vehicleProjectLimit - trial.vehicle_project_count)");
  });

  it("shows the note as text on the page, not only as a hover title", () => {
    // A new trial user's question is "where do I put my car in", and a phone has no hover.
    const block = page.slice(page.indexOf('data-testid="evaluation-vehicle-note"'));
    const paragraph = block.slice(0, block.indexOf("</p>"));
    expect(paragraph).toContain("{vehicleNote}");
    expect(paragraph).not.toContain("hint");
  });
});

describe("the cockpit row renders the included vehicle", () => {
  it("shows the count in the row and keeps the note on it", () => {
    const html = renderToStaticMarkup(
      React.createElement(CockpitCard, {
        numbers: [
          {
            id: "evaluation.number.projects",
            label: "Vehicle Projects",
            value: "1 included",
            hint: NOTE_FREE,
            tone: "plain" as const,
          },
        ],
      }),
    );
    expect(html).toContain("Vehicle Projects");
    expect(html).toContain("1 included");
    expect(html).toContain(NOTE_FREE);
    expect(html).not.toContain("Not available");
  });
});
