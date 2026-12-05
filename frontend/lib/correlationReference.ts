/**
 * lib/correlationReference.ts
 *
 * Where the reference trace on /correlation came from, and the legend wording for it.
 *
 * The backend response is the authority: when it carries reference_source, the page
 * believes it. Only a response that does not say falls back to the local sample flag.
 * Kept out of the page so the rule can be exercised directly instead of grepped.
 */

/** True when the comparison was not run against an uploaded file. */
export function correlationReferenceIsSynthetic(
  referenceSource: string | undefined | null,
  isSampleDataset: boolean,
): boolean {
  return referenceSource !== undefined && referenceSource !== null
    ? referenceSource !== "uploaded"
    : isSampleDataset;
}

/** Legend label for the reference trace. */
export function correlationLegendLabel(referenceIsSynthetic: boolean): string {
  return referenceIsSynthetic ? "SAMPLE (Demo CSV)" : "UPLOADED CSV";
}
