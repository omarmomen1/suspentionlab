/**
 * lib/numberProvenance.ts — the words a number is allowed to be labelled with.
 *
 * Single source of truth: src/suspensionlab/apexsim/truth_registry.py defines
 * Provenance (MEASURED, DERIVED, PUBLISHED_REF, USER_INPUT, ASSUMED_DEFAULT,
 * REFERENCE_ESTIMATE). This file mirrors that list so a page can label a number
 * without inventing a second vocabulary; tests/numberProvenance.test.ts fails
 * when the two lists drift apart.
 *
 * A label is a statement about where a value came from, so it is only ever set
 * where the code knows the answer. A number with no known origin is left
 * unlabelled on purpose: an unlabelled number is honest, a guessed badge is not.
 */

export const NUMBER_PROVENANCE_VALUES = [
  "MEASURED",
  "DERIVED",
  "PUBLISHED_REF",
  "USER_INPUT",
  "ASSUMED_DEFAULT",
  "REFERENCE_ESTIMATE",
] as const;

export type NumberProvenance = (typeof NUMBER_PROVENANCE_VALUES)[number];

/** A value plus where it came from, and why, when the reason is not obvious. */
export type NumberOrigin = { kind: NumberProvenance; reason?: string };

/** Short badge text. Long enough to read, short enough for a 60px column. */
export const PROVENANCE_LABEL: Record<NumberProvenance, string> = {
  MEASURED: "MEASURED",
  DERIVED: "DERIVED",
  PUBLISHED_REF: "PUBLISHED",
  // "YOURS" alone read as if the number were verified. It is not: it is a value the
  // owner supplied, and nothing here measures it.
  USER_INPUT: "YOURS, UNVERIFIED",
  ASSUMED_DEFAULT: "ASSUMED DEFAULT",
  REFERENCE_ESTIMATE: "ESTIMATE",
};

/** Badge colours: only MEASURED earns the signal green. */
export const PROVENANCE_TONE: Record<NumberProvenance, string> = {
  MEASURED: "border-signal/50 text-signal",
  DERIVED: "border-sky-500/40 text-sky-300",
  PUBLISHED_REF: "border-violet-500/40 text-violet-300",
  USER_INPUT: "border-emerald-500/40 text-emerald-300",
  ASSUMED_DEFAULT: "border-slate-500/50 text-slate-200",
  REFERENCE_ESTIMATE: "border-slate-500/40 text-slate-300",
};

export function assumedDefault(reason: string): NumberOrigin {
  return { kind: "ASSUMED_DEFAULT", reason };
}

export function userInput(reason: string): NumberOrigin {
  return { kind: "USER_INPUT", reason };
}

export function derived(reason: string): NumberOrigin {
  return { kind: "DERIVED", reason };
}

/**
 * The keys a loaded record actually carried.
 *
 * A field the record did not carry keeps whatever it had, so it must not be marked as the
 * user's own: a profile saved before a field existed would otherwise badge a default with
 * YOURS, which is a false claim about where the number came from. A carried value of 0 is a
 * real value and counts as carried; only a missing or null field does not.
 */
export function keysCarriedBy<K extends string>(
  record: Record<string, unknown> | null | undefined,
  keys: readonly K[],
): K[] {
  if (!record) return [];
  return keys.filter((k) => record[k] !== undefined && record[k] !== null);
}
