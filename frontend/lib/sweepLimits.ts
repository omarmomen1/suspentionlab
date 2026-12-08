/**
 * The largest grid resolution the sweep route accepts.
 *
 * The route rejects anything above this with a 400
 * (src/suspensionlab/backend/api/routes/simulate/sweep.py: "grid_res exceeds maximum
 * synchronous limit of 25"), and SweepRequest caps the field at le=25 in
 * src/suspensionlab/shared/models.py. The slider used to offer 40, so every value from
 * 26 to 40 failed after the click. The cap protects the serverless compute budget, so
 * the control moves to it, not the other way round.
 *
 * tests/sweepLimits.test.ts reads both Python files and fails if this constant drifts
 * from them, so the slider cannot silently offer a grid the route will refuse.
 */
export const SWEEP_MAX_GRID_RES = 25;

/** Keep a resolution inside what the route accepts, whatever the caller passes. */
export function clampGridRes(value: number): number {
  if (!Number.isFinite(value)) return SWEEP_MAX_GRID_RES;
  return Math.min(Math.max(Math.round(value), 2), SWEEP_MAX_GRID_RES);
}
