/**
 * lib/pageProvenance.ts — what backs the numbers on each studio page.
 *
 * The registry (pageProvenance.json) has one entry per studio page and says, in the page's own
 * words, what its numbers are checked against, what is assumed, and the measurement that would
 * close the gap. It is data, not a badge factory: a page only gets a strip because an entry
 * exists for it, and an entry only says "measured" when it can name the check.
 *
 * scripts/validation/page_ledger.py enforces the coverage (every page that renders StudioShell
 * has an entry, every entry names a real page) and generates docs/validation/page-number-ledger.md
 * from this same file, so the app and the document cannot drift apart.
 */

import registry from "./pageProvenance.json";

export type PageVerdict = "measured" | "mixed" | "assumed" | "yours" | "derived" | "record";

export interface PageGap {
  /** The measurement that would close the gap. */
  data: string;
  /** Where that measurement could come from. */
  where: string;
}

export interface PageProvenanceEntry {
  verdict: PageVerdict;
  /** One sentence, shown on the strip. */
  line: string;
  /** The checks or sources behind the numbers that are backed. */
  basis: string[];
  /** What the numbers rest on that nothing measured supports. */
  assumed: string[];
  /** The measurement that would close the remaining gap, or null when there is none. */
  gap: PageGap | null;
  /** A check that currently fails, when the page shows a number that is wrong today. */
  defect?: string;
}

const PAGES = (registry as { pages: Record<string, PageProvenanceEntry> }).pages;

/** The strip's badge text. Only a measured-backed page gets the word measured. */
export const VERDICT_LABEL: Record<PageVerdict, string> = {
  measured: "MEASURED-BACKED",
  mixed: "PART MEASURED",
  assumed: "SIMULATION",
  yours: "YOUR DATA",
  derived: "DERIVED",
  record: "RECORD",
};

/** Badge colours: green only where a measured check passes. */
export const VERDICT_TONE: Record<PageVerdict, string> = {
  measured: "border-signal/50 text-signal",
  mixed: "border-sky-500/40 text-sky-300",
  assumed: "border-amber-500/40 text-amber-300",
  yours: "border-emerald-500/40 text-emerald-300",
  derived: "border-slate-500/50 text-slate-300",
  record: "border-slate-600/50 text-slate-400",
};

export function getPageProvenance(pageId: string): PageProvenanceEntry | undefined {
  return PAGES[pageId];
}

export function allPageProvenance(): Record<string, PageProvenanceEntry> {
  return PAGES;
}
