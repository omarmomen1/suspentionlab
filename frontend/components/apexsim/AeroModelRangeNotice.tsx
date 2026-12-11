/**
 * What the Studio says about ride height on an ApexSim lap.
 *
 * ApexSim's aero has one fixed lift-area coefficient per axle and no ride-height dependence, so this
 * is not a warning about a bound the map crossed: there is no map on this path and no bound to
 * cross. What the notice does is state the heights the lap actually ran at, say in the same clause
 * that the datum behind them is an assumption, explain that the aero number cannot respond to them,
 * and give the bump-stop margin, which is the one quantity here that is measured and that does
 * change with ride height.
 *
 * Every figure comes from the run. Nothing is typed in, so a preset that changes its static datum
 * changes the sentence without anyone editing it. There is no percentage, no fit error and no
 * accuracy figure: none of those exist on this path and quoting one would invent a measurement.
 */
import { AlertTriangle } from "lucide-react";

import type { AeroModelRange } from "../../lib/apexsimClient";

const mm = (m: number, places = 2) => (m * 1000).toFixed(places);

export function aeroModelRangeSentence(range: AeroModelRange | null | undefined): string | null {
  const front = range?.front;
  if (!front || front.lowest_m === null || front.lowest_m === undefined) return null;
  const corner = front.lowest_corner ?? "front";
  const datum = range?.datum;
  const datumMm = datum?.value_m != null ? mm(datum.value_m, 0) : null;
  const assumed = datum?.is_assumed
    ? datum?.reason
      ? `, recorded in the vehicle manifest as an assumption: ${datum.reason}`
      : ", recorded in the vehicle manifest as an assumption"
    : datum?.reason
      ? `, recorded in the vehicle manifest as ${datum.reason}`
      : "";
  const bump = range?.bump;
  let bumpClause = "";
  if (bump && bump.corners_total > 0) {
    bumpClause =
      bump.corners_exhausted > 0
        ? ` Bump-stop margin ran out on ${bump.corners_exhausted} of ${bump.corners_total} corners.`
        : bump.smallest_m != null
          ? ` Bump-stop margin reached ${mm(bump.smallest_m)} mm at its smallest, at the ` +
            `${bump.smallest_corner}, so the car stayed off its stops.`
          : "";
  }
  return (
    `Front ride height reached ${mm(front.lowest_m)} mm at the ${corner} on this lap` +
    (datumMm ? `, from a static front datum of ${datumMm} mm${assumed}, minus suspension travel` : "") +
    `. This model's aero is one fixed lift-area coefficient per axle with no ride-height ` +
    `dependence, so the downforce figure here is arithmetic from speed and that coefficient: it ` +
    `cannot respond to these heights and is not a prediction about the car.` +
    bumpClause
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
          RIDE HEIGHT AND THE AERO MODEL
        </span>
        {sentence}
      </p>
    </div>
  );
}
