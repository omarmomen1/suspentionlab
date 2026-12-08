import { describe, expect, it } from "vitest";
import { parseTelemetryCsv } from "../lib/telemetryCsv";

/**
 * The correlation page prints "Peak combined G", "Peak lateral G" and "Peak longitudinal G"
 * straight from this parse. A seeded default here is a number on a live page that came from
 * the code rather than from the file, so these tests assert both directions: the peaks the
 * file really contains, and "nothing" when it contains none.
 */

function rowsToCsv(header: string, rows: string[]): string {
  return [header, ...rows].join("\n");
}

/** 200 samples at 100 Hz whose real peaks are 0.60 g lateral and 0.30 g longitudinal. */
function lowGFile(): string {
  const rows: string[] = [];
  for (let i = 0; i < 200; i += 1) {
    const t = (i * 0.01).toFixed(2);
    const lat = (0.6 * Math.sin(2 * Math.PI * 0.4 * i * 0.01)).toFixed(4);
    const lon = (0.3 * Math.sin(2 * Math.PI * 0.25 * i * 0.01 + 0.7)).toFixed(4);
    rows.push(`${t},120.00,${lat},${lon}`);
  }
  return rowsToCsv("Time (s),Speed (km/h),G_Lat (g),G_Lon (g)", rows);
}

describe("correlation peak G is computed from the samples", () => {
  it("reports a 0.60 / 0.30 g file as 0.60, 0.30 and a consistent combined peak", () => {
    const parsed = parseTelemetryCsv(lowGFile());
    expect(parsed.latG).toBeCloseTo(0.6, 2);
    expect(parsed.longG).toBeCloseTo(0.3, 2);
    expect(parsed.maxG).toBeCloseTo(0.67, 2);
    // The old floor: a resultant that never reached 1.5 g left every peak at its seed.
    expect(parsed.maxG).not.toBe(1.5);
    expect(parsed.latG).not.toBe(0);
    expect(parsed.longG).not.toBe(0);
    // Combined can never be smaller than either component.
    expect(parsed.maxG as number).toBeGreaterThanOrEqual(Math.max(parsed.latG as number, parsed.longG as number));
  });

  it("reports null when the G columns carry no numbers, never 0 and never 1.5", () => {
    const rows = Array.from({ length: 50 }, (_, i) => `${(i * 0.01).toFixed(2)},120.00,,`);
    const parsed = parseTelemetryCsv(rowsToCsv("Time (s),Speed (km/h),G_Lat (g),G_Lon (g)", rows));
    expect(parsed.maxG).toBeNull();
    expect(parsed.latG).toBeNull();
    expect(parsed.longG).toBeNull();
  });

  it("reports null for a file whose G columns are literal NaN", () => {
    const rows = Array.from({ length: 50 }, (_, i) => `${(i * 0.01).toFixed(2)},120.00,NaN,NaN`);
    const parsed = parseTelemetryCsv(rowsToCsv("Time (s),Speed (km/h),G_Lat (g),G_Lon (g)", rows));
    expect(parsed.maxG).toBeNull();
    expect(parsed.latG).toBeNull();
    expect(parsed.longG).toBeNull();
  });

  it("reports null when the file has no G channel at all", () => {
    const rows = Array.from({ length: 50 }, (_, i) => `${(i * 0.01).toFixed(2)},120.00`);
    const parsed = parseTelemetryCsv(rowsToCsv("Time (s),Speed (km/h)", rows));
    expect(parsed.maxG).toBeNull();
    expect(parsed.latG).toBeNull();
    expect(parsed.longG).toBeNull();
  });

  it("keeps the longitudinal peak null when only lateral G is present", () => {
    const rows = Array.from({ length: 100 }, (_, i) => {
      const lat = (0.45 * Math.sin(2 * Math.PI * 0.5 * i * 0.01)).toFixed(4);
      return `${(i * 0.01).toFixed(2)},120.00,${lat}`;
    });
    const parsed = parseTelemetryCsv(rowsToCsv("Time (s),Speed (km/h),G_Lat (g)", rows));
    expect(parsed.latG).toBeCloseTo(0.45, 2);
    expect(parsed.longG).toBeNull();
    expect(parsed.maxG).toBeCloseTo(0.45, 2);
  });

  it("reports signed peaks as magnitudes, so a hard left turn is not a negative peak", () => {
    const rows = Array.from({ length: 100 }, (_, i) => {
      const lat = (-0.8 * Math.abs(Math.sin(2 * Math.PI * 0.5 * i * 0.01))).toFixed(4);
      return `${(i * 0.01).toFixed(2)},120.00,${lat},0.0000`;
    });
    const parsed = parseTelemetryCsv(rowsToCsv("Time (s),Speed (km/h),G_Lat (g),G_Lon (g)", rows));
    expect(parsed.latG).toBeCloseTo(0.8, 2);
    expect(parsed.longG).toBeCloseTo(0, 2);
    expect(parsed.maxG).toBeCloseTo(0.8, 2);
  });
});
