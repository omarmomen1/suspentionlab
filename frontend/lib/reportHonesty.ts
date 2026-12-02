/**
 * Honesty helpers for the client-side export path.
 *
 * The exported artifact is what a customer attaches to a decision, so it must
 * never print a value the app does not actually hold. Two rules:
 *   1. A provenance field with no user selection prints NOT_SET. There is no
 *      default car, track, tyre, telemetry reference or document id.
 *   2. A metrics block with no simulation run prints NOT_RUN and the section
 *      heading says so. Values are printed only when a run produced them.
 */

export const NOT_SET = "NOT SET";
export const NOT_RUN = "NOT RUN";

export interface ProvenanceInput {
  vehicleRef?: string;
  setupRef?: string;
  trackRef?: string;
  tireRef?: string;
  telemetryRef?: string;
  solverVersion?: string;
  physicsVersion?: string;
  validationStatus?: string;
}

/** Resolve one provenance field: the user's value, or NOT_SET. */
export function provenanceValue(value: unknown): string {
  return typeof value === "string" && value.trim() ? value.trim() : NOT_SET;
}

/** Build the provenance block printed in section 1 of the export. */
export function buildProvenance(p: ProvenanceInput): Record<string, string> {
  return {
    "Vehicle Model": provenanceValue(p.vehicleRef),
    "Setup Revision": provenanceValue(p.setupRef),
    "Tire Model / Spec": provenanceValue(p.tireRef),
    "Track / Event": provenanceValue(p.trackRef),
    "Telemetry Ref": provenanceValue(p.telemetryRef),
    "Solver Algorithm": provenanceValue(p.solverVersion),
    "Physics Core": provenanceValue(p.physicsVersion),
    "Validation Status": provenanceValue(p.validationStatus),
  };
}

/**
 * Section 2 rows. With a run: the run's own numbers, in the order the caller
 * supplied them, capped at eight so the page layout holds. Without a run: a
 * single NOT_RUN row, never a row of placeholders dressed as output.
 */
export function buildMetricEntries(
  metrics?: Record<string, unknown> | null
): [string, string][] {
  const entries = metrics ? Object.entries(metrics) : [];
  const usable = entries.filter(([, v]) => v !== undefined && v !== null && String(v).trim() !== "");
  if (usable.length === 0) return [["Simulation run", NOT_RUN]];
  return usable.slice(0, 8).map(([k, v]) => [k, String(v)]);
}

/** Heading for section 2, matching what the block actually contains. */
export function metricSectionTitle(metrics?: Record<string, unknown> | null): string {
  const entries = metrics ? Object.entries(metrics) : [];
  const hasRun = entries.some(([, v]) => v !== undefined && v !== null && String(v).trim() !== "");
  return hasRun
    ? "2. Key Simulated Metrics & Performance Indicators (Actual Simulation Output)"
    : "2. Key Simulated Metrics (NO SIMULATION RUN IN THIS EXPORT)";
}

/**
 * Completion toast. Reads the fields the solver actually returns (f_n_s and
 * zeta_s). If the run did not return them, it says that instead of printing
 * "N/A" next to a panel that shows a number.
 */
export function formatSimulationToast(
  result: { f_n_s?: number; zeta_s?: number } | null | undefined
): string {
  if (!result || typeof result.f_n_s !== "number" || typeof result.zeta_s !== "number") {
    return "Simulation completed. This run did not return a natural frequency or damping ratio.";
  }
  return `Simulation completed. Natural frequency: ${result.f_n_s.toFixed(2)} Hz, damping ratio: ${result.zeta_s.toFixed(3)}`;
}

/**
 * Completion text for the body-mode studios (heave, roll, pitch). It names only the
 * frequencies the run returned. If none came back it says so, never "N/A".
 */
export function formatModesToast(
  result: { f_n_heave?: number; f_n_roll?: number; f_n_pitch?: number } | null | undefined,
  modes: Array<"heave" | "roll" | "pitch"> = ["heave", "roll", "pitch"]
): string {
  const fields = { heave: result?.f_n_heave, roll: result?.f_n_roll, pitch: result?.f_n_pitch };
  const parts = modes
    .filter((m) => typeof fields[m] === "number" && Number.isFinite(fields[m] as number))
    .map((m) => `${m} frequency: ${(fields[m] as number).toFixed(2)} Hz`);
  if (parts.length === 0) {
    return `Simulation completed. This run did not return a ${modes.join(", ")} natural frequency.`;
  }
  return `Simulation completed. ${parts.join(", ").replace(/^./, (c) => c.toUpperCase())}`;
}

/**
 * Document id for an export with none supplied. Derived from the export
 * timestamp and clearly a generated reference, not an invented project code.
 */
export function generatedDocId(at: Date = new Date()): string {
  const p = (n: number, w = 2) => String(n).padStart(w, "0");
  return `SL-EXP-${at.getUTCFullYear()}${p(at.getUTCMonth() + 1)}${p(at.getUTCDate())}-${p(
    at.getUTCHours()
  )}${p(at.getUTCMinutes())}${p(at.getUTCSeconds())}`;
}
