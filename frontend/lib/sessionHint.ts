/**
 * Did this browser sign in at some point?
 *
 * The access cookie is HttpOnly, so the page cannot read it. The backend also writes a
 * readable `sl_authed` helper cookie on login and deletes it on logout / clear-cookie,
 * and `csrf_token` is written with the session and cleared with it. Either is evidence
 * that a session existed here, which is what a page needs to tell "a session that died"
 * apart from "a visitor who never signed in".
 *
 * The cookie string is a parameter so the decision can be exercised without a browser.
 */
export function hasSessionHint(cookie?: string): boolean {
  const jar = cookie ?? (typeof document !== "undefined" ? document.cookie : "");
  if (!jar) return false;
  return /(?:^|;\s*)(sl_authed|csrf_token)=/.test(jar);
}

/**
 * The cookies this page is allowed to expire itself.
 *
 * `sl_token` and the refresh cookie are HttpOnly, so the page cannot touch them; these two
 * are the readable pair the backend writes on login and deletes on logout. They are what
 * `hasSessionHint` reads, so they are also the pair that has to go when a sign-out fails to
 * clear them - otherwise the next page load reads them, gets a 401 from /auth/me, and tells
 * the reader their session expired on a browser they deliberately signed out of.
 */
export const HINT_COOKIES = ["sl_authed", "csrf_token"] as const;

/** `document.cookie` strings that expire the readable session hints in this browser. */
export function hintCookieExpiry(): string[] {
  const past = new Date(0).toUTCString();
  return HINT_COOKIES.map((name) => `${name}=; expires=${past}; path=/`);
}
