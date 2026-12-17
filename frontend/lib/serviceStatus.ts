/**
 * How a backend call failed, as far as the page can honestly tell.
 *
 * Three facts used to arrive as one sentence ("Engineering services
 * unavailable"), and they have different owners:
 *
 * - waking: a free Render instance hibernates, and while it hibernates or wakes
 *   it answers HTTP 503 with its own HTML page and
 *   `x-render-routing: hibernate-pending-wake`. Measured 2026-12-09 05:38Z with
 *   both services asleep: 258,535 bytes, text/html, `retry-after: 5`; the API
 *   container boots in ~13 s and answers ~14 s later. The app is asleep, not
 *   down, and nothing about it is broken.
 * - quota: HTTP 402 from a metered route means the account has no runs left. The
 *   service is healthy and answering, so calling it an outage is a false
 *   statement about a working product.
 * - unavailable: an impaired dependency (5xx without the hibernation header) or
 *   a transport failure.
 *
 * A 401, 403, 404, 422 or 429 says something about the caller, the plan or a
 * lease, not about whether the service is up, so it classifies as nothing and
 * never raises an outage banner.
 */
import { ApiError } from "./api";

export type BackendState = "waking" | "quota" | "unavailable";

export const RENDER_HIBERNATE_HEADER = "x-render-routing";
export const RENDER_HIBERNATE_VALUE = "hibernate-pending-wake";

/** True when this response is Render's hibernation page rather than the app. */
export function isRenderWake(status: number, renderRouting: string | null | undefined): boolean {
  return status === 503 && (renderRouting ?? "").trim().toLowerCase() === RENDER_HIBERNATE_VALUE;
}

/** Classify a response status. Returns null when the status says nothing about the service. */
export function stateFromStatus(
  status: number,
  renderRouting: string | null | undefined,
): BackendState | null {
  if (status === 402) return "quota";
  if (isRenderWake(status, renderRouting)) return "waking";
  if (status >= 500) return "unavailable";
  return null;
}

/**
 * Classify a thrown call failure. Only `ApiError` carries a status; anything else
 * (a transport TypeError, a DNS failure) is the service not being reachable.
 */
export function describeFailure(err: unknown): { state: BackendState; status: number | null } | null {
  if (err instanceof ApiError) {
    const state = stateFromStatus(err.status, err.renderRouting);
    return state ? { state, status: err.status } : null;
  }
  return { state: "unavailable", status: null };
}

export const BACKEND_STATE_COPY: Record<BackendState, string> = {
  waking: "The engineering backend is starting up. Live values will appear in a few seconds.",
  // No period in this sentence: the counter is month-keyed
  // (core/compute_governance.py monthly_usage_key), but the customer-facing copy
  // does not assert a quota window until the product decision names one.
  quota: "This account has no solve runs left. Values shown are from the last run, not a new one.",
  // This sentence used to promise "unvalidated telemetry states" and then each card displayed
  // the sentence itself, so the page promised a state it never showed. Say the one true thing:
  // the services did not answer, so nothing here is shown.
  unavailable: "Engineering services did not answer, so nothing on this page is shown.",
};

export function backendStateCopy(state: BackendState): string {
  return BACKEND_STATE_COPY[state];
}
