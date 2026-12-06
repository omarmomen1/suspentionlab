import { describe, expect, it } from "vitest";

import { lap14Report } from "../lib/report/lap14";

/**
 * The frozen solver does not measure sector times. dynamic_lap_sim.py sets
 * `sec_times = [total_time / n_sec] * n_sec`, so the payload's `sector_times_s`
 * is the lap time split into equal parts and echoed back. The export used to
 * print those as "Sector times 3.21 s · 3.21 s · 3.21 s" beside the lap time,
 * which reads as measured splits.
 *
 * The row is gone on purpose. This test keeps it gone, even when the payload
 * still carries the field, so nobody adds it back without confronting what the
 * number actually is.
 */
function payload() {
  const n = 40;
  const chan = (base: number) => ({
    values: Array.from({ length: n }, (_, i) => base + Math.sin(i / 4) * 10),
  });
  return {
    lap_completed: true,
    total_time_s: 9.63,
    max_speed_kmh: 142.2,
    min_speed_kmh: 99.7,
    avg_speed_kmh: 112.1,
    // the fabricated field, present in the real payload
    sector_times_s: [3.21, 3.21, 3.21],
    telemetry: {
      distances: { values: Array.from({ length: n }, (_, i) => i) },
      times: { values: Array.from({ length: n }, (_, i) => i * 0.25) },
      channels: {},
      unsprung_travel_fl_mm: chan(-3),
      unsprung_travel_fr_mm: chan(-4),
      unsprung_travel_rl_mm: chan(-2),
      unsprung_travel_rr_mm: chan(-2),
      wheel_load_fl_n: chan(2968),
      wheel_load_fr_n: chan(3319),
      wheel_load_rl_n: chan(2800),
      wheel_load_rr_n: chan(2800),
      body_roll_deg: chan(0.6),
      body_pitch_deg: chan(0.1),
    },
  } as never;
}

describe("14-DOF report and sector times", () => {
  it("has no sector-times row, even when the payload carries the field", () => {
    const doc = lap14Report({
      result: payload(),
      knownLimits: [{ id: "pitch", text: "Braking pitch is not validated." }],
      // Pinned: the document stamps generatedAt from the wall clock, and the
      // assertion below looks for "3.21" in the whole serialised document. A run
      // whose timestamp happens to contain that substring (04:50:03.212Z) failed
      // CI with the row correctly absent, so the clock is fixed here.
      now: new Date("2026-01-01T00:00:00.000Z"),
    } as never);
    const flat = JSON.stringify(doc);
    expect(flat.toLowerCase()).not.toContain("sector");
    // and the row is not hiding behind a label either
    expect(flat).not.toContain("3.21");
  });

  it("still prints the run's real numbers", () => {
    const doc = lap14Report({
      result: payload(),
      knownLimits: [{ id: "pitch", text: "Braking pitch is not validated." }],
      // Pinned: the document stamps generatedAt from the wall clock, and the
      // assertion below looks for "3.21" in the whole serialised document. A run
      // whose timestamp happens to contain that substring (04:50:03.212Z) failed
      // CI with the row correctly absent, so the clock is fixed here.
      now: new Date("2026-01-01T00:00:00.000Z"),
    } as never);
    const flat = JSON.stringify(doc);
    expect(flat).toContain("9.63");
    expect(flat).toContain("142.2");
  });
});
