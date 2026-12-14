export const REFERENCE_LAP_DISCLOSURE =
  "Across the three circuits with published GT3 qualifying times, this model laps about 3\u20114 seconds " +
  "under a real qualifying lap at Spa and Silverstone, and about a second over at Monza. It runs " +
  "optimistic wherever grip is the limit, and the cause is the grip value it runs rather than the " +
  "sub-models it leaves out: there is no thermal, wear, fuel-burn or driver modelling, and what those " +
  "would cost is unquantified.";

/**
 * Sits under the assumed-vehicle note on the lap-sim test-conditions card.
 *
 * It names both directions of the error on purpose. A line that mentioned only
 * the circuits where the model is slower than life would leave the reader with
 * a model that looks conservative, which is as wrong as one that looks quick.
 *
 * The first sentence is a measurement of the model as it stands and moves only
 * when the model moves: those seconds are what this build produces against real
 * qualifying laps, so editing them alone would make the card describe something
 * the app does not do. The second sentence is the cause, and it used to name the
 * wrong one - it said the optimism came from the sub-models the model leaves out,
 * when the grip value it runs is what produces the gap and the sub-models' effect
 * is unquantified. A disclosure that explains a number with a cause that is not
 * the cause is worse than one that only states the number.
 */
export function ReferenceLapDisclosure() {
  return (
    <p className="mb-2 text-xs text-zinc-400" data-testid="lapsim-reference-lap-disclosure">
      {REFERENCE_LAP_DISCLOSURE}
    </p>
  );
}
