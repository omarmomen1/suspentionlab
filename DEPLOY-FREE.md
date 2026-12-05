# Running SuspensionLab on free hosts

A Hobby Vercel team gets 4 CPU-hours a month and, once it goes over, the whole
team is paused and stays paused until support lifts it or the team moves to Pro.
This is the free way out: keep the app exactly as it is, run the frontend on
Render's free plan, and run the Python API on a free container host.

Nothing in the app changes. The only code edits on this branch are the port
handling in the Dockerfiles plus `PORT=8000` pins in docker-compose and the Helm
chart so those two keep behaving as before.

- Frontend: Next.js server, Render free plan. Keeps `middleware.ts` and the
  `/api/*` rewrite proxy, which is what keeps the login cookie first-party.
- API: FastAPI container from `Dockerfile.backend`, on a Hugging Face Docker
  Space (2 vCPU / 16 GB, free) or Cloud Run (free tier, needs a card).
- Unchanged: Neon Postgres, Redis, Gumroad, Stripe, Sentry, Gemini.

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

## 2. API on a Hugging Face Space (free, no card)

1. huggingface.co, New Space, SDK **Docker**, Blank template, hardware **CPU
   Basic (free)**.
2. Push this repository to the Space. The root `Dockerfile` is the API image, so
   the Space builds with no extra files:
   ```
   git remote add hf https://huggingface.co/spaces/<user>/<space>
   git push hf HEAD:main
   ```
3. Space, Settings, Variables and secrets: add the API variables from the table.
   Secrets for anything private.
4. The container listens on 7860 by default (the Dockerfile falls back to it when
   `$PORT` is unset), which is what a Docker Space expects. No port setting
   needed.
5. When the build finishes, `https://<user>-<space>.hf.space/health` should
   answer. That origin is your new `BACKEND_URL`.

Free hardware goes to sleep when unused and wakes on the next request, so the
first call after a quiet spell is slow. The Space repo is public on the free
tier; this repo is already public.

## 3. Frontend on Render (free, no card)

1. Render, New, **Blueprint**, pick this repo. `render.yaml` creates
   `suspensionlab-studio` on the free plan with `rootDir: frontend`.
2. Render prompts for the two `sync: false` values: `BACKEND_URL` (the Space
   origin) and `JWT_SECRET` (same as the API's `JWT_SECRET_KEY`).
3. Deploy. It builds with `npm ci && npm run build` and serves with
   `npx next start -p $PORT`.
4. Your new frontend URL is `https://suspensionlab-studio.onrender.com` unless
   the name is taken.

Free web services spin down after 15 minutes without traffic and take about a
minute to wake (the visitor sees a loading page). 750 instance hours a month.
512 MB RAM. The Next build uses a 4 GB heap flag in `package.json`; if the build
runs out of memory, the fix is a build with more memory or lowering that flag,
not a code change.

## 4. Point the outside world at the new hosts

- Gumroad product, Ping URL: `https://<api-host>/api/v1/billing/gumroad/ping`
- Stripe, Developers, Webhooks, endpoint: `https://<api-host>/api/v1/billing/webhooks/stripe`
  (copy the new signing secret into `STRIPE_WEBHOOK_SECRET`)
- API `FRONTEND_URL` and `ALLOW_ORIGINS`: the Render URL (comma-separated list
  for more than one)
- Every link to `suspensionlab-studio.vercel.app` in the README, docs, portfolio,
  outreach emails and marketplace listings is now dead and cannot be redirected.

## 5. Verify

- `GET /health` and `GET /ready` on the API
- Load the studio, sign in, and confirm you land on a page rather than a login loop
- Run a kinematics solve and a handling solve
- Export a PDF report
- Check the license/tier banner shows the right plan
- Request a password reset and follow the emailed link (it uses `FRONTEND_URL`)
- Start a live run if you use the WebSocket path, to confirm the host proxies it

## What it costs

Nothing, on Render free plus HF CPU Basic. No card for either. The old
`vercel.app` URL is gone either way. A domain is the only way to keep a stable
address: about $10-13 a year for a `.com`, $30-60 for `.io`.

## Alternative: API on Cloud Run (card on file, $0 inside the free tier)

240,000 vCPU-seconds and 450,000 GiB-seconds a month, reset monthly, which is
roughly 66 vCPU-hours, about 16x the Vercel allowance. Scale to zero, so the
first request after idle is slow.

```
gcloud run deploy suspensionlab-api \
  --source . \
  --region europe-west1 \
  --allow-unauthenticated \
  --memory 2Gi --cpu 2 \
  --set-env-vars FRONTEND_URL=...,ALLOW_ORIGINS=...
```

Then set the frontend's `BACKEND_URL` to the Cloud Run URL and redeploy the
frontend, because the rewrite reads that value at build time.

## Worker count

`--workers` in the Dockerfile is the parallelism knob, not a speed knob. Each
worker is a separate Python process with its own scipy and numpy imports, so
memory and CPU burn scale linearly with it, and a single solve is no faster.
Two workers is master's existing value; on a 1-2 vCPU free host, one is usually
the better setting, and raising it is never the fix for a page that feels slow.

## When something breaks

- Studio shows 502 or "Failed to fetch": `BACKEND_URL` is wrong, or the API is
  asleep. Hit `/health` directly.
- Sign-in loops or instant logouts: `JWT_SECRET` and `JWT_SECRET_KEY` differ.
- CORS errors in the console: `ALLOW_ORIGINS` is missing the frontend URL.
- Everyone gets 401 after the move: the API is up but the browser is calling the
  old host; check the built `NEXT_PUBLIC_API_URL` is empty so the proxy is used.
