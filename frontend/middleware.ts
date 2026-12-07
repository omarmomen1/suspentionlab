import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// Routes that don't require authentication
const PUBLIC_ROUTES = [
  "/",
  "/pricing",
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

// Routes that logged-in users shouldn't visit (redirect to app)
const AUTH_ROUTES = ["/auth/login", "/auth/register"];

import { jwtVerify } from "jose";

// Route guard (Next 14.2 only loads `middleware.ts`; the old `proxy.ts` name is Next 16+).
//
// FAIL-SAFE: the guard is active only when JWT_SECRET is set on the FRONTEND host and
// equals the backend's active JWT signing key. If it is missing the guard does nothing
// (current behaviour: the pages render and the client AuthContext / backend 401s protect
// data) and a warning is logged once per server instance. A signature failure on a token
// that IS present never redirects either (key rotation must not bounce signed-in users);
// only a request with no session cookie at all is sent to the login page.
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
  const JWT_SECRET = new TextEncoder().encode(JWT_SECRET_RAW);

  const isPublic = PUBLIC_ROUTES.some(
    (route) => pathname === route || pathname.startsWith(route + "/")
  );

  const token = request.cookies.get("sl_token")?.value;
  const refresh = request.cookies.get("sl_refresh_token")?.value;
  let verified = false;
  if (token) {
    try {
      await jwtVerify(token, JWT_SECRET);
      verified = true;
    } catch {
      verified = false;
    }
  }
  // Only a request with NO session cookie at all counts as logged out. A present but
  // unverifiable cookie (rotated key, expiry, wrong secret) is left to the client/backend.
  const hasSession = Boolean(token || refresh);

  // Only a verified token bounces a signed-in user away from the login page.
  if (verified && AUTH_ROUTES.some((r) => pathname.startsWith(r))) {
    return NextResponse.redirect(new URL("/quarter-car", request.url));
  }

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


