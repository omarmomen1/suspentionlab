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
 * How long any single step of the check may wait before it counts as "did not come back".
 * Live cold loads of a valid account settle in 1 to 7 s (PASS 33 audit), so 20 s is
 * about three times the slowest healthy load: a slow but working check cannot trip it.
 * It is a last resort. Real auth failures (401, network error, non-JSON) resolve at once
 * and never wait for it. Until it fires, PlanGate shows a calm "taking longer" note
 * (see SLOW_CHECK_HINT_MS), not the retry card.
 */
export const ENTITLEMENT_STEP_TIMEOUT_MS = 20000;

class StepTimeout extends Error {}

/** Rejects with StepTimeout if the promise has not settled in ms. A hung request must not hold the gate forever. */
function within<T>(ms: number, p: Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const t = setTimeout(() => reject(new StepTimeout("timeout")), ms);
    p.then(
      (v) => { clearTimeout(t); resolve(v); },
      (e) => { clearTimeout(t); reject(e); },
    );
  });
}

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
  refresh: () => Promise<boolean> = tryRefreshSession,
  stepTimeoutMs: number = ENTITLEMENT_STEP_TIMEOUT_MS
): Promise<EntitlementCheck> {
  // Every step is bounded and every failure maps to an outcome. This function never
  // rejects and never hangs: the gate waiting on it must always get an answer.
  const readProfile = async (r: Response): Promise<EntitlementCheck> => {
    try {
      return { kind: "profile", profile: await within(stepTimeoutMs, r.json()) };
    } catch {
      return { kind: "unanswered" };
    }
  };

  let res: Response;
  try {
    res = await within(stepTimeoutMs, fetchImpl(meUrl, { credentials: "include" }));
  } catch {
    return { kind: "unanswered" };
  }

  if (res.ok) {
    return readProfile(res);
  }

  if (res.status === 401 || res.status === 403) {
    // Refresh once before concluding anything about the session.
    let refreshed = false;
    try {
      refreshed = await within(stepTimeoutMs, refresh());
    } catch {
      // A refresh that hangs or throws did not renew the session.
      refreshed = false;
    }
    if (refreshed) {
      try {
        const again = await within(stepTimeoutMs, fetchImpl(meUrl, { credentials: "include" }));
        if (again.ok) {
          return readProfile(again);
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
 *
 * Never on an auth route. The sign-in page already shows a credential form, so a modal
 * that says "session expired, your work is still here" over the top of it both hides the
 * thing the reader needs and claims work that does not exist there. Measured on the live
 * build on 15 Dec: a browser with no session at all opened the modal on /auth/login.
 */
export function shouldOpenExpiryModal(
  kind: EntitlementCheck["kind"],
  hadSession: boolean,
  signingOut: boolean,
  pathname = ""
): boolean {
  if (kind !== "session-expired" || !hadSession || signingOut) return false;
  return !isAuthRoute(pathname);
}

/** Is this one of the routes that already carries a sign-in form? */
export function isAuthRoute(pathname: string): boolean {
  return /^\/auth(\/|$)/.test(pathname || "");
}

/**
 * What the re-auth modal says when the submit cannot go, or null when it can.
 *
 * The button used to return silently when the email box was empty, which is the box the
 * reader has to fill themselves once the session is gone: the modal's own sentence said
 * "re-enter your password", so the natural action produced nothing at all, with no error.
 */
export function reAuthSubmitError(email: string, password: string): string | null {
  const hasEmail = Boolean((email || "").trim());
  const hasPassword = Boolean(password);
  if (hasEmail && hasPassword) return null;
  if (!hasEmail && !hasPassword) return "Enter your email and your password to continue.";
  if (!hasEmail) return "Enter your email as well as your password to continue.";
  return "Enter your password to continue.";
}

/**
 * Where to go after a successful re-auth, or null to stay put.
 *
 * Staying put is the point on a work page: the modal exists so unsaved inputs survive, and
 * navigating would destroy the thing it promised to keep. On an auth route there is nothing
 * to keep, so a signed-in reader left on /auth/login is just stuck on a form.
 */
export function reAuthSuccessTarget(pathname: string, search: string): string | null {
  if (!isAuthRoute(pathname)) return null;
  const requested = new URLSearchParams(search || "").get("redirect");
  if (requested && requested.startsWith("/") && !requested.startsWith("//")) return requested;
  return "/overview";
}

/**
 * Whether a profile answer may be applied to the app. A check that was in flight when a
 * deliberate sign-out started must not resurrect the user after the state was cleared.
 */
export function mayApplyProfile(signingOut: boolean): boolean {
  return !signingOut;
}

/**
 * What a page should do about the visitor's session once the check has settled.
 *
 * "wait" and "signed-out" are different answers, and treating them the same is what sent a
 * signed-in visitor back to the sign-in page: on a free instance the first request after a spin-up
 * takes 30 to 45 s, /auth/me ran out of its own timeout, the check reported "unanswered", and the
 * page saw "no user" and redirected. A check that did not come back is not a refusal - the visitor
 * may well be signed in - so the page waits and offers a retry instead.
 */
export type SessionGateAction = "wait" | "signed-out" | "proceed";

export function sessionGateAction(input: {
  authLoading: boolean;
  hasUser: boolean;
  entitlement: "loading" | "ready" | "failed" | null | undefined;
}): SessionGateAction {
  if (input.authLoading) return "wait";
  if (input.hasUser) return "proceed";
  // "failed" is a check that did not come back; "loading" is one still running, including the
  // retry the waking panel offers. Neither is the server saying this visitor has no session.
  if (input.entitlement === "failed" || input.entitlement === "loading") return "wait";
  if (input.entitlement === "ready") return "signed-out";
  // No entitlement state at all: nothing has answered yet, so nothing may be concluded.
  return "wait";
}
