import { isUnansweredProblem, NETWORK_FAILURE_MESSAGE } from "./apiProblem";

/**
 * The login round trip, on its own so it can be tested without mounting the provider.
 *
 * Two things this function is responsible for, both learned from a production dead end:
 *
 * 1. A 2xx whose body carries no session is not a sign-in. It used to close the session-expired
 *    modal while signing nobody in.
 *
 * 2. A 2xx whose body carries a session is not proof either. Production served a full session -
 *    token, refresh_token, user_id - to the modal, and the app still rendered signed out, while
 *    the plain form signed the same account in with the same password seconds later. The only
 *    thing the form does that the modal does not is leave the page: it pushes a route, and the
 *    app re-reads the session from the cookie the response set. The modal stays put and trusts
 *    React state. So the session is confirmed against the server here, with the same credentials
 *    mode the app uses, and a session that does not survive that check is reported rather than
 *    assumed.
 */

export interface LoggedInUser {
  user_id: string;
  email: string;
  name: string;
  plan: string;
  onboarding_complete: boolean;
  is_trial: boolean;
  trial_status?: string;
  trial_expires_at?: string;
  redirect_url?: string;
}

/** What the modal says when the server answered but did not sign anyone in. */
export const NO_SESSION_IN_RESPONSE =
  "The sign-in did not come back with a session, so nothing was signed in. Try again, or use the sign-in form.";

/** What the modal says when the sign-in was answered but this browser did not keep the session. */
export const SESSION_NOT_KEPT =
  "The sign-in was accepted but this browser is not signed in, so nothing was resumed. Try again, or use the sign-in form.";

export function userFromLoginBody(data: any): LoggedInUser {
  // A body without a user id is not a session. Anything else is guessing at what came back.
  if (!data || typeof data !== "object" || !data.user_id) {
    throw new Error(NO_SESSION_IN_RESPONSE);
  }
  return {
    user_id: data.user_id,
    email: data.email,
    name: data.name ?? "",
    plan: data.plan ?? "FREE",
    onboarding_complete: data.onboarding_complete ?? true,
    is_trial: data.is_trial ?? (data.plan === "TRIAL"),
    trial_status: data.trial_status,
    trial_expires_at: data.trial_expires_at,
    redirect_url: data.redirect_url,
  };
}

/**
 * Ask the server who this browser is, now that the login response has been received.
 *
 * Cookie-only auth: the HttpOnly access cookie set by the login response travels with
 * `credentials: "include"`. A profile here is the same evidence the plain form gets when it
 * navigates and the app re-reads the session, so the two paths end in the same state.
 */
export async function confirmSession(meUrl: string): Promise<LoggedInUser> {
  const res = await fetch(meUrl, { credentials: "include" });
  if (!res.ok) {
    throw new Error(SESSION_NOT_KEPT);
  }
  const data = await res.json().catch(() => null);
  if (!data || typeof data !== "object" || !(data.user_id || data.email)) {
    throw new Error(SESSION_NOT_KEPT);
  }
  return {
    user_id: data.user_id,
    email: data.email,
    name: data.name ?? "",
    plan: data.plan ?? "FREE",
    onboarding_complete: data.onboarding_complete ?? true,
    is_trial: data.is_trial ?? (data.plan === "TRIAL"),
    trial_status: data.trial_status,
    trial_expires_at: data.trial_expires_at,
    redirect_url: data.redirect_url,
  };
}

export async function loginWithPassword(
  email: string,
  password: string,
  loginUrl: string,
  meUrl: string
): Promise<LoggedInUser> {
  const res = await fetch(loginUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    // A 5xx with no problem document came from something in between, not from the API, so the
    // login never reached it. "Login failed" would read as a rejected password.
    if (isUnansweredProblem({ status: res.status, requestId: err.request_id })) {
      throw new Error(NETWORK_FAILURE_MESSAGE);
    }
    throw new Error(err.detail ?? "Login failed");
  }
  const data = await res.json().catch(() => null);
  // The body has to carry a session before anything else is claimed...
  userFromLoginBody(data);
  // ...and the session has to survive a round trip that carries the cookies it set.
  return confirmSession(meUrl);
}
