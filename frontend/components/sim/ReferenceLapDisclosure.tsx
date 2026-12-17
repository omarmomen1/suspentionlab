export const REFERENCE_LAP_DISCLOSURE =
  "Across the three circuits with published GT3 qualifying times, this model runs a flat-track " +
  "assumption: each corner's demand is measured against the axle's capacity rather than against the " +
  "grip available at that corner. That assumption runs in the optimistic direction, so a lap here can " +
  "come out quicker than a real car would manage, and this page quotes no figure for it because the " +
  "errors either side of it cannot be separated. It runs optimistic wherever grip is the limit, and " +
  "the cause is the grip value it runs rather than the sub-models it leaves out: there is no thermal, " +
  "wear, fuel-burn or driver modelling, and what those would cost is unquantified.";

/**
 * Sits under the assumed-vehicle note on the lap-sim test-conditions card.
 *
 * It used to open with a measured band - about 3-4 seconds under a real qualifying lap at Spa and
 * Silverstone, about a second over at Monza - and that band is gone. It was two errors cancelling
 * rather than a physics statement: the friction-ellipse basis divides a per-corner demand by a
 * per-axle capacity, which on its own is worth 13.2 s at Spa, and the comparison against a real
 * qualifying lap carries its own error pulling the other way. The band looked right because the two
 * nearly cancelled, so quoting it told a reader something precise about a quantity neither term had
 * earned. What replaces it is the assumption itself and its direction, which the model does own, and
 * no number at all.
 *
 * The second half is unchanged and still names the cause rather than a cause: the grip value the
 * model runs is what produces the optimism, not the sub-models it leaves out, and what those would
 * cost is unquantified. A disclosure that explains a number with a cause that is not the cause is
 * worse than one that states no number.
 */
export function ReferenceLapDisclosure() {
  return (
    <p className="mb-2 text-xs text-zinc-400" data-testid="lapsim-reference-lap-disclosure">
      {REFERENCE_LAP_DISCLOSURE}
    </p>
  );
}
