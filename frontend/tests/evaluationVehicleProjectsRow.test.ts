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

const NOTE =
  "Your evaluation includes one vehicle. Open a seeded setup and enter your own numbers in it.";

describe("the evaluation cockpit says the vehicle is included", () => {
  it("no longer reports vehicle projects as unavailable", () => {
    expect(page).not.toContain('label: "Vehicle Projects", value: "Not available"');
  });

  it("takes the row from the trial's own vehicle project limit", () => {
    expect(page).toContain("trial?.vehicle_project_limit");
    expect(page).toContain("${vehicleProjectLimit} included");
  });

  it("carries the note the page shows, which is frontend copy rather than a backend string", () => {
    expect(page).toContain(NOTE);
  });

  it("shows the note as text on the page, not only as a hover title", () => {
    // A new trial user's question is "where do I put my car in", and a phone has no hover.
    const block = page.slice(page.indexOf('data-testid="evaluation-vehicle-note"'));
    const paragraph = block.slice(0, block.indexOf("</p>"));
    expect(paragraph).toContain(NOTE);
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
            hint: NOTE,
            tone: "plain" as const,
          },
        ],
      }),
    );
    expect(html).toContain("Vehicle Projects");
    expect(html).toContain("1 included");
    expect(html).toContain(NOTE);
    expect(html).not.toContain("Not available");
  });
});
