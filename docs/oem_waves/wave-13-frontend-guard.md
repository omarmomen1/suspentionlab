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
Anonymous/default state shows "No vehicle selected / No setup selected / No track selected"
instead of the invented GT3 / Spa Rev 28 labels (status bar and `activeVehicleContext`).

## Titles / favicon
Per-page titles for login, register, forgot, status; `app/icon.svg` favicon.

## Webhooks
Stripe webhook, Gumroad redeem/license verification and Gumroad ping return 503 (not 500) when
their secret/config is unset. Retryable persistence failures remain 500.
