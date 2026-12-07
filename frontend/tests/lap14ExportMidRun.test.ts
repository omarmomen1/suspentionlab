import { describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

(globalThis as any).React = React;

vi.mock("../components/PlanGate", () => ({
  default: ({ children }: { children: React.ReactNode }) => React.createElement(React.Fragment, null, children),
}));

import PDFExport from "../components/PDFExport";
import { lap14Report, trackFromPayload } from "../lib/report/lap14";

/**
 * The audit found the /14dof export button enabled while a lap was in flight.
 * Clicking it produced a document headed "1210 m test track" that carried the
 * previous 300 m run's numbers, corner table and charts, with a footer claiming
 * every value traced to the payload.
 *
 * Two things are pinned here: the document refuses while a lap is running, and
 * the track it prints is the one the payload drove, never the one in the form.
 */

const WHY = "A lap is running. The export opens when it finishes.";

/** A finished lap payload with the channels the real response carries. */
function payload(lengthM: number, cornerFrom = 100, cornerTo = 220, radius = 80) {
  const samples = 12;
  const step = lengthM / (samples - 1);
  const distances = Array.from({ length: samples }, (_, i) => i * step);
  const curvatures = distances.map((d) => (d >= cornerFrom && d <= cornerTo ? 1 / radius : 0));
  const line = (base: number) => Array.from({ length: samples }, (_, i) => base + Math.sin(i / 2));
  return {
    status: "success",
    lap_completed: true,
    model_version: "dynamic-transient-14dof-v3.2",
    total_time_s: lengthM === 300 ? 9.63 : 26.64,
    max_speed_kmh: lengthM === 300 ? 142.2 : 199.3,
    min_speed_kmh: 99.7,
    avg_speed_kmh: 112.1,
    energy_used_kj: 753.9,
    avg_power_kw: 78.3,
    telemetry: {
      distances,
      curvatures,
      channel_times_s: distances.map((_, i) => i * 0.25),
      channels_thinning: { source_hz: 100, kept_hz: 20, factor: 5, alignment: "", peaks: "" },
      unsprung_travel_fl_mm: line(-3),
      unsprung_travel_fr_mm: line(-4),
      unsprung_travel_rl_mm: line(-3),
      unsprung_travel_rr_mm: line(-4),
      wheel_load_fl_n: line(2968),
      wheel_load_fr_n: line(3319),
      wheel_load_rl_n: line(2519),
      wheel_load_rr_n: line(3351),
    },
  } as never;
}

describe("the 14-DOF export never prints a run it was not given", () => {
  it("refuses while a lap is in flight, even with the previous run in hand", () => {
    // A fixed clock. The document carries generatedAt, and a live one can put the
    // number being asserted about inside the timestamp: 07:52:39.637Z contains
    // "9.63". The assertion below is about the previous run's lap time, not about
    // the second the document was built in.
    const doc = lap14Report({
      result: payload(300),
      running: true,
      knownLimits: [],
      now: new Date("2026-12-07T00:00:00.000Z"),
    });
    expect(doc.hasRun).toBe(false);
    expect(doc.sections).toHaveLength(0);
    expect(doc.subject).toContain("a lap is in flight");
    expect(doc.emptyReason ?? "").toMatch(/lap is running/i);
    // None of the previous run's numbers, table or track may appear.
    const flat = JSON.stringify(doc);
    expect(flat).not.toContain("9.63");
    expect(flat).not.toContain("142.2");
    expect(flat).not.toContain("300 m test track");
    expect(flat).not.toContain("2968");
  });

  it("reads the track from the run payload, so a longer lap cannot wear the shorter lap's track", () => {
    const shortRun = trackFromPayload(payload(300));
    const longRun = trackFromPayload(payload(1210, 400, 520));
    expect(shortRun?.length).toBeCloseTo(300, 5);
    expect(shortRun?.corner?.radius).toBeCloseTo(80, 5);
    expect(longRun?.length).toBeCloseTo(1210, 5);
    // the corner is found where the curvature channel puts it
    expect(longRun?.corner?.start).toBeGreaterThanOrEqual(400);
    expect(longRun?.corner?.start).toBeLessThanOrEqual(520);
    expect(longRun?.corner?.radius).toBeCloseTo(80, 5);

    const doc = lap14Report({ result: payload(1210, 400, 520), knownLimits: [] });
    expect(doc.subject).toContain("1210 m test track");
    expect(doc.subject).not.toContain("300 m");
    const run = doc.sections.find((s) => s.title === "Run definition");
    expect(run?.fields?.find((f) => f.label === "Track length")?.value).toBe("1210");
    expect(Number(run?.fields?.find((f) => f.label === "Corner entry")?.value)).toBeGreaterThanOrEqual(400);
  });

  it("says the track is missing when the payload carries no distance channel", () => {
    const doc = lap14Report({
      result: { lap_completed: true, total_time_s: 9.63, telemetry: { channel_times_s: [0, 1] } } as never,
      knownLimits: [],
    });
    const run = doc.sections.find((s) => s.title === "Run definition");
    const track = run?.fields?.find((f) => f.label === "Track length");
    expect(track?.missing).toBe(true);
    expect(track?.value).toMatch(/no distance channel/i);
    expect(doc.subject).toContain("track not in the payload");
  });
});

describe("the export button is closed while a lap runs", () => {
  it("renders disabled with the reason on it", () => {
    const html = renderToStaticMarkup(
      React.createElement(PDFExport, {
        buildReport: () => lap14Report({ result: payload(300), knownLimits: [] }),
        disabled: true,
        disabledReason: WHY,
        fileName: "Lap14_300m_run",
      })
    );
    expect(html).toContain('disabled=""');
    expect(html).toContain(WHY);
  });

  it("renders enabled when nothing is running", () => {
    const html = renderToStaticMarkup(
      React.createElement(PDFExport, {
        buildReport: () => lap14Report({ result: payload(300), knownLimits: [] }),
        disabled: false,
        fileName: "Lap14_300m_run",
      })
    );
    expect(html).not.toContain('disabled=""');
  });
});

describe("the page wires the guard", () => {
  const page = fs.readFileSync(path.join(__dirname, "..", "app", "14dof", "page.tsx"), "utf8");

  it("closes the export while the run is in flight", () => {
    expect(page).toContain("disabled={busy}");
    expect(page).toContain("running: busy");
  });

  it("hands the builder no track from the form", () => {
    const call = page.slice(page.indexOf("lap14Report({"), page.indexOf("lap14Report({") + 400);
    expect(call).not.toMatch(/track\s*:/);
  });
});

describe("why the mid-run export test needs a fixed clock", () => {
  it("a live clock can put 9.63 in the document with no lap time in it", () => {
    // The document carries generatedAt and a docId built from it. A document
    // built at 07:52:39.637Z contains "39.637", which contains "9.63" - the
    // number the test above asserts is absent. Pinned here so the cause stays on
    // the record instead of the assertion being quietly dropped later.
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-07T07:52:39.637Z"));
    try {
      const doc = lap14Report({ result: payload(300), running: true, knownLimits: [] });
      const flat = JSON.stringify(doc);
      expect(flat).toContain("9.63"); // from generatedAt, not from a lap
      expect(flat).not.toContain("142.2"); // the previous run's top speed is still absent
      expect(doc.hasRun).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });
});
