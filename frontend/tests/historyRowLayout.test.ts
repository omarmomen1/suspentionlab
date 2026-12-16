/**
 * Two defects on one row of the History panel, and the class behind both.
 *
 * Measured inside the panel at 1440 on 1c5d2c30 with 20 populated handling rows: 80 leaf
 * overlaps - 40 value against value, 39 value against Remove - and 0 clipped leaves. Nothing
 * was truncated; text was painted on top of text, because the row put the values in a
 * three-column grid beside the buttons in a 340 px panel and a value wider than its cell
 * simply overflowed it.
 *
 * Cause 1: `roll_dist` was printed raw, "54.5984622742155%", while every other surface in the
 * app shows 54.6%. Cause 2: the values and the buttons shared one band. Either alone leaves the
 * other visible, so these tests pin both.
 */
import { describe, it, expect, vi } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import fs from "node:fs";
import path from "node:path";

import { HistoryRow } from "../components/SimHistory";
import { handlingHistoryParams } from "../lib/v2/handlingHistory";

(globalThis as any).React = React;

vi.mock("../contexts/AuthContext", () => ({
  useAuth: () => ({ user: null }),
}));

const ENTRY = {
  id: "h1",
  timestamp: new Date("2026-12-14T18:30:00Z").toISOString(),
  // The real value from the failing row: a raw roll distribution, not a rounded one.
  params: { v_init_kph: 84.5, roll_dist: 0.545984622742155, maneuver_type: "step_steer" },
  metrics: { rms_body_accel: 0.4123, peak_transmissibility: 1.8342, zeta_s: 0.4212, f_n_s: 1.9123 },
};

const renderRow = () =>
  renderToStaticMarkup(
    React.createElement(HistoryRow, {
      entry: ENTRY as any,
      renderParams: handlingHistoryParams,
      onRestore: () => {},
      onRemove: () => {},
    }),
  );

const read = (rel: string) => fs.readFileSync(path.join(path.resolve(__dirname, ".."), rel), "utf-8");

describe("a history row cannot paint text on top of text", () => {
  it("prints a handling run's roll distribution to one decimal, as the rest of the app does", () => {
    const pairs = handlingHistoryParams(ENTRY.params);
    expect(pairs).toEqual([
      ["Speed", "84.5 km/h"],
      ["RollDist", "54.6%"],
      ["Maneuver", "step_steer"],
    ]);
    // The raw float is what overflowed its cell; it must not reach the panel at all.
    expect(JSON.stringify(pairs)).not.toContain("54.5984622742155");
  });

  it("prints that run through the formatter, not by pasting the float into a template", () => {
    const page = read("app/handling/page.tsx");
    expect(page).toContain("renderParams={handlingHistoryParams}");
    expect(page, "the raw roll distribution is still being printed").not.toContain("roll_dist * 100}%");
  });

  it("puts Load and Remove on the timestamp line, in a band with no values in it", () => {
    const markup = renderRow();
    const actions = markup.indexOf('data-testid="sim-history-row-actions"');
    const params = markup.indexOf('data-testid="sim-history-row-params"');
    expect(actions, "the row has an actions band").toBeGreaterThan(-1);
    expect(params, "the row has a values band").toBeGreaterThan(-1);
    // The values come after the actions band closes: the two never share a line.
    expect(actions).toBeLessThan(params);
    const between = markup.slice(actions, params);
    for (const value of ["54.6%", "step_steer", "84.5 km/h"]) {
      expect(between, `"${value}" is inside the actions band`).not.toContain(value);
    }
  });

  it("lets every value cell shrink and clip to its own box, with the full text on hover", () => {
    const markup = renderRow();
    const cells = markup.match(/class="min-w-0 truncate/g) ?? [];
    expect(cells.length, "one shrinkable, clipping cell per value").toBe(3);
    expect(markup).toContain('title="54.6%"');
    expect(markup).toContain('title="step_steer"');
  });
});
