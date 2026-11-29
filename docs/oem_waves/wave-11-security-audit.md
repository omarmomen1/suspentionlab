# Wave 11: security audit (in progress, first pass)

Method: in-process black-box scan of every OpenAPI route with no credentials (800+ method/path pairs, incl. unprefixed duplicates), static review of router mounts in `backend/api/main.py`, header/CORS/error probes. No production traffic.

## Findings (ranked)
| # | Sev | Finding | Proof | Status |
|---|---|---|---|---|
| 1 | Medium | `GET /telemetry/stats` and `/telemetry/replay/status` answered 200 with no credentials and take a caller-chosen `session_id`: ingestion/hub counters and replay state readable by anyone | scan: 200 anonymous | FIXED (verify_api_key), tests/test_wave11_security.py |
| 2 | Medium | `inline_compute_guard` referenced `HTTPException` without importing it. With Redis down, a metering 402/429 became NameError -> 500 | ruff F821, compute_governance.py | FIXED (Wave 10) |
| 3 | Low | `GET /docs/api-reference.pdf` rebuilds a PDF per request (~4.7 s CPU, anonymous). Blocked by `block_docs_middleware` when ENVIRONMENT is PROD or TRIAL; exposed in other envs | timing in scan | OPEN: cache + thread offload |
| 4 | Info | Stripe webhook and Gumroad ping return 500 (not 503) when their secret is unconfigured. Fail-closed, correct, status code is misleading | scan | OPEN |
| 5 | Info | `/trials/register` and `/trials/questions` are anonymous by design; `/trials/questions` hit 429 on the first request in the test client (limiter keyed on shared test IP) | scan | needs review of limiter key |

| 6 | High | SL-13 (my wave 4) was wrong: `requirements-lock.txt` pinned each dependency to the FLOOR of its range, labelled "exact pins for reproducible installs". The set was never installed, was not installable together (pydantic==2.0.0 conflicts), and pinned releases with published advisories: pyjwt 2.10.0 (24 advisories, fix 2.15), cryptography 42.0.0 (15, fix 49), python-multipart 0.0.9 (14, fix 0.0.31), jinja2 3.1.2 (10), streamlit 1.30.0 (6), lxml 4.9.0 (4), fastapi 0.100.0, pydantic 2.0.0, opentelemetry-api 1.20.0 | pip-audit on the lock; pip resolver error | FIXED: lock now records versions pip resolved (scripts/generate_requirements_lock.py rewrite, `--check` verifies the lock satisfies the requirement files). Resolved on Python 3.10 here (cryptography 45.0.7 still has 6 advisories, fix needs >=49/50 which needs Python 3.11); regenerate on 3.11 before release. |
| 7 | Info | Production serverless install (`backend_vercel/requirements.txt`) uses unpinned `>=` ranges, so deploys pick the newest releases (good for advisories, no reproducibility) | file review | OPEN: needs the real deploy Python to produce a tested pin set |
| 8 | High/decision | Frontend `npm audit --omit=dev`: 11 vulnerabilities (3 critical: next <=16.3 range, plotly.js 2.35-4.1, maplibre-gl; 5 high: @vercel/og, postcss, sharp, probe-image-size, source-map-js). Fixes for `next` are major bumps (16.x). The user decided to keep Next 14.2 | npm audit | OPEN: not changed; needs his call and a compiled frontend |

| 9 | Medium | Body cap bypass: `payload_size_limit_middleware` trusted `Content-Length` only. A chunked upload (no length header) of 15 MB reached the app past the 10 MB cap (memory pressure / DoS) | in-process chunked POST returned 422 from the handler, not 413 | FIXED: pure-ASGI `BodySizeLimitASGI` counts real bytes and answers 413; tests pin both the over-cap and small-chunked cases |
| 10 | Medium | `/parse-tir` accepted `nan` and `inf` tyre coefficients (parser is frozen physics, so fixed at the route): non-finite coefficients flow into simulation as silent bad numbers | parser returned pCy1=nan, pDy1=inf | FIXED at route (400), test added |
| 11 | Low/decision | Telemetry CSV parser accepts `nan` in channels (speed=nan). Real logs have dropouts, so rejecting may be wrong; downstream use must handle NaN | parser output | OPEN: report, no change |

Parser timing (hostile inputs, in-process): 5 MB single-line .tir 0.01 s, 500k-key .tir 0.29 s, 200k-row CSV 0.59 s, 10k-column CSV 0.04 s, 1e308 values and CSV formula cells parse without error (formula cells are stored as text, not executed; exporters must still escape them when writing CSV back out).

## Checked and fine
- 748 of ~800 route/method pairs return 401 with no credentials; all 200 answers are on the public-by-design list pinned by `test_no_unlisted_route_answers_anonymous_gets_200`.
- Hostile CORS preflight (Origin evil.example) is rejected with no Access-Control-Allow-Origin.
- API security headers present: CSP, HSTS (2y, preload), X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy.
- 60 MB body rejected with 413. Login failure returns a generic message. Path traversal in a profile id returns 404.
- No private keys, live Stripe keys, AWS keys or GitHub tokens found by pattern scan of tracked source.

## Not yet done (next pass)
IDOR/tenant scoping per resource route with two throwaway tenants (needs DB fixtures locally), .tir / telemetry CSV / FMU parser fuzzing, SSRF review of webhook and URL-taking routes, cookie flags and session fixation, rate limit coverage on auth routes, dependency CVEs (pip-audit / npm audit), audit-log hash chain integrity, error-leak review of 500 paths.

## Wave 12 follow-up (two-tenant, SSRF, id sweep)

12. **High, fixed: SCIM cross-organization access.** PUT/PATCH/DELETE of a user by id, group PATCH/DELETE by id, and group-member add looked users and groups up by id with no organization filter. A per-organization SCIM token could read or deprovision another organization's users if it knew the UUID. All lookups now go through `_org_scoped_user_query` / `_org_scoped_group_query` (global token keeps global scope; a context with no organization fails closed).
13. **High (truthfulness), fixed: fabricated approved decision.** `GET /decisions/reconstruct/{identifier}` returned a canned APPROVED Silverstone record with an invented approver, R2 0.941 and HMAC signature for any unknown identifier. Unknown or foreign ids are now 404. For real decisions, missing fields no longer fall back to invented values (R2, evidence score, governance gate, vehicle, model version, approver role).
14. **Medium, fixed: lineage reconstruct was unscoped.** `GET /decision-loop/reconstruct/{identifier}` resolved roots across all tenants and answered 200 `provenance_verified: true` for unknown ids. It now requires the caller to own the root (team or user), and unknown/foreign ids are 404. `/decision-loop/phase3k1/reconstruct/...` returns 404 instead of 500 when its case artifact is absent.
15. **SSRF review, no change needed:** outbound webhooks validate scheme, block loopback/private/link-local/metadata, pin the resolved IP, and refuse redirects; the SSRF bypass flag is refused in PROD. OIDC discovery/JWKS/token URLs derive from the admin-configured issuer, not request input. The Gemini calls use fixed hosts.
16. **Guard added:** `tests/test_wave12_route_sweep.py` calls every parametrised GET route in the OpenAPI schema with an id that belongs to nobody. It fails on any 5xx or any 200 carrying data.

Not yet done from the original list: auth rate-limit review on SAML/SCIM/trial endpoints, audit-log integrity review, FMU upload size/type checks beyond the existing allowlist. Frontend note: `frontend/lib/api_client.ts` consumers of `/decisions/reconstruct` now see 404 for unknown ids (frontend not compiled here).

## Wave 14 additions
17. SAML, SSO and SCIM routers had no rate limit (IdP callback / token brute force). Now `rate_limit_login` (SAML, SSO) and `rate_limit_auth` (SCIM, bulk-friendly), per IP. Test: `tests/test_wave14_sso_rate_limit.py`.
18. Solver-import file upload buffered the whole body before the 25 MB cap was checked. The read is now bounded (cap+1) and returns 413. (There is no FMU upload endpoint; FMU is export-only.)
19. `/docs/api-reference.pdf` rendered ~800 operations per anonymous request. Now cached per OpenAPI hash and rate limited. Test: `tests/test_wave14_upload_pdf.py`.
Open: telemetry CSV NaN/inf channel (parser file is frozen; route-level screen not yet written); audit-log integrity review.
Pre-existing: 11 failures in the phase7 / saml / scim suites are identical with and without these changes.

## Wave 17: audit-log integrity and telemetry NaN review
20. Telemetry NaN/inf/1e999 cells: `/telemetry/analyse` rejects the file with 422 REJECTED and a stated reason (NaN counted as missing data); `/channel-map-preview` answers 200 without parsing values. No 5xx and no NaN/Infinity tokens in any response (6 variants, `tests/test_wave14_telemetry_nan.py`). No route change needed; no frozen parser touched.
21. Audit log: `security/audit.py` already implements an RFC 8785 canonical SHA-256 hash chain with sequence numbers, a diagnostic verifier and a transactional outbox; `/audit` routes verify per team/user. FINDING (not changed): I found no trigger or privilege revoke in the alembic migrations that blocks UPDATE or DELETE on `audit_logs` (grep only; production grants not inspected), so a DB-privileged actor can rewrite rows and recompute the chain. Hash chaining detects partial edits, not a full rewrite. Recommended hardening, needs a migration and a deliberate run: a trigger raising on UPDATE/DELETE of audit_logs, and periodic anchoring of the chain head outside the database (e.g. signed daily head hash in object storage). Also `log_audit_event` (used for RATE_LIMIT_VIOLATION and similar) only writes to the log stream, not the chain.
