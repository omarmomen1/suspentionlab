/**
 * What `POST /api/v1/auto-tune` actually returns, read from `routes/optimize.py`.
 *
 * The route has three answers. A converged search names its point `optimal_ks` and
 * `optimal_c`. A search that stopped before it converged is not an error: the route reports the
 * best point it reached under `best_ks_reached` / `best_c_reached` with `best_cost_reached`,
 * the iteration count, and scipy's own stop message, and it refuses to call that point optimal.
 * A model that could not evaluate the start comes back as `evaluation_failed` with nothing to
 * show.
 *
 * The page has to be able to show the second without dressing it as the first, so the names
 * here are the route's names and the parser keeps the two answers apart. A field the route
 * renames fails the tests in `tests/autoTuneBestPoint.test.ts`, which read a captured response
 * rather than a literal.
 */

export type BoundSide = "lower" | "upper";

/** A point in the search space: spring rate in N/m at the spring, damper rate in Ns/m at the damper. */
export interface AutoTunePoint {
  ks: number;
  c: number;
  /** The variables the returned point sits on the edge of the box for, as the route reports them. */
  boundHits: Record<string, BoundSide>;
}

export type AutoTuneResult =
  | ({
      kind: "converged";
      message: string;
      noImprovement: boolean;
      reason?: string;
    } & AutoTunePoint)
  | ({
      kind: "best_point";
      message: string;
      /** Iterations the search actually ran, or null when the route did not report one. */
      iterations: number | null;
      /** The optimiser's objective at that point: Wk RMS accel plus any travel penalty. */
      cost: number;
    } & AutoTunePoint)
  | { kind: "error"; message: string };

/** The panel heading for a point that came out of a search that stopped. */
export const AUTO_TUNE_BEST_POINT_LABEL = "Best point from a run that did not converge";

function finite(v: unknown): number | null {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

function boundHits(raw: unknown): Record<string, BoundSide> {
  const hits: Record<string, BoundSide> = {};
  if (raw && typeof raw === "object") {
    for (const [name, side] of Object.entries(raw as Record<string, unknown>)) {
      if (side === "lower" || side === "upper") hits[name] = side;
    }
  }
  return hits;
}

/**
 * Read the route's body into one of its three answers. Anything else, including a body that
 * claims `not_converged` without a point to show, comes back as an error rather than as a
 * result: the page cannot show a best point the route did not send.
 */
export function parseAutoTuneResult(raw: unknown): AutoTuneResult {
  const body = (raw ?? {}) as Record<string, unknown>;
  const message = typeof body.message === "string" ? body.message : "";

  if (body.status === "success") {
    const ks = finite(body.optimal_ks);
    const c = finite(body.optimal_c);
    if (ks === null || c === null) {
      return { kind: "error", message: message || "The optimiser returned no spring rate and damper." };
    }
    return {
      kind: "converged",
      ks,
      c,
      message,
      noImprovement: body.no_improvement === true,
      boundHits: boundHits(body.bound_hits),
      ...(typeof body.reason === "string" ? { reason: body.reason } : {}),
    };
  }

  if (body.failure_type === "not_converged") {
    const ks = finite(body.best_ks_reached);
    const c = finite(body.best_c_reached);
    const cost = finite(body.best_cost_reached);
    if (ks === null || c === null || cost === null) {
      return {
        kind: "error",
        message: message || "The search did not converge and returned no point to show.",
      };
    }
    return {
      kind: "best_point",
      ks,
      c,
      cost,
      iterations: finite(body.iterations),
      message,
      boundHits: boundHits(body.bound_hits),
    };
  }

  return { kind: "error", message: message || "The optimiser returned no result." };
}

/**
 * The bounds a point sits on, in the route's own wording ("k_s at its upper bound"). Empty for
 * a point inside the box.
 */
export function boundHitLines(hits: Record<string, BoundSide>): string[] {
  return Object.entries(hits).map(([name, side]) => `${name} at its ${side} bound`);
}

/**
 * What the page says when the optimiser did not return a result it can show.
 *
 * A refusal is not a convergence failure. The route refuses a road profile longer than its cap
 * with status "failed", failure_type "profile_too_long" and a sentence naming the cap and the
 * reason - and in that case the optimiser never ran, so "the search did not converge" would be a
 * cause the server never gave. The server's own sentence is used when it sent one; the fallback
 * says only what is known, that the request was refused.
 */
export function autoTuneRefusalMessage(
  body: unknown,
  context = "The optimiser refused this request",
): string {
  const b = (body ?? {}) as Record<string, unknown>;
  const sentence = typeof b.message === "string" ? b.message.trim() : "";
  if (sentence) return sentence;
  const detail = typeof b.detail === "string" ? b.detail.trim() : "";
  if (detail) return detail;
  return context;
}
