/**
 * Which paths the route guard lets through without a session.
 *
 * The guard exists to stop a logged-out visitor landing on a studio page whose data will never
 * arrive. It must not stop a link that was designed to be opened by someone without an account:
 * a shared report is /report/<token>, and the API serves GET /reports/{token} with no auth at all,
 * because the token itself is the capability. When those two disagreed, every report he sent to a
 * customer bounced to a login page that customer had no account for.
 */

export const PUBLIC_ROUTES = [
  "/",
  "/pricing",
  // Paid setup-report listing: a sales page has to be readable logged out.
  "/setup-reports",
  "/docs",
  "/auth/login",
  "/auth/register",
  "/auth/forgot",
  "/legal",
  // Probes. Public on purpose: an outside check must be able to ask what this
  // origin is serving without holding a session cookie.
  "/health",
  "/ready",
];

/**
 * A shared report link: exactly one path segment after /report. The owner's own /report index is
 * not covered by this and still needs a session, as does anything deeper.
 */
export function isSharedReportLink(pathname: string): boolean {
  return /^\/report\/[^/]+\/?$/.test(pathname);
}

export function isPublicPath(pathname: string): boolean {
  if (isSharedReportLink(pathname)) return true;
  return PUBLIC_ROUTES.some((route) => pathname === route || pathname.startsWith(route + "/"));
}
