# OEM wave 6 — code re-audit findings (branch `oem-wave-6-hardening`)

Chained off `oem-wave-5-commerce-ux-legal`. This branch exists because the
re-audit read the code again instead of trusting the wave notes, and found three
things the notes had wrong or left unsaid. master untouched, nothing pushed.

| Finding | Item it touches | Status | Files changed | Proof test |
|---------|-----------------|--------|---------------|------------|
| Native `alert()` dialogs survived wave 2's fix in five places, including the two on `/report` that SL-07 said were replaced | SL-07 / SL-08 | Fixed | `frontend/app/report/page.tsx`, `components/kinematics/EngineeringQuestionModal.tsx`, `components/kinematics/KinematicsOptimizerPanel.tsx`, `components/TraceManager.tsx` | `test_no_native_alert_dialogs_left_in_the_ui` |
| Hardcoded solver names in the UI had no guard against drifting from the registry again | SL-20 | Guard added | `tests/test_oem_wave6.py` | `test_frontend_solver_labels_match_the_registry` |
| ~50 phase 3g/3h/3l tests fail on a clean clone because their fixtures are gitignored `data/` artifacts — this predates every wave | SL-01 (sweep), suite integrity | Documented, not papered over | `tests/ARTIFACTS.md` | `test_artifact_dependency_is_documented` |

## The three findings in detail

**1. Native alerts.** Wave 2 replaced `alert()` on the PDF path but left five
calls: two on `/report` (share-token failure, approval failure), one in
`EngineeringQuestionModal`, one in `KinematicsOptimizerPanel`, one in
`TraceManager`. All five now use the themed `alertModal` from
`components/sim/ModalHost` (already mounted in the root layout), so a failure is
a real dialog with the error text and not a browser popup that a kiosk or a
screenshot run swallows. The test fails the build on any new native `alert(`.

**2. Solver drift guard.** SL-20 made `/quarter-car` read its label from
`GET /api/v1/solvers`, but `/investigate` and `/docs` still print `RK45` as a
literal. Those literals happen to agree with the registry today, which is
exactly the state that drifts silently. The new test collects every solver name
in the UI and fails when one is not declared by `physics.solver_contract` (plus
the SciPy methods `physics/solvers.py` accepts for interop). It immediately
caught `DOP853` in the interop workspace, which turned out to be a legitimate
interop option, so the guard was widened to the real declaration set rather than
the literal being changed.

**3. The clean-clone suite is not green, and never was.** `data/` is gitignored,
so `data/phase3h_final_validity_manifest.json`, `phase3g1_regime_audit.json` and
their siblings do not exist in a fresh clone. The phase 3g/3h/3l provenance,
regime, energy and integrity suites therefore fail or error, on this branch and
on untouched `master` (verified: `tests/test_phase3h_energy_balance.py` gives the
same 1 failed / 2 errors on `7d8a757`). `tests/ARTIFACTS.md` records the fact,
names the generators, and states the two honest ways to fix CI (commit the small
JSON manifests, or run the generators in CI). Deleting or skipping those tests
to get a green number is explicitly ruled out there.

## pytest (exact tail)

```
25 passed in 4.69s
```

(wave 6 + wave 5 + wave 4 + tenant isolation.)

## Caveats

- The re-audit is code-level and test-level. It does not claim the frontend
  compiles: no `node_modules` here, so `tsc`/`next build` still run only in
  Antigravity. The TS changes are import additions and `void alertModal(...)`
  replacements, but they are unverified by a compiler in this sandbox.
- The full 2762-test suite takes about 15 minutes serial on this box. Groups run
  so far: g2 complete (23 failed / 227 passed / 1 skipped / 26 errors, all
  failures in the artifact-dependent phase 3 group), g1/g3/g4 partial before the
  per-call time limit. Remaining groups run next.
