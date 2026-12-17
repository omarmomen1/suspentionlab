/**
 * Published reference lap times for the lap-sim circuits, and the note that says what the
 * simulated number is not.
 *
 * Two rules this module exists to enforce, both enforced by its test:
 *
 * 1. A time cannot render without saying what it is. `label` names the lap, the event, the
 *    year and the car; `source` names who published it. An entry with `seconds` and an empty
 *    label or source fails the test rather than reaching the page.
 * 2. A circuit with no published time says so. It does not get a remembered number, and it
 *    does not get a blank space that reads as an omission.
 */

export interface CircuitReference {
  /** The lap in seconds, or null when no reference time is published for this circuit. */
  seconds: number | null;
  /** What the lap was, in the page's own words. Empty when `seconds` is null. */
  label: string;
  /** Who published it. Empty when `seconds` is null. */
  source: string;
}

export const NO_REFERENCE_COPY = "No reference time published";

/**
 * The disclosure that sits beside the reference time, in two halves.
 *
 * The first half is about the simulated number and is true whether or not a reference lap
 * exists for the circuit. The second half is about the reference lap, so it may only render
 * when there is one: telling a reader that "the reference time beside it" was set by a driver
 * on Monza, where no reference time exists, points at nothing in the same paragraph that
 * promises the page does not overstate.
 */
export const MODEL_NOTE = "Simulated lap time from a quasi-steady model.";

export const REFERENCE_NOTE =
  "The reference time beside it was set by a driver on the real circuit, in conditions this model does not represent. " +
  // What the gap between the two numbers is, and is not. Two known errors pull in opposite
  // directions here - the friction-ellipse basis makes the model optimistic, and the circuit
  // and conditions the reference was set in make the comparison pessimistic - so the
  // difference is their net, not a measured error bar, and it is not the sum of the two.
  // No figure is quoted: a number here would be arithmetic on two unknowns.
  "The gap between them is the net of two known errors pulling in opposite directions, and it will be re-measured once the friction-ellipse basis is corrected.";

/** The note for a card: the model caveat always, the reference caveat only when one exists. */
export function noteFor(hasReference: boolean): string {
  return hasReference ? `${MODEL_NOTE} ${REFERENCE_NOTE}` : MODEL_NOTE;
}

const NONE: CircuitReference = { seconds: null, label: "", source: "" };

export const CIRCUIT_REFERENCES: Record<string, CircuitReference> = {
  spa: {
    seconds: 133.718,
    label:
      "GT3 Superpole lap record, CrowdStrike 24 Hours of Spa 2024, F. Perera, Lamborghini Huracán GT3 EVO2",
    source: "Official Superpole result list, 28 June 2024",
  },
  silverstone: {
    seconds: 116.569,
    label:
      "GT3 qualifying lap, British GT Silverstone 500 2025, M. Kirchhöfer, Optimum Motorsport McLaren 720S GT3 Evo",
    source: "British GT Championship, 26 April 2025",
  },
  monza: {
    seconds: 105.0,
    label: "GT3 qualifying lap, GTWC Europe Monza 2025 Q2, J. Gounon, Mercedes-AMG GT3 EVO",
    source: "Official GTWC Europe Monza 2025 qualifying classification, 1 June 2025",
  },
  // No published reference time for FSAE Michigan: an autocross course with no benchmark lap.

  fsae_michigan: NONE,
};

/** The reference for a circuit, or the honest empty one for a circuit we know nothing about. */
export function referenceFor(circuitId: string): CircuitReference {
  return CIRCUIT_REFERENCES[circuitId] ?? NONE;
}

/** `m:ss.mmm`, the same shape the page uses for a simulated lap. */
export function formatReferenceTime(seconds: number | null): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds <= 0) return NO_REFERENCE_COPY;
  const m = Math.floor(seconds / 60);
  const s = seconds - m * 60;
  return `${m}:${s.toFixed(3).padStart(6, "0")}`;
}

/**
 * Why the model is expected to be optimistic, in the one sentence the page can defend.
 *
 * It is a property of the model, not a measurement of it: a quasi-steady solver holds peak grip
 * for the whole lap, has no tyre thermal model and no wear, so it never pays for a tyre going
 * off. That is why a simulated lap can come out quicker than an outright record, and it is the
 * claim the page was missing when it presented the baseline's times as realistic.
 */
export const OPTIMISM_NOTE =
  "A quasi-steady model holds peak grip for the whole lap and carries no tyre thermal model and no wear, " +
  "so it is expected to be optimistic: it never pays for a tyre going off.";

/**
 * What this run's lap is against the published reference, said out loud.
 *
 * Empty when there is nothing honest to compare: no run, or no published reference for the
 * circuit. When there is a comparison, it names both numbers, the difference and its direction,
 * and - when the simulation is the quicker of the two - says plainly that a simulated lap beating
 * an outright record is the model being optimistic rather than the car being better. The last
 * sentence keeps the old rule intact: this is a comparison of two numbers, not an error bar.
 */
export function comparisonFor(
  simulatedSeconds: number | null,
  circuitId: string,
  custom = false,
): string {
  const ref = custom ? NONE : referenceFor(circuitId);
  if (simulatedSeconds == null || ref.seconds == null) return "";
  const delta = simulatedSeconds - ref.seconds;
  const gap = Math.abs(delta).toFixed(2);
  const direction = delta < 0 ? "faster than" : "slower than";
  const optimism =
    delta < 0
      ? ` ${OPTIMISM_NOTE} A simulated lap quicker than the reference is the model being optimistic, not the car being better.`
      : "";
  return (
    `This run laps it in ${formatReferenceTime(simulatedSeconds)}, ${gap} s ${direction} the reference lap above.` +
    optimism +
    " It is a comparison of two numbers, not a measured error bar."
  );
}

export interface ReferenceCardModel {
  /** True when a published reference lap exists for this circuit. */
  hasReference: boolean;
  /** The formatted lap, or the honest line that no reference is published. */
  timeText: string;
  /** What the lap was, empty when there is no reference. */
  label: string;
  /** Who published it, empty when there is no reference. */
  source: string;
  /** The note, with the reference caveat only when there is a reference to caveat. */
  note: string;
  /** This run against the reference, or empty when there is nothing honest to compare. */
  comparison: string;
}

/**
 * Everything the card renders, decided here rather than in JSX, so the test can assert on the
 * strings a reader actually sees: a card with no reference time must not mention one.
 */
export function referenceCardFor(
  circuitId: string,
  custom = false,
  simulatedSeconds: number | null = null,
): ReferenceCardModel {
  const ref = custom ? NONE : referenceFor(circuitId);
  const hasReference = ref.seconds != null;
  return {
    hasReference,
    timeText: formatReferenceTime(ref.seconds),
    label: hasReference ? ref.label : "",
    source: hasReference ? ref.source : "",
    note: noteFor(hasReference),
    comparison: comparisonFor(simulatedSeconds, circuitId, custom),
  };
}
