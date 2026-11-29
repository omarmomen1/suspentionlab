# Readiness gates self-check (as of the wave 24 branch, Nov 29 2026)

Verdicts: MET, PARTLY, NOT MET. Evidence is in the repo or in CI on integration PR #14 (head wave 21). Gate wording is Main's, from the user's scope, plus the user's own item 8.

| # | Gate | Verdict | Evidence | What is missing |
|---|---|---|---|---|
| 1 | Credibility: every number backed, no open P0/P1, frozen physics untouched except approved re-cert | PARTLY | Fabricated approved-decision and zero-delta fixes (wave 11 findings 13, 14). Synthetic-telemetry refusal and `MIXED_ASSUMED` labels kept. Re-cert is PR #2 only (user approval, WhatsApp 7:56 AM Nov 29). Wave 15 to 24 services label every output and refuse to extrapolate. | Several tests fail on master itself (zero-delta label text, cockpit NO_VERDICT x6, CAE NOT_COMPARABLE, approval signature verify, phase3k1, phase7_5, SAML ACS). They predate my work and each needs a decision on intended behaviour or an env fix. Dead-code finding still open. |
| 2 | Security: harsh pass done, findings fixed or listed with proof; tenant isolation and parsers tested | PARTLY | `wave-11-security-audit.md` findings 1 to 21, route sweep test, tenant isolation tests, SAML/SSO/SCIM rate limits, bounded uploads, no raw exception text in 500s, hostile-payload test over every new route. | Open by decision: audit-log DB immutability (needs a migration and your call), npm audit with Next 14.2 kept, `requirements` pins need a 3.11 resolve, `secret_linter` flags 4 pre-existing `or` fallbacks in license_keys, saml, billing_routes. No external pen test. |
| 3 | CI honest and green, skips counted | PARTLY | PR #14 CI: lint/typecheck, Helm and frontend pass. Python tests: 17 failed, 2293 passed, 529 skipped (counted by the wave 8 gate). 13 of the 17 were re-run on master here and fail there too. One was mine (wave 14 PDF test, env pollution; fixed, reproduced both ways). 3 are not re-verified on master: 2 pareto timing tests (9.8 s vs a 5 s limit on the CI runner, optimizer code untouched by my waves) and the native `.so` test (binary not built in CI). | Green needs the base failures fixed or waived by you. Master's own CI never reached the unit tests (lint failed first). |
| 4 | ApexSim as flagship: what a serious lap sim does, top gap items built | PARTLY | Roadmap PDF. Built as wrappers: error-budget and run seal/verify, correlation verdict gate, pre-race brief, weekend plan, aero ride-height map, tire load sensitivity, stint and fuel. | The lap solver does not use the aero map, the tire curve or fuel yet (that changes numeric results and needs the frozen-physics procedure). No tire dataset, no driver model, no thermal model, no 625-point surrogate. |
| 5 | Engineer value: would an engineer or OEM team pay | PARTLY | Each wave has a one-line value case. Pre-race flow works end to end on `/prerace`. | No engineer has used it. Value is unproven until a team tries it. |
| 6 | Plan gates and pricing consistent (Free, Pro, Team, Enterprise), exports on right tiers | PARTLY | Wave 7 export tier alignment and tests. All new routes need PRO. Pricing page honest about checkout. | I did not re-audit the Team vs Enterprise naming across every page. Checkout needs your real Gumroad/Stripe config. |
| 7 | UI v2: dark, single lime accent, no orange, simple, bug-free | PARTLY | Contrast and focus fixes, status bar fix, honest header, `/prerace` screenshot. | No full-app pass for stray orange or visual bugs in this stack. Authenticated pages were not live-tested (no throwaway account). |
| 8 | Enterprise level, the number one app an engineer opens before a race | NOT MET | The pre-race workflow exists. | Needs real data in, speed and reliability under real use, saved sessions in the UI, and a team using it. |

## Cannot be proven by me alone
- Measured-vehicle validation (one logged car; spec gate G1 correlation 0.5 s or better).
- A real tire dataset and a real aero map.
- External penetration test.
- Production-only services (payments, email domain, real Postgres run of the migration in production).

## Clip
Not justified yet. The earliest honest point is when gates 1 to 3 are MET and one correlation run on real logged data exists.
