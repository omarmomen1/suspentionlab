# Hosting on one free service

Written 9 December 2026. Branch `feat/single-service-hosting`. **Nothing here is
applied**: `render.yaml` still describes the two-service deployment, no service
was touched, nothing was deployed, nothing was spent.

Two free Render web services cannot both stay awake: Render grants **750 instance
hours per calendar month** and bills every hour a service is running. One service
awake around the clock is 744 hours. Two is 1488, and when the allowance runs out
Render suspends *all* free services until the 1st of the next month
([render.com/docs/free](https://render.com/docs/free), read 9 Dec 2026).

So: one service, serving the studio's static export and the API from the same
origin. That keeps the session cookie first-party (the reason the frontend is a
Next server today), and it is the only shape that fits the allowance.

## What it costs

Three things get worse. Two of them cannot be removed, only stated.

1. **Both halves ship as one artifact.** A frontend change rebuilds and restarts
   the API with it, and the other way round. There is no way to deploy one half
   alone.
2. **A kernel-level kill of the process group takes everything.** If the OOM
   killer kills uvicorn, the pages die with it: there is no second service left to
   serve a holding page, so the visitor gets Render's error page, not ours. Render
   restarts the container, and the first visitor after that waits out the cold
   start.
3. **The URL changes.** See "The URL" below. This is the one that needs a decision.

Smaller changes, all deliberate:

* `/api/og` (the dynamic share-card image) is gone in export builds. Share links
  preview a static card, `frontend/public/og/report-fallback.png`.
* `/report/<token>` is rendered in the browser instead of on the server. A valid
  link looks the same once loaded. An invalid one shows "Report not found" inside
  the page instead of an HTTP 404, and the preview card is the static one, not the
  report's title.
* The studio's own `/health` and `/ready` routes go with the Next server. The same
  paths, with the same meanings, are answered by the API on the same origin.
  `/healthz` is new: it is what Render's health check points at, and it answers 200
  only when the process is up **and** the solver package imports. It does not run a
  solve, so a solver that dies inside a live process after import is not caught by
  the probe (the request that needs it fails).
* **The route guard** moves from `frontend/middleware.ts` to
  `src/suspensionlab/backend/api/static_site.py`, list for list, including the
  fail-safe: the guard runs only when `JWT_SECRET` is set. `render.yaml` sets
  `JWT_SECRET` on the studio service today, so the guard is on there. The API's env
  calls the same secret `JWT_SECRET_KEY`; **the unified service must also carry
  `JWT_SECRET`**, or the guard silently turns off and logged-out visitors start
  seeing pages that used to bounce them. `STATIC_GUARD=0|1` overrides either way.
  `tests/test_single_service_hosting.py` fails if the two route lists drift.

## The URL

This is the part that needs the owner's decision, and it is not something I can
work around:

* **A service's runtime cannot be changed in place.** A Node service cannot become
  a Docker service; Render rejects it, and every migration is a new service
  alongside the old one
  ([migration paths](https://render.com/tutorials/web-service-vs-static-site/migration-paths)).
  The studio is `runtime: node` today, so the unified image needs a new service,
  and a new service gets a new `onrender.com` name.
* **A deleted `onrender.com` name is not recoverable.** Render support, on exactly
  this: "we can't restore the old url. The best approach would be to use a Custom
  Domain"
  ([community.render.com](https://community.render.com/t/reusing-old-url/26327)).

So `suspensionlab-studio.onrender.com` cannot be moved onto the new service. Three
ways out, his call:

| Option | What it means | Cost |
| --- | --- | --- |
| Accept the new name | The new service is the app from switch day. Old links (prospect emails, share links, anything already sent) stop working when the old service is deleted. | none |
| Keep the old service as a redirect | Old links keep working: the studio service deploys a build that redirects every path to the new host. Until that deploy it still serves the real app on the old URL, with an API that no longer exists behind it. | 15 minutes of instance-hours each time a stale link is opened |
| Custom domain | Links stop depending on Render's naming. | ~$10/year. He has said he will not pay for hosting, so this is listed, not proposed. |

## What it does not fix

The free service still **spins down after 15 minutes without traffic** and takes
about a minute to come back. Measured on the studio service, twice, to the second:
last request 04:21:16 → "Shutting down" 04:36:16; 05:14:32 → 05:29:32. A visitor
who arrives cold waits about 57 seconds on Render's "Application loading" page
before the first real page. Collapsing two services into one does not change that.

The one free arrangement that does survive a paying customer returning after a day
is one service **kept awake** by a free external ping every 5 minutes: 744 hours of
the 750, so 6 hours a month for deploys and restarts. UptimeRobot's free plan
(50 monitors, 5-minute checks, no card) does this
([uptimerobot.com/pricing](https://uptimerobot.com/pricing/), read 9 Dec 2026).
The risk is the margin: one month with more than about 24 deploys, or a day of heavy
traffic on top, crosses 750 and Render suspends everything until the 1st. A pinger
also needs his word, because it changes how the app is kept alive and because it
means the hours are always being spent.

At the rate measured since the 1st (75.47 hours by 05:40 on 9 December, about
9.2 hours a day) a month uses roughly 285 of the 750 hours. The allowance is not
today's binding constraint; the collapse matters for the worst case, not the
average.

## Switch day, in order

Everything below is a dashboard action. Nothing runs from this branch until it is
merged, and nothing here is merged.

0. **Write down both services' environment variables first.** Studio: `JWT_SECRET`,
   `BACKEND_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_STUDIO_MODE`,
   `NEXT_PUBLIC_GUMROAD_PRO_URL`, `NEXT_PUBLIC_GUMROAD_TEAM_URL`. API: `DATABASE_URL`,
   `REDIS_URL`, `JWT_SECRET_KEY`, `FRONTEND_URL`, `ALLOW_ORIGINS`, and anything else
   the dashboard holds that `render.yaml` does not (`sync: false` values are only in
   the dashboard). These are the only copy of the API's secrets.
1. Check the guard on the host that is live now:
   `curl -sI https://suspensionlab-studio.onrender.com/full-car | head -1`
   `307` means the guard is on (leave `STATIC_GUARD` unset). `200` means it is off
   there; set `STATIC_GUARD=0` on the new service so the switch does not start
   bouncing visitors.
2. New → Web Service → this repo → Docker → `Dockerfile.unified`, plan Free, the
   same region as the studio, health check `/healthz`. Name it `suspensionlab-unified`.
3. Add every variable from step 0, plus `SERVE_STATIC_SITE=1` and
   `STATIC_SITE_DIR=/app/static`. `BACKEND_URL` is not needed: the export has no
   rewrites and calls `/api` on its own origin.
4. Deploy. It is healthy when `https://<new>.onrender.com/healthz` answers 200 and
   its body says the solver check is ok.
5. Walk the journeys on the new host before touching anything else: sign in, one
   quarter-car solve, one full-car solve, a share link in a private window, the
   legal and pricing pages, and one cold start (wait 15 minutes, then time the first
   page).
6. Only then: delete the `api-docker` service. That is the half of the meter this
   was for. The studio service stays until the URL decision above is made.
7. If the URL decision is "keep the old name working", the studio service needs a
   redirect-only deploy. Until it gets one it still serves the real app against an
   API that is gone, which is worse for a stale link than a clean 404.

## Rollback

Until step 6 nothing is deleted, so rollback is "keep using the studio and
api-docker; delete the new service". After step 6, rollback is re-creating the API
from `Dockerfile.backend` (it is in the repo, unchanged) with the variables from
step 0, pointing the studio's `BACKEND_URL` at it again. The studio service is
never modified, so it comes back exactly as it was.

## What was proven, and how

On this branch, in a container-shaped copy of `frontend/`:

* `NEXT_OUTPUT=export npm run build` after `deploy/prepare-export.sh`: **58 pages
  exported, 19 MB**, `/report/_/index.html` emitted as the one report shell,
  `/health`, `/ready` and `/api/og` absent. Compile 22 s, whole build 55 s on this
  machine; Render's builder is slower and is the number that matters on switch day.
* The exported tree served through `static_site.StaticStudio` with the guard on:
  `/` and `/pricing` 200; `/full-car`, `/garage` and `/report/<token>` 307 to
  `/auth/login?redirect=...` without a cookie and 200 with one; `/lapsim` 307 to
  `/lap-sim`; `/7dof` 307 to `/full-car`; `/api/v1/ping` passed straight through;
  hashed assets `immutable`; unknown paths 404 from the API.
* `tests/test_single_service_hosting.py`: 14 tests. 13 run without the backend's
  dependencies and pass. The `/healthz` test needs the real solver import and runs
  in CI.

Not proven, because it would mean deploying: the Docker image build itself, the
512 MB instance running pages and solver together under load, and the cold start of
the unified service.
