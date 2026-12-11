import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  NOT_RUN,
  NOT_SET,
  buildMetricEntries,
  buildProvenance,
  formatSimulationToast,
  metricSectionTitle,
  provenanceValue,
} from "../lib/reportHonesty";
import {
  fullCarExportMetrics,
  halfCarExportMetrics,
  handlingExportMetrics,
  quarterCarExportMetrics,
} from "../lib/exportMetrics";

/**
 * The quarter-car numbers below come from tests/fixtures/quarterCarSolverRuns.json, which
 * tests/test_quarter_car_solver_runs_fixture.py re-checks against the model on every run.
 *
 * These tests pin the honesty rules for the client-side export:
 *   1. no invented provenance (car, track, tyre, telemetry ref, document id);
 *   2. a metrics block with no run says NOT_RUN instead of a page of N/A;
 *   3. the completion toast reads the fields the solver returns.
 *
 * They fail on the pre-fix code: the helpers did not exist, and the component
 * carried the hardcoded values the source guard below rejects.
 */

const RUNS = JSON.parse(
  readFileSync(join(__dirname, "fixtures", "quarterCarSolverRuns.json"), "utf8"),
) as Record<string, Record<string, number | null>>;

const QUARTER_CAR_RUN = RUNS.page_defaults;

describe("provenance", () => {
  it("prints NOT SET for every field when nothing was selected", () => {
    const p = buildProvenance({});
    expect(Object.values(p).every((v) => v === NOT_SET)).toBe(true);
  });

  it("never invents a car, track, tyre or telemetry reference", () => {
    const values = Object.values(buildProvenance({})).join(" ");
    expect(values).not.toContain("CAR-07");
    expect(values).not.toContain("SPA-FRANCORCHAMPS");
    expect(values).not.toContain("TIRE-MF52");
    expect(values).not.toContain("TELEMETRY-SYNC");
  });

  it("keeps the user's real selection when there is one", () => {
    const p = buildProvenance({ vehicleRef: "VEHICLE-016", trackRef: "DUBAI-GP" });
    expect(p["Vehicle Model"]).toBe("VEHICLE-016");
    expect(p["Track / Event"]).toBe("DUBAI-GP");
    expect(p["Setup Revision"]).toBe(NOT_SET);
  });

  it("treats blank strings as missing", () => {
    expect(provenanceValue("   ")).toBe(NOT_SET);
    expect(provenanceValue(undefined)).toBe(NOT_SET);
  });
});

describe("metrics block", () => {
  it("says NOT RUN when the export has no run behind it", () => {
    const rows = buildMetricEntries(undefined);
    expect(rows).toEqual([["Simulation run", NOT_RUN]]);
    expect(rows.flat().join(" ")).not.toContain("N/A");
  });

  it("carries the run's own numbers when there is a run", () => {
    const rows = buildMetricEntries({ "Heave Natural Frequency": "1.20 Hz" });
    expect(rows).toEqual([["Heave Natural Frequency", "1.20 Hz"]]);
  });

  it("ignores empty values rather than printing them as output", () => {
    expect(buildMetricEntries({ a: "", b: null, c: undefined })).toEqual([
      ["Simulation run", NOT_RUN],
    ]);
  });

  it("labels the section to match what it contains", () => {
    expect(metricSectionTitle(undefined)).toContain("NO SIMULATION RUN");
    expect(metricSectionTitle({ x: "1" })).toContain("Actual Simulation Output");
  });
});

describe("completion toast", () => {
  it("reads f_n_s and zeta_s, the fields the solver returns", () => {
    const msg = formatSimulationToast(QUARTER_CAR_RUN);
    expect(msg).toContain("1.20 Hz");
    expect(msg).toContain("0.282");
    expect(msg).not.toContain("N/A");
  });

  it("is built from the solver response on the page, not from anything else on screen", () => {
    // There is no component to render here: the toast is assembled in app/quarter-car/page.tsx
    // from the response the solver returned. This guard is what stops the page feeding it a
    // preview or the previous run instead.
    const page = readFileSync(join(__dirname, "..", "app", "quarter-car", "page.tsx"), "utf8");
    expect(page).toMatch(/formatSimulationToast\(\s*results/);
  });

  it("says the run returned nothing rather than printing N/A beside a number", () => {
    expect(formatSimulationToast(null)).not.toContain("N/A");
    expect(formatSimulationToast({})).toContain("did not return");
  });
});

describe("per-studio metric builders", () => {
  it("quarter-car returns nothing without a run and the run's numbers with one", () => {
    expect(quarterCarExportMetrics(null)).toBeUndefined();
    expect(quarterCarExportMetrics({ error: true })).toBeUndefined();
    const m = quarterCarExportMetrics(QUARTER_CAR_RUN);
    expect(m).toEqual({
      "Heave Natural Frequency": "1.20 Hz",
      "Damping Ratio": "0.282",
      "Wk-Weighted RMS Accel": "0.3416 m/s²",
    });
  });

  it("full-car and half-car report their own fields", () => {
    expect(fullCarExportMetrics(null)).toBeUndefined();
    expect(halfCarExportMetrics(null)).toBeUndefined();
    const fc = fullCarExportMetrics({ rms_heave_accel: 0.5, rms_pitch_accel: 0.2 });
    expect(fc).toEqual({ "RMS Heave Accel": "0.5000 m/s²", "RMS Pitch Accel": "0.2000 rad/s²" });
  });

  it("handling reports the diagram and the scenario separately", () => {
    expect(handlingExportMetrics(null, null)).toBeUndefined();
    const m = handlingExportMetrics(
      { kus_linear_deg_per_g: -0.85, ay_peak_g: 1.3, load_transfer_summary: { front_roll_stiffness_pct: 55.9 } },
      { metrics: { yaw_time_constant_ms: 120 } }
    );
    expect(m?.["Understeer Gradient Kus"]).toBe("-0.850 deg/g");
    expect(m?.["Front Roll Stiffness"]).toBe("55.9 %");
    expect(m?.["Yaw Time Constant"]).toBe("120.0 ms");
  });
});

describe("source guard", () => {
  const root = join(__dirname, "..");
  const files = [
    "components/PDFExport.tsx",
    "app/quarter-car/page.tsx",
    "app/full-car/page.tsx",
    "app/half-car/page.tsx",
    "app/handling/page.tsx",
  ];
  const banned = [
    "CAR-07",
    "SPA-FRANCORCHAMPS",
    "TIRE-MF52-COMPOUND-SOFT",
    "TELEMETRY-SYNC-Q2",
    "DOC-2026-SL-0001",
  ];

  it("no export source file carries a hardcoded car, track, tyre, telemetry ref or document id", () => {
    for (const f of files) {
      const src = readFileSync(join(root, f), "utf8");
      for (const b of banned) {
        expect(src, `${f} must not contain ${b}`).not.toContain(b);
      }
    }
  });
});

describe("formatModesToast", () => {
  it("names only the frequencies the run returned", async () => {
    const { formatModesToast } = await import("../lib/reportHonesty");
    const msg = formatModesToast({ f_n_heave: 1.2801, f_n_pitch: 1.39 }, ["heave", "pitch"]);
    expect(msg).toContain("Heave frequency: 1.28 Hz");
    expect(msg).toContain("pitch frequency: 1.39 Hz");
    expect(msg).not.toContain("N/A");
  });
  it("says so when nothing came back", async () => {
    const { formatModesToast } = await import("../lib/reportHonesty");
    expect(formatModesToast(null)).not.toContain("N/A");
    expect(formatModesToast(null)).toContain("did not return");
  });
});
