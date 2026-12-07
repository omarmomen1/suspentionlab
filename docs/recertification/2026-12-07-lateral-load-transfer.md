# Baseline re-certification: lap_sim.py lateral load transfer convention

Date: 2026-12-07. PR #137, branch `fix/lateral-load-transfer-half-counted`, rebased on master
`d2cde05a`.

Approval: owner Omar Momen, on his own channel, 2026-12-07 01:35 EET, answering "Go" to the assistant's
message of 01:34 that put the decision as: "the corner-load fix moves three ApexSim golden numbers by
1 to 2 percent. That is a published number moving, so I am not doing it silently. Say go and it goes."
That is his approval for the physics change and for the golden regeneration and re-certification it
forces, and nothing else. He gave it again at 14:13 EET, answering "Fix" to the readiness scorecard.
The exact scope of the regeneration (22 fields in `tests/apexsim/golden/engine_defaults.json`, three lap
times at +1.221%, +1.297% and +2.365%) was put to him at 01:39 EET and he raised no objection. This
record is what he signs; the PR is not merged without it, and the before-and-after is owed to him
before it merges.

## What changed in pre_phase4_3_hashes.json

One hash entry and two provenance blocks. No other hash, file or physics module is touched.

`src/suspensionlab/physics/lap_sim.py`
- recorded on master: `097dbcff8d6e8a432f61b90c019558b33e50055608973be1128351cde8baa674`
- new:                `c9680c8c2bf12e8095b43b2063c5fbbd0e63840f9316fa1d3a36c7ea81e3c2f8`
  (sha256 of the file as it stands on this branch; verified against the file, not copied from a run)

Provenance blocks added: `wave_lateral_transfer_convention_notes` with
`wave_lateral_transfer_convention_previous_hashes`, and `wave_lateral_transfer_wheel_lift_notes`
with `wave_lateral_transfer_wheel_lift_previous_hashes`. Both previous-hash blocks hold master's
`097dbcff...`, which is what the wave66 guard compares against.

`lap_sim.py` is not listed in the phase3g/3h/3h1/3o/3p manifests, so no manifest changed.

## Source commits

The commits are listed by subject because master keeps moving and every rebase rewrites their
shas. The sha for each is on this PR's commit list at the head being merged; the subject lines are
stable across rebases.

- "Fix lateral load transfer halved in lap_sim.wheel_loads and ApexSim corner loads; add
  m*a_y*h/t reference tests; re-certify lap_sim.py hash": the convention fix, the failing-first
  reference tests, and the hash re-certification.
- "Add wheel-lift limit to lateral load transfer: unmet roll moment moves to the other axle;
  re-certify lap_sim.py hash": the wheel-lift limiter in `shared/lateral_transfer.py`.
- "Regenerate ApexSim golden for 3 cases whose lap time moves with the corrected lateral
  transfer" and "Regenerate the ApexSim goldens on top of master with #112": the two golden
  captures.
- "Measured-validation findings: LS.llt_1g now passes, AX.llt restated as a physical failure".
- "Re-certification record for the lap_sim.py lateral load transfer convention" and the three
  follow-up corrections to it: this record.

## Justification: this is a proven correction, not a number fitted to output

Rigid body, steady cornering: taking moments about the ground roll axis, the sum over axles of
`(Fz_outer - Fz_inner) * t/2` must equal `m * a_y * h`. An axle carrying share `s` of the roll
moment therefore moves `s * m * a_y * h / t` from its inner wheel to its outer wheel: the outer
gains `dFz` and the inner loses `dFz`, so the axle difference is `2 * dFz`. Before this change both
solvers applied `dFz/2` per wheel, so each axle carried half its roll moment. In `lap_sim` the two
paths also disagreed with each other: the GG envelope loop already applied the full transfer while
`wheel_loads` applied half, so the app computed one number and displayed another.

Four independent confirmations:

1. Analytic identity, `tests/test_lap_sim_lateral_load_transfer_reference.py` and
   `tests/apexsim/test_apexsim_lateral_load_transfer_reference.py`: before the fix the one-side
   transfer is exactly 50.00% of `m a_y h / t`; after it, 100.00% at 1 g.
2. The measured-vehicle harness (`scripts/validation/measured_vehicle_check.py`, NHTSA 1998 Civic
   inputs): `LS.llt_1g` was 1959 N against a 3917 N reference and is now 3917.2 N. Its documented
   failure list is updated in the measured-validation findings commit rather than left stale.
3. A one-off check against measured wheel-force data on a different car (1888 kg, wheelbase
   3.182 m, front axle to CG 1.292 m, track 1.900 m, CG height 0.615 m, springs 66 and 62 kN/m, no
   anti-roll bars): the closed form predicts a front-axle side-to-side difference of
   `2 x 0.5156 x M x h / T = 630 N` per m/s2 against 637.5 and 639.0 measured (r2 0.955 and 0.888),
   and a front share of lateral force of 1121 N per m/s2 against 1094 and 1082 (r2 0.97 and 0.96).
   Master's `dFz = lltd M a_y h / t` applied as `+dFz/2` and `-dFz/2` per wheel reports 315 where
   the measurement supports 630. On the corrected convention the closed form sits 1.2 to 1.4
   percent from the measurement. The measured file is licence-restricted and is not in the repo,
   not in any test, and not a dependency of anything shipped.
4. The car's own measured static stability factor, which needs no reading of either solver. SSF is
   defined as the lateral acceleration at which the inside wheels reach zero load. The NHTSA entry
   measures 1.431 for this Civic and `t/(2h) = 1.432`. With the full transfer the inside-side load
   at 1.431 g is 5610.3 - 3916.9 = 5.5 N, that is zero, which is the measurement. With the halved
   transfer 2807.9 N is still on the inside wheels, which puts wheel lift at 2.86 g: more than twice
   the measured SSF and beyond any tyre.

No tyre, aero or geometry parameter was retuned to make any of this land.

## Golden changes: tests/apexsim/golden/engine_defaults.json

Re-captured with `tests/apexsim/golden_capture.py` on the environment the file records (x86_64,
numpy 2.2, python 3.10). Nothing hand-edited. Measured against master `d2cde05a`:

| case | field | old | new | move |
|---|---|---|---|---|
| preset-fsae-300kg\|skidpad | lap_time_s | 8.74482316391659 | 8.951673458861926 | +2.365% |
| preset-gt3-1300kg\|circuit | lap_time_s | 27.717605741761844 | 28.05604631306295 | +1.221% |
| preset-gt3-1300kg\|skidpad | lap_time_s | 9.883637373657491 | 10.011836568331702 | +1.297% |
| preset-fsae-300kg\|circuit | lap_time_s | 30.577593998640612 | unchanged | 0 |

Those three cases also carry new `corner_loads_sha256`, `ride_heights_sha256`,
`sector_times_sha256` and `speed_profile_sha256` values, and `preset-fsae-300kg|circuit` carries
new corner-load and ride-height hashes with an unchanged lap time. `preset-gt3-1300kg|circuit` also
moves `seam_gap_ms`, `seam_excess_ms2` and `seam_speed_change_ms` (the fields #112 added), because
its corner loads feed the seam integration. 22 fields in all; no fourth case enters and no case
leaves.

Why `preset-fsae-300kg|circuit` keeps its lap time and peak g while its loads change: that solve is
never grip-limited. None of its 282 curved nodes reaches the engine's own lateral limit (the highest
achieved-to-limit ratio is 0.81 on this branch, 0.77 on master), so its speeds are set by the
longitudinal limits and the elevation profile. The correction does lower the lateral limit at its
peak-g node from 29.70 to 28.34 m/s2 (-4.6%), but the car only asks for 22.16 m/s2 there, so no
node's speed changes: the loads move at the same `a_y` and the lap time and peak g are bit-identical.
No limiter binds at that node either, the inside wheels still carry 618 and 995 N. Every other case
is fully grip-limited: `gt3|circuit` 282 of 282 curved nodes at the limit, both skidpads 251 of 251.
That is also why `gt3|circuit` moves more than `gt3|skidpad`: at the peak node the circuit carries
16,756 N of vertical load against 13,521 N on the skidpad, because of downforce at 41.5 m/s against
25.1 m/s, and a tyre loses more grip per newton of transfer as load rises. Same cause, -3.71% of
capacity on the circuit against -2.54% on the skidpad.

The count is 22 rather than the 20 fields put to the owner at 01:39 because #112 added seam
metrics to a case that was already in scope: two of the moved fields are those diagnostics, fed by
the corrected corner loads. The fix did not reach further than approved; a different fix added a
metric to the same case.

Why the new numbers are the right ones rather than merely the current ones: lap time is
distance over speed and speed comes from the grip limit, which depends on the wheel loads. The
corrected transfer is twice what master used, tyres lose grip as load rises, so grip falls and lap
time rises. The direction and the size both follow from the loads; nothing was fitted.

## Before and after, on the real surfaces

Measured on the same 1998 Civic as the harness, one-side transfer =
`((Fz_right - Fz_left) summed over axles) / 2`, reference `M a_y h / t_mean`:

| surface | lateral g | before | after | reference | before | after |
|---|---|---|---|---|---|---|
| lap_sim `wheel_loads` | 1.00 | 1958.6 N | 3917.2 N | 3917.1 N | 50.00% | 100.00% |
| lap_sim `wheel_loads` | 1.56 | 3055.4 N | 5610.3 N | 6110.7 N | 50.00% | 91.81% |
| ApexSim corner loads | 1.00 | 1958.4 N | 3916.8 N | 3917.1 N | 50.00% | 99.99% |
| ApexSim corner loads | 1.56 | 3055.1 N | 5608.4 N | 6110.7 N | 50.00% | 91.78% |

At 1 g both solvers now meet the analytic reference. At 1.56 g they sit about 8% under it, and that
is the wheel-lift limit doing its job: the Civic's static rollover threshold is `t/(2h) = 1.43 g`,
so above it an axle cannot move more than half its own vertical load, and the moment nothing can
react is dropped rather than invented. The reference assumes the whole roll moment is reacted,
which is not physically available past 1.43 g.

User-visible number to note: ApexSim's peak lateral g on the Civic moves from 1.5560 to 1.5037,
because corner loads feed the lateral capacity.

## Not part of the physics fix (named so it is not buried)

- `54d4a687` adds a `BUMPSTOP_CONTACT:` entry to ApexSim `solver_warnings` and restates the router
  headroom test as a guard that flags and bounds bump-stop contact instead of requiring none. It
  changes no physics and no `run_hash`.
- `e98ba3e3` adds two guard test files: `tests/physics/test_vehicle_equilibrium_invariants.py`
  (the moment balance above, asserted as statics) and `tests/physics/test_units_and_dimensions.py`
  (preset quantities against the SI registry and wide magnitude ranges). Neither asserts on source
  strings; both fail on master and pass here.

## Test proof

Local (Linux, Python 3.10, numpy 2.2, the golden file's capture environment):
- `tests/apexsim` and `tests/validation`: 111 passed.
- frozen-hash guard, wave66 re-cert guard, reconciliation, both reference test files, the limit
  test and `tests/physics`: 63 passed, 1 skipped (native runtime binary absent).

GitHub Actions on the final head: the Golden-File Physics & Truthfulness Regression gate passed
with 12 passed and 1 skipped, on CI's Python 3.11 rather than only on the capture environment
recorded in the file. That matters here more than usual: a hash captured on one machine can be a
lie on another, which is the reason the frozen-file protocol exists. Python Unit Tests passed with
3037 passed and 534 skipped. Every blocking job is green; the quarantined legacy Playwright job is
non-blocking by name.

## Change-control note

`lap_sim.py` is one of the 81 frozen files. The change is the proven defect fix above, the
previous hash is preserved in two provenance blocks, and this record is the re-certification the
frozen-file rule requires. No other frozen file is touched.
