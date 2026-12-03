/**
 * lib/report/model.ts
 *
 * The document model behind "Export PDF Report".
 *
 * The export is a record of one run, so the model is built from the run
 * payload and nothing else. Two rules hold everywhere in this module:
 *
 *   1. A value is printed only when the run returned it. A field with no data
 *      carries a sentence saying what is missing and why, never a placeholder
 *      such as "NOT SET" and never a default that looks like an answer.
 *   2. A section exists only when the run produced data for it. There is no
 *      generic template body to fill.
 *
 * Studio-specific builders (handling, 14-DOF) live beside this file and feed
 * the renderer in ./render.ts.
 */

export type SeriesStyle = "accent" | "ink" | "muted" | "dash" | "points";

export interface ReportField {
  label: string;
  /** The run's own value. When `missing` is true this is a sentence, not a value. */
  value: string;
  /** Unit as the run reports it, e.g. "kg", "deg/g". Never invented. */
  unit?: string;
  /** True when the field explains an absence instead of carrying a number. */
  missing?: boolean;
}

export interface ReportTable {
  columns: string[];
  rows: string[][];
  note?: string;
}

export interface ReportSeries {
  name: string;
  x: number[];
  y: number[];
  style?: SeriesStyle;
}

export interface ReportChart {
  title: string;
  xLabel: string;
  yLabel: string;
  series: ReportSeries[];
  note?: string;
  /** Draw the y = 0 hairline (used where zero is a physical reference). */
  zeroLine?: boolean;
}

export interface ReportSection {
  title: string;
  intro?: string;
  fields?: ReportField[];
  table?: ReportTable;
  charts?: ReportChart[];
}

export interface ReportDocument {
  title: string;
  /** What was run, in one line: studio, maneuver, conditions. */
  subject: string;
  docId: string;
  /** ISO timestamp of the export itself. */
  generatedAt: string;
  /** True only when the export carries a completed run. */
  hasRun: boolean;
  /** Shown instead of sections when there is no run. */
  emptyReason?: string;
  provenance: ReportField[];
  sections: ReportSection[];
  /** Model limits, solver warnings and validity notes, verbatim from the payload. */
  caveats: string[];
  /** Heading for the caveats block; defaults to "What this document does not claim". */
  caveatsTitle?: string;
  /** Footer provenance badge. */
  badge: string;
}

/** A finite number, or null. Never NaN, never Infinity, never a string. */
export function num(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

/** Fixed-decimal text for a finite number, or null so callers can say what is missing. */
export function fmt(v: unknown, digits = 2): string | null {
  const n = num(v);
  if (n === null) return null;
  return n.toFixed(digits);
}

/** A non-empty trimmed string from the payload, or null. */
export function str(v: unknown): string | null {
  return typeof v === "string" && v.trim() ? v.trim() : null;
}

/** A field carrying a real value. */
export function field(label: string, value: string, unit?: string): ReportField {
  return { label, value, unit };
}

/** A field that explains an absence: what is missing and why, in words. */
export function absent(label: string, why: string): ReportField {
  return { label, value: why, missing: true };
}

/** A numeric field, or an absence that says why the number is not there. */
export function numField(
  label: string,
  v: unknown,
  unit: string,
  digits: number,
  why: string
): ReportField {
  const s = fmt(v, digits);
  return s === null ? absent(label, why) : field(label, s, unit);
}

/** Series with fewer than two finite points cannot draw a line; drop it. */
export function usableSeries(series: ReportSeries[]): ReportSeries[] {
  return series
    .map((s) => ({
      ...s,
      x: s.x.filter((_, i) => num(s.x[i]) !== null && num(s.y[i]) !== null),
      y: s.y.filter((_, i) => num(s.x[i]) !== null && num(s.y[i]) !== null),
    }))
    .filter((s) => s.x.length >= 2);
}

/** A chart with no drawable series is not a chart, and does not go in the document. */
export function chart(c: ReportChart): ReportChart | null {
  const series = usableSeries(c.series);
  return series.length > 0 ? { ...c, series } : null;
}

export function charts(...list: Array<ReportChart | null>): ReportChart[] {
  return list.filter((c): c is ReportChart => c !== null);
}

/** Deduplicate caveat lines while keeping the payload's order. */
export function uniqueLines(lines: Array<string | null | undefined>): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const line of lines) {
    const s = str(line);
    if (!s || seen.has(s)) continue;
    seen.add(s);
    out.push(s);
  }
  return out;
}
