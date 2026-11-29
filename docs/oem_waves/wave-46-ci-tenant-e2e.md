# Wave 46: CI fixes found in the first run on integration PR #45

CI and script changes, one small non-physics backend seed fix. No frozen files.

| Job | Cause | Kind | Fix |
|---|---|---|---|
| Build wheels (ubuntu) | `find_package(GTest)` fails: libgtest-dev not installed in the CTest step | Environment | install `libgtest-dev` in that step |
| Tenant isolation canary and red team | Harness seed inserts `teams` (owner_id FK to users) before the user exists; Postgres enforces it, SQLite does not. The red team also used a 38-char share token for a VARCHAR(36) column | Harness bugs, found only on Postgres | insert org and user, flush, then team, then link the user; token prefix shortened |
| E2E smoke (4 tests) | `seed.py` has the same ordering bug: the demo team is flushed with an owner id that does not exist yet, so on Postgres seeding fails (logged as a warning) and `james@company.com` is never created, so sign-in is rejected | Real bug in dev seeding (DEV only, never PROD) | create the owner first, then the team |

Reproduced against a local Postgres: before the fix both tenant harnesses crashed during seeding and sign-in returned 401; after it the canary harness passes 30/30 with 0 leaks, the red team reports zero leaks across 18 canaries, and sign-in returns 200.

This is not a tenant isolation breach: both harnesses crashed before running any probe. The same seed code is on master, so the same crash applies there on Postgres (source compared, not run).
