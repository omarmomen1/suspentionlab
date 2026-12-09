/**
 * lib/runStaleness.ts — do the numbers on screen still describe the car on screen?
 *
 * The quarter-car page keeps its inputs live and editable while the results stay put. Change a
 * knob and the numbers below keep describing the car as it was set up for the run that produced
 * them. This module answers the one question a marker needs: has anything the solver actually
 * receives moved since the shown run was solved?
 *
 * The solver payload in lib/qcarParams.ts is the authority for that field list, so it is derived
 * from buildQCarPayload rather than restated here. A field the solver never sees cannot make a
 * result stale, and a field added to the payload cannot be forgotten here.
 *
 * Neither answer claims the numbers are wrong. They are correct for the run they came from.
 */

import { buildQCarPayload, type QCarParams } from "./qcarParams";

/** Why the numbers on screen are not the current car's numbers, or null when they are. */
export type StaleReason = "inputs-changed" | "run-failed" | null;

function flatten(value: unknown, out: unknown[] = []): unknown[] {
  if (Array.isArray(value)) {
    value.forEach((v) => flatten(v, out));
    return out;
  }
  if (value && typeof value === "object") {
    Object.keys(value as Record<string, unknown>)
      .sort()
      .forEach((k) => flatten((value as Record<string, unknown>)[k], out));
    return out;
  }
  out.push(value);
  return out;
}

function sameValue(a: unknown, b: unknown): boolean {
  // A null damper curve and a NaN one both mean "no curve was sent"; JSON cannot carry NaN.
  if (typeof a === "number" && typeof b === "number" && Number.isNaN(a) && Number.isNaN(b)) return true;
  return a === b;
}

/**
 * True when the inputs on screen differ from the inputs the shown run was solved with.
 * No snapshot yet (nothing has solved in this session) means nothing to compare, so not stale.
 */
export function paramsDifferFromRun(
  current: QCarParams | null | undefined,
  run: QCarParams | null | undefined,
): boolean {
  if (!current || !run) return false;
  const now = flatten(buildQCarPayload(current));
  const then = flatten(buildQCarPayload(run));
  if (now.length !== then.length) return true;
  return now.some((v, i) => !sameValue(v, then[i]));
}

/** The sentence the marker shows. One wording per reason; both are true whichever door loaded the run. */
export const STALE_RUN_TEXT: Record<Exclude<StaleReason, null>, string> = {
  "inputs-changed":
    "The inputs on this page have changed since this run was solved, so these numbers still describe the car as it was set up for that run. Run again to update them.",
  "run-failed":
    "The last run did not return a result, so these numbers are from the run before it. Run again to update them.",
};

/**
 * The single decision the page makes. A result the hook fell back to after a failed run is stale
 * whatever the inputs say; otherwise it is stale only when an input the solver receives moved.
 */
export function staleReason(input: {
  isHistorical?: boolean;
  current?: QCarParams | null;
  run?: QCarParams | null;
}): StaleReason {
  if (input.isHistorical) return "run-failed";
  if (paramsDifferFromRun(input.current, input.run)) return "inputs-changed";
  return null;
}
