# Readiness gates self-check (updated at the wave 29 tip, Nov 29 2026, 8:40 PM)

Verdicts: MET, PARTLY, NOT MET. Evidence is in the repo or in CI on integration PR #27 (head wave 29). Gate wording is Main's, from the user's scope, plus the user's own item 8.

| # | Gate | Verdict | Evidence | What is missing |
|---|---|---|---|---|
| 1 | Credibility: every number backed, no open P0/P1, frozen physics untouched except approved re-cert | PARTLY | Fabricated approved-decision and zero-delta fixes (wave 11 findings 13, 14). Synthetic-telemetry refusal and `MIXED_ASSUMED` labels kept. Re-cert is PR #2 only (user approval, WhatsApp 7:56 AM Nov 29). Wave 15 to 24 services label every output and refuse to extrapolate. | The base-master test failures are fixed with root causes (wave 25 doc); where a test encoded the bug, the test was changed and called out. Dead-code finding still open. |
| 2 | Security: harsh pass done, findings fixed or listed with proof; tenant isolation and parsers tested | PARTLY | `wave-11-security-audit.md` findings 1 to 21, route sweep test, tenant isolation tests, SAML/SSO/SCIM rate limits, bounded uploads, no raw exception text in 500s, hostile-payload test over every new route. | Open by decision: audit-log DB immutability (needs a migration and your call), npm audit with Next 14.2 kept, `requirements` pins need a 3.11 resolve, No external pen test. |
| 3 | CI honest and green, skips counted | PARTLY | Integration PR #27 (waves 1-29), all jobs pass: Python 2337 passed, 528 skipped (counted, with reasons), 1 xfailed, 0 failed; lint/typecheck, Helm and frontend pass. First run had 17 failures: 13 were base failures fixed in wave 25 with root causes, 1 was mine, 3 env/timing-bound handled in wave 26 (CI builds the native extension, pareto limit 10 s marked slow, both reversible judgment calls). | The one xfail is a real open finding: native `kinematics_core` gives 0.00 deg static camber where the Python reference gives -1.20 deg (wave 29, frozen area, needs your decision). Master's own CI still never reaches the unit tests. |
| 4 | ApexSim as flagship: what a serious lap sim does, top gap items built | PARTLY | Roadmap PDF. Built as wrappers: error-budget and run seal/verify, correlation verdict gate, pre-race brief, weekend plan, stint and fuel. Wave 27 (#24): the lap engine accepts an optional ride-height aero map (golden gate bit-identical, out-of-map refused). Wave 28 (#25): the older aero-map and tire endpoints are labelled standalone calculators. The engine already has a Magic Formula tire with load sensitivity (`PUBLISHED_REF`). | No real aero map exists in the repo, so the aero-map path is a mechanism without data. Fuel and stint are not in the solver. No tire dataset beyond the published reference, no driver model, no thermal model, no 625-point surrogate. |
| 5 | Engineer value: would an engineer or OEM team pay | PARTLY | Each wave has a one-line value case. Pre-race flow works end to end on `/prerace`. | No engineer has used it. Value is unproven until a team tries it. |
| 6 | Plan gates and pricing consistent (Free, Pro, Team, Enterprise), exports on right tiers | PARTLY | Wave 7 export tier alignment and tests. All new routes need PRO. Pricing page honest about checkout. | I did not re-audit the Team vs Enterprise naming across every page. Checkout needs your real Gumroad/Stripe config. |
| 7 | UI v2: dark, single lime accent, no orange, simple, bug-free | PARTLY | Contrast and focus fixes, status bar fix, honest header, `/prerace` screenshot. | No full-app pass for stray orange or visual bugs in this stack. Authenticated pages were not live-tested (no throwaway account). |
| 8 | Enterprise level, the number one app an engineer opens before a race | NOT MET | The pre-race workflow exists. | Needs real data in, speed and reliability under real use, saved sessions in the UI, and a team using it. |

## Cannot be proven by me alone
- Measured-vehicle validation (one logged car; spec gate G1 correlation 0.5 s or better).
- A real tire dataset and a real aero map. The native-vs-Python camber mismatch needs your decision.
- External penetration test.
- Production-only services (payments, email domain, real Postgres run of the migration in production).

## Clip
Not justified yet. The earliest honest point is when gates 1 to 3 are MET and one correlation run on real logged data exists.
