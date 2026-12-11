import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// Routes that don't require authentication
const PUBLIC_ROUTES = [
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

// Route guard (Next 14.2 only loads `middleware.ts`; the old `proxy.ts` name is Next 16+).
//
// FAIL-SAFE: the guard is active only when JWT_SECRET is set on the FRONTEND host. If it
// is missing the guard does nothing (the pages render and the client AuthContext /
// backend 401s protect data) and a warning is logged once per server instance. Only a
// request with no session cookie at all is sent to the login page; a present cookie is
// left to the client and the backend, because a signature check cannot tell a live
// session from a revoked one.
const JWT_SECRET_RAW = process.env.JWT_SECRET ?? "";
let warned = false;

export default async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isStatic =
    pathname.startsWith("/_next") ||
    pathname.startsWith("/api") ||
    pathname.includes(".") ||
    pathname.startsWith("/onboarding");

  if (isStatic) return NextResponse.next();

  if (!JWT_SECRET_RAW) {
    if (!warned) {
      warned = true;
      console.warn(
        "[SuspensionLab] ROUTE GUARD DISABLED: JWT_SECRET is not set on the frontend host. " +
          "Protected pages are served to logged-out visitors (API data remains protected by the backend)."
      );
    }
    return NextResponse.next();
  }
  const isPublic = PUBLIC_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(route + "/")
  );

  const token = request.cookies.get("sl_token")?.value;
  const refresh = request.cookies.get("sl_refresh_token")?.value;
  // Only a request with NO session cookie at all counts as logged out. A present but
  // unverifiable cookie (rotated key, expiry, wrong secret) is left to the client/backend.
  const hasSession = Boolean(token || refresh);

  // No route is redirected away from on the strength of a cookie. A signature check is
  // not a session check: a REVOKED token still verifies, and bouncing /auth/login on it
  // sent a user whose session had ended away from the one page that could fix it, so the
  // app route behind it failed with a solver error. The login page asks /auth/me itself
  // (lib/loginPageGate.ts) and clears a refused cookie through /auth/clear-cookie.

  if (!isPublic && !hasSession) {
    const loginUrl = new URL("/auth/login", request.url);
    loginUrl.searchParams.set("redirect", pathname);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    /*
     * Match all request paths EXCEPT:
     * - _next/static (static files)
     * - _next/image (image optimisation)
     * - favicon.ico
     */
    "/((?!_next/static|_next/image|favicon.ico).*)",
  ],
};


