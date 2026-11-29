/**
 * SL-05: the telemetry-correlation percentage comes from a real uploaded
 * telemetry correlation and nothing else. Returns null when no such dataset
 * exists, so the UI can say "NO TELEMETRY DATASET" instead of presenting an
 * analytical V&V pass rate as if it were measured correlation.
 */
export function deriveTelemetryCorrelationPct(
  telemetryCorrelation?: number | null
): number | null {
  if (typeof telemetryCorrelation !== "number" || !Number.isFinite(telemetryCorrelation)) {
    return null;
  }
  return Math.round(telemetryCorrelation * 100);
}
