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
 * The disclosure that sits beside the reference time. It says what the simulated number is
 * not: quasi-steady, no tyre wear, no tyre thermals, no lap-to-lap variation, and no driver
 * judgement about braking, tyre loading or kerbs. It makes no claim about accuracy and no
 * claim about how far from the reference the simulation lands.
 */
export const QUASI_STEADY_NOTE =
  "Simulated lap time from a quasi-steady model: no tyre wear, no tyre thermals, no lap-to-lap variation. " +
  "What is missing is the driver: where they brake, how hard they lean on the tyres, how they use the kerbs. " +
  "The reference time beside it was set by a driver on the real circuit, in conditions this model does not represent.";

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
  // No published reference time for either. Monza's lap-sim output gets the honest state
  // rather than a remembered figure, and FSAE Michigan is an autocross course with no
  // published benchmark lap.
  monza: NONE,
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
