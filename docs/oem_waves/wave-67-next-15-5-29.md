# Wave 67: Next.js 14.2 -> 15.5.29 (isolated PR, owner request)

Why: advisories against 14.2.35. Owner asked for the upgrade in its own PR after the bundle.

Changes
- frontend/package.json and lockfile: next 15.5.29, eslint-config-next 15.5.29 (both exact), react and react-dom 19.1.1, @types/react and @types/react-dom ^19, @react-three/fiber ^9 and @react-three/drei ^10.
  Why React 19 and r3f 9: the first CI build with React 18.3.1 failed prerendering /kinematics ("Cannot read properties of undefined (reading 'ReactCurrentBatchConfig')"), because Next 15's App Router runs on React 19 and @react-three/fiber 8 (react-reconciler for React 18) cannot load there. r3f 9 and drei 10 are the React 19 line.
- Two type fixes React 19 / r3f 9 require: `JSX.Element` -> `React.ReactElement` (components/ModelValidity.tsx), and `<bufferAttribute args={[array, 3]}>` instead of count/array/itemSize props (components/v2/instruments/TerrainElevation3D.tsx; same buffer, same item size). React stays 18.3.1; `npm install` without `--legacy-peer-deps` resolves, no peer conflict.
- frontend/app/report/[token]/page.tsx: `params` is a Promise in Next 15 (generateMetadata and the page now `await params`). It is the only dynamic route.
- frontend/next.config.mjs: removed `swcMinify` (an unrecognised key in Next 15, minification is always on).

Proven locally: `tsc --noEmit` exit 0; `vitest run` 405 passed (45 files); both re-run after the React 19 change; `npm ci --dry-run` clean.
NOT proven locally: `next build` was killed by the sandbox for memory (SIGKILL), so the build is proven only by the CI Frontend job and the E2E smoke gate on this PR.
No other `cookies()`, `headers()` or sync `params` use was found in app/ or middleware.ts.

Not visually checked: the five three.js scenes (kinematics 3D, rig 3D, terrain, attitude, landing hero) moved from r3f 8 to 9. tsc and the build prove they compile, not that they look the same. Needs a browser look after the preview deploys.
