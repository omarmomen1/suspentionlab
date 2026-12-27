# Failure as a result: the sweep record

Read-only sweep of `omarmomen1/suspentionlab` at master `244a1ab` (8 Dec 2026), one shape:
**a failure that comes back looking like a result.**

Method: parsed every `.py` under `src/suspensionlab/{backend,physics,apexsim,analytics,validation,calibration,telemetry}`
with `ast` and pulled 97 returns inside except handlers, 165 silent handlers (pass or log-only)
with their enclosing function, and 190 assignments inside except handlers. Each candidate was
traced to the route, the response field, and the sentence or number the frontend renders.

Rows are ordered worst first, on one rule: **a fabricated diagnostic ranks above a fabricated
value**, because a wrong number can be noticed and a wrong verdict on the number cannot. That
is why the Fisher-matrix row and the track-closure row lead.

`Disposition` is one of:

- **fixed** - patch attached to the sweep; the patch file is named.
- **kept** - deliberately left as a fallback, with the reason.
- **open** - found, not fixed, with the reason.

PR numbers were filled on 8 Dec 2026, each checked against the PR's file list and, for merged ones, the squash commit on master (`b171d94d`). "Merged" means the squash commit is on master. "Open" means the PR exists and is not merged. Rows 9, 10, 11 and 17 have no PR. Every patch is a single commit on its own branch off `244a1ab`
and touches only the files its row names, so each can be reverted alone.

## Re-checked on master `cb7fcab`, 27 December 2026

This table was written on 8 December and the tree has moved a long way since. A disposition that
says a defect is still open when the code on master no longer contains it is its own kind of false
claim - it sends the next reader to fix something that is already fixed. Each row was re-read at
its code site on master `cb7fcab`; where the disposition below differs from the 8 December one, the
row says so and names what the code now does.

- **Fixed on master since the sweep** (the row's disposition is corrected below): rows 3, 6, 12, 13
  and 18. Row 18 is the one that changed class entirely - it was recorded as "a patch exists and
  the old condition is still on master", and the old condition is gone.
- **Still live on master, unchanged**: rows 1, 4 and 9. Rows 1 and 4 are carried by open PR #432,
  which is not merged; row 9 has no PR and its malformed-identifier half is still a 200.
- **Still kept deliberately, unchanged**: rows 10, 11 and 17 - the sentinels and the
  anti-enumeration sentence are as described (`pareto_optimizer.py:616-618`,
  `optimization_engine.py:977`).
- **Merged before the sweep was written**: rows 2, 5, 7, 8, 14, 15, 16, 19. Not re-verified here
  beyond their squash commits being on master, which they were at the time.

The sweep's shape is still the right one to audit against, but this document is a record of 8
December and not a work queue. The open defect queue lives in the todos, not here.

| # | Where | What the caller or user was told that was not true | Disposition |
|---|---|---|---|
| 1 | `physics/parameter_identification.py:689-698` | A singular Fisher matrix, the case that means the data cannot separate the parameters, was reported as every parameter **IDENTIFIABLE at +-5%**, with a 95% CI, a t-statistic and a confidence score computed from an invented standard error. | fixed in open PR #432, not merged - `0001-refuse-instead-of-inventing-singular-Fisher-not-comp.patch` (baseline re-certification, frozen set, authorised) |
| 2 | `backend/api/routes/lap_sim_routes.py:263-270` | A track map that could not be integrated came back with empty coordinates **and `closure_error_m: 0.0`**: the one signal that would have flagged the failure was the fabricated one. The web client then fell through to a substituted track and drew a loop this run did not produce. | fixed, merged in #443 (`71aa5c1a`) - `0001-lap-sim-a-track-map-that-could-not-be-drawn-is-not-a.patch` |
| 3 | `backend/services/report_service.py:761-770` | For an overdamped or unidentified coupled mode the solver returns `zeta = None`; the report printed a damping ratio from a 1-DOF formula that ignores the coupling, and a wheel-hop frequency of **11.20 Hz for every such car** because it is a literal. | **fixed on master** (re-checked 27 Dec 2026: `report_service.py:773-782` keeps `zeta_s = None` when the solver reports none and the report formats it conditionally at :935; no 11.20 Hz literal remains). Was: fixed in open PR #430, not merged. |
| 4 | `physics/kinematics_sensitivity.py:451-469` | Any solver failure, in all four branches, became **sensitivity 0.0** for every metric. The matrix renders 0 as the neutral grey "no effect" cell, so "this hardpoint does nothing" was reported where the truth was "this perturbation did not run". | fixed in open PR #432, not merged - `0001-refuse-instead-of-inventing-singular-Fisher-not-comp.patch` (same re-certification bundle) |
| 5 | `backend/api/routes/sensitivity.py:129-133` | A failed perturbed run was assigned the baseline KPIs, so the sensitivity came out exactly **0.0** and drew as no bar. The baseline failure raises 422; the perturbation failure was silent, and the user had paid for the simulations that failed. | fixed, merged in #436 (`d814b085`) - `0001-sensitivity-half-a-derivative-is-not-a-sensitivity.patch` |
| 6 | `backend/api/routes/share_routes.py:189-199` | When the report could not be hydrated the share was still created with `provenance: "verified"`, a valid HMAC, and `artifact_hash: None`, while the modal said the report was **"hash-sealed: the engine provenance and the artifact are recorded, so the file is provably unchanged"**. | **fixed on master** (re-checked 27 Dec 2026: `share_routes.py:267-272` runs the share's provenance through `reported_share_provenance(provenance, artifact_hash)`, with a comment naming exactly this fallback). Was: open - PR #445 (open, not merged). |
| 7 | `backend/core/compute_governance.py:293-331` | A failed usage read (Redis, then the durable counter) returned **0 used**, so a user who had spent the month's quota was shown "0/500" and an empty bar. The gate path raises 402, so this was the number the user plans around, not a revenue hole. | fixed, merged in #439 (`61138336`) - `0001-usage-meter-a-counter-that-cannot-be-read-is-not-zer.patch` |
| 8 | `backend/api/routes/telemetry_routes.py:359-361` | A failed session listing returned `[]`, merged with the on-disk list, and the panel said **"0 stored" and "No sessions yet. Upload a CSV to inspect every channel and QA row."** to an account whose sessions merely could not be read. | fixed, merged in #442 (`d9fbb0a6`) - `0001-telemetry-a-session-list-that-could-not-be-read-is-n.patch` |
| 9 | `backend/api/routes/parameter_trust_routes.py:2222-2240` | A nonexistent run, an unknown parameter and a malformed identifier all returned **200 UNASSESSED** with "No trust assessment or evidence exists yet for this parameter", so a typo read as an absence of evidence. | open - the malformed-identifier case should refuse; the unassessed-parameter case is a legitimate state and needs a different empty state, so it is a product decision |
| 10 | `physics/pareto_optimizer.py:609-620` | A failed candidate became **9999.0 mm travel, 9999.0 m/s2 acceleration** and, if it passed the constraints, appeared as an ordinary frontier row; nothing in the serialised row says the evaluation failed. | kept as a fallback - ranking last is intended and the constraint manager penalises it; whether a penalised row belongs in the response at all, rather than in a rejected count, is still open |
| 11 | `physics/optimization_engine.py:968-980` | A solver exception became **t_lap 999.0 s** in the metrics dict that travels with the candidate: a plausible-looking lap time for a lap that was never simulated. | kept as a fallback - `converged: False` drives a 10000 penalty so a failed point cannot win; the open question is whether the metrics dict should be empty on failure rather than carrying sentinel numbers |
| 12 | `backend/services/report_service.py:789-792` | When the VDV integral came back non-positive the report printed **"Vibration Dose Value"** computed as `rms * 1.4 * duration^0.25`: a fitted multiplier standing in for the ISO 2631 integral, on a report shown to other people. | **fixed on master** (re-checked 27 Dec 2026: `report_service.py:106-138` computes VDV as the ISO 2631-1 fourth-power integral `(∫a_w⁴dt)^(1/4)` and the report prints `NOT COMPUTED (no acceleration time history)` at :928-929 when it has no history, instead of the fitted `rms * 1.4 * duration^0.25`; :1045-1048 emits `comfort_weighting` as `Wk` or `UNWEIGHTED`, and :945 removes the `Wk-Weighted RMS Accel` key when the filter was not applied). Was: fixed in open PR #431, not merged. |
| 13 | `backend/services/report_service.py:778-784, 888` | A run with no Wk-weighted value had its unweighted RMS printed under the key **"Wk-Weighted RMS Accel"**, and the comfort band was graded from it; `comfort_weighting: "UNWEIGHTED"` was emitted and read by nothing. | **fixed on master** (same evidence as row 12: the key is dropped rather than relabelled, and the weighting is emitted at :1048). Was: fixed in open PR #431, not merged. |
| 14 | `backend/api/routes/jobs.py:272-301` | The worker cancel and the Redis cancel flag were both swallowed, the row was written CANCELLED, and the user was told **"Cancellation requested; worker notified."** while the worker kept solving and kept burning quota. | fixed, merged in #440 (`8991fdb8`) - `0001-jobs-report-whether-the-cancel-actually-reached-the-.patch` |
| 15 | `backend/api/routes/report_routes.py:603-625`, `backend/services/report_service.py:1264-1265`, `backend/api/routes/share_routes.py:301-302` | The audit write was swallowed in all three places, so an APPROVED, Ed25519-signed report, or a live public share link, could exist with **no audit row recording that it was ever issued**. | fixed, merged in #441 (`b171d94d`) - `0001-governance-an-artifact-whose-audit-record-cannot-be-.patch` |
| 16 | `backend/services/report_service.py:411-421, 354-360, 1046-1059` | An unparseable tenant id dropped the tenant condition entirely, so the lookup ran with **no tenant filter** and could return another tenant's run. | fixed, merged in #435 (`6aeb4d9a`) - `0001-report-an-unparseable-tenant-id-refuses-it-does-not-.patch` |
| 17 | `backend/api/routes/auth_routes.py:313-326` | A password-reset email that failed to send was indistinguishable from a nonexistent account: the user was told "If an account with that email exists, a reset link has been sent" and waited for mail that never came. | kept - the vague reply is correct anti-enumeration practice and must stay; the fix is to alert on the delivery failure, which is operational work outside this sweep |
| 18 | `backend/api/routes/optimize.py:379` | `/auto-tune` answered **"Converged in 300 iterations. Cost: 0.4200"** for a solve that hit maxiter and gave up, because `res.success or res.fun < 1e5` promoted any run whose loss was small. The threshold had no comment and appears only in the commit that introduced the route. | **fixed on master** (re-checked 27 Dec 2026: `optimize.py:406` decides on `res.success` alone; the `res.fun < 1e5` promotion is gone and a stopped search returns `status: failed, failure_type: not_converged` with the best point under its own names). Was: fixed in a patch only, no PR, old condition still on master. |
| 19 | `physics/optimizer.py`, `calibration/engine.py` (Auto-Tune search) | The travel penalty used inside the search to reject a candidate **escaped into the reported answer**: `best_loss` came back as the penalty floor, 1000000.0092129882, presented as the best fit of the set. | fixed, merged in #438 (`2edaeef8`) - `0001-auto-tune-a-rejected-candidate-is-not-a-loss-and-the.patch` (the penalty stays inside the search; it no longer reaches the result) |

Nineteen rows for eighteen findings: row 19 is the Auto-Tune rejected-candidate defect, which
is a separate patch from row 18 and is listed here so the document accounts for every patch
that exists. Rows 4 and 1 share one patch (both are in the frozen physics set and had to move
hash records together), and rows 12 and 13 share one patch (both are the report naming a number
by a filter that was not applied).

## Notes on the three that are kept rather than fixed

Row 10 and row 11 keep a sentinel because the penalty is what makes a failed candidate lose, and
removing it would let a failed point win a comparison. The defect is not the penalty, it is that
the sentinel is also the number a caller can render. If either is revisited, the shape to aim for
is an explicit `evaluation_failed` flag on the row and the sentinel confined to the ranking.

Row 17 keeps the sentence. Anti-enumeration beats a precise error here; the missing half is that
nobody is told when delivery fails.

## Two rows worth reading together

Rows 1 and 2 are the same failure at different layers: a diagnostic was produced that asserted
the healthy case. Row 1 invented a 5% standard error, which turned "the data cannot separate
these parameters" into "every parameter is well determined". Row 2 invented a closure error of
zero, which turned "there is no geometry" into "the loop closes perfectly". In both, the number
that would have raised the alarm was the number that was fabricated.

## Not covered here

The five known items on the user's own list were excluded from the sweep and are not rows.
Group 1 of the sweep, the legitimate handlers (JWT refusal, fail-closed auth, named backend
fallbacks, `FAILED` states returned as states), is recorded in the sweep message rather than
here, because a row that says "this one is fine" ages into a claim nobody re-checks.
