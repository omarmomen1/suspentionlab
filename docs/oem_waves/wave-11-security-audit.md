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

## Checked and fine
- 748 of ~800 route/method pairs return 401 with no credentials; all 200 answers are on the public-by-design list pinned by `test_no_unlisted_route_answers_anonymous_gets_200`.
- Hostile CORS preflight (Origin evil.example) is rejected with no Access-Control-Allow-Origin.
- API security headers present: CSP, HSTS (2y, preload), X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy.
- 60 MB body rejected with 413. Login failure returns a generic message. Path traversal in a profile id returns 404.
- No private keys, live Stripe keys, AWS keys or GitHub tokens found by pattern scan of tracked source.

## Not yet done (next pass)
IDOR/tenant scoping per resource route with two throwaway tenants (needs DB fixtures locally), .tir / telemetry CSV / FMU parser fuzzing, SSRF review of webhook and URL-taking routes, cookie flags and session fixation, rate limit coverage on auth routes, dependency CVEs (pip-audit / npm audit), audit-log hash chain integrity, error-leak review of 500 paths.
