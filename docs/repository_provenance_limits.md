# What this repository cannot reproduce, and what that means

Status: record. Nothing in the product changes because of this document.
Written from the files and line numbers cited here; every claim below can be
checked with `git grep` in a clean clone.

Three constants in this repository are load-bearing and cannot be recomputed
from it. That is not the same as being wrong. It is a limit on what a reader can
verify, and it should be visible to anyone who signs off on a number or shows a
before/after to a customer.

## 1. `k_delta = 0.000451 rad/(m/s^2)`

The steering compliance coefficient is classified `IDENTIFIED_MODEL_CALIBRATION`
in `docs/phase3c1_calibration_provenance.md:7`, which also records that it must
not be described as a measured steering compliance because K&C rig compliance
curves are absent.

The fit that produced it is not in this repository. Both audit scripts evaluate
at the value rather than fitting it:

- `scripts/run_phase3c1_integrity_audit.py:461` sweeps `[0.0, 0.000451, 0.00090]`
  and reports the result at each.
- `scripts/run_phase3c2_residual_experiment_audit.py:13` compares `k_delta = 0`
  against `k_delta = 0.000451` across cornering holdouts.

Neither file contains `lstsq`, `polyfit` or `curve_fit`. The integrity audit's
own parameter record at `scripts/run_phase3c1_integrity_audit.py:757-761`
describes the method as "Linear regression of steering residual against ay",
which describes a fit that is not in the tree.

**What it is:** a recorded constant. It is the value that was in use when the
Phase 3D calibration was frozen (`docs/phase3c1_frozen_baseline_manifest.json:43`,
`docs/phase3d_prechange_baseline.json:10`), and the product still offers it as
`HISTORICAL_CALIBRATED_REFERENCE` beside `RIGID_REFERENCE_BASELINE` at
`src/suspensionlab/backend/services/phase3n_case_service.py:12-18`.

**What it means for a before/after:** the improvement attributed to `k_delta`
between the two references is real in the sense that the two runs differ by
exactly that term. It is not an independently derived result, so it cannot be
defended as "we identified this from data and here is the fit". Anyone comparing
a before/after that rests on this number should say that the number is a
recorded constant, not a reproducible result.

## 2. The `pKy1` base: 15.0 in the product, 20.0 in the Phase 3C scripts

The full account is in `docs/calibration_base_reconciliation.md`. The part that
matters for anyone applying a published factor to the product:

| Side | Base `pKy1` | Where |
|---|---|---|
| Product dynamic lap path | 15.0 | `src/suspensionlab/physics/magic_formula.py:141` (`TireCoeffs` default), applied as `15.0 * s_tire` at `src/suspensionlab/physics/dynamic_lap_sim.py:847` |
| Phase 3C.1 / 3C.2 audit scripts | 20.0 | `scripts/run_phase3c1_integrity_audit.py:405`, `scripts/run_phase3c2_residual_experiment_audit.py:59` |

The two bases are 33% apart, so the same scale number is two different
stiffnesses. The conversion, written out:

- A factor expressed on the 20.0 base becomes the product's scale when
  multiplied by **15.0 / 20.0 = 0.75**.
- A product scale is expressed on the 20.0 base when multiplied by
  **20.0 / 15.0 = 1.3333**.

Applied without that conversion, a Phase 3C factor makes the product's tire a
third too stiff.

Scripts that produce factors on the 20.0 base, so anything they report is in
that unit: `scripts/run_phase3c1_integrity_audit.py:405`
(`pKy1 = 20.0 * 1.3161 * mult`) and
`scripts/run_phase3c2_residual_experiment_audit.py:59` (`pKy1 = 20.0 * s_tire`).
The legacy `1.3161` multiplier also appears on the 15.0 base at
`scripts/run_phase3c_multimaneuver_validation.py:341`,
`scripts/run_phase3d_baseline_comparison.py:125` and
`scripts/run_phase3e_blind_validation.py:170`, where it is a different effective
stiffness again (15.0 * 1.3161 = 19.74, against 20.0 * 1.3161 = 26.32).

Neither 15.0 nor 20.0 is changed by this document. The old scripts are not
rewritten. The point is that a number written down as "the calibration" has to
say which base it is on.

## 3. `data/` is not in the repository, and never was

- `data/` is gitignored at `.gitignore:2`.
- No `.tir` file has ever been committed: `git log --all -- '*.tir'` returns
  nothing.
- The one reference to a tire file is `docs/calibration_base_reconciliation.md:33`,
  pointing at `data/interop_artifacts/.../tire.tir`, which does not exist in a
  clean clone.

Restoring it means re-obtaining the licensed Stanford SDR dataset. It does not
mean recovering a file from git history, because the file was never in the
history. That distinction changes what anyone would do about it: there is no
lost commit to find, and no backup of this repository contains the file.

## What this document is not

It is not a claim that any of these numbers is wrong, and it does not change one.
It records which of them a reader cannot re-derive, so that a sign-off or a
customer-facing comparison rests on a stated limit instead of an unstated one.
