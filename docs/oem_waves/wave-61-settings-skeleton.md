# Wave 61 - Settings profile skeleton (no wrong-plan flash)

## Symptom (observed live, production, 2026-11-30)

Signed in as the Pro test account (`omarmomen685@gmail.com`, plan `PRO`), `/settings` first
painted:

```
Name            —
Email           —
Current Plan    Free Sandbox
```

and then corrected itself after hydration to `omar momen` / `omarmomen685@gmail.com` /
`Pro Engineer ($79/mo)`. The server-rendered HTML carries the anonymous fallbacks because
`AuthContext.user` is `null` until `/auth/me` answers, and the page derived the plan badge
from `user?.plan ?? "FREE"`.

A Pro user therefore sees "Free Sandbox" on their own account page, and a Free user sees the
same string whether or not their session has resolved - the two states are indistinguishable
on first paint.

## Fix

`frontend/app/settings/page.tsx`

- `useAuth()` now exposes `loading` to the page.
- Account tab renders `<ProfileSkeleton />` (`data-testid="settings-profile-skeleton"`,
  `aria-busy="true"`) while `loading` is true, instead of the `—` / `Free Sandbox` fallbacks.
- Billing tab renders a plan-badge placeholder (`data-testid="settings-plan-skeleton"`) and a
  description placeholder while loading, so the wrong plan cannot appear there either.
- Once `loading` is false the real values render exactly as before, including "Free Sandbox"
  for a genuinely free account.

No API, schema, physics, hash or copy changes. No new dependency.

## Test

`frontend/tests/settingsProfileSkeleton.test.ts` renders the real page with a mocked
`AuthContext` through `renderToStaticMarkup` (the pattern used by
`tests/billingAndPlanGate.test.ts`):

1. `loading: true`, `user: null` -> skeleton present, `Free Sandbox` and
   `Pro Engineer ($79/mo)` both absent, no `—` fallback.
2. `loading: false`, Pro user -> name, email and `Pro Engineer ($79/mo)` present, no skeleton.
3. `loading: false`, Free user -> `Free Sandbox` present, no skeleton.

Test 1 fails on the pre-fix file (verified by stashing the page change) and passes after.

## Caveat

This removes the wrong-plan flash; it does not shorten the session round-trip. The Account tab
still shows skeleton bars until `/auth/me` returns.
