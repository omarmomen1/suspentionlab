/**
 * lib/kinematicsRun.ts
 *
 * One kinematics action, one charge.
 *
 * A press of Recompute Sweep is two requests: the travel sweep, and the motion-ratio
 * field the page draws from it. Turning comparison mode on is two as well: the A/B
 * comparison and the Setup B sweep that feeds its overlay. The customer made one request,
 * so the server charges one run: the first call of the action opens it and names it in
 * the X-Run-Id response header, and every later call of the same action carries that id
 * back instead of opening a run of its own.
 *
 * The run is a plain object the page creates at the action's entry point, not module
 * state, so a sweep and a comparison in flight at the same time never share an id.
 */

export interface KinematicsRun {
  /** The run the server opened for this action, once its first call has answered. */
  id: string | null;
}

export function newKinematicsRun(): KinematicsRun {
  return { id: null };
}

/** Adopt the run id the first call of this action came back with. */
export function adoptRunId(
  run: KinematicsRun | null | undefined,
  id: string | null | undefined,
): void {
  if (run && !run.id && id) run.id = id;
}

/** Header that keeps a later call of the same action on the run it belongs to. */
export function runHeaders(run: KinematicsRun | null | undefined): Record<string, string> {
  return run?.id ? { "X-Run-Id": run.id } : {};
}
