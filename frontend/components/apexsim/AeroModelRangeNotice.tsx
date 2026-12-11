/**
 * The Studio's aero-model-range disclosure.
 *
 * The counts and the lowest figure come from the run, counted server-side over every node of the
 * lap, so a lap that never drops below the floor renders nothing at all and costs no space.
 *
 * The wording is deliberate and is the point of this component:
 *   - it states the range the model is trusted in, with the run's own numbers;
 *   - it says the static ride height the model uses is an assumption, not a measurement;
 *   - it names the car and the manufacturer's published figure, so the contradiction is checkable
 *     rather than asserted in the abstract;
 *   - it says the aero result at those heights is not a prediction about the car.
 *
 * There is no percentage, no fit error, no accuracy figure and no caution. A percentage here would
 * be read as an accuracy statement, and the number it would sit next to is an artefact of the
 * assumption this notice is about. Neutral treatment, no pass and no failure. The warning triangle
 * is kept inline because it is what makes a reader stop and read the sentence at all.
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
    `The model's ${datumMm ?? 30} mm static datum is a class-typical assumption, not a measurement` +
    (car && clearanceMm
      ? `, and the manufacturer publishes ${clearanceMm} mm of minimum ground clearance for the ` +
        `${car}, the only real car this repository is tied to, so the assumption is contradicted ` +
        `by roughly a factor of four`
      : "") +
    `. Neither figure moves the datum. ` +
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
      <p className="text-xs leading-relaxed text-slate-200">
        <AlertTriangle
          className="mr-1.5 inline h-3.5 w-3.5 align-[-2px] text-slate-300"
          aria-hidden="true"
        />
        <span className="mr-1.5 font-mono text-[10px] font-bold tracking-wider text-slate-300">
          AERO OUT OF MODEL RANGE
        </span>
        {sentence}
      </p>
    </div>
  );
}
