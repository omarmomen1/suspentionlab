# Wave 67: Next.js 14.2 -> 15.5.29 (isolated PR, owner request)

Why: advisories against 14.2.35. Owner asked for the upgrade in its own PR after the bundle.

Changes
- frontend/package.json and lockfile: next 15.5.29, eslint-config-next 15.5.29 (both exact). React stays 18.3.1; `npm install` without `--legacy-peer-deps` resolves, no peer conflict.
- frontend/app/report/[token]/page.tsx: `params` is a Promise in Next 15 (generateMetadata and the page now `await params`). It is the only dynamic route.
- frontend/next.config.mjs: removed `swcMinify` (an unrecognised key in Next 15, minification is always on).

Proven locally: `tsc --noEmit` exit 0; `vitest run` 405 passed (45 files); `npm ci --dry-run` clean.
NOT proven locally: `next build` was killed by the sandbox for memory (SIGKILL), so the build is proven only by the CI Frontend job and the E2E smoke gate on this PR.
No other `cookies()`, `headers()` or sync `params` use was found in app/ or middleware.ts.
