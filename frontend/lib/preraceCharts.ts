// Chart inputs for the /prerace page. The lap points are the laps the engineer typed; the means and
// the ranked effects come from the brief service. A sample is recognised by exact match, so any edit
// to the text turns the SAMPLE chip off.
import type { PreRaceDraft } from "./preraceDraft";

// Made-up numbers, only to show the screen. Not a car, not a track.
export const SAMPLE_DRAFT: PreRaceDraft = {
  baseLabel: "FP1 (sample)", candLabel: "FP2 (sample)", baseSource: "PREDICTION", candSource: "PREDICTION",
  baseLaps: "91.20, 91.35, 91.10, 91.40, 91.25, 91.30", candLaps: "91.05, 91.20, 91.00, 91.15, 91.10, 91.30",
  setupText: "rear_ride_height, mm, 42, 38\narb_front, N/m, 45000, 48000",
  sensText: [
    "rear_ride_height, rear -2 mm, -0.12, 5, 0.03, PREDICTION",
    "arb_front, front ARB +1 step, -0.05, 4, 0.04, PREDICTION",
    "tyre_pressure, -0.5 psi, 0.04, 3, 0.05, PREDICTION",
  ].join("\n"),
};

export function isSampleDraft(d: Pick<PreRaceDraft, "baseLaps" | "candLaps" | "setupText" | "sensText">): boolean {
  return d.baseLaps === SAMPLE_DRAFT.baseLaps && d.candLaps === SAMPLE_DRAFT.candLaps
    && d.setupText === SAMPLE_DRAFT.setupText && d.sensText === SAMPLE_DRAFT.sensText;
}

export type RankedChange = { label: string; delta: number };
export function rankedChanges(rec: { do: { change: string; expected_delta_lap_s: number }[]; avoid: { change: string; expected_delta_lap_s: number }[] }): RankedChange[] {
  return [...rec.do, ...rec.avoid].map((r) => ({ label: r.change, delta: r.expected_delta_lap_s })).sort((a, b) => a.delta - b.delta);
}
