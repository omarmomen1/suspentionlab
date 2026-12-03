/**
 * Coordination between a deliberate sign-out and every async call that can mistake it
 * for a session expiry.
 *
 * The failure this exists for: logout() awaits the clear-cookie request, and during that
 * window the cookies are already gone, so any data call or entitlement check that
 * resolves inside it sees a 401 whose refresh also fails. Without a marker, that race is
 * classified as "your session expired" and the re-auth modal opens over a deliberate
 * sign-out; a check that refreshes successfully can even land after setUser(null) and
 * bring the session back. A deliberate sign-out is not an expiry, so the moment one
 * starts, every expiry surface must stand down until a new session begins.
 */
let signingOut = false;

/** Called by logout() before anything else, synchronously, before the first await. */
export function beginSignOut(): void {
  signingOut = true;
}

/** Called by login()/register() once a new session exists, so a real later expiry still opens the modal. */
export function beginSession(): void {
  signingOut = false;
}

/** True from the start of a deliberate sign-out until a new session begins. */
export function isSigningOut(): boolean {
  return signingOut;
}
