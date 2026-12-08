import { describe, expect, it } from "vitest";
import { parseTelemetryCsv } from "../lib/telemetryCsv";
import { resamplingGridLabel, timestampQualityDetail, timestampQualityLabel } from "../lib/correlationTimeAxis";

/**
 * The correlation page used to print "Timestamp quality: Strictly monotonic", "Sample rate
 * 100.0 Hz" and "Resampling grid 100.0 Hz PCHIP" over any file at all, including one whose
 * time axis runs backwards or never moves. These tests pin the derived values and the words
 * the page uses for them.
 */

function file(times: string[], lat = "0.20"): string {
  const rows = times.map((t) => `${t},120.00,${lat},0.0000`);
  return ["Time (s),Speed (km/h),G_Lat (g),G_Lon (g)", ...rows].join("\n");
}

const hundredHz = Array.from({ length: 200 }, (_, i) => (i * 0.01).toFixed(2));

describe("the time axis is read from the file", () => {
  it("reports the rate and duration a monotonic 100 Hz file really has", () => {
    const parsed = parseTelemetryCsv(file(hundredHz));
    expect(parsed.sampleRateHz).toBeCloseTo(100, 1);
    expect(parsed.durationSec).toBeCloseTo(1.99, 2);
    expect(parsed.timestampQuality).toBe("monotonic");
    expect(parsed.duplicateTimestamps).toBe(0);
    expect(parsed.backwardsSteps).toBe(0);
    expect(parsed.sampleRateAssumed).toBe(false);
  });

  it("reports a time column that runs backwards as non-monotonic", () => {
    const times = hundredHz.map((t, i) => (i >= 100 && i < 120 ? (1.0 - (i - 100) * 0.01).toFixed(2) : t));
    const parsed = parseTelemetryCsv(file(times));
    expect(parsed.timestampQuality).toBe("non_monotonic");
    expect(parsed.backwardsSteps).toBeGreaterThan(0);
    expect(parsed.sampleRateAssumed).toBe(false);
  });

  it("reports a time column that never moves as duplicates with no rate and no duration", () => {
    const parsed = parseTelemetryCsv(file(hundredHz.map(() => "0.00")));
    expect(parsed.timestampQuality).toBe("duplicates");
    expect(parsed.duplicateTimestamps).toBe(199);
    // Not 100.0 Hz and not 2.0 s: the file has no rate and no span to report.
    expect(parsed.sampleRateHz).toBeNull();
    expect(parsed.durationSec).toBeNull();
    expect(parsed.sampleRateAssumed).toBe(true);
  });
});

describe("the page's words for the time axis", () => {
  it("names each quality the parse can report", () => {
    expect(timestampQualityLabel("monotonic")).toBe("Strictly monotonic");
    expect(timestampQualityLabel("non_monotonic")).toBe("Non-monotonic");
    expect(timestampQualityLabel("duplicates")).toBe("Duplicate timestamps");
    expect(timestampQualityLabel("not_available")).toBe("Not available");
    expect(timestampQualityLabel(null)).toBeNull();
  });

  it("counts what it found instead of asserting a clean axis", () => {
    expect(timestampQualityDetail("monotonic", 0, 0)).toBe("0 duplicate timestamps, 0 backwards steps");
    expect(timestampQualityDetail("duplicates", 199, 0)).toBe("199 duplicate timestamps");
    expect(timestampQualityDetail("non_monotonic", 0, 20)).toBe("20 backwards steps");
    expect(timestampQualityDetail("non_monotonic", 3, 1)).toBe("1 backwards step, 3 duplicates");
    expect(timestampQualityDetail("not_available", 0, 0)).toBe("no usable time column");
  });

  it("labels the 100 Hz grid as an assumption when the file cannot carry it", () => {
    expect(resamplingGridLabel("monotonic", false)).toBe("100.0 Hz PCHIP");
    expect(resamplingGridLabel("duplicates", false)).toBe("100.0 Hz PCHIP (duplicate timestamps)");
    expect(resamplingGridLabel("non_monotonic", false)).toBe("100.0 Hz PCHIP (time axis runs backwards)");
    expect(resamplingGridLabel("duplicates", true)).toBe("assumed 100.0 Hz PCHIP - this file has no usable time axis");
    expect(resamplingGridLabel(null, false)).toBeNull();
  });
});
