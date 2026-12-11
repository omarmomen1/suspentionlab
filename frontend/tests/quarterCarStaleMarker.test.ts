/**
 * tests/quarterCarStaleMarker.test.ts
 *
 * A run's numbers describe the car as it was set up for that run. The quarter-car page keeps the
 * inputs editable beside them, and until this marker existed nothing on the page said when the
 * two had parted company: the verdict, the KPI cards and the plots went on reading as the car on
 * screen. These tests hold the decision to its two sources and hold the wording to what is true.
 */

import { describe, it, expect } from "vitest";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

import { DEFAULT_QCAR_PARAMS, buildQCarPayload, type QCarParams } from "../lib/qcarParams";
import { paramsDifferFromRun, staleReason, STALE_RUN_TEXT } from "../lib/runStaleness";
import StaleRunNotice, { StaleRunChip } from "../components/sim/StaleRunNotice";
import VerdictRail from "../components/v2/VerdictRail";
import KPIRibbon from "../components/quarter-car/KPIRibbon";

function leaves(value: unknown): number {
  if (Array.isArray(value)) return value.reduce<number>((n, v) => n + leaves(v), 0);
  if (value && typeof value === "object") return Object.values(value).reduce<number>((n, v) => n + leaves(v), 0);
  return 1;
}

/** Every input buildQCarPayload sends to the solver, with a change to it. */
const SOLVER_INPUTS: Array<[keyof QCarParams, (p: QCarParams) => QCarParams]> = [
  ["m_s", (p) => ({ ...p, m_s: p.m_s + 10 })],
  ["m_u", (p) => ({ ...p, m_u: p.m_u + 5 })],
  ["k_s", (p) => ({ ...p, k_s: p.k_s + 1000 })],
  ["c", (p) => ({ ...p, c: p.c + 100 })],
  ["k_t", (p) => ({ ...p, k_t: p.k_t + 10000 })],
  ["MR", (p) => ({ ...p, MR: p.MR + 0.05 })],
  ["c_t", (p) => ({ ...p, c_t: p.c_t + 10 })],
  ["damper_curve_v", (p) => ({ ...p, damper_curve_v: [0, 0.1, 0.2] })],
  ["damper_curve_f", (p) => ({ ...p, damper_curve_f: [0, 90, 140] })],
  ["road_profile", (p) => ({ ...p, road_profile: "sine" })],
  ["amplitude", (p) => ({ ...p, amplitude: p.amplitude + 0.005 })],
  ["frequency", (p) => ({ ...p, frequency: p.frequency + 0.5 })],
  ["duration", (p) => ({ ...p, duration: p.duration + 1 })],
  ["iso_class", (p) => ({ ...p, iso_class: "C" })],
  ["speed_mps", (p) => ({ ...p, speed_mps: p.speed_mps + 5 })],
];

describe("whether the numbers on screen still describe the car on screen", () => {
  it("watches every field the solver receives", () => {
    // A solver input added to the payload without a case here is a blind spot, so the count is
    // asserted too: the payload has to grow past this list on purpose, not by accident.
    expect(leaves(buildQCarPayload(DEFAULT_QCAR_PARAMS))).toBe(SOLVER_INPUTS.length);
    for (const [name, mutate] of SOLVER_INPUTS) {
      expect(paramsDifferFromRun(mutate(DEFAULT_QCAR_PARAMS), DEFAULT_QCAR_PARAMS), String(name)).toBe(true);
    }
  });

  it("does not fire when the inputs match the run", () => {
    expect(paramsDifferFromRun(DEFAULT_QCAR_PARAMS, { ...DEFAULT_QCAR_PARAMS })).toBe(false);
  });

  it("does not fire on a field the solver never receives", () => {
    // A display-only value on the params object is not a reason to call the numbers old.
    const withExtra = { ...DEFAULT_QCAR_PARAMS, notes: "kerb strike", selected_tab: 2 } as unknown as QCarParams;
    expect(paramsDifferFromRun(withExtra, DEFAULT_QCAR_PARAMS)).toBe(false);
  });

  it("does not fire before anything has solved", () => {
    expect(paramsDifferFromRun(DEFAULT_QCAR_PARAMS, null)).toBe(false);
    expect(paramsDifferFromRun(null, DEFAULT_QCAR_PARAMS)).toBe(false);
  });

  it("names the reason a run fell back to an earlier result", () => {
    // The hook sets isHistorical on the lastValidResult fallback. Those numbers are from an
    // earlier run even when no input moved, so the inputs alone cannot answer this.
    expect(staleReason({ isHistorical: true, current: DEFAULT_QCAR_PARAMS, run: DEFAULT_QCAR_PARAMS })).toBe("run-failed");
    expect(staleReason({ isHistorical: false, current: { ...DEFAULT_QCAR_PARAMS, k_s: 30000 }, run: DEFAULT_QCAR_PARAMS })).toBe("inputs-changed");
    expect(staleReason({ isHistorical: false, current: DEFAULT_QCAR_PARAMS, run: DEFAULT_QCAR_PARAMS })).toBe(null);
  });
});

describe("what the marker is allowed to say", () => {
  it("never calls the numbers wrong", () => {
    for (const text of Object.values(STALE_RUN_TEXT)) {
      expect(text.toLowerCase()).not.toMatch(/wrong|incorrect|invalid|out of date|outdated|stale/);
      expect(text).toContain("Run again");
    }
  });

  it("renders the sentence and a chip, and nothing when there is nothing to say", () => {
    const html = renderToStaticMarkup(React.createElement(StaleRunNotice, { reason: "inputs-changed" }));
    expect(html).toContain('data-testid="stale-run-notice"');
    expect(html).toContain("Previous run");
    expect(html).toContain(STALE_RUN_TEXT["inputs-changed"]);
    expect(renderToStaticMarkup(React.createElement(StaleRunNotice, { reason: null }))).toBe("");
  });

  it("marks the verdict rail, the KPI cards and the plots", () => {
    const rail = (stale: boolean) =>
      renderToStaticMarkup(
        React.createElement(VerdictRail, { status: "OK", heroes: [{ label: "Sprung ƒₙ", value: 1.2 }], stale }),
      );
    expect(rail(true)).toContain("stale-run-chip");
    expect(rail(false)).not.toContain("stale-run-chip");

    const ribbon = (stale: boolean) =>
      renderToStaticMarkup(React.createElement(KPIRibbon, { r: { f_n_s: 1.2, zeta_s: 0.3 }, MR: 0.85, stale }));
    expect(ribbon(true)).toContain("kpi-ribbon-stale");
    expect(ribbon(false)).not.toContain("kpi-ribbon-stale");

    expect(renderToStaticMarkup(React.createElement(StaleRunChip))).toContain("stale-run-chip");
  });

});
