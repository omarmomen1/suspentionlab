# Wave 18: persistent run registry (DB MIGRATION)

**Merging this PR does not run the migration by itself, but deploying the new code without running it will make the new `/runs/records` and `/runs/budgets` routes fail. Run `alembic upgrade head` deliberately before or with the deploy.** Rollback: `alembic downgrade -1` (drops the two new tables and the stored records in them).

- Revision `c1d2e3f4a5b6` (down: `b1c2d3e4f5a1`). Additive: creates `apexsim_run_records` and `apexsim_budget_records`; no existing table is altered.
- Verified on local Postgres: `upgrade head` -> `downgrade -1` (tables gone, current back to `b1c2d3e4f5a1`) -> `upgrade head`.
- Routes (PRO, authenticated, tenant scoped by organization id, else user id): `POST /runs/records`, `GET /runs/records/{run_id}`, `POST /runs/budgets`, `GET /runs/budgets/{run_id}`. Insert-only: identical re-POST is a no-op, different content for the same run id is 409. GET recomputes the SHA-256 and reports `intact`.
- Alembic head-pin tests (phase7_1/2/3/4) listed only old heads, so they were already failing on the base; they now also accept `b1c2d3e4f5a1` and `c1d2e3f4a5b6`.
- Not done: the lap solver does not yet emit budget terms or sensitivity ids, so nothing writes records automatically. Callers supply them.
