/**
 * An ended session stops being true the moment a new session exists.
 *
 * Observed on production at 69ce654b: with the session cookie cleared, Run Solver raised
 * the re-auth dialog and the SESSION ENDED card behind it; signing in again answered
 * /auth/me 200 and closed the dialog, but the status chip and the verdict card kept
 * reading SESSION ENDED until the next run completed. The session was back, so the
 * statement was already false and nothing on screen should have kept saying it.
 *
 * The rule is about the event, not a timestamp: a session that comes back answers the
 * ended-session state that is on screen at that moment. A 401 that arrives afterwards
 * belongs to the new session and keeps its card, because a restore only happens once.
 */
import { isSessionProblem, type ApiProblem } from "./apiProblem";

/** What a page's stored error becomes when a session is restored. */
export function stateAfterSessionRestored(problem: ApiProblem | null): ApiProblem | null {
  if (!problem) return null;
  return isSessionProblem(problem) ? null : problem;
}
