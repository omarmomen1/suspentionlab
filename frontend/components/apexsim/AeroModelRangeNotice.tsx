/**
 * The Studio's aero-model-range disclosure.
 *
 * The counts and the lowest figure come from the run, counted server-side over every node of the
 * lap, so a lap that never drops below the floor renders nothing at all.
 *
 * The wording is deliberate and is the point of this component:
 *   - it states the range the model is trusted in, with the run's own numbers;
 *   - it says the static ride height the model uses is an assumption, not a measurement;
 *   - it says that assumption is contradicted by the manufacturer's published ground clearance
 *     for the only real car this repository is tied to;
 *   - it says the aero result at those heights is not a prediction about the car.
 *
 * There is no percentage, no fit error, no accuracy figure and no caution. A percentage here would
 * be read as an accuracy statement, and the number it would sit next to is an artefact of the
 * assumption this notice is about. Neutral treatment, no pass and no failure.
 */
import { AlertTriangle } from "lucide-react";

import type { AeroModelRange } from "../../lib/apexsimClient";

export function aeroModelRangeSentence(range: AeroModelRange | null | undefined): string | null {
  const front = range?.front;
  if (!front || !front.below_floor) return null;
  if (front.lowest_m === null || front.lowest_m === undefined) return null;
  const cutoffMm = (front.floor_m * 1000).toFixed(1);
  const lowestMm = (front.lowest_m * 1000).toFixed(2);
  const corner = front.lowest_corner ?? "front";
  const datumMm = range?.assumed_static_front_datum_mm;
  const clearanceMm = range?.published_min_ground_clearance_mm;
  const car = range?.measured_car;
  return (
    `Front ride height fell below ${cutoffMm} mm, the range this aero model is trusted in: ` +
    `${front.corner_samples_below} of ${front.corner_samples} front corner samples, lowest ` +
    `${lowestMm} mm at the ${corner}. ` +
    `The static ride height the model works from is a class-typical assumption of ` +
    `${datumMm ?? 30} mm, not a measurement of any car. ` +
    (car && clearanceMm
      ? `For the ${car}, the only real car this repository is tied to, the manufacturer publishes ` +
        `a minimum ground clearance of ${clearanceMm} mm, so the assumption is contradicted by ` +
        `roughly a factor of four. Neither figure is used here to move the datum. `
      : "") +
    `The aero result at those ride heights is therefore not a prediction about the car.`
  );
}

export default function AeroModelRangeNotice({
  range,
}: {
  range: AeroModelRange | null | undefined;
}) {
  const sentence = aeroModelRangeSentence(range);
  if (!sentence) return null;
  return (
    <div
      data-testid="apexsim-aero-model-range"
      className="rounded border border-white/15 bg-white/[0.03] p-3"
    >
      <span className="inline-flex items-center gap-1.5 rounded border border-white/20 bg-white/[0.06] px-2 py-0.5 font-mono text-[10px] font-bold tracking-wider text-slate-200">
        <AlertTriangle className="h-3 w-3 text-slate-300" aria-hidden="true" />
        AERO OUT OF MODEL RANGE
      </span>
      <p className="mt-2 text-xs leading-relaxed text-slate-200">{sentence}</p>
    </div>
  );
}
