/**
 * Paths for the deterministic optimiser, kept in one place.
 *
 * The path is not a free choice: `src/suspensionlab/backend/api/main.py` mounts
 * `optimize.router` with `prefix="/api/v1"` and `routes/optimize.py` declares
 * `@router.post("/auto-tune")`, so the address the app has to call is those two
 * joined. The quarter-car page and its test both read the value here, and the test
 * recomposes it from those two backend declarations, so a change on either side
 * fails the test instead of silently 404ing in production.
 */
export const AUTO_TUNE_ENDPOINT = "/api/v1/auto-tune";
