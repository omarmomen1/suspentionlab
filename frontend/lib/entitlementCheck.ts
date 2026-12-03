import { tryRefreshSession } from "./api";

/**
 * The result of asking the server "who is this, and what are they on?".
 *
 * The four outcomes are deliberately distinct, because the plan gate may only turn one
 * of them into a paywall:
 * - profile:        the server answered with the account. The plan on it is the answer.
 * - anonymous:      the server answered "no session" for a visitor who never held one.
 *                   A signed-out visitor may be shown plan pages and pricing.
 * - session-expired: the server answered "no session" for a tab that HAD one, and the
 *                   refresh cookie could not bring it back. That is a session problem,
 *                   never a plan problem: the account behind it may hold the entitlement.
 * - unanswered:     the check itself did not come back (5xx, proxy error, dropped
 *                   connection). Not an answer at all.
 */
export type EntitlementCheck =
  | { kind: "profile"; profile: Record<string, unknown> }
  | { kind: "anonymous" }
  | { kind: "session-expired" }
  | { kind: "unanswered" };

/**
 * Runs the entitlement check against /auth/me.
 *
 * A 401/403 first triggers one session-refresh attempt: an expired access cookie with a
 * live refresh cookie is still a session, and concluding "no session" without asking the
 * refresh endpoint is how a paying account ends up looking at PRO REQUIRED. Only when the
 * refresh also fails (or the re-check still refuses) is the session really gone.
 *
 * fetchImpl and refresh are injectable so the decision can be exercised without a network.
 */
export async function checkEntitlement(
  hadSession: boolean,
  fetchImpl: typeof fetch = fetch,
  meUrl: string,
  refresh: () => Promise<boolean> = tryRefreshSession
): Promise<EntitlementCheck> {
  let res: Response;
  try {
    res = await fetchImpl(meUrl, { credentials: "include" });
  } catch {
    return { kind: "unanswered" };
  }

  if (res.ok) {
    return { kind: "profile", profile: await res.json() };
  }

  if (res.status === 401 || res.status === 403) {
    // Refresh once before concluding anything about the session.
    if (await refresh()) {
      try {
        const again = await fetchImpl(meUrl, { credentials: "include" });
        if (again.ok) {
          return { kind: "profile", profile: await again.json() };
        }
        if (again.status !== 401 && again.status !== 403) {
          return { kind: "unanswered" };
        }
      } catch {
        return { kind: "unanswered" };
      }
    }
    // The server answered: there is no session. For a visitor who never signed in that
    // is simply "signed out". For a tab that held a session it is a session problem.
    return hadSession ? { kind: "session-expired" } : { kind: "anonymous" };
  }

  return { kind: "unanswered" };
}

/**
 * Whether an entitlement outcome may open the session-expired modal. Only a real
 * session-expired answer, in a tab that held a session, with no deliberate sign-out in
 * flight. The signing-out check is what stops a logout's own 401s from opening it.
 */
export function shouldOpenExpiryModal(
  kind: EntitlementCheck["kind"],
  hadSession: boolean,
  signingOut: boolean
): boolean {
  return kind === "session-expired" && hadSession && !signingOut;
}

/**
 * Whether a profile answer may be applied to the app. A check that was in flight when a
 * deliberate sign-out started must not resurrect the user after the state was cleared.
 */
export function mayApplyProfile(signingOut: boolean): boolean {
  return !signingOut;
}
