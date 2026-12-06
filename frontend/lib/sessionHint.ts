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
