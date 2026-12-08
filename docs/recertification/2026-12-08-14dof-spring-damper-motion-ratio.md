# Baseline Re-Certification: 14-DOF spring and damper rates through the motion ratio

Cycle: `WAVE_14DOF_SPRING_DAMPER_MOTION_RATIO`
Date: 2026-12-08
Physics PR: `fix/14dof-spring-damper-motion-ratio`

## What changed

`DynamicVehicleParams.k_spring_front_nm`, `k_spring_rear_nm`, `c_damper_front_nsm` and
`c_damper_rear_nsm` are quoted at the spring and at the damper. `motion_ratio_front` and
`motion_ratio_rear` are spring travel divided by wheel travel. A rate quoted at the spring
therefore reaches the wheel as `k * MR^2`, and a damper rate as `c * MR^2`.

`DynamicLapSimulator.compute_derivatives` used both as if they were already wheel rates and
never read `motion_ratio_*`. The rest of the codebase already applies the lever:
`lap_sim.py:756-760` computes `k_wf = k_spring_front_n_m * motion_ratio_front ** 2`, and
`apexsim/lap_engine.py:310` returns `k_spring_f * mr_f * mr_f`. The 14-DOF force law was the
outlier. The front ARB balance report line takes the same lever, so the spring and the bar in
that ratio are quoted in the same frame.

This is a force law brought into line with the rest of the codebase. It is not a correction
that makes the model right: see the labelling note below.

## Files and hashes

| file | previous sha256 | new sha256 | change |
|---|---|---|---|
| `src/suspensionlab/physics/dynamic_lap_sim.py` | `692da03510c625511fffffad48ac45e35388a2901456a8998295f535a35aa628` | `7652713cd0909703eb0d38eb78492ce51269ddd645be79b03724b65a7f92b152` | behaviour: the four suspension force terms and the front ARB balance report line |
| `src/suspensionlab/physics/suspension_aero_coupling.py` | `05f9ff837d5255d01b551e1566f9f9c03a956d5cab02a1edff928b35e38e4c2d` | `ff2abc6a5bbf169ba235e7da270cc022ae3124af00a6992ae7dff29a8fab7829` | docstring only: the `SuspensionConfig` notes printed the pre-fix roll-stiffness formula. No behaviour change. |

The second file moves inside this wave because a docstring that prints the old formula is the
same defect as the code. It is re-certified here rather than moved silently.

## Goldens re-recorded

Same circuit, `tests/test_14dof_telemetry_channels.build_test_circuit`:

| channel | before | after |
|---|---|---|
| lap time | 26.09 s | 26.079 s |
| speed sum | 99977.50959724313 | 99987.71003434117 |
| wheel-load sum | 28015921.478302293 | 28126250.233300537 |
| max speed | 202.07 km/h | 202.07 km/h (unchanged, not re-recorded) |

## Evidence that the lever is applied once

Sweeping each motion ratio with everything else fixed, and recording lap time, speed sum and
wheel-load sum at each point.

Front (rear held at 0.92):

| MR_f | lap time | speed sum | wheel-load sum |
|---|---|---|---|
| 0.75 | 26.064 | 100014.72060637164 | 28238426.68373846 |
| 0.80 | 26.070 | 99980.35976442488 | 28185559.407344148 |
| 0.88 | 26.079 | 99987.71003434117 | 28126250.233300537 |
| 0.95 | 26.085 | 100006.83706641226 | 28085038.231497303 |
| 1.05 | 26.093 | 100018.40604789736 | 28030524.134062875 |

Rear (front held at 0.88):

| MR_r | lap time | speed sum | wheel-load sum |
|---|---|---|---|
| 0.80 | 26.077 | 99997.3537752371 | 28199631.380616553 |
| 0.86 | 26.078 | 99992.30327806203 | 28159010.606702693 |
| 0.92 | 26.079 | 99987.71003434117 | 28126250.233300537 |
| 1.00 | 26.080 | 99981.82949274188 | 28091471.297293484 |
| 1.08 | 26.081 | 100032.37985105539 | 28077351.686731137 |

- Wheel-load sum falls strictly and smoothly as either motion ratio rises.
- Lap time rises strictly and smoothly as either motion ratio rises.
- Speed sum is not monotonic (it dips and recovers, spread about 0.05 percent). It cannot be
  evidence either way: sum of sampled speeds times the fixed step is distance travelled, so on
  a fixed circuit it is near-invariant and its wiggle is lap-line detail.
- Decisive check: at `MR_f = MR_r = 1.0` the new code reduces exactly to the previous force law
  and reproduces the pre-wave numbers to the last digit: lap time 26.09, speed sum
  99977.50959724313, wheel-load sum 28015921.478302293. The lever is applied once, in one
  place, and nothing else in the solver moved.

## Labelling

These numbers are internally consistent, not validated. There is no measured vehicle data in
this repository, so no lap time, load sum or speed sum from this model has been checked against
a real car. Anything that displays one of these numbers must carry that label.
