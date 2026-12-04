# Baseline re-certification: full before/after table

Appendix to the Baseline Re-Certification PR. Calibration base: `pKy1 = 15.0`, `s_tire = 1.0`,
against the 15.0 product base named in `magic_formula.py:135`, `shared/models.py:384`,
`dynamic_lap_sim.py:847` and the `.tir` PKY1 = -15.0 entry. Branch base commit: `73cd65e` (merge-base with `origin/master`).

Every number below comes from regenerating the producer at the new calibration and reading
the artifact it wrote. No expected value was edited before the artifact was regenerated.

## 1. Artifact-level values (producer output, `data/`, gitignored)

| quantity | old calibration | new calibration (pKy1 15.0) |
|---|---|---|
| CF_A vx_rmse_mps | 4.70807 | 4.76377 |
| CF_B2 vx_rmse_mps | 3.03510 | 3.09133 |
| CF_C vx_rmse_mps | 8.08823 | 8.13869 |
| mean synthetic engine torque (Nm) | 70.90745 | 70.88258 |
| 3h4.2 clutch interface error (%) | 2.11900 | 2.08019 |
| 3h4.2 wheel KE (J) | 280.94002 | 288.16738 |
| 3h4.3 1 ms residual magnitude (J) | 1082.23739 | 1085.98571 |
| 3h4.3 1.25 ms residual (J) | -553.78717 | -557.66335 |

## 2. Test literals re-certified (old -> new)

All 19, taken from the diff against master 73cd65e rather than transcribed.

| file | old | new |
|---|---|---|
| `tests/test_phase3h1_counterfactuals.py` | 4.4821 | 4.76377 |
| `tests/test_phase3h1_counterfactuals.py` | 7.3330 | 7.7368 |
| `tests/test_phase3h1_counterfactuals.py` | 1.475 | 1.5594 |
| `tests/test_phase3h1_counterfactuals.py` | 2.7672 | 3.09133 |
| `tests/test_phase3h1_counterfactuals.py` | 4.9446 | 5.4257 |
| `tests/test_phase3h1_counterfactuals.py` | 0.859 | 0.9615 |
| `tests/test_phase3h1_counterfactuals.py` | 38.26 | 35.11 |
| `tests/test_phase3h1_counterfactuals.py` | 7.9255 | 8.13869 |
| `tests/test_phase3h1_counterfactuals.py` | 2.3649 | 2.5313 |
| `tests/test_phase3h1_counterfactuals.py` | 2.7881 | 3.0969 |
| `tests/test_phase3h42_residual_allocation.py` | 335.95 | 288.17 |
| `tests/test_phase3h42_residual_allocation.py` | 44.86 | 49.62 |
| `tests/test_phase3h43_rate_refinement.py` | 1080.18 | 1085.99 |
| `tests/test_phase3h43_rate_refinement.py` | 727.70 | 731.48 |
| `tests/test_phase3h43_rate_refinement.py` | 556.18 | 557.66 |
| `tests/test_phase3h43_rate_refinement.py` | 468.00 | 469.51 |
| `tests/test_phase3h43_rate_refinement.py` | 424.06 | 425.51 |
| `tests/test_phase3h43_rate_refinement.py` | -556.18 | -557.66 |
| `tests/test_phase3h43_rate_refinement.py` | 23.90857 | 23.9057 |

`tests/test_phase3h1_counterfactuals.py` :43 is a derived value, the percent Vx-RMSE improvement of
the physical gear ratio, not a raw artifact field: it moves 38.26 -> 35.11 because both RMSEs it
divides moved. The test docstring was updated from ~38.3% to ~35.1% to match, and the docs still
publish ~38.3%, which is no longer supported.

Not re-certified here, on purpose: `tests/test_phase3k1_end_to_end_case.py:297` and
`tests/test_phase5_5_historical_blind_case.py:247` assert the same 3K.1 `holdout_r2`, and both keep
`0.7664` in this PR. The calibration unification did not move that number. pKy1 has been 15.0 at every
point in the history, including the commit that first wrote `0.7664`, and the 3K.1 candidate never
passes `tire_coeffs`. The move to `0.7902` comes from the physics that landed between `983d92e` and
`73cd65e`, so it is re-certified in a separate PR. For the same reason the two pre-reveal leak guards
at `tests/test_phase5_5_historical_blind_case.py:401` and `tests/test_phase5_6_redteam_acceptance.py:255`
are unchanged here and still assert only that `0.7664` is absent.

## 3. Assertions deliberately left red

| test | class | measured | threshold | moved by the re-fit? |
|---|---|---|---|---|
| `test_phase3h1_powertrain_provenance.py::test_synthetic_engine_torque_envelope` | contract band | 70.88258 | 71.0 <= x <= 75.0 | yes, -0.025 Nm; was 70.90745, already below the floor at the old calibration |
| `test_phase3h21_gear_equivalence.py::test_reproduces_phase3h1_benchmark_within_tolerance` | open investigation (3h21) | reproduces = False | True | no |
| `test_phase3h2_counterfactuals.py::test_gear_correction_impact` | contract threshold | 15.3% | > 20% | yes, down from 20.0%+ |
| `test_phase3h2_counterfactuals.py::test_measured_torque_replay_counterfactual` | contract threshold | 30.3% | > 35% | yes, down |
| `test_phase3h42_clutch_interface.py::test_clutch_interface_energy` | contract threshold | 2.080% | <= 2.0% | yes, improved from 2.119% |
| `test_phase3c2_residual_experiment_integrity.py::test_fine_tire_sweep_objective_curve_and_classification` | stale expected range | Turn 4 optimum 1.28 at RMSE 1.6716; Turn 3 optimum 1.12 at RMSE 2.3306, both on the 15.0 base | `1.15 <= t4_opt <= 1.25` and `0.95 <= t3_opt <= 1.05` | yes, the base change moved the axis under the bounds |

That c2 row is red on any tree where the artifacts exist, and invisible in CI, which skips the module
in a clean clone: `data/` is gitignored, so the artifact it reads exists at no commit and the artifact
gate skips all five of its tests. The bounds miss by one grid step on flat minima, measured from the
31-point sweep in section 5:

| window | asserted | measured optimum | RMSE at optimum | neighbours |
|---|---|---|---|---|
| Turn4_Sweeper | 1.15 to 1.25 | 1.28 | 1.6716 | 1.24 at 1.6725 (+0.0009), 1.32 at 1.6758 (+0.0042) |
| Turn3_Hairpin | 0.95 to 1.05 | 1.12 | 2.3306 | 1.08 at 2.3326 (+0.0021), 1.16 at 2.3350 (+0.0044) |

A minimum that is flat to 0.0009 across a grid step is a grid artefact in the bound, not a
disagreement about the model. Two re-pins are prepared and neither is applied: `1.23 <= t4_opt <=
1.33` with `1.07 <= t3_opt <= 1.17`, which keeps the old +/-0.05 width around the measured optima, or
the grid-aligned `1.24 <= t4_opt <= 1.32` with `1.08 <= t3_opt <= 1.16`. The re-pin is held for his
word on which base the pins should describe, since a bound written in `s_tire` terms means a
different pKy1 on the 20.0 base than on the 15.0 one. Both asserts are unchanged in this PR.


## 4. Not run in this pass

- Full suite and the four physics gates: pending.

## 5. Phase 3C.2 fine sweep at the new calibration (completed, verified on a local re-run at `e2b9270`)

Executed over the widened grid `linspace(0.60, 1.80, 31)` (step 0.04) at `s_tire` multiplier on the
15.0 base, four maneuver windows, `dt = 0.005 s`. The 31-point grid did not fit in one foreground
call, so each completed `s_tire` point is checkpointed and reused on the next invocation
(`PHASE3C2_SWEEP_CACHE`, default `/tmp/phase3c2_sweep_cache.json`).

**Correction to the sentence that stood here.** It read: "The grid itself is unchanged; only its
execution was split, and the script resumes to a complete 31-point curve." That is false. The grid
before this branch was `np.linspace(0.80, 1.80, 26)` (`:69` at `73cd65e`, docstring "from 0.80 to
1.80"); the grid here is `np.linspace(0.60, 1.80, 31)`, docstring "from 0.60 to 1.80". The lower bound
moved from 0.80 to 0.60 and the point count from 26 to 31. What is true: the step (0.04), the upper
bound (1.80) and the four windows are unchanged, and every one of the old 26 points is still
evaluated, because 0.80 - 0.60 = 0.20 = 5 x 0.04, so the old grid is a subset of the new one. The same
false sentence stands in the commit message of `f306d99` ("the grid, step, bounds and windows are
unchanged"), which cannot be corrected without rewriting the branch, and it stood in the producer's
own comment and in the PR body; both of those are corrected in this head.

**How the table below was verified.** The Stanford file was fetched unauthenticated from
`https://stacks.stanford.edu/file/hh613qz0317/VehicleDynamicsDataset/Nov2023/2023-11.csv`: 16,934,088
bytes, SHA-256 `489adbf01d27da1c281c0fff353554dfd7d07a3f1c48e2744e9dd902546b74d3`, matching the pin at
`docs/PHASE_3C1_VALIDATION_INTEGRITY_REPORT.md:19`. The checkpoint cache was deleted first, then the
sweep was re-run from an empty cache in a fresh worktree of this branch at `e2b9270` with `dt = 0.005`
over the four windows: 31 of 31 points, and all four optima reproduce exactly to four decimals. That is
why this table reads as measured rather than recorded.

The checkpoint key carried `s_tire` alone before this head, so an entry written under another pKy1 base
would have been reused without notice. It now carries the base,
`f"{PKY1_NOMINAL_BASE:.4f}:{s_val:.4f}"` with `PKY1_NOMINAL_BASE = 15.0` named at `:42`, so a cache from
another base no longer matches and is ignored. The local re-run at `e2b9270` also settles which base the cached
values sat on: they were 15.0 values, not 20.0 ones, because a 20.0-base cache reused under 15.0 would
have returned the base-20.0 curve instead of this one.

| window | optimal s_tire | min RMSE (deg/s) | RMSE at s_tire = 1.0 (shipped) | R2 at 1.0 |
|---|---|---|---|---|
| Turn1_Calibration | 0.92 | 2.0370 | 2.0527 | 0.9810 |
| Turn1_Holdout | 0.88 | 1.2398 | 1.3701 | 0.5018 |
| Turn4_Sweeper | 1.28 | 1.6716 | 1.8240 | 0.9419 |
| Turn3_Hairpin | 1.12 | 2.3306 | 2.3600 | 0.9553 |

Equal-weight mean RMSE at `s_tire = 1.0` is 1.9017, and no point on the grid does better: the
equal-weight mean over the four windows, computed from the 31-point sweep above, is minimized at
`s_tire = 1.00` itself, with 0.96 at 1.9036 and 1.04 at 1.9100. The pooled curve is flat around
nominal, so the pooled minimum is not a meaningful target. The per-window optima are what disagree
with each other, and they straddle nominal (0.88 and 0.92 below it, 1.12 and 1.28 above it). Expressed
on the 15.0 base these are pKy1 13.2, 13.8, 16.8 and 19.2.

**Correction.** This paragraph previously read "The pooled equal-weight optimum is 1.9011, a 0.0006
deg/s improvement". That figure has no producer: no script or artifact in the tree yields it, and this
sweep's own pooled curve never goes below 1.9017. It is replaced by the reproducible values above,
which come from the same 31-point run that produced the table.

The producer's own verdict text regenerates from these numbers and still reads that the shipped
scale is not a universal physical optimum; that sentence is unchanged in meaning, only its
numbers moved.

## 6. Full-suite coverage in this pass (partial, stated as partial)

3158 tests across 397 files, run in 10 balanced chunks (`/tmp/full_suite_plan.txt`), one chunk per
foreground call because the machine has one CPU. Completed in this pass:

| chunk | result |
|---|---|
| 0 | 6 failed, 310 passed, 16 skipped (51.2 s) |
| 1 | 5 failed, 329 passed, 14 skipped (50.6 s) |
| 2 | not completed: exceeded a single foreground call |
| 3-9 | not run |

`tests/test_remediation_release_gate.py` is excluded from the local run because it imports
`tomllib`, which needs Python 3.11. `pyproject.toml:11` declares `requires-python = ">=3.11"` and
`.github/workflows/ci.yml:14` pins `PYTHON_VERSION: "3.11"`, so the file is correct and the local
venv (3.10.12) is the limitation. This is a local environment gap, not a defect at base.

The suite is not green and this table is not a green claim: chunks 2 through 9 remain unrun, and
the numbers above cover 985 of 3158 tests.

### Why the suite cannot be read as green here

`tests/ARTIFACTS.md` (in-repo) states that `data/` is gitignored, that a fresh clone carries none of
the phase 3g / 3h / 3l JSON manifests those provenance, regime, energy and integrity suites assert
against, and that they fail or error "including on untouched master", with messages such as
`FileNotFoundError: data/phase3h_final_validity_manifest.json`. It records that these are checks
whose fixture is a generated artifact rather than broken code or a regression, that a green run
requires regenerating the artifacts with the phase scripts first, and Omar's 29 Nov 2026 decision on
the hybrid: commit small frozen provenance JSON, generate fixtures deterministically in CI, count
binary-gated skips, never hide them.

The five `test_phase5_5_historical_blind_case.py` failures in chunk 0 are that documented condition:
`data/phase3h_final_validity_manifest.json` is absent from this worktree and from the untouched base
checkout, and no script in `scripts/` writes that filename. They are not attributable to the
recalibration. The chunks below were run with the phase 3h artifacts regenerated but without the
phase 3g / 3l1 / 3e fixtures, so their pass rate is not a statement about the recalibration alone.

## 7. Classified suite failures observed (29, across 1302 tests run)

Measured on this worktree with the phase 3h artifacts regenerated and the phase 3g / 3l1 / 3e
fixtures absent. Category 1 is the documented clean-clone condition from `tests/ARTIFACTS.md`;
category 2 is the re-fit; category 3 is real defects that are neither; category 4 is this sandbox
lacking a binary. No failure below is attributed to the recalibration.

| file | n | cause | category |
|---|---|---|---|
| `test_phase5_5_historical_blind_case.py` | 5 | `Missing Phase 3H manifest file: data/phase3h_final_validity_manifest.json` | 1 |
| `test_phase5_5_historical_blind_case.py` | 1 | `assert 0.7902 == 0.7664` at line 247: the case artifact emits 0.7902, the literal still asserts 0.7664 | not the re-fit; split PR |
| `test_phase4_3_historical_backfill.py` | 3 | `TypeError: create_engineering_question() got an unexpected keyword argument 'author'` at `phase3k1_case_service.py:1681` | 3 |
| `test_phase4_3_historical_backfill.py` | 1 | `assert 'Approval' in {...}` at line 625 | 3 |
| `test_phase3l2_governance_closure.py` | 1 | `'SETUP_ENGINEERING_NOT_APPROVED' == 'SETUP_ENGINEERING_WORKFLOW_READY'` at line 341 | 3 |
| `test_phase3l_setup_engineering.py` | 1 | `KeyError: 'status'` at line 515 | 3 |
| `test_phase3n_case.py` | 2 | simulation audit artifact | 1 or 3, open |
| `test_phase7_1_solver_interop_contract.py` | 1 | `_csv.Error: line contains NUL` | 3 |
| `test_phase6_6_phase7_4_integration_hostile.py` | 1 | open | open |
| `test_phase7_3_solver_execution_reconciliation.py` | 7 | solver returns `FAILED` instead of `COMPLETED`, external CAE solver absent | 4 |
| `test_cloud_hardening.py` | 6 | `PermissionError: [Errno 13] Permission denied: 'helm'` | 4 |

That line-247 row is not this PR's and this PR does not fix it. pKy1 has been 15.0 at every point in
the history, including the commit that first wrote `0.7664`, and the 3K.1 candidate never passes
`tire_coeffs`, so the calibration unification cannot move that number. The physics between `983d92e`
and `73cd65e` did. Re-certifying it, and widening the two leak guards to cover both values, is a
separate PR; this branch leaves those literals exactly as they are at base.

Coverage: chunks 0, 1 and 2 complete; chunk 3 complete except `test_lap_sim_ggv_closed_loop.py`,
which alone exceeds a single foreground call. Chunks 4 through 9 are unrun. `test_lap_sim_ggv_closed_loop.py`
is a slow file, not a failure.

## 8. Audit response on this head

Four producer sites, and what changed at each.

| site | before | after | why |
|---|---|---|---|
| `run_phase3e_blind_validation.py` `sim_rigid` | `s_tire=1.16` | `s_tire=1.0` | at `73cd65e` the rigid arm and `sim_3d` shared `s_tire=1.16`, so the steering-compliance test differed in `k_delta` alone. Moving `sim_3d` to 1.0 left the rigid arm on 1.16, so the test varied two parameters. pKy1 now 15.0 against 15.0, `k_delta` 0.0 against 0.000451. |
| `run_phase3e_blind_validation.py` tire special test | compared `sim_3d` (pKy1 15.0) with `sim_nom_tire` (pKy1 15.0) | compares a new `sim_legacy_tire` arm (s_tire 1.16, pKy1 17.4) with `sim_nom_tire` (pKy1 15.0) | the branch made the two arms identical, so `pct_difference` was identically zero for every maneuver and the findings sentence still claimed a 1.16 result. The restored arm is the same parameter set `sim_3d` had at `73cd65e`. |
| `run_phase3c1_integrity_audit.py` `get_base()` | `pKy1 *= 1.3161` (19.7415) | `pKy1 = 15.0 * 1.0` (15.0) | experiment A was moved to the 15.0 base by `f306d99` while experiments B (brake torque) and C (steering compliance) stayed on the legacy base in the same function. `run_phase3c2`'s equivalent `get_base_params()` default moved to 1.0 in the same commit. |
| `run_phase3c2_residual_experiment_audit.py` verdict | "The shipped scale was an early joint calibration point from Turn 1" | "The 1.3161 scale that preceded the current shipped base was an early joint calibration point from Turn 1" | the shipped scale is nominal 1.0; 1.3161 is the scale that preceded it. |

Deliberately not moved, and now labelled in code as frozen Phase 3C baselines:
`run_phase3d_baseline_comparison.py:127` and `run_phase3e_blind_validation.py:126`, both
`15.0 * 1.3161` (pKy1 19.7415). They are the comparison arms the Phase 3D model is scored against;
moving them to 15.0 would make baseline and evaluated model the same car.

## 9. File list for review

Modified, 18 producer scripts: `scripts/freeze_phase3e_manifest.py`, `run_phase3b_expansion_validation.py`,
`run_phase3c1_integrity_audit.py`, `run_phase3c2_residual_experiment_audit.py`,
`run_phase3c_multimaneuver_validation.py`, `run_phase3d_baseline_comparison.py`,
`run_phase3e_blind_validation.py`, `run_phase3g1_audit.py`, `run_phase3h1_audit.py`,
`run_phase3h21_audit.py`, `run_phase3h22_audit.py`, `run_phase3h2_audit.py`, `run_phase3h3_audit.py`,
`run_phase3h41_audit.py`, `run_phase3h42_audit.py`, `run_phase3h43_audit.py`, `run_phase3h4_audit.py`,
`run_phase3h_forensic.py`.

Modified, 4 test files: `tests/test_phase3h1_counterfactuals.py`,
`tests/test_phase3h42_residual_allocation.py`, `tests/test_phase3h43_rate_refinement.py`, and
`tests/test_phase3c2_residual_experiment_integrity.py` (three JSON key names, no range touched).

Not modified, reverted in `c227b5b`: `tests/test_phase3k1_end_to_end_case.py`,
`tests/test_phase5_5_historical_blind_case.py`, `tests/test_phase5_6_redteam_acceptance.py`. They carry
the 0.7902 re-certification, which is a separate PR.

Added: `recal/baseline_recertification_appendix.md` (this file).

Not touched: the 81 frozen v1 physics files, `pre_phase4_3_hashes.json`, and
`apply_tire_calibration` itself. `docs/` is reverted after every producer run, so no generated
markdown ships in this PR. 23 files across eleven commits, 384 insertions, 78 deletions.
