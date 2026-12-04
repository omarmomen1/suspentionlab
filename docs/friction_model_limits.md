# Friction model: what the code does and where it differs from the textbook

Status: documentation only. No source file and no frozen hash was changed to write this page.
Covers the quarter-car, half-car and full-car dry-friction terms (Coulomb and Stribeck).

## Does anything live use this?

No. Every friction parameter defaults to zero (`stribeck_fs = stribeck_fc = coulomb_friction = 0`), so the
friction branch is off. No API route, frontend field, preset or test turns it on, other than
`tests/test_optimizations.py` (constructor checks) and
`tests/test_quarter_car_nonlinear_spring_and_stribeck.py` (the behaviour described below). It can only be
reached by building the parameter object directly in Python. This is a documentation gap, not a live defect.

## 1. The law as implemented

Suspension velocity `v = dz_s - dz_u` [m/s] (per axle in the half-car, per corner in the full-car).
Force on the wheel side:

    fric(v) = ( Fc + (Fs - Fc) * exp( -(v / vs)^2 ) ) * tanh( v / W ) + sigma * v
    F_wheel = fric * MR                      (quarter-car only; the half-car and full-car add fric directly)

| Symbol | Parameter | Unit | Role |
|---|---|---|---|
| Fs | `stribeck_fs` (`_f`, `_r` in half/full car) | N | Static friction level. Must be at least Fc. |
| Fc | `stribeck_fc` | N | Kinetic (Coulomb) level, the value at speeds well above vs. |
| vs | `stribeck_vs` | m/s | Speed scale of the fall from Fs to Fc. Must be above 0. Default 0.01. |
| sigma | `stribeck_sigma` | N per (m/s) | Viscous slope, added linearly at every speed. |
| W | fixed literal 0.01 | m/s | Width of the tanh that stands in for sign(v). Not a parameter. |
| MR | `MR` | - | Motion ratio, refers the force to the wheel. |

The older Coulomb-only term is `coulomb_friction * tanh(v / W)` (times MR in the quarter-car), used when
Fs and Fc are both zero. The Stribeck term is used as soon as either is above zero.

## 2. The smoothing width W

`sign(v)` is replaced by `tanh(v / W)` with `W = 0.01 m/s` (10 mm/s). The stated reason, in the code comment at
`full_car.py` (`_get_damper_fast`) and in `project_summary.md`, is to keep the Jacobian finite at `v = 0` and the
force strictly dissipative, so the integrators do not chatter.

The literal 0.01 appears at ten sites and is not a named constant or a parameter:

| File | Sites |
|---|---|
| `src/suspensionlab/physics/quarter_car.py` | 4 (Stribeck and Coulomb, in both ODE paths) |
| `src/suspensionlab/physics/half_car.py` | 4 (front and rear, Stribeck and Coulomb) |
| `src/suspensionlab/physics/full_car.py` | 2 (the numba kernel `_get_damper_fast`) |

These three files are hash-frozen (`pre_phase4_3_hashes.json`), which is why this note lives in `docs/` and
the sources were not annotated.

## 3. The consequence

`W` and the default `vs` are the same number (0.01 m/s). The smoothing is as wide as the effect it should
resolve, so the dry-friction peak does not reach Fs. For Fs = 100 N, Fc = 50 N, sigma = 0, the peak of the dry part:

| vs [m/s] | Peak with W = 0.01 (as coded) | Peak of the standard curve |
|---|---|---|
| 0.002 | 50.00 N | 100 N |
| 0.005 | 50.00 N | 100 N |
| 0.01 (default) | 52.09 N | 100 N |
| 0.05 | 89.28 N | 100 N |
| 0.2 | 98.41 N | 100 N |

In plain terms:

- At the default vs, Fs = 100 / Fc = 50 gives a peak of about 52 N, not 100 N.
- Setting `stribeck_vs` at or below about 0.01 m/s gives exactly Coulomb friction at Fc, with no Stribeck dip at
  all. `stribeck_vs` only changes the result when it is larger than W.
- `stribeck_fs` therefore does not set the breakaway force in the way its name says. It sets how far the peak
  rises above Fc, and the rise is limited by W.
- `sigma` is not affected.

Worked values at vs = 0.01: at v = 0.01 m/s, (50 + 50 e^-1) * tanh(1) = 68.394 * 0.761594 = 52.09 N; at v = 0.02 m/s,
(50 + 50 e^-4) * tanh(2) = 50.916 * 0.964028 = 49.08 N. These and the other properties (odd symmetry,
continuity through zero, high-speed limit Fc + sigma v, viscous slope, peak between Fc and Fs) are asserted in
`tests/test_quarter_car_nonlinear_spring_and_stribeck.py`, which pins the behaviour as coded.

How much a simulated result moves (default car, one run each, comparing the coded law with W set to vs/10 in
memory, friction off as the base):

| Case | Quantity | Friction off | Coded law | W = vs/10 |
|---|---|---|---|---|
| ISO B, 30 m/s, 5 s, Fs 100 / Fc 50 | rms body acceleration | 0.755 m/s^2 | +7.07% | +7.32% |
| ISO B, 30 m/s, 5 s, Fs 100 / Fc 50 | peak suspension travel | 11.85 mm | -3.39% | -3.99% |
| ISO B, 30 m/s, 5 s, Fs 400 / Fc 200 | rms body acceleration | 0.755 m/s^2 | +35.6% | +40.7% |
| 40 mm step, Fs 100 / Fc 50 | rms body acceleration | 1.047 m/s^2 | -0.07% | +0.04% |

Single runs, quarter-car only. Half-car and full-car were not re-run with a different W.

## 4. What the standard curve does, and the open decision

The usual Stribeck law is `F(v) = [Fc + (Fs - Fc) exp(-(|v|/vs)^d)] sign(v) + sigma v` with `d = 2` here.
Fs is the breakaway force as `v` goes to 0 from above. Fc is the level well above vs. vs is the speed scale of
the fall. To integrate it, `sign(v)` is smoothed as `tanh(v/eps)` with eps well below vs. With `eps = vs/10` the peak
for Fs 100 / Fc 50 / vs 0.01 is about 95.7 N, and it tends to 100 N as eps goes to 0.

Whether to move to that form is a modelling decision and has not been taken. It would change friction-bearing
results (table above), it needs a half-car and full-car pass, the choice of eps affects integrator stiffness
near `v = 0`, and it touches the three frozen files, so it is a re-certification. If it is done, name the
smoothing width as a constant in the same change so the files are re-hashed once.

Until then, treat `stribeck_fs` as the level the peak rises towards, not as a breakaway force, and do not set
`stribeck_vs` below 0.01 m/s expecting a sharper dip.
