import type { TimestampQuality } from "./telemetryCsv";

/**
 * Wording for the time-axis facts the correlation page shows. The parse reports what the
 * time column actually does; this module decides how to say it, so the cockpit and the
 * NUMBERS rail cannot describe the same file differently.
 */

const TIMESTAMP_QUALITY_LABEL: Record<TimestampQuality, string> = {
  monotonic: "Strictly monotonic",
  non_monotonic: "Non-monotonic",
  duplicates: "Duplicate timestamps",
  not_available: "Not available",
};

export function timestampQualityLabel(quality: string | null | undefined): string | null {
  if (!quality) return null;
  return TIMESTAMP_QUALITY_LABEL[quality as TimestampQuality] ?? null;
}

export function timestampQualityDetail(
  quality: string | null | undefined,
  duplicates: number,
  backwards: number,
): string | null {
  if (!quality) return null;
  if (quality === "monotonic") return "0 duplicate timestamps, 0 backwards steps";
  if (quality === "duplicates") return `${duplicates} duplicate timestamp${duplicates === 1 ? "" : "s"}`;
  if (quality === "non_monotonic") {
    const parts = [`${backwards} backwards step${backwards === 1 ? "" : "s"}`];
    if (duplicates > 0) parts.push(`${duplicates} duplicate${duplicates === 1 ? "" : "s"}`);
    return parts.join(", ");
  }
  return "no usable time column";
}

/**
 * The resampling grid is the backend's 100 Hz constant, not a measurement of the file. It
 * is only honest to print it bare when the file's own time axis can carry it; when the
 * rate had to fall back to that constant, the label says it is assumed.
 */
export function resamplingGridLabel(quality: string | null | undefined, assumed: boolean): string | null {
  if (!quality) return null;
  if (assumed) return "assumed 100.0 Hz PCHIP - this file has no usable time axis";
  if (quality === "non_monotonic") return "100.0 Hz PCHIP (time axis runs backwards)";
  if (quality === "duplicates") return "100.0 Hz PCHIP (duplicate timestamps)";
  return "100.0 Hz PCHIP";
}
