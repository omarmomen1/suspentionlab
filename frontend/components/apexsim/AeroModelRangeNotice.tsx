/**
 * What the Studio says about ride height on an ApexSim lap, in two pieces.
 *
 * `aeroModelRangeRows` is provenance and is always present: this model's aero is one fixed
 * lift-area coefficient per axle with no ride-height dependence, and the ride heights come from the
 * preset's assumed static datum minus suspension travel. A property that is true on every lap
 * belongs with the vehicle and the circuit, not in a warning.
 *
 * `aeroBumpStopSentence` is the warning, and it fires only when the run actually ran out of
 * suspension travel. That margin is computed against the preset's assumed bump travel, so the card
 * says so itself: it reports that the model ran out of travel, not that the car hit its stops. The
 * card carries its own provenance because that is the whole reason it is allowed a triangle.
 *
 * Every figure comes from the run and from the manifest it was given. Nothing is typed in, so a
 * preset that changes its assumptions changes these sentences without anyone editing them. There is
 * no percentage, no fit error and no accuracy figure: none of those exist on this path.
 */
import { AlertTriangle } from "lucide-react";

import type { AeroModelRange } from "../../lib/apexsimClient";

const mm = (m: number, places = 2) => (m * 1000).toFixed(places);

const datumClause = (range: AeroModelRange | null | undefined): string => {
  const datum = range?.datum;
  if (datum?.value_m == null) return "";
  const assumed = datum.is_assumed
    ? datum.reason
      ? `, assumed: ${datum.reason}`
      : ", assumed"
    : datum.reason
      ? `, ${datum.reason}`
      : "";
  return `, from a static datum of ${mm(datum.value_m, 0)} mm${assumed}`;
};

/** The two provenance rows. Empty when there is no run or no logged ride heights. */
export function aeroModelRangeRows(
  range: AeroModelRange | null | undefined,
): Array<{ label: string; value: string }> {
  const front = range?.front;
  if (!front || front.lowest_m === null || front.lowest_m === undefined) return [];
  const corner = front.lowest_corner ?? "front";
  return [
    { label: "Aero model", value: "fixed lift-area coefficient per axle, no ride-height dependence" },
    {
      label: "Front ride height",
      value: `${mm(front.lowest_m)} mm at the ${corner}${datumClause(range)}`,
    },
  ];
}

/** The warning sentence, only when the run ran out of bump-stop travel. */
export function aeroBumpStopSentence(range: AeroModelRange | null | undefined): string | null {
  const bump = range?.bump;
  if (!bump || bump.corners_total <= 0 || bump.corners_exhausted <= 0) return null;
  const smallest =
    bump.smallest_m != null && bump.smallest_corner
      ? `, smallest ${mm(bump.smallest_m)} mm at the ${bump.smallest_corner}`
      : "";
  return (
    `Bump-stop margin ran out on ${bump.corners_exhausted} of ${bump.corners_total} corners` +
    `${smallest}. That margin is measured against this preset's assumed bump travel, which carries ` +
    `no bump-stop data: it says the model ran out of travel, not that the car hit its stops. The ` +
    `aero cannot respond to ride height, so the downforce figure on this lap is arithmetic rather ` +
    `than a prediction about the car.`
  );
}

export default function AeroModelRangeNotice({
  range,
}: {
  range: AeroModelRange | null | undefined;
}) {
  const sentence = aeroBumpStopSentence(range);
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
          BUMP STOPS
        </span>
        {sentence}
      </p>
    </div>
  );
}
