# Running SuspensionLab on free hosts

A Hobby Vercel team gets 4 CPU-hours a month. Once it goes over, the team is
paused: Vercel's own pause email says the account stays paused for 30 days and
then unpauses by itself, which for this team means January 4, 2027. Paying for
Pro or moving the app are the two ways not to wait that long.

This document lays out the ways out. It does not claim any of them is free with
nothing attached. The app itself does not change: the frontend stays a Next.js
server on Render, and the Python API moves to a container host.

- Frontend: Next.js server, Render free plan, no card. Keeps `middleware.ts` and
  the `/api/*` rewrite proxy, which is what keeps the login cookie first-party.
- API: FastAPI container from `Dockerfile.backend`, on Cloud Run ($0 inside the
  free tier, card required at signup) or on a Hugging Face Docker Space (needs a
  paid PRO account, about $9 a month).
- Unchanged: Neon Postgres, Redis, Gumroad, Stripe, Sentry, Gemini.

## What each host really costs

| Host | Card at signup | Money | Real limit | Can it run a solve |
| --- | --- | --- | --- | --- |
| Render, free plan | No | $0 | 0.1 CPU, 512 MB RAM, sleeps after 15 min idle | No. Frontend only |
| Hugging Face Docker Space | No, but PRO required to create one | About $9/month | 2 vCPU, 16 GB, sleeps when idle | Yes |
| Cloud Run | Yes | $0 inside the free tier, billed beyond | 180,000 vCPU-seconds a month (request-based billing) | Yes |

Sources: Render's compute plan table and free-plan limits, Hugging Face's Spaces
docs and pricing, Google's Cloud Run pricing and Free Tier pages. Links are at
the bottom of this file.

## 1. Collect the values first

Vercel goes read-only once it pauses, so copy these out of the Vercel project
settings (or your local `.env`) before you start.

| Variable | Goes to | Notes |
| --- | --- | --- |
| `DATABASE_URL` | API | Neon connection string, unchanged |
| `REDIS_URL` | API | must be reachable from the new host; Upstash free works |
| `JWT_SECRET_KEY` | API | the signing key |
| `JWT_SECRET` | frontend | same value as `JWT_SECRET_KEY` |
| `GUMROAD_PRODUCT_ID`, `GUMROAD_TEAM_PRODUCT_ID`, `GUMROAD_SELLER_ID`, `GUMROAD_PRODUCT_PERMALINK` | API | unchanged |
| `STRIPE_WEBHOOK_SECRET`, Stripe price ids | API | the webhook secret changes if you recreate the endpoint |
| `GEMINI_API_KEY`, `SENTRY_DSN` | API | unchanged |
| `BACKEND_URL` | frontend | new API URL, no trailing slash |
| `FRONTEND_URL`, `ALLOW_ORIGINS` | API | new frontend URL |

## 1b. Static studio (verified 2026-12-10)

The studio can run as a Render **static site**, which consumes no instance hours
(static sites count only against bandwidth and pipeline minutes). That matters
because 750 hours over 31 days is 24.19 a day: exactly one always-awake service.
Two services awake is 2.0x and cannot fit; one is fine.

What the dashboard needs for a static site built from this repo. The same
rules are checked in as `frontend/static-site.rules.json`, because these
settings used to live in `next.config.mjs` where a test could read them, and
the tests now read that file. If the dashboard and the file disagree, the file
is what the repo believes it deployed.

| Setting | Value |
| --- | --- |
| Build Command | `cd frontend && npm ci && npm run build` |
| Publish Directory | `frontend/out` |
| Rewrite rule | source `/api/*`, action **Rewrite**, destination `<API origin>/api/*` |
| Redirect rules | `/lapsim` -> `/lap-sim`, `/login` -> `/auth/login`, `/7dof` -> `/full-car`, `/alternative-to-msc-adams` -> `/` |
| Headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()` |
| Report link | source `/report/*`, action **Rewrite**, destination `<API origin>/api/v1/reports/*/preview` |

Why the rewrite works and a bare cross-origin API does not: `onrender.com` is on
the public suffix list, so the studio and the API are different *sites*. A
SameSite=Lax cookie set by the API would not be sent from the studio's origin,
and the double-submit `csrf_token` cookie would be unreadable. The rewrite keeps
one origin for the browser, so both work unchanged.

What the static studio gives up, and where it went:

- `/health` and `/ready`: no server to answer. The build now publishes
  `public/build-info.json` (commit, build time, backend origin) at
  `<origin>/build-info.json`, which is what a deploy check should read. The API
  keeps its own `/health`.
- The report page's server-rendered title and OpenGraph image: the API serves
  them. `/report/<token>` rewrites to `GET /api/v1/reports/<token>/preview`,
  which answers with the studio's own exported `/report` document with the
  report's real title, description and `og:image` written into the head and
  `window.__SL_REPORT_TOKEN__` set so the page hydrates for that token. There is
  no redirect: the address bar keeps reading `/report/<token>`. The head is read
  from the database per request, so a report issued a second ago previews with
  its own title (the old server component cached the fetch for 60 s). The image
  is `GET /api/v1/reports/<token>/og.png`, drawn with Pillow. Set
  `REPORT_PUBLIC_ORIGIN` on the API if a proxy rewrites the Host header, so the
  absolute `og:image` URL resolves.
- `middleware.ts`: a logged-out visitor sees the app shell and the client's 401
  handling sends them to login, instead of a 302 before render.

## 2. Frontend on Render (free, no card)

Render is the one host here that needs no card and no subscription. It is enough
for the Next server, and not enough for the solver.

1. Render, New, **Blueprint**, pick this repo. `render.yaml` creates
   `suspensionlab-studio` on the free plan with `rootDir: frontend`.
2. Render prompts for the two `sync: false` values: `BACKEND_URL` (the API
   origin) and `JWT_SECRET` (same as the API's `JWT_SECRET_KEY`).
3. Deploy. It builds with `npm ci && npm run build` and serves with
   `npx next start -p $PORT`.
4. Your new frontend URL is `https://suspensionlab-studio.onrender.com` unless
   the name is taken.

What the free plan means in practice: 0.1 CPU and 512 MB RAM, spin-down after 15
minutes without traffic, about a minute to wake with a loading page for the
visitor, 750 instance hours a month (a month is 720-744 hours, so the hour cap
is not what binds). The sleep costs a minute of latency on the first request
after a quiet spell. It does not touch the login cookie or the middleware: the
cookie lives in the browser and the middleware runs on every request, including
the one that wakes the service.

Do not put the API on this plan. scipy, numpy, pandas and FastAPI take roughly
200-300 MB before any solve, and at 0.1 CPU a three-second solve takes about
thirty seconds of wall time. It will answer `/health`; it will not serve real
solves.

The Next build uses a 4 GB heap flag in `package.json`. If the build runs out of
memory, the fix is a build with more memory or lowering that flag, not a code
change.

## 3. API on Cloud Run ($0 spend, card required)

This is the option that actually runs the solver without paying, provided a card
can be on file. Google requires a payment method at signup: "During the sign up,
you must provide a credit card or other payment method."

Free tier, request-based billing: 2 million requests, 360,000 GB-seconds of
memory and 180,000 vCPU-seconds of compute a month. On instance-based billing it
is 240,000 vCPU-seconds and 450,000 GiB-seconds. Inside those limits the bill is
$0; beyond them it is billed at the published rate. Scale to zero, so the first
request after idle pays a cold start of a few seconds.

```
gcloud run deploy suspensionlab-api \
  --source . \
  --region europe-west1 \
  --allow-unauthenticated \
  --memory 2Gi --cpu 2 \
  --set-env-vars FRONTEND_URL=...,ALLOW_ORIGINS=...,GIT_COMMIT=$(git rev-parse HEAD)
```

`GIT_COMMIT` is not optional if reports are to name their build. Cloud Build from
`--source` is not told which commit it is building and Hugging Face passes no build
arguments either, so without this the process has nothing to read and every report says
`Build commit UNSET`. The substitution is evaluated from the checkout being deployed, so
it names exactly the code going up. `/health` publishes the same value (`build.commit`),
and a report and `/health` are pinned to agree by `tests/test_wave67b_report_build_identity.py`.

The resolver reads the commit the image records at build time (`/app/BUILD_COMMIT`) first and
then GIT_COMMIT, RENDER_GIT_COMMIT, SOURCE_COMMIT, COMMIT_SHA and GITHUB_SHA. It does not read
VERCEL_GIT_COMMIT_SHA, and a value that is not a hex SHA is dropped from any of these variables
rather than printed in a report.

On a Hugging Face Space there is no equivalent build argument. Set the same variable in
Space, Settings, Variables at each push, or build the image in CI (which passes
`GIT_COMMIT=${{ github.sha }}`) and deploy that image instead of pushing the repo.

Then set the frontend's `BACKEND_URL` to the Cloud Run URL and redeploy the
frontend, because the rewrite reads that value at build time.

## 4. API on a Hugging Face Docker Space (needs PRO, about $9 a month)

Hugging Face used to allow this on free accounts. It no longer does. Their docs
change, merged 21 July 2026, states it plainly: "Creating Gradio and Docker
Spaces (anything that runs on compute, including CPU Basic) requires a paid
plan: PRO for personal accounts, Team or Enterprise for organizations." Free
accounts keep static Spaces, and accounts in good standing can host up to two
ZeroGPU Spaces.

The hardware would have been fine: CPU Basic is 2 vCPU and 16 GB, which runs the
solver comfortably, and image size was never the blocker (the API image is a few
GB with the compiled C++ core, well inside a Space's 50 GB disk).
The blocker is the subscription.

1. With a PRO account: huggingface.co, New Space, SDK **Docker**, Blank
   template, hardware **CPU Basic**.
2. Push this repository to the Space. The root `Dockerfile` is the API image, so
   the Space builds with no extra files:
   ```
   git remote add hf https://huggingface.co/spaces/<user>/<space>
   git push hf HEAD:main
   ```
3. Space, Settings, Variables and secrets: add the API variables from the table.
   Secrets for anything private.
4. The container listens on 7860 by default (the Dockerfile falls back to it
   when `$PORT` is unset), which is what a Docker Space expects.
5. When the build finishes, `https://<user>-<space>.hf.space/health` should
   answer. That origin is your new `BACKEND_URL`.

Free-tier hardware sleeps when unused and wakes on the next request, so the first
call after a quiet spell is slow. A public Space is visible to everyone; this
repo is already public.

## 5. Point the outside world at the new hosts

- Gumroad product, Ping URL: `https://<api-host>/api/v1/billing/gumroad/ping`
- Stripe, Developers, Webhooks, endpoint: `https://<api-host>/api/v1/billing/webhooks/stripe`
  (copy the new signing secret into `STRIPE_WEBHOOK_SECRET`)
- API `FRONTEND_URL` and `ALLOW_ORIGINS`: the Render URL (comma-separated list
  for more than one)
- Every link to `suspensionlab-studio.vercel.app` in the README, docs, portfolio,
  outreach emails and marketplace listings is now dead and cannot be redirected.

## 6. Verify

- `GET /health` and `GET /ready` on the API
- Load the studio, sign in, and confirm you land on a page rather than a login loop
- Run a kinematics solve and a handling solve
- Export a PDF report
- Check the license/tier banner shows the right plan
- Request a password reset and follow the emailed link (it uses `FRONTEND_URL`)
- Start a live run if you use the WebSocket path, to confirm the host proxies it

## What it costs, in one line each

- Render free: $0, no card, frontend only.
- Cloud Run: $0 inside the free tier, card required at signup, runs the solver.
- Hugging Face: about $9 a month for PRO, no card needed at signup, runs the
  solver.
- The old `vercel.app` URL is gone in every case. A domain is the only way to
  keep a stable address: about $10-13 a year for a `.com`, $30-60 for `.io`, or
  one free domain for the first year on a new Vercel Pro subscription.

## Worker count

`--workers` in the Dockerfile is the parallelism knob, not a speed knob. Each
worker is a separate Python process with its own scipy and numpy imports, so
memory and CPU burn scale linearly with it, and a single solve is no faster.
Two workers is master's existing value; on a 1-2 vCPU host, one is usually the
better setting, and raising it is never the fix for a page that feels slow.

## When something breaks

- Studio shows 502 or "Failed to fetch": `BACKEND_URL` is wrong, or the API is
  asleep. Hit `/health` directly.
- Sign-in loops or instant logouts: `JWT_SECRET` and `JWT_SECRET_KEY` differ.
- CORS errors in the console: `ALLOW_ORIGINS` is missing the frontend URL.
- Everyone gets 401 after the move: the API is up but the browser is calling the
  old host; check the built `NEXT_PUBLIC_API_URL` is empty so the proxy is used.

## Sources

- Render free-plan limits: https://render.com/docs/free
- Render compute plans, `free` is 0.1 CPU / 512 MB: https://render.com/docs/blueprint-spec
- Cloud Run pricing and free tier: https://cloud.google.com/run/pricing
- Google Cloud Free Tier, payment method at signup: https://cloud.google.com/free/docs/free-cloud-features
- Hugging Face Spaces, compute Spaces require a paid plan: https://huggingface.co/docs/hub/spaces-overview
- Hugging Face docs change that introduced it, merged 2026-07-21: https://github.com/huggingface/hub-docs/pull/2624
- Hugging Face PRO benefits: https://huggingface.co/pricing
- Vercel Hobby CPU allowance and pause: https://vercel.com/docs/plans/hobby
