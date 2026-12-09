export const REFERENCE_LAP_DISCLOSURE =
  "Across the three circuits with published GT3 qualifying times, this model laps about 3\u20114 seconds " +
  "under a real qualifying lap at Spa and Silverstone, and about a second over at Monza. It carries no " +
  "thermal, wear, fuel-burn or driver modelling, so it runs optimistic wherever grip is the limit.";

/**
 * Sits under the assumed-vehicle note on the lap-sim test-conditions card.
 *
 * It names both directions of the error on purpose. A line that mentioned only
 * the circuits where the model is slower than life would leave the reader with
 * a model that looks conservative, which is as wrong as one that looks quick.
 */
export function ReferenceLapDisclosure() {
  return (
    <p className="mb-2 text-xs text-zinc-400" data-testid="lapsim-reference-lap-disclosure">
      {REFERENCE_LAP_DISCLOSURE}
    </p>
  );
}
