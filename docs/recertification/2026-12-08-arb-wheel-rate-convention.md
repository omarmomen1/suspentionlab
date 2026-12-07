# Baseline re-certification: anti-roll bar wheel-rate convention

Date: 2026-12-08. Branch `recal/arb-wheel-rate-recert`, stacked on
`fix/arb-wheel-rate-differential-rate` (the physics change), which is rebased on master
`5ba8c9a8`.

Approval: **not yet recorded.** This record is the thing to sign. It states what moves, what does
not, and why the new numbers are the right ones rather than merely the current ones. Nothing here
is merged until the owner approves the physics change and this re-certification on the PR.

## What changed, in one line

The anti-roll bar rate `k_arb_*_nm` is a wheel rate [N/m] (the rate at one wheel in roll). The
14-DOF force law and the axle roll stiffness consumed it as a differential (wheel-to-wheel) rate,
so the bar ran at twice its stated stiffness: `k_arb * track^2` instead of `0.5 * k_arb * track^2`.

## Where the conversion lives, and who already applied it

`src/suspensionlab/physics/arb_units.py` owns the conversion and states both conventions:

- wheel rate (what a setup sheet, the API schema and the UI quote): `K_phi = 0.5 * k * track^2`
- differential rate (what `FullCarParams` consumes): `K_phi = k * track^2`
- `k_differential = 0.5 * k_wheel`

Every `FullCarParams` boundary already converts: `simulate/full_car.py`, `export_routes.py` (two
sites), `workers/unified_worker.py`, `vehicle_presets.py`. The two call sites fixed here did not:
`DynamicLapSimulator.compute_derivatives` (the 14-DOF force law) and `SuspensionConfig.
roll_stiffness_front` / `roll_stiffness_rear` plus `CoupledVehicleModel.sensitivity_to_arb`'s
perturbed branch.

The same file disagreed with itself before the change: `dynamic_lap_sim.py`'s own `arb_balance`
report computes `(k_spring + k_arb) * track^2 / 2`, that is `0.5 * k_arb * track^2`, while its
force law applied `k_arb * track^2`. On the 14-DOF defaults that is a reported 48.2% front share
against a solver that ran 50.3%. Both are now 48.2%.

## What changed in pre_phase4_3_hashes.json

Two hash entries and two provenance blocks. No other hash, file or physics module is touched.

`src/suspensionlab/physics/dynamic_lap_sim.py`
- recorded on master: `0a1968af44a13371c43d92c27995f38be034953e4f74aeaeea93032f79cf54af`
- new:                `692da03510c625511fffffad48ac45e35388a2901456a8998295f535a35aa628`

`src/suspensionlab/physics/suspension_aero_coupling.py`
- recorded on master: `dbab6610f2483dc166ebf0d42cd9c8d62718cdeb2662cf50858c62df5f73591b`
- new:                `05f9ff837d5255d01b551e1566f9f9c03a956d5cab02a1edff928b35e38e4c2d`

Both are sha256 of the files as they stand on the physics branch, verified against the file, not
copied from a run. Provenance blocks added: `wave_arb_wheel_rate_convention_notes` and
`wave_arb_wheel_rate_convention_previous_hashes` (holding master's two hashes, which is what the
wave66 guard compares against).

## Unlike the lap_sim.py re-cert, this one does touch the phase manifests

`dynamic_lap_sim.py` is listed in the phase3g/3h/3h1/3o/3p records, so the same re-certification
updates them, and the phase3o manifest's own sha moves with them:

- `docs/phase3g_frozen_phase3f1_manifest.json`, `docs/phase3h_frozen_phase3g1_manifest.json`,
  `docs/phase3h1_frozen_phase3h_manifest.json`: `physics_file_hashes` / `physics_files_sha256`
  entry for `dynamic_lap_sim.py`.
- `docs/phase3o_preregistration_manifest.json` and `docs/phase3p_preregistration_manifest.json`:
  `protected_physics_manifest["dynamic_lap_sim.py"]`, plus a
  `wave_arb_wheel_rate_convention_recertification` block carrying the previous hash. The phase3o
  manifest's own sha moves from `d114c27b...` to `c5afac545b9432201196709cb40e17a81a9fac37791d8c3fdd3dea64dded527f`,
  so `EXPECTED_PROTOCOL_HASH_V101` in `tests/test_phase3o_preregistration.py` and the same constant
  in `tests/test_phase3p_preregistration.py` are updated with the previous value in the comment.
- `src/suspensionlab/backend/services/phase3o_case_service.py` and `phase3p_case_service.py`:
  the hard-coded `PROTECTED_PHYSICS` hash, with the previous value in the comment trail.

`suspension_aero_coupling.py` appears only in `pre_phase4_3_hashes.json`; no phase manifest lists it.

## Justification: this is a conversion, not a fitted number

A roll angle `phi` moves the left wheel up and the right wheel down by `(track / 2) * phi`. A bar
whose quoted rate is the force at one wheel per unit of that wheel's roll displacement pushes each
wheel with `k * (track / 2) * phi`; the two forces act at `+-(track / 2)` from the roll axis, so

    M_bar = 2 * k * (track / 2) * phi * (track / 2) = 0.5 * k * track^2 * phi

Hence `K_phi,bar = 0.5 * k * track^2` for a wheel rate. The differential coefficient the force law
needs is `0.5 * k`, because a differential displacement of `phi * track` is twice each wheel's own
displacement. Three independent confirmations:

1. Analytic, `tests/test_arb_wheel_rate_convention.py`: 4 tests, each hand-derived from recorded
   inputs before running anything. All 4 fail on master and pass on the physics branch.
2. Same input, two consumers: the 14-DOF route (`lap_sim_routes.py:481`) passes the setup's
   `sc.k_arb_front` straight into `DynamicVehicleParams`, while every `FullCarParams` boundary
   halves the same field. After the fix both describe the same bar.
3. The 14-DOF's own `arb_balance` report already used the wheel-rate form, so the change makes the
   solver agree with the number the app was already showing.

No tyre, aero or geometry parameter was retuned.

## Numbers that move, measured

Measured on master `5ba8c9a8` with the physics hunks applied, not on the original PR's stale base.

Setup-sensitivity page, class defaults, tracks 1.60 / 1.55:

| quantity | before | after | move |
|---|---|---|---|
| front roll stiffness | 70,768 N m/rad | 51,568 N m/rad | -27.1% |
| rear roll stiffness | 67,811 N m/rad | 55,798 N m/rad | -17.7% |
| total roll stiffness | 138,579 N m/rad | 107,366 N m/rad | -22.5% |
| ARB balance (front) | 51.07% | 48.03% | -3.04 pts |
| perturbed balance, +5 kN/m front bar | 55.2% | 51.0% | -4.2 pts |
| delta front lateral load transfer | 121.8 N | 86.0 N | -29.4% |

Both balance values sit inside the page's 44 to 54% band, so no pass/fail flag flips.

14-DOF, the production path behind `/14dof`:

| quantity | before | after | move |
|---|---|---|---|
| bar roll moment at phi = 0.01 rad, k_arb 25,000, track 1.60 | -640 N m | -320 N m | halved |
| default car front axle roll stiffness | 147,200 N m/rad | 115,200 N m/rad | -21.7% |
| default car rear axle roll stiffness | 145,351 N m/rad | 123,729 N m/rad | -14.9% |

Golden re-recorded in `tests/test_14dof_telemetry_channels.py` (lap time and peak speed unchanged):

| field | before | after |
|---|---|---|
| `BASELINE_SPEED_SUM` | 99980.993094479 | 99977.50959724313 |
| `BASELINE_WHEEL_LOAD_SUM` | 28016320.885625 | 28015921.478302293 |

## Test proof

Local (Linux, Python 3.10, numpy 2.2):
- `tests/test_arb_wheel_rate_convention.py`: 4 failed on master, 4 passed on the physics branch.
- `tests/test_14dof_telemetry_channels.py`: the physics golden passes with the two re-recorded sums.
- The five frozen-file guards (`test_frozen_physics_hashes_are_clean_and_81`,
  `test_phase3h1_input_independence::test_production_physics_zero_modification_gate`,
  `test_phase3o_preregistration::test_protected_physics_hashes_unchanged`,
  `test_phase3p_preregistration::test_14_production_physics_hashes_unaltered`,
  `test_phase4_3_historical_backfill::test_28_production_physics_unchanged`): red on the physics
  branch, green on this re-certification branch.
- No other test in the swept set newly failed: `test_arb_consistency`, the lap-sim lateral load
  transfer reference, phase3l1/l2 governance, units and dimensions, vehicle equilibrium invariants,
  trace decimation and handling dynamics were identical before and after.

## Change-control note

Two of the 81 frozen files move. The change is the conversion above, the previous hashes are
preserved in the provenance blocks and in the manifest recertification blocks, and this record is
the re-certification the frozen-file rule requires. No other frozen file is touched, and no
expected value other than the two 14-DOF lap sums is re-recorded.
