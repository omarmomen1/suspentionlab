# Re-certification record: ApexSim lateral acceleration capped at the rollover threshold

Date: 2026-12-09. PR **#188**, branch `fix/apexsim-rollover-cap`, re-cut onto master
`52c5b21a` (the branch previously sat on `fix/lateral-load-transfer-half-counted`, whose
work is on master as `85ca13b0` and `78ae0b0f`).

Closing-list item: **rule 4, #188 "no rollover cap"**. Nothing else is in this PR.

Decision open for his review. No certified hash moves in this change (see Change control),
so it does not wait on a signature to land. What it does carry is a modelling choice - the
threshold includes downforce - and that choice is recorded here rather than presented as
settled. The static alternative and what it would have cost are below, so the decision stays
visible and can be reversed. This record states what was done and why. It does not claim his
approval, which has not been given.

## What was on the branch, and why it could not ship

The commit that opened this PR (`f9488b47`) clamped `a_y` **inside the corner-load
function** and clamped the same argument in the GGV envelope. Measured on the re-cut
branch before it was replaced:

- The reported lateral acceleration still went past the threshold everywhere it mattered:
  FSAE skidpad 2.02 g against a 1.917 g threshold at 251 of 251 nodes; FSAE circuit
  2.26 g at 282 of 683 nodes; GT3 circuit 1.95 g at 92 of 683. The warning fired, and the
  number it warned about was still published.
- It made the car **faster**, not slower: FSAE skidpad moved 8.951673 s to 8.925721 s
  (-0.29 %). Clamping the `a_y` that drives load transfer lowers the transfer, evens the
  corner loads, and the tyre model returns *more* grip, so the solver allowed a higher
  speed. A car that would roll over was reported cornering quicker.
- The warning was set by any trial the bisection passed through, so GT3 skidpad - which
  never reaches its threshold - carried `LATERAL_G_LIMIT`, and a reused engine carried the
  previous run's warning into the next one.

That is a number moving for the wrong reason, so it was not kept.

## What the cap is now

The limit is applied where the solver decides how fast a node can be taken
(`_lateral_limit`, and the per-slice search in `compute_ggv_envelope`), not inside the
load model. Moments about the outer contact patches of the narrower track: the
overturning moment is `m a_y h`, the restoring moment is `(W + D) t / 2`, so

    a_y = t / (2 h) * (W + D) / m

with `W` the vertical load the tyres already carry (mass times the effective vertical
acceleration, so grade and banking are in it) and `D` the downforce at that node and
speed. With no downforce this is the familiar `a_y / g = t / (2 h)`.

Hand-derived check in the tests: the NHTSA-measured 1998 Civic (track 1.471 / 1.468 m,
CG height 0.513 m) gives 1.4308 g, against the static stability factor 1.431 measured on
the same car.

Two consequences of putting the cap on the limit instead of on the loads: the achieved
`a_y` is limited rather than the transfer being limited while the demand runs on, and a
node that is capped is a node whose speed the solver lowers, so a lap time cannot be
reported as if the car could corner past lift-off.

## Why the threshold includes downforce, and what the alternative costs

The threshold includes downforce because the static `t / (2 h)` reading would move
published numbers and would be wrong: it would slow FSAE circuit by 3.78 % and FSAE
skidpad by 2.39 % for a car that pulls 2.26 g on four wheels, where its downforce has more
than doubled the load its tyres carry. The static alternative and its cost are recorded
here for his review. Measured on the four golden cases with the static cap substituted for
the one in this branch:

| case | this branch | static t/(2h) only | move |
|---|---|---|---|
| fsae-300kg circuit | 30.577594 s | 31.732312 s | +3.78 % |
| fsae-300kg skidpad | 8.951673 s | 9.165924 s | +2.39 % |
| gt3-1300kg circuit | 28.056046 s | 28.073832 s | +0.06 % |
| gt3-1300kg skidpad | 10.011837 s | 10.011705 s | -0.00 % |

The FSAE car pulls 2.26 g on the reference circuit because its downforce more than
doubles the load on its tyres there (`N / m g` = 2.25 at the peak node); the static
threshold is 1.92 g. Capping it there would publish a lap time about 3.8 % slow for a car
that is on four wheels the whole way, and would warn on GT3 circuit for the same reason.
Downforce is taken to act on the centreline at the CG height, so it enters only as
vertical load and adds no overturning moment of its own; aero side force is not modelled
anywhere in this engine and is not modelled here.

## Golden impact: none

`tests/apexsim/golden/engine_defaults.json` is **unchanged**, byte for byte, against
master `52c5b21a`. Recaptured with `tests/apexsim/golden_capture.py` on the environment
the file records (x86_64, numpy 2.2, python 3.10): 0 of the 48 recorded fields (12 per case)
move in any of the four cases, and the baseline reproduces the committed file exactly before the patch.

Why nothing moves: with downforce in the threshold, no preset reaches it.

| case | peak a_y | threshold at that node | nodes above |
|---|---|---|---|
| fsae-300kg skidpad | 2.0095 g | 2.7964 g | 0 |
| fsae-300kg circuit | 2.2595 g | 4.3108 g | 0 |
| gt3-1300kg skidpad | 1.6065 g | 2.0447 g | 0 |
| gt3-1300kg circuit | 1.9520 g | 2.5339 g | 0 |

Against the static threshold the same runs read 251, 282, 0 and 92 nodes above it. So the
static reading was the wrong one, and the cap on the correct threshold is a guard rather
than a published number: it fires on a car that would actually lift a wheel, and no
preset does.

The cap does bind when it should. Raising the FSAE car's CG to 0.60 m (static threshold
0.958 g) makes it rollover-limited at 1.2274 g, against the hand-derived 1.2273 g for a
constant-radius skidpad, with `LATERAL_G_LIMIT` reported and the lap time 8.951673 s to
11.454116 s.

## Other changes in the same PR

- `solver_warnings` `LATERAL_G_LIMIT` is now derived from the settled speed profile
  against the threshold at each node, not from any trial inside the bisection, and the
  flag is reset at the start of every `solve()`. Two consequences: a car that never
  reaches its threshold does not carry the warning, and a reused engine does not inherit
  the last run's warning. The old code did both.
- `compute_ggv_envelope` caps `max_lat_g` per slice and returns `rollover_limited`, so the
  G-G plot cannot show a lateral g the car cannot hold without saying so. The key is
  additive; the router passes the envelope dict through unchanged.
- The measured-validation finding for `AX.llt` is restated, because the reason it was a
  documented failure no longer exists. It read: the check fails because ApexSim's peak node
  sits at 1.50 g, above the Civic's static rollover threshold t/(2h) = 1.43 g, and `a_y`
  carries no cap, so at wheel lift the tyres hold at most 5608 N of a 5890 N reference,
  -4.8 percent. With the cap the node sits at the threshold and the same check reads
  5601.5 N against 5604.6 N, -0.06 percent, which passes. Nothing was retuned: the
  threshold is computed from the measured track 1.4695 m and CG height 0.513 m, the check
  keeps its 2 percent tolerance and its reference, and it stays in the harness so a
  regression fails again, the same way `LS.llt_1g` stays after its own fix. The harness's
  coverage note no longer describes the node as 1.50 g.

## Test proof

- `tests/apexsim`: **118 passed**, including the golden gate on the unchanged golden file.
- `tests/validation/test_measured_vehicle_check.py`: **8 passed**, including the check that
  a documented failure may only start passing deliberately. The harness's own AX.llt record
  goes from FAIL at -4.78 percent to PASS at -0.055 percent.
- Fail-before: the new file `tests/apexsim/test_apexsim_rollover_limit.py` run against
  master `e7924d71`, the base this branch is now built on, fails 5 of its 7 tests (the two that pass there are the guards that
  assert nothing moves: no preset reaches its threshold, and the winged car passes its
  static threshold without rolling over).
- Guards: `test_frozen_test_hashes.py`, `test_hygiene_wave66_followups.py`,
  `test_frozen_hash_reconciliation.py` - 24 passed, 1 skipped.
- Suites that import ApexSim outside `tests/apexsim` (`test_frontend_api_prefix`,
  `test_oem_wave4`, `test_tenant_isolation`, `test_wave11_security`,
  `test_wave18_run_registry_persistence`, `test_wave22_new_routes_audit`,
  `test_wave23_maps`): 43 passed.

## Change control

`src/suspensionlab/apexsim/lap_engine.py` is not in the 82-file physics block of
`pre_phase4_3_hashes.json` and is not listed in any phase3g/3h/3h1/3o/3p manifest, so no
physics hash moves. The golden file and its test in the `tests` block are untouched, so
no test hash moves either. `pre_phase4_3_hashes.json` is not edited by this PR. The
goldens are bit-identical, so nothing published moves: what this PR changes is the
behaviour of a car that would roll over, which no preset does.
