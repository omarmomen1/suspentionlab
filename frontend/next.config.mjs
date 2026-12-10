/** @type {import('next').NextConfig} */
// The studio is a static export: Render serves it as a static site, which costs
// no instance hours. Three things that used to live in this file moved to the
// Render dashboard, because a static export has no server to run them:
//
// - rewrites(): /api/* is a Render dashboard rewrite rule
//   (source /api/*, action Rewrite, destination <API origin>/api/*). That rule
//   proxies server-side, so the browser only ever talks to this origin and the
//   login cookie stays first-party. Verified 2026-12-10 against a probe site:
//   register returned 201 with Set-Cookie on the probe's own origin, /auth/me
//   then answered 200 with the HttpOnly session cookie, and a CSRF-protected
//   POST answered 422 with the X-CSRF-Token header and 401 without it.
// - redirects(): four legacy paths, now Render dashboard redirect rules
//   (listed in DEPLOY-FREE.md).
// - headers(): the security headers, now Render dashboard custom headers.
//
// middleware.ts is gone with them. The route guard used to 302 a logged-out
// visitor before render; now they see the app shell and the client's 401
// handling sends them to login. The app already treats a 401 as a session
// problem everywhere, so this is a behaviour change, not a break. Do not
// replace it with a client-side guard that runs before data loads.
const nextConfig = {
  output: "export",
  // No image optimiser without a server: serve the source images as they are.
  images: { unoptimized: true },
  reactStrictMode: true,
  productionBrowserSourceMaps: false,
  experimental: {
    optimizePackageImports: ["lucide-react", "framer-motion", "three"],
    workerThreads: false,
    cpus: 1,
  },
};

export default nextConfig;
