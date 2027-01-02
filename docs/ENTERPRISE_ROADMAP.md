# SuspensionLab PRO — Enterprise Roadmap

Status as of 2026-08-23. This document maps the prioritised improvement
backlog against what is **already implemented**, so effort estimates apply
only to remaining work.

## 1. Improvement backlog — status

Legend: ✅ DONE · 🔶 PARTIAL · ⬜ TODO

| # | Improvement | Effort (remaining) | ROI | Status |
|---|-------------|--------------------|-----|--------|
| 1 | Motion-ratio contract fix | — | Extreme | ✅ DONE — MR = spring/wheel travel, k_w = k_s·MR² consistent everywhere |
| 2 | Remove false enterprise/F1 claims | — | High | ✅ DONE — ISO/ADAMS wording corrected; no F1-grade claims |
| 3 | JWT secret handling | — | Extreme | ✅ DONE — PROD fail-fast gate, key rotation, weak-secret rejection |
| 4 | Team creation/analytics | — | High | ✅ DONE — slug fix; team_id propagated through all job paths |
| 5 | Audit infrastructure | — | High | ✅ DONE — durable AuditLog + EngineeringAuditLog, team-scoped API |
| 6 | Secure public reports | — | High | ✅ DONE — server-side artifacts, SHA-256, HMAC-signed tokens, provenance labels |
| 7 | Move all compute to queue | ~3 days | Extreme | 🔶 PARTIAL — orchestrator + bounded pool + concurrency caps done; sensitivity/inline paths still bypass RQ for small runs |
| 8 | Physics V&V framework | ~2 weeks | Extreme | 🔶 PARTIAL — registry + runner + API live (6/6 cases); add commercial-solver & physical-test correlation cases |
| 9 | Proper damper model | — | Extreme | ✅ DONE — compression/rebound curves, validation, energy-equivalent linearisation |
| 10 | Kinematics engine | ~2 weeks | Extreme 🔥🔥🔥 | 🔶 PARTIAL — C++ NR solver live (camber/toe/RC/MR/scrub); missing anti-dive/squat, jacking, rocker/ARB geometry |
| 11 | Dynamic 3D roll center | 2–4 weeks | Very high 🔥🔥 | ⬜ TODO — RC-vs-travel exists; RC-vs-roll + 3D visualisation pending |
| 12 | Real tire model/calibration | 3–6 weeks | Extreme 🔥🔥🔥 | 🔶 PARTIAL — MF 5.2 + TIR parsing + thermal µ; no fitting/calibration pipeline |
| 13 | Telemetry ingestion/calibration | ~2 weeks | Extreme 🔥🔥🔥 | 🔶 PARTIAL — parse/QA/segment/compare pipeline + **Digital Setup Twin parameter identification live** (Welch PSD → SDOF acceleration-FRF NLLS fit; verified recovering f_n within 2.1% and ζ within 1.4% on noisy synthetic telemetry); multi-parameter/full-vehicle identification pending |
| 14 | Real lap-time engine | ~3 weeks | Extreme 🔥🔥🔥 | 🔶 PARTIAL — GGV QSS solver w/ aero, ERS, thermal; missing transients, diff, brake bias |
| 15 | Multiobjective optimization | — | Very high 🔥🔥 | ✅ DONE — Pareto frontier + constraint-driven lap-time optimizer |
| 16 | Aero map integration | ~2 weeks | Very high 🔥🔥🔥 | 🔶 PARTIAL — ride-height-dependent CL/CD map; no CFD/wind-correlation import |
| 17 | Vehicle/setup versioning | ~3 days | Very high 🔥🔥 | ✅ DONE — immutable RUN artifacts with version pinning + hashes |
| 18 | Setup comparison/diff | — | Very high 🔥🔥 | ✅ DONE — /runs/{a}/diff/{b} + what-changed headline |
| 19 | SSO + SCIM | — | High | ✅ DONE — OIDC auth-code flow (PKCE/JWKS); SCIM 2.0 CRUD |
| 20 | RBAC | ~1 week | High | 🔶 PARTIAL — plan gating + team roles (Owner/Admin/Viewer); per-resource permissions pending |
| 21 | Audit/provenance | — | High 🔥 | ✅ DONE — immutable artifacts + engineering audit ledger |
| 22 | Private/on-prem deployment | 2–4 weeks | Extreme 🔥🔥🔥 | 🔶 PARTIAL — Docker/K8s/Terraform exist; air-gapped packaging + license enforcement pending |
| 23 | Enterprise API/SDK | 2–3 weeks | Very high 🔥🔥 | 🔶 PARTIAL — API keys + OpenAPI docs; official SDK packages pending |
| 24 | AI engineer grounded in physics | — | Very high 🔥🔥 | ❌ REMOVED — deleted from the app on the owner's instruction (2026-12-08); setup tuning is the deterministic `/api/v1/optimize/auto-tune` |
| 25 | Layered decision UI | ~2 days | High | 🔶 PARTIAL — decision engine + DecisionPanel component; integrate across all result pages |
| 26 | **Digital Setup Twin** (#40) | ~4 weeks (to full vehicle) | Extreme 🔥🔥🔥 | 🔶 PARTIAL — VehicleTwin model, telemetry-driven parameter identification, calibration history, learning store (`/twins` API) live for the ride domain; extend to tire/aero/kinematics domains |
| 27 | **Vehicle-specific learning moat** (#41) | ongoing | Extreme 🔥🔥🔥 | 🔶 PARTIAL — CalibrationObservation ledger + aggregated learnings endpoint live; response-surface modelling over accumulated observations pending |
| 28 | **Setup Proposal workflow** (#50) | ~1 week (to full UX) | Extreme 🔥🔥🔥 | ✅ CORE DONE — twin params → candidate search → simulate → validate → immutable proposal with predicted effects + approve/reject/export lifecycle (`/twins/{id}/propose`) |
| 26 | **Digital Setup Twin** (#40) | ~4 weeks (to full vehicle) | Extreme 🔥🔥🔥 | 🔶 PARTIAL — VehicleTwin model, telemetry-driven parameter identification, calibration history, learning store (`/twins` API) live for the ride domain; extend to tire/aero/kinematics domains |
| 27 | **Vehicle-specific learning moat** (#41) | ongoing | Extreme 🔥🔥🔥 | 🔶 PARTIAL — CalibrationObservation ledger + aggregated learnings endpoint live; response-surface modelling over accumulated observations pending |

### Dated backlog

Items here are real defects or gaps that are deliberately kept out of the current release.
Each is dated the day it was opened and stays open until it is fixed or withdrawn, so a known
problem is never lost by being out of scope for a release.

| Ref | Opened | Item | Effort | Status |
|-----|--------|------|--------|--------|
| B-1 | 2026-12-09 | Production reports record `software_build: "UNSET"` | one file read plus two tests | 🟨 FIX IN THE TREE, NOT VERIFIED - resolved in code at `e0d37bf4`: the report and `/health` now read one resolver, and the API image records its own commit; no deployed report has been read since, so it is unverified in production |
| B-2 | 2026-12-09 | The audit plan gate admits PRO; the permission layer does not | one line, plus a product decision | ⬜ OPEN - decision needed |
| B-3 | 2026-12-09 | Release note to carry: outbox rows damaged by #449 still dead-letter as refused | none - wording only | ⬜ OPEN |
| B-4 | 2026-12-09 | The audit outbox has no worker, so its rows move only when a human flushes | one scheduled job | ⬜ OPEN - not built |
| B-5 | 2026-12-09 | Nothing reconciles issued artifacts against ledger rows | needs a definition first | ⬜ OPEN - question stated below |
| B-6 | 2026-12-09 | The audit export stops at 2000 rows and reports the file as the ledger | a product decision, then a declared cap or a streamed export | ⬜ OPEN - decision needed; until then the export names what it left out |
| B-7 | 2026-12-09 | Opening a studio page bills a monthly run: the landing page POSTs `/models/validity` on mount, behind `inline_compute_guard` | a router-level gate decision plus a per-route audit | ⬜ OPEN - measured on production 02:19-02:21Z |
| B-8 | 2026-12-09 | The serial suite never runs the live Postgres check: `tests/test_integration_e2e.py` rewrites `DATABASE_URL` to sqlite at import | one line in that module, plus a re-read of what it changes | ⬜ OPEN - named from the shard proof on 2026-12-09 |
| B-9 | 2026-12-09 | Two screens quote "ARB rate" in different units: /handling means a roll stiffness (Nm/rad), /setup-sensitivity means a rate at the wheel (kN/m) | a schema decision, then one canonical field per quantity | ⬜ OPEN - logged under Decision 6; the axis labels land now on both screens, the unification waits for after the release |
| B-10 | 2026-12-09 | The handling model caps total brake torque at 3,000 Nm (`handling_model.py:192`), so a 3 s full-brake test from 30 m/s can only reach about 7.3 m/s² and leaves 8.07 m/s | raise the cap, then re-certify every golden that depends on the braking path | ⬜ OPEN - logged under Decision 13; the cap is labelled a model cap in the report until then |
| B-11 | 2026-12-09 | A waking API is not distinguished from a cold start: the studio shows one sentence for both | frontend copy (landed in #517) plus one probe decision | 🟩 OBSERVED, REFRAMED - on a free instance the visitor never reaches the studio during a wake: they get Render's own hibernation page, which says the service is starting. The studio's sentence covers the already-loaded case. The fix landed in the wrong layer for the cold-start case, and the correct layer is the host. Dated 2027-01-02 |
| B-12 | 2026-12-12 | One share leaves two `shared_reports` rows behind: two tokens 0.3 s apart for the same run | not sized - one reproduction first | ⬜ OPEN - two tokens, identical provenance and artifact hash, both resolving; cause not investigated |

**B-1 - a report cannot be traced to the build that produced it.** The report path stamps
itself with `resolve_build_id()` (`src/suspensionlab/backend/services/build_id.py:10`), which
reads only the five environment names in `_ENV_CHAIN` - `GIT_COMMIT`,
`VERCEL_GIT_COMMIT_SHA`, `SOURCE_COMMIT`, `COMMIT_SHA`, `GITHUB_SHA` - and returns the literal
`"UNSET"` when none of them is set. Production sets none of them: `Dockerfile.backend` takes
`GIT_COMMIT` as a build ARG and promotes it to `ENV`, and nothing passes that ARG. So every
report written on production stores `software_build: "UNSET"`, the widened
`shared_reports.software_version` column is never exercised on the host that matters, and a
customer's report cannot be tied to the commit that made it.

The fix is to read the identity from the image rather than the environment. The root
`Dockerfile:86-91` already writes the commit to `/app/BUILD_COMMIT` in the same step that
writes `/app/BUILD_TIME`, and `physics/provenance.py` reads exactly that file for the solver's
build stamp. `resolve_build_id()` reads no file at all. So the change is:

1. `resolve_build_id()` reads `/app/BUILD_COMMIT` first, the way `get_build_stamp()` does,
   and only then falls back to `_ENV_CHAIN`.
2. `Dockerfile.backend` writes `/app/BUILD_COMMIT` from `RENDER_GIT_COMMIT` (or the
   `GIT_COMMIT` ARG) in the same step as `/app/BUILD_TIME`, so the API image carries the
   identity whichever Dockerfile the service is built from.
3. `RENDER_GIT_COMMIT` joins `_ENV_CHAIN` as the last line of defence, the name the studio's
   build script has always read.

Why this order, rather than just adding `RENDER_GIT_COMMIT` to the chain: an environment
variable is a property of the deploy, and it is exactly the thing that silently stopped being
set here. A file baked into the image travels with the code it identifies, so the report, the
solver's build stamp and the image all name the same commit by construction - and the next
deploy that forgets a variable cannot reproduce this class of bug. Adding the variable alone
fixes one instance of the bug; reading the image fixes the class.

`build_id.py` is not in `pre_phase4_3_hashes.json`, so no baseline re-certification is
involved.

**B-2 - the audit plan gate and the permission layer disagree about who owns the ledger.**
`POST /api/v1/audit/outbox/flush` and the rest of the audit surface call
`_require_enterprise()`, whose plan gate admits exactly `{"ENTERPRISE", "TEAM", "PRO"}`
(`api/routes/audit_routes.py:79-98`). The permission layer tells a different story:
`UserContext.model_post_init` grants `audit:read` from the plan only for `TEAM` and
`ENTERPRISE` (`security/auth.py:156-160`), with the comment "the audit ledger is sold with the
Team and Enterprise tiers", and `SOLO_PERMISSIONS` does not include it either
(`security/permissions.py:72-88`). A solo PRO account therefore passes the plan gate and fails
the permission gate, and the stricter gate is the one that is invisible in the route.
Trial is not the inconsistency: `can()` denies `audit:read` to trials explicitly and by
design (`security/auth.py:171-181`), and both gates refuse a trial, which is correct.

Either the ledger ships with PRO, in which case the plan-derived grant in `auth.py` and
`SOLO_PERMISSIONS` should say so, or it does not, in which case `PRO` should come out of
`_AUDIT_PLANS`. Which one is intended is a product decision, not a code question, so the row
stays open rather than picking a side.

**B-3 - release note to carry, not a defect to fix.** `#449` dead-lettered any refusal-gated
outbox row whose status was `FAILED`. Before `#458` separated the two writers, the flush also
wrote `FAILED` when a replay merely threw, so rows for reports and shares that really were
issued were dead-lettered as "refused ... never issued" and no audit row was ever written for
them. Those rows are still in the outbox, and nothing can now distinguish them from a genuine
refusal. If anyone asks whether the audit ledger is complete for a given window, the honest
answer is that a report or share issued while the audit write was failing between the two
merges may have no ledger row, and the outbox row that would have proved it was marked a
refusal.

**B-4 - the outbox has no worker.** `process_audit_outbox` is called from exactly one place:
`POST /api/v1/audit/outbox/flush` (`api/routes/audit_routes.py:288`). No scheduler, no worker
process and no beat job calls it, so a row written by the fail-safe sits in the outbox until a
person presses the button. Two consequences worth naming: a PENDING row can age indefinitely
while nothing in the product looks wrong, and a REFUSED row stays refused until someone
flushes it, which is why B-3's damaged rows are still there. A scheduled flush (or a worker
consuming the table) is the fix; it needs a decision about frequency and about whether the
flush should run per-database or per-tenant.

**B-5 - nothing reconciles issued artifacts against ledger rows.** The chain verifier proves
the rows it has are internally consistent; it cannot prove that every artifact that was issued
has a row. `#458`'s own status split makes the gap concrete: a refusal-gated event can end up
dead-lettered, which means an artifact was issued and no ledger row exists for it. The question
that has to be settled before any code is written is what counts as an issuance - a row in
`shared_reports`, a report row, an approval sign-off, all three - and what the reconciliation
should do when it finds a gap: report it, or refuse to call the ledger healthy. Until that is
answered, the attestation sentence on `GET /audit/verify` is the honest statement of the
limitation rather than a fix for it.

**B-6 - the export stops at 2000 rows and calls the result the whole ledger.**
`GET /api/v1/audit/export` builds its query, takes `.limit(2000)`, and then reports
`total_records` as the length of what came back (`api/routes/audit_routes.py:291-395`). On a
ledger of 2005 rows the response said `total_records: 2000` and
`chain_integrity: VERIFIED_VALID`, with no field anywhere saying five rows existed (probe:
2005 rows in the ledger, sequences 1-2000 exported, newest ledger sequence 2005). The chain was
valid over the rows it verified; the export never said which rows those were, and the one number
a reader takes for "the ledger" was the size of the file.

The tradeoff is not a code question. Removing the cap means streaming an unbounded response out
of one endpoint, with the memory and time that implies and no ceiling on what a customer can
pull; keeping it means the product has a limit nobody has declared, which a customer discovers by
counting. A declared cap with a paging story is the third option and the most work. Until one is
chosen, the export says what it left out: `rows_in_ledger`, `records_exported` and `truncated` in
the JSON body, the same three as `X-Audit-Rows-In-Ledger`, `X-Audit-Rows-Exported` and
`X-Audit-Truncated` on the CSV, and the CSV's per-row column renamed from `Chain Integrity` to
`Chain Integrity (scope)` so a filtered or truncated export names the scope it verified rather
than implying per-row provenance. `total_records` is gone from the export body and stays on
`GET /audit/verify`, where it means what it says.

**B-7 - a page view is billed as a run.** `model_validity_router` is mounted with
`Depends(inline_compute_guard)` (`api/main.py:323-324`), and that guard meters one monthly
simulation *on entry*, before the handler runs (`core/compute_governance.py:552-557` ->
`_meter_inline_solve` -> `meter_simulation` -> `usage_counters`). The studio landing page reaches
`POST /api/v1/models/validity` from a mount effect, so loading the front door costs a run with
nothing clicked. Measured on production 2026-12-09: `sims_used` 9 at 02:21:03Z -> 10 at
02:21:16Z, one page load.

What a load actually does, counted from the page's own resource entries on a cold load and on a
warm reload: 11 `/api/` requests, each URL exactly once. The aggregate is
`components/CommandCenterWorkspace.tsx:165-168`
(`useEffect(..., [vehicle.id, setup.id, simulation.activeRunId])` -> `refreshBackendData`, five
top-level calls), and `VehicleHealthApi.assessAggregateHealth` fans out again at
`lib/api_client.ts:1695-1706` to `models/validity`, `vnv/run`, `telemetry/stats` and, only with
an active run label, `getRunDecision`. Two of the 11 are on solver-gated routes and one of those
two bills on FREE: `models/validity` answers 200 and charges, `vnv/run` answers 403 from
`_require_enterprise` inside the handler so `solver_gate` never reaches its post-yield charge.
`GET /models/validity/meta` never fired in production, and `getValidityMeta`
(`lib/api_client.ts:1251`) has no caller in this tree, so it is dead code rather than a hidden
charge.

Two refusals behave differently and must not be conflated. A 402 spends the run it refuses:
`meter_simulation` records the increment first and compares against the quota second
(`core/compute_governance.py:408-411`), so being told you are out of runs costs a run and the
counter reads 51 while the message says 50/50. A 403 from `_require_enterprise` costs nothing,
because it is raised inside the handler and the gate's charge never runs. A 429 from the
concurrency lease costs nothing either: the lease refusal precedes the meter
(`core/inline_leases.py:192-197`).

What this costs is not the free quota. The account it was measured on is FREE
(`omarmomen685+sldrive`, `is_trial` false, no trial record, so the 50 it counts against is the
monthly quota, not a trial budget), but the charge is the same on every plan: a PRO customer
loading the home page burns a paid run for doing nothing, and on PRO or TRIAL the `vnv/run` the
same page fires would execute the whole V&V suite and bill a run for it on every load. FREE's
403 is the only reason that request is free today.

Stated risk, not measured: on a browser whose workspace context hydrates after mount, all three
dependencies change on one tick, the aggregate runs twice, and the first page load would spend
two runs instead of one. The count above comes from a browser that already had the workspace in
`localStorage`, so the deps did not change and the effect ran once. Measuring the fresh case
would spend runs on an account, so it is labelled rather than smoothed over.

The charge cannot be traced after the fact. `usage_counters` holds one integer per user-month
with no route, timestamp or run id, and the API's request log records the authenticated user as
`-` on the access lines, so a per-request record cannot explain a per-account counter. Between
02:00Z and 02:22Z on 2026-12-09 the log shows four `POST /models/validity` calls (402, 429, 200,
200), of which the 402 and the two 200s each bill one and the 429 bills nothing, while the
counter moved four units (6 -> 10) and already read 7 at 02:19:30Z. One unit is still
unexplained and stays that way, for the reason just given.

**B-8 - the sharded suite is more truthful than the serial one, and this is exactly where.**
The shard proof (#465) and the serial run (#464) agree on collection - 3825 nodeids, each
collected by exactly one shard - and on execution totals, 3827 executed either way. They do not
agree on one outcome: `tests/test_url.py::test_database_connection` skipped in the serial run
and passed in the sharded run.

The cause is neither the environment nor a difference between the two commits.
`tests/test_integration_e2e.py:2` sets `os.environ["DATABASE_URL"] =
"sqlite+aiosqlite:///./test.db"` at module import. A whole-suite serial run collects every
module into one process, so that assignment lands before `test_url` runs and rewrites the
Postgres URL the workflow set; the test then takes its second skip branch, "DATABASE_URL is not
configured for PostgreSQL", and the live `SELECT 1` never happens. In the sharded run
`test_url.py` is in shard 2 and `test_integration_e2e.py` is in shard 3, so the polluter is
never imported in the process that runs the check, the real URL survives, and the test connects
and asserts.

What that means for the claim worth making: the union proof covers collection, the serial run
covers execution, and on this one outcome the sharded side is the truthful one. Any future
statement that the serial run is the baseline has to carry that caveat. The same import-time
pollution is a latent hazard for every test that reads `DATABASE_URL` at run time, and
`.github/workflows/ci.yml` already carries a comment about it having made the drift checks
skip. Changing it changes what several tests do, so it belongs to a lane rather than to a
release-night edit.

Dated 2026-12-09. Named from #464 job 147954719452 line 5036 and #465's shard 2 JUnit
(artifact 16236361483).

**B-11 - a waking API and a cold start read the same on screen.** Three reads of
`https://suspensionlab-api-docker.onrender.com/ready` at 08:42:40Z, 08:42:47Z and 08:43:05Z on
2026-12-09 each returned HTTP 503, and nothing on screen tells a visitor whether that is a nap,
a deploy, a crash or a slow network. The two 503s that can reach a browser carry different
evidence: Render's edge answers with its own HTML page and `x-render-routing:
hibernate-pending-wake` while a free instance hibernates or wakes, and the API's own `/ready`
answers with a JSON body naming the dependency that is not ready (`api/main.py:474-545`). The
studio reads neither. Its backend health read maps any non-200 to `reachable: false` with the
status carried in a string (`frontend/lib/health.ts:39`), so the state arrives at the page as
one fact.

`#471` already took the wrong claim out of the sentence: "Check your connection and retry" is
now "No result came back from the server. It may still be starting up, so trying again in a few
seconds can work." (`frontend/lib/apiProblem.ts`), and the run, sensitivity and experiment
screens all use it. What is left is precision rather than honesty. The visitor is not told the
wrong thing, but is not told the true one either, and someone who reloads through a wake has no
way to know that the wait is ours and nearly over.

`#517` merged at `bc1a8e13` and is deployed, and the cold-start state has still not been
observed on production, so the waking sentence remains unproven there.

The waking copy itself is written and unit-tested and has never been seen rendered, so this row
is not closed by it. What a fix needs decided first is where the distinction comes from: probe
`/ready` before offering the retry, which costs one request per page load and is itself the
request that wakes a sleeping instance, or read the wake header and the 503 body the browser
already receives and say "starting up" from those. The second costs nothing, but a browser can
only read that header if the API exposes it through CORS (`Access-Control-Expose-Headers`),
which is worth checking before any copy depends on it. Dated 2026-12-09.

**Observed on production, 2027-01-02.** At 05:32:15 local the API had been hibernating since its
last request at about 05:02. A fresh browser session on `app.suspension-lab.workers.dev` returned
Render's own hibernation page, not the studio: `INCOMING HTTP REQUEST DETECTED`, `SERVICE WAKING
UP`, then a progress log through `ALLOCATING COMPUTE RESOURCES`, `PREPARING INSTANCE FOR
INITIALIZATION`, `STARTING THE INSTANCE`, `ENVIRONMENT VARIABLES INJECTED`, `FINALIZING STARTUP`,
`OPTIMIZING DEPLOYMENT`, `STEADY HANDS. CLEAN LOGS. YOUR APP IS ALMOST LIVE`, with `START BUILDING
ON RENDER TODAY` and `APPLICATION LOADING` on the page. Once the instance came up the studio
rendered normally on its own.

What that settles: on a free instance the visitor never reaches the studio during a wake, because
the studio's HTML is not served at all until the instance is already up. The distinction between a
nap and a crash is made by Render, and it is made correctly. The waking sentence the studio
carries can only appear in the different case where the page is already loaded and a later API
call fails, which is a real case and not this one. So the fix landed in the wrong layer for the
cold-start case: the layer that decides what a first visitor sees is the host, and the thirty
seconds of Render's page is the free plan doing what the free plan does. Moving it means running
the one service that must stay warm on a host that can also solve, not collapsing two services
into one on a 512 MB instance that cannot. Dated 2027-01-02.

**B-12 - one share can leave two rows behind.** On 2026-12-12 at 17:41:37Z the
`shared_reports` table gained two rows for one simulation run
(`8580f176-7e83-40a5-b2ec-33696df8e904`): tokens `461b4642-2bc7-40d9-b4f3-ec66bb5f8300` and
`6e3b8438-bbe2-405b-8447-cd487419f4b6`, created at 17:41:37.452871Z and 17:41:37.752551Z. Both
carry the same provenance (`server_executed_missing_references`) and the same artifact hash, and
both tokens resolve, so nothing is lost and no customer is blocked. What is not known is what
produced them: a double submit from the studio's share control, two clicks, or a client retry
after a slow response. Nothing beyond those two rows was examined.

One pointer for whoever reproduces it, from reading the two handlers while fixing the share
sentence (#691) rather than from this incident: `POST /reports/{id}/share` returns the stored
token (`report_routes.py`, `rep.token`), so two calls there cannot mint two tokens, while
`POST /reports/share` mints a fresh `uuid4()` per call (`share_routes.py:313`). Two tokens for one
run is consistent with two calls to the second route, and the run's row was written by the report
service rather than by that route, so the reproduction should start by watching which route the
studio's share control actually calls and whether it is called twice. Sized after that, not
before. Dated 2026-12-12.

## 2. Explicitly NOT building yet

Per strategy: no social collaboration, dashboard-widget bloat, excessive AI
chat, gamification, mobile app, simulation-type sprawl, or export-format
sprawl until the 🔥 items above close.

## 3. Target architecture

```
                    ┌─────────────────────┐
                    │     Next.js UI      │
                    │ Engineer Workspace  │
                    └──────────┬──────────┘
                               │ REST / WebSocket
                    ┌──────────▼──────────┐
                    │      FastAPI        │
                    │ API + Auth + RBAC   │
                    └──────────┬──────────┘
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
        PostgreSQL           Redis        Object Storage
        metadata             queue        results/data
              └────────────────┼────────────────┘
                               ▼
                       Compute Orchestrator   ← DONE (workers/orchestrator.py)
              ┌────────────────┼─────────────────┐
              ▼                ▼                 ▼
        Python Workers    C++ Physics       ML Surrogate   ← C++ kinematics live; ML surrogate TODO
              └────────────────┘
                       │
              ┌────────▼─────────┐
              │ Physics Engine   │  ← kinematics ✅ · suspension ✅ · tires 🔶
              │                  │    vehicle dynamics ✅ · aero 🔶 · lap sim 🔶
              └──────────────────┘
                       │
              Validation Engine    ← model validity ✅ · V&V suite 🔶
                       │
              Optimization Engine  ← Pareto + constraint-driven ✅
                       │
              Engineering Decision ← layered decision UI 🔶 · run artifacts ✅
```



## 4. Business model & positioning (Issues 47–49)

### Pricing tiers

| Tier | Price | Includes |
|------|-------|----------|
| Professional | $100–300/month | Engineers, students, consultants: core simulators, profiles, history |
| Motorsport Team | $10k–50k/year | Multi-user workspace, telemetry + twin calibration, optimization, API, reports |
| Enterprise / OEM | $50k–250k+/year | Private deployment, dedicated compute, SSO/SCIM/RBAC, audit, custom models, validation SLA |
| Custom engineering | $50k–500k/project | Vehicle/tire model calibration, telemetry and data-pipeline integration, solver integration, on-prem |

Deliberately **not** a "$49/month simulator" — that positioning is a race to the bottom.

### Honest pitch (the only one that works)

> SuspensionLab does not replace an F1 team's existing CAE ecosystem. It is a
> rapid vehicle-dynamics exploration, telemetry-correlation, optimization, and
> engineering-decision layer that sits on top of it.

What makes an engineer listen: *"Upload your telemetry and vehicle parameters.
SuspensionLab identifies where the model disagrees with reality, quantifies the
discrepancy, searches the feasible setup space, and produces a traceable
engineering recommendation."* — not "we have AI."

## 5. Phased execution status (Issue 51)

| Phase | Scope | Status |
|-------|-------|--------|
| **0 — Stop the bleeding** | Motion ratio, damper consistency, secrets, teams, audit, provenance, SSO/SCIM honesty, compute protection | ✅ DONE — trustworthy prototype |
| **1 — V&V engine** | Framework, regression suite, references, tolerances, versioning, hashes | ~70% — registry+runner+API live; commercial/physical correlation cases pending |
| **2 — Kinematics engine** | Hardpoints, NR solver, camber/toe/RC/MR, anti-geometry, 3D dynamic geometry | ~60% — C++/Eigen solver live; anti-geometry, jacking, rockers, 3D viz pending |
| **3 — Telemetry intelligence** | Ingestion, mapping, sync, segmentation, correlation, parameter identification, residuals | ~65% — full pipeline + Digital Twin identification live; residual analysis and multi-domain ID pending |
| **4 — Vehicle dynamics coupling** | Kinematics+tire+aero+suspension to load transfer to lap sim | ~55% — GGV QSS lap sim with aero+ERS+thermal; transient/diff/bias pending |
| **5 — Optimization** | DOE, Pareto, constraints, surrogates, uncertainty, robust | ~60% — Pareto + constraint-driven done; DOE/surrogates/UQ pending |
| **6 — Enterprise** | OIDC done, SCIM done, RBAC partial, audit done, artifacts done; private deploy / SDK / SLOs pending | ~70% |

## 6. Immediate next sprint (highest ROI)
1. **Close #7** — route remaining inline compute through the orchestrator.
2. **Kinematics completion (#10)** — anti-geometry, jacking, rockers.
3. **Decision panel integration (#25)** — mount `DecisionPanel` on every result page.
4. **V&V expansion (#8)** — add half-car/full-car analytical cases + first commercial-solver benchmark.
5. **RBAC (#20)** — resource-level permissions on runs/profiles within teams.
