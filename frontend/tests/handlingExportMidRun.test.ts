import { describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("../components/PlanGate", () => ({
  default: ({ children }: { children: React.ReactNode }) => React.createElement(React.Fragment, null, children),
}));

import DataExport from "../components/DataExport";
import { handlingReport, type HandlingReportInput } from "../lib/report/handling";

/**
 * The audit pressed Solve Handling and exported 120 ms later: the button was
 * enabled while the page read SOLVING, and it wrote a document for the previous
 * run with nothing on the page or in the document saying so.
 *
 * These pin the same two properties PR 128 gave /14dof: the export is closed
 * while a solve runs, and the document refuses rather than print the run in
 * hand when it is reached another way.
 */

const WHY = "A solve is running. The export opens when it finishes.";

function diagram(n = 6) {
  const points = Array.from({ length: n }, (_, i) => {
    const ay = (i / (n - 1)) * 1.2;
    return {
      ay_g: ay,
      delta_steer_deg: 0.4 + ay * 1.1,
      delta_ack_deg: ay * 0.9,
      kus_deg_per_g: 0.3,
      sideslip_deg: -ay * 4,
      mu_util_f: ay / 1.25,
      mu_util_r: ay / 1.4,
      Fz_fl: 3000 - ay * 800,
      Fz_fr: 3000 + ay * 800,
      Fz_rl: 2500 - ay * 700,
      Fz_rr: 2500 + ay * 700,
    };
  });
  return {
    kus_linear_deg_per_g: 0.288,
    ay_peak_g: 1.167,
    limiting_axle: "FRONT",
    neutral_steer_ay_g: 0.0,
    critical_speed_kph: null,
    stability_warning: null,
    points,
    load_transfer_summary: { front_roll_stiffness_pct: 54.7, front_weight_pct: 53.2 },
    model_assumptions: { tire_model: "PACEJKA_MF52" },
  };
}

const input = (over: Partial<HandlingReportInput> = {}): HandlingReportInput => ({
  params: {
    m: 1320,
    h_cg: 0.4,
    tw_f: 1.6,
    tw_r: 1.6,
    K_spring_f: 30000,
    K_spring_r: 30000,
    K_arb_f: 20000,
    K_arb_r: 10000,
    C_l: 1.65,
    C_d: 0.3,
    frontal_area: 2.2,
    tire_coeffs: null,
  },
  rollDist: 0.55,
  request: { maneuver: "step_steer", speedKph: 100, maxAyG: 1.3, steerAmplitudeDeg: 3, durationS: 6, setupId: "SETUP-ACTIVE-01" },
  diagram: diagram(),
  scenario: null,
  provenance: { handling_run_id: "HRUN-8E9A326C", solver_versions: { handling_dynamics: "2.4.0-BDF", tire_model: "Pacejka-MF5.2-Canonical" } },
  validity: { model_validation_status: "PROVISIONAL", checks: [] },
  warnings: [],
  now: new Date("2026-12-03T04:10:00Z"),
  ...over,
});

describe("the handling export refuses while a solve is in flight", () => {
  it("carries no run at all, even with the previous run in hand", () => {
    const doc = handlingReport(input({ running: true }));
    expect(doc.hasRun).toBe(false);
    expect(doc.sections).toHaveLength(0);
    expect(doc.subject).toContain("a solve is in flight");
    expect(doc.emptyReason ?? "").toMatch(/solve is running/i);

    const flat = JSON.stringify(doc);
    expect(flat).not.toContain("HRUN-8E9A326C");
    expect(flat).not.toContain("1.167");
    expect(flat).not.toContain("0.288");
    expect(flat).not.toContain("PROVISIONAL");
    // the one provenance row says why there is nothing to describe
    expect(doc.provenance).toHaveLength(1);
    expect(doc.provenance[0].missing).toBe(true);
  });

  it("still carries the run once the solve is done", () => {
    const doc = handlingReport(input({ running: false }));
    expect(doc.hasRun).toBe(true);
    const flat = JSON.stringify(doc);
    expect(flat).toContain("HRUN-8E9A326C");
    expect(flat).toContain("1.167");
  });
});

describe("the MATLAB export is closed while a solve runs", () => {
  const results = { time: [0, 1, 2], z_s: [0, 0.1, 0.2], kus: 0.288 };

  it("renders disabled with the reason on it", () => {
    const html = renderToStaticMarkup(
      React.createElement(DataExport, { results, fileName: "Handling_Analysis", disabled: true, disabledReason: WHY })
    );
    expect(html).toContain('disabled=""');
    expect(html).toContain(WHY);
  });

  it("renders enabled when nothing is running", () => {
    const html = renderToStaticMarkup(
      React.createElement(DataExport, { results, fileName: "Handling_Analysis", disabled: false })
    );
    expect(html).not.toContain('disabled=""');
  });
});

describe("the handling page wires the guard", () => {
  const page = fs.readFileSync(path.join(__dirname, "..", "app", "handling", "page.tsx"), "utf8");

  it("closes both exports while the solve is in flight", () => {
    expect(page).toContain("disabled={isRunning}");
    expect(page).toContain("running: isRunning");
    expect(page.match(/disabled=\{isRunning\}/g)?.length).toBe(2);
  });

  it("closes the MATLAB export on the other pages that have one", () => {
    for (const rel of ["app/quarter-car/page.tsx", "app/full-car/page.tsx", "app/half-car/page.tsx"]) {
      const src = fs.readFileSync(path.join(__dirname, "..", rel), "utf8");
      expect(src, rel).toContain("disabled={isRunning}");
    }
  });

  it("names the run on screen while solving", () => {
    // The note lives in the solve-status strip now, which renders it and has its own test for the
    // words. Here the page only has to hand the strip the run the charts still refer to.
    expect(page).toContain("<SolveStatusStrip");
    expect(page).toContain("runId={provenanceData?.handling_run_id}");
  });
});
