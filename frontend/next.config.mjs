/**
 * Two build shapes from one tree (docs/hosting-single-service.md):
 *
 *   NEXT_OUTPUT unset  -> "standalone" Next server, the current two-service
 *                         deployment. Nothing below changes for it.
 *   NEXT_OUTPUT=export -> static files in out/, served by the API itself from one
 *                         free instance. Export mode has no server, so the four
 *                         redirects, the /api rewrites and the header rules move
 *                         into src/suspensionlab/backend/api/static_site.py, and
 *                         the image optimizer is off.
 */
const EXPORT = process.env.NEXT_OUTPUT === "export";

/** @type {import('next').NextConfig} */
const nextConfig = {
  async redirects() {
    if (EXPORT) return []; // served by static_site.py in export builds
    return [
      {
        // The page lives at /lap-sim; /lapsim was a 404 with nothing in the app
        // linking to it. Keep the short spelling working.
        source: "/lapsim",
        destination: "/lap-sim",
        permanent: false,
      },
      {
        source: "/login",
        destination: "/auth/login",
        permanent: false,
      },
      {
        source: "/alternative-to-msc-adams",
        destination: "/",
        permanent: false,
      },
      {
        // The 7-DOF model page is /full-car; /7dof was a 404 with nothing in the
        // app linking to it. Keep the old URL working instead of dropping it.
        source: "/7dof",
        destination: "/full-car",
        permanent: false,
      },
    ];
  },

  // Rewrites: /api/* -> backend (avoids CORS issues in same-origin deployments)
  async rewrites() {
    if (EXPORT) return []; // /api is the same origin as the API in export builds
    const rawBase = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
    const apiOrigin = rawBase.replace(/\/api(?:\/v\d+)?$/, "");
    return [
      {
        source: "/api/v2/:path*",
        destination: `${apiOrigin}/api/v2/:path*`,
      },
      {
        source: "/api/:path*",
        destination: `${apiOrigin}/api/:path*`,
      },
    ];
  },

  // Allow images only from trusted external hostnames.
  // FIXED: Wildcard hostname "**" was an SSRF vector — the Next.js image optimizer
  // would proxy requests to any HTTPS host including internal network addresses.
  images: {
    unoptimized: EXPORT, // no image optimizer without a server
    remotePatterns: [
      { protocol: "https", hostname: "avatars.githubusercontent.com" },
      { protocol: "https", hostname: "lh3.googleusercontent.com" },
      { protocol: "https", hostname: "www.gravatar.com" },
      { protocol: "https", hostname: "assets.lemonsqueezy.com" },
    ],
  },

  // Strict React mode for better error catching in dev
  reactStrictMode: true,

  // Zero Source Map Exposure in production builds
  productionBrowserSourceMaps: false,
  output: EXPORT ? "export" : "standalone",
  trailingSlash: EXPORT ? true : undefined,

  experimental: {
    optimizePackageImports: ["lucide-react", "framer-motion", "three"],
    workerThreads: false,
    cpus: 1,
  },

  async headers() {
    if (EXPORT) return []; // static_site.py sets the same headers on every page
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
