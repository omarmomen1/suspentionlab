# Wave 13: route guard, honest header, titles, webhook 503

## Route guard (`frontend/middleware.ts`, renamed from `proxy.ts`)
Next 14.2 only loads `middleware.ts`; `proxy.ts` is the Next 16 name, so the old guard never ran
(`.next/server/middleware-manifest.json` showed `"middleware": {}`).

**Env var the owner must set on the FRONTEND host (Vercel/Railway frontend service): `JWT_SECRET`**,
equal to the backend's active JWT signing key (HS256). Until it is set the guard is OFF and logs
`ROUTE GUARD DISABLED` once per instance, so merging cannot bounce users.

Behaviour when enabled: a request with no `sl_token` and no `sl_refresh_token` cookie on a
non-public route is redirected to `/auth/login?redirect=...`. A present but unverifiable cookie
(rotated key, expiry) is NOT redirected. A verified token on `/auth/login|register` redirects to
`/quarter-car`. API data stays protected by the backend regardless (752/790 operations 401 anonymous).

## Header
Anonymous/default state shows "VEHICLE: None selected / SETUP: None selected / TRACK: None selected" (short enough not to clip in the status bar; the badge reads "defaults")
instead of the invented GT3 / Spa Rev 28 labels (status bar and `activeVehicleContext`).

## Titles / favicon
Per-page titles for login, register, forgot, status; `app/icon.svg` favicon.

## Webhooks
Stripe webhook, Gumroad redeem/license verification and Gumroad ping return 503 (not 500) when
their secret/config is unset. Retryable persistence failures remain 500.

## Verified (production build, `next build` + `next start`, 2026-11-29)
`middleware-manifest.json` now registers the middleware. Measured with cookies via HTTP:

| Case | JWT_SECRET unset | JWT_SECRET set |
|---|---|---|
| anon /quarter-car | 200 (warning logged) | 307 -> /auth/login?redirect=%2Fquarter-car |
| anon /pricing, /auth/login | 200 | 200 |
| valid token /quarter-car | 200 | 200 |
| token signed with wrong key | 200 | 200 (never bounced) |
| valid token on /auth/login | 200 | 307 -> /quarter-car |
