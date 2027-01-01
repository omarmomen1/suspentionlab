/** @type {import('next').NextConfig} */
const nextConfig = {
  async redirects() {
    return [
      {
        // The v1 lap page (/lap-sim) is gone; ApexSim 2.0 at /apexsim is the lap surface.
        // Both spellings land there instead of 404ing on an old bookmark.
        source: "/lapsim",
        destination: "/apexsim",
        permanent: false,
      },
      {
        source: "/lap-sim",
        destination: "/apexsim",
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
  output: "standalone",

  experimental: {
    optimizePackageImports: ["lucide-react", "framer-motion", "three"],
    workerThreads: false,
    cpus: 1,
  },

  async headers() {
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
