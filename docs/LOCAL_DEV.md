# Running the stack locally to look at a page

Backend, on a scratch database:

    PYTHONPATH=src \
    DATABASE_URL="sqlite+aiosqlite:////tmp/sl_dev.db" \
    ENVIRONMENT=DEV SECRET_KEY=<32 random bytes> JWT_SECRET_KEY=<the same value> \
    SL_TEST_RELAX_FK=1 \
    python -m uvicorn suspensionlab.backend.api.main:app --host 127.0.0.1 --port 8000

Frontend: `cd frontend && npm run dev -- -p 3100`. `/api/*` is rewritten to `BACKEND_URL`,
which defaults to `http://127.0.0.1:8000`.

Two things that cost an hour each when they catch someone.

## Sign in and browse on the same hostname

The auth cookies are host-scoped. Signing in on `127.0.0.1` and then loading the page on
`localhost` (or the reverse) sends no cookies, so the page renders as a signed-out visitor and
looks like an auth or entitlement failure. Nothing is wrong with auth. Use the hostname you
signed in on for every request that has to carry the session.

## Getting a studio page past its plan gate

A studio page behind PRO or ENTERPRISE shows `PRO REQUIRED`, or `We could not confirm your plan
just now` when the entitlement check cannot answer, until the account's plan allows that studio.
On a throwaway local database the way through is:

1. Register on the local API with a corporate-looking domain. The validator refuses consumer
   domains and `.test`, so an address on something like `example-corp.com` is what it accepts.
2. Set that account's plan in the local sqlite file.
3. Sign in through the API, then carry the returned cookie jar into the browser.

That is local only: it changes a scratch database, not a gate, and not production.

## A stale scratch database

An old local sqlite file can be behind the current schema and fail at the first query with
`no such column: users.plan_source`. Start from a fresh file rather than migrating a scratch one.

## next dev rewrites tsconfig.json

Running `next dev` inside a worktree rewrites `frontend/tsconfig.json` (`jsx: react-jsx` to
`jsx: preserve`). It shows up as an unexplained one-line diff in the next commit. Check
`git status` before committing, or run the dev server in a worktree you are not committing from.
