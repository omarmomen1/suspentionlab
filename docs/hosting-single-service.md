# Hosting on one free service

Written 9 December 2026. Branch `feat/single-service-hosting`.
**Nothing here is applied**: `render.yaml` still describes the two-service
deployment, no service was touched, nothing was deployed, nothing was spent, no
pull request is open.

Two free Render web services cannot both stay awake: Render grants **750 instance
hours per calendar month** and bills every hour a service is running. One service
awake around the clock is 744 hours. Two is 1488, and when the allowance runs out
Render suspends *all* free services until the 1st of the next month
([render.com/docs/free](https://render.com/docs/free), read 9 Dec 2026).

So: one service, serving the studio's static export and the API from the same
origin. That keeps the session cookie first-party (the reason the frontend is a
Next server today), and it is the only shape that fits the allowance.

## The address: `suspensionlab.onrender.com` (decided 9 December 2026)

A service's runtime cannot be changed in place, so the unified image needs a new
service, and a new service gets a new `onrender.com` name. A deleted `onrender.com`
name cannot be restored (Render support: "we can't restore the old url. The best
approach would be to use a Custom Domain",
[community.render.com](https://community.render.com/t/reusing-old-url/26327)). So
`suspensionlab-studio.onrender.com` cannot be carried onto the new service.

**Decided: yes.** `suspensionlab.onrender.com` is the app's address from switch day.
It is free on Render as of 9 December 2026
(`https://suspensionlab.onrender.com/` answers 404 from Render's edge, which means
no service is attached to the name). `suspendlab`, `suspensionlab-app` and
`suspensionlab-unified` are free too; `suspensionlab` is the one I would take.

What breaks if the answer is yes: any link he has already pasted somewhere stops
working when the old service is deleted. Checked on 9 December, so far that is
nothing public. No sent mail contains an `onrender.com` address (0 results for
`in:sent onrender.com`; the only `onrender.com` mail in the account is Render's own
marketing), the 48 cold emails sent on 7 December carry no app link, the Gumroad
product page carries no app link, and no report links exist outside the app. The
only place the old address is written down is `DEPLOY-FREE.md` and two scripts in
this repo.

If he would rather keep the old address working, the studio service gets a
redirect-only deploy (step 11), which costs 15 minutes of instance hours each time
a stale link is opened. A custom domain (~$10/year) is the durable answer and is
listed, not proposed: he has said he will not pay for hosting.

## What it costs

Three things get worse. Two of them cannot be removed, only stated.

1. **Both halves ship as one artifact.** A frontend change rebuilds and restarts the
   API with it, and the other way round. There is no way to deploy one half alone.
2. **A kernel-level kill of the process group takes everything.** If the OOM killer
   kills uvicorn, the pages die with it: no second service is left to serve a
   holding page, so the visitor gets Render's error page, not ours. Render restarts
   the container, and the first visitor after that waits out the cold start.
3. **The address changes**, unless he picks the redirect or a custom domain.

Smaller changes, all deliberate:

* `/api/og` (the dynamic share-card image) is gone in export builds. Share links
  preview a static card, `frontend/public/og/report-fallback.png`.
* `/report/<token>` renders in the browser instead of on the server. A valid link
  looks the same once loaded. An invalid one shows "Report not found" inside the
  page instead of an HTTP 404, and the preview card is the static one, not the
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
  `JWT_SECRET` on the studio today, so the guard is on there. The API's env calls
  the same secret `JWT_SECRET_KEY`. **The unified service must carry `JWT_SECRET`
  too**, or the guard silently turns off and logged-out visitors start seeing pages
  that bounce them today. `STATIC_GUARD=0|1` overrides either way.
  `tests/test_single_service_hosting.py` fails if the two route lists drift.

## The return journey

The free service still **spins down after 15 minutes without traffic** and takes
about a minute to come back. Measured on the studio service, twice, to the second:
last request 04:21:16 → "Shutting down" 04:36:16; 05:14:32 → 05:29:32. A visitor
who arrives cold waits about 57 seconds on Render's "Application loading" page
before the first real page. Collapsing two services into one does not change that.

Keeping it awake would fix it, and the window matters more than the idea:

| Kept awake | Hours a month | Left of 750 | Risk |
| --- | --- | --- | --- |
| 24/7 | 744 | 6 | One month with ~24 deploys, or a heavy day, crosses 750 and Render suspends every free service until the 1st |
| UK business hours, Mon–Fri 09:00–18:00 | ~213 | ~537 | None worth naming |
| Nothing (as today) | only when visited, ~9.2 h/day measured = ~285 | ~465 | None |

The business-hours figure is 23 weekdays in December × 9 h = 207 h, plus the
15-minute spin-down grace after each day's last ping (23 × 0.25 = 5.75 h). 537 hours
left is about 2,100 deploys at the 0.25 h a deploy costs when the service is asleep.

What it buys: pages are instant during the window and slow outside it. The window
can only cover one hemisphere's working day. UK 09:00–18:00 is 11:00–20:00 Cairo and
covers the UK shops; the same nine hours placed over US Pacific hours covers the US
shops (Radical Northwest, EV West, Crown Concepts, Team Stradale) instead. Same cost
either way.

**Decided 9 December 2026: no pinger for now.** The app has almost no visitors, so
keeping it warm would cost about 1,200 scheduled runs a month to shorten a wait
nobody is making. This is a post-switch option, not part of the switch.

**The trigger for turning one on is the first week with real visitors, not a date.**
When a reply turns into traffic and the cold start starts costing replies, the first
answer is a paid instance: $7 a month for 512 MB and less than one CPU
(render.com/pricing, read 9 December 2026), which removes the spin-down completely. A
pinger is the fallback if he will not pay, and then the choice is one of these four.

**GitHub Actions is out, measured rather than assumed.** This repo's own two
scheduled workflows are the evidence. `security.yml` (`0 6 * * 1`) has started
between 1 h 00 m and 12 h 46 m after its slot, twenty weeks out of twenty, median
about 7 h 30 m. `audit-evidence.yml` (`0 4 * * 1`): three out of three, 9 h 45 m to
10 h 38 m late. Not one run in twenty-three started inside the 15 minutes a warm
window needs, so a GitHub ping would let the service sleep through the whole window
it was meant to hold.

If one is ever turned on, the four routes, by what they cost him. The window is UK
business hours, Mon-Fri 09:00-18:00:

| Option | Account he owns | Cost | Verdict |
| --- | --- | --- | --- |
| A scheduled ping run by Instinct | none | about 1,000-1,250 short runs a month; holds only while the platform is up, and if it is down the app sleeps, which is no worse than today | smallest footprint, the one to use if it is ever turned on |
| Cloudflare Workers Cron Trigger | a Cloudflare account, plus a Worker to keep | free plan, no card, 5 cron triggers per account, `*/10 9-17 * * 1-5` in UTC | the only free third-party option that holds a window |
| UptimeRobot | an UptimeRobot account | free plan, but monitors run 24/7, so it cannot hold a window | not suitable |
| GitHub Actions `schedule` | none new, uses his existing account | about 1,175 minutes a month on the free allowance | measured unusable, above |

A health check does not keep it awake: the studio already has `healthCheckPath: /`
and still spun down twice, to the second, on 9 December.

## Switch day

Someone half asleep should be able to follow this. Each step is one action and one
check. Do not start until the merge queue is clear: a deploy in the middle of a wave
restarts the API under someone's solve.

1. **Check the guard on the host that is live now.**
   `curl -sI https://suspensionlab-studio.onrender.com/full-car | head -1`
   `307` → the guard is on; leave `STATIC_GUARD` unset in step 4.
   `200` → it is off there; set `STATIC_GUARD=0` in step 4 so the switch does not
   start bouncing visitors.
2. **Write down both services' environment variables.** Studio: `JWT_SECRET`,
   `BACKEND_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_STUDIO_MODE`,
   `NEXT_PUBLIC_GUMROAD_PRO_URL`, `NEXT_PUBLIC_GUMROAD_TEAM_URL`. API:
   `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET_KEY`, `FRONTEND_URL`, `ALLOW_ORIGINS`.
   `sync: false` values exist only in the dashboard, so this list is the only copy of
   the API's secrets. Keep it somewhere that is not a chat.
3. **Create the service.** Dashboard → New → Web Service → this repo → Docker →
   `Dockerfile.unified` → plan Free → the same region as the studio → health check
   path `/healthz` → name from the decision above.
4. **Fill in the environment.** Everything from step 2, plus `SERVE_STATIC_SITE=1`
   and `STATIC_SITE_DIR=/app/static`, plus `STATIC_GUARD=0` only if step 1 said the
   guard is off today. `BACKEND_URL` is not needed: the export has no rewrites and
   calls `/api` on its own origin.
5. **Deploy.** Change nothing on the studio or the API service.
6. **Check the probe.**
   `curl -s https://<new-name>.onrender.com/healthz` → 200 and
   `"checks":{"solver":"ok"}`. A 503 here means the image is wrong; stop, read the
   build log, and delete the new service. Nothing else has changed yet.
7. **Check the routes.** From a shell, on the new host:

   | Request | Expected |
   | --- | --- |
   | `/` | 200, the landing page |
   | `/pricing`, `/docs`, `/legal/privacy` | 200 |
   | `/full-car` with no cookie | 307 to `/auth/login?redirect=%2Ffull-car` |
   | `/lapsim` | 307 to `/lap-sim` |
   | `/7dof` | 307 to `/full-car` |
   | `/report/<a real token>` | 200 with a cookie, 307 without |
   | `/api/v1/health` | 200 JSON |
   | `/health`, `/ready` | 200 / 503 JSON from the API, not a page |
   | `/no-such-page` | 404 |

8. **Walk the journeys in a browser** on the new host: sign in; run one quarter-car
   solve; run one full-car solve; open a share link in a private window; open the
   pricing and legal pages; check the console is free of failed `/api` calls.
9. **Check a cold start.** Leave it 15 minutes untouched, then time the first page:
   about 57 seconds is the expected figure, and the page after it should be under
   2 seconds. If it never comes up, roll back.
10. **Retire the API service.** Delete `api-docker`. This is the half of the meter
    the work was for. The studio service stays for now.
11. **Decide the old address.** If it is "accept the new name": delete the studio
    service and update `DEPLOY-FREE.md` and the two scripts. If it is "keep it
    working": the studio service gets a redirect-only deploy; until it does, it still
    serves the real app against an API that is gone, which is worse for a stale link
    than a clean 404.
12. **The next morning:** `curl -s https://<new-name>/healthz`, one journey, and the
    Render dashboard's Free Instance Hours, compared with the ~9.2 h/day baseline.

## Rollback

**Before step 10** nothing is deleted, so rollback is: keep using the studio and
`api-docker`, delete the new service. The old deployment was never modified.

**After step 10** the API service is gone but not lost: recreate it from
`Dockerfile.backend` (unchanged, in the repo) with the variables from step 2, then
point the studio's `BACKEND_URL` at its new address and redeploy the studio. The
studio service itself is never modified, so it comes back exactly as it was. Budget
about 15 minutes, mostly build time.

## What was proven, and how

In a container-shaped copy of `frontend/`, on this branch:

* `NEXT_OUTPUT=export npm run build` after `deploy/prepare-export.sh`: **58 pages
  exported, 19 MB**, `/report/_/index.html` emitted as the one report shell,
  `/health`, `/ready` and `/api/og` absent. Compile 22 s, whole build 55 s on this
  machine; Render's builder is slower and is the number that matters on switch day.
* The exported tree served through `static_site.StaticStudio` with the guard on:
  `/` and `/pricing` 200; `/full-car`, `/garage` and `/report/<token>` 307 to
  `/auth/login?redirect=...` without a cookie and 200 with one; `/lapsim` 307 to
  `/lap-sim`; `/7dof` 307 to `/full-car`; `/api/v1/ping` passed straight through;
  hashed assets `immutable`; unknown paths 404 from the API.
* The standalone build still builds with `NEXT_OUTPUT` unset, and `/report/[token]`
  is still server-rendered there, so the live path is not regressed.
* `tests/test_single_service_hosting.py`: 14 tests. 13 run without the backend's
  dependencies and pass. The `/healthz` test needs the real solver import and runs in
  CI.

Not proven, because it would mean deploying: the Docker image build itself, the
512 MB instance running pages and solver together under load, and the cold start of
the unified service.
