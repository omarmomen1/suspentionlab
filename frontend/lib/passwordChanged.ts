/**
 * What happens in the browser after a password change succeeds.
 *
 * The server ends every session the account had, including the one the change was made from. The
 * card used to leave a signed-in shell behind a session that no longer existed, so the browser
 * signs out and lands on the login page carrying the sentence that explains why. Both halves live
 * here so they can be executed in a test rather than read out of a component's source.
 */

export const PASSWORD_CHANGED_PARAM = "password_changed";

/** Where the browser goes once the session it was using has been ended. */
export const AFTER_PASSWORD_CHANGE_ROUTE = `/auth/login?${PASSWORD_CHANGED_PARAM}=1`;

/** The sentence the login page shows. It is the same claim the card makes before redirecting. */
export const PASSWORD_CHANGED_NOTICE =
  "Password changed. Every session on this account was ended, including the one you changed it " +
  "from. Sign in with the new password.";

/** The notice for a login page URL, or null when the visitor did not arrive from a change. */
export function passwordChangedNotice(search: string | null | undefined): string | null {
  if (!search) return null;
  const value = new URLSearchParams(search).get(PASSWORD_CHANGED_PARAM);
  return value ? PASSWORD_CHANGED_NOTICE : null;
}

/**
 * End the browser's session first, then go to the login page.
 *
 * Order is the point: redirecting first leaves a live signed-in shell for the moment in between,
 * and not signing out at all leaves one for good. `logout` is awaited before `replace` is called.
 */
export async function finishPasswordChange(
  logout: () => Promise<void> | void,
  replace: (route: string) => void,
): Promise<void> {
  await logout();
  replace(AFTER_PASSWORD_CHANGE_ROUTE);
}
