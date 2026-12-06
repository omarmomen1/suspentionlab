# Design note: ride-height aero map and tire load sensitivity inside the ApexSim lap solver

Docs only. No code in this branch. Written after reading `src/suspensionlab/apexsim/lap_engine.py`, `tire_model.py`, `presets.py`, `truth_registry.py` and `pre_phase4_3_hashes.json` on the wave 26 branch.

## What the repo already has (spec conflict, flagged)
`docs/apexsim_2_0_spec.md` section 2 and 3.2 say "no tire curve, single mu 1.38". The code disagrees:
- `apexsim/tire_model.py` is a Magic Formula tire (.tir parser, MF 5.2 / 6.1 / 6.2 layouts) with load-sensitive mu, cornering stiffness and a friction ellipse. The two reference tires are labelled `ASSUMED_DEFAULT` with "class-typical, not a measured fit".
- `lap_engine._corner_loads` already feeds per-corner Fz through those tires, so load sensitivity is already in the lap time.
- Still missing, as the spec says: aero is constant. `cla_f`, `cla_r`, `cda` come straight from the manifest (`aero_cla_front_m2` etc.) and are used in `_corner_loads` (`aero * c["cla_f"]`) and in the braking/drive passes. The engine's own docstring lists "aero map dependence on ride height and yaw" as not modelled.
- So the wave 23 tire-load endpoint is a standalone calculator for a user-supplied curve and overlaps with `TireModel`. It is not a solver feature. The aero map from wave 23 is the real gap.

Decision for the user: treat the spec section 3.2 as outdated for tire, and plan only the aero map. Tire work that remains is pressure and temperature scaling (listed as `not_modelled` in `TireModel.to_dict`).

## Frozen files
None of the 81 files in `pre_phase4_3_hashes.json["physics"]` is under `src/suspensionlab/apexsim/` (all are `src/suspensionlab/physics/...`). The ApexSim 2.0 engine is not frozen by hash. The user's rule still applies in spirit: "don't mess anything" means defaults must stay bit-identical. So there is no re-cert PR, but there is a golden-file gate (below). If the plan later needs a change under `physics/`, stop and use the PR #2 procedure.

## Change needed
1. Manifest: optional `aero_map` field (the wave 23 `AeroMap` shape: front/rear ride-height axes, Cl, Cd, optional front balance, source, source_kind). Absent means today's constants.
2. `lap_engine`: when a map is present, replace `c["cla_f"]`, `c["cla_r"]`, `c["cda"]` with values interpolated at the current front and rear ride height. Ride height at a node depends on wheel travel, which depends on loads, which depend on aero. Two options:
   - A (smaller): use the previous node's converged ride height (one-node lag). Cheap, deterministic, stated as an approximation.
   - B: fixed-point iteration per node (2 to 3 passes, tolerance stated). More exact, slower.
   Recommend A first, label it, measure its error against B on the two reference circuits, and only ship B if the gap matters.
3. Out of map: refuse the run (`OUT_OF_MAP`) instead of clamping or extrapolating, as the wave 23 evaluator does.
4. Truth registry: new parameters carry provenance. A map with `USER_SUPPLIED` or `CFD` kind never produces a "measured" label; run output states the map source. Seconds figures stay spec hypotheses until a correlation run exists.
5. `run_hash`: the manifest hash must not change when no map is supplied. The canonical form has to omit the field when None. This needs a test, not an assumption.

## Golden tests that prove unchanged defaults
Before touching the engine, on a branch:
1. Capture, for each reference preset (`preset-fsae-300kg`, `preset-gt3-1300kg`) times each reference track (`ref-flat-skidpad-40m`, `ref-elevation-circuit`): `lap_time_s`, `run_hash`, and SHA-256 of the speed profile, corner loads and ride-height arrays as raw float64 bytes. Store as a golden JSON.
2. After the change, assert equality exactly (`==` on the hashes and `np.array_equal`), not `approx`. Any difference fails the build.
3. Add a "map equal to the constant" test: a flat map with Cl and Cd equal to the manifest constants must reproduce the default lap time within a stated float tolerance. That proves the interpolation path is wired, without claiming physics.
4. Add a monotonic test: a map with more rear downforce at lower rear ride height must not increase lap time on the elevation circuit (direction only, no number).
5. Existing `tests/apexsim/*` (conservation, why-chain attribution sums, router API single mount) must pass unchanged. `test_mount_is_the_only_v1_change` stays as it is.

## Re-cert plan
No frozen-hash change expected, so no re-cert PR. If any golden value in step 2 moves, stop: the change is not allowed to ship as "additive". Report the exact file and delta to Main before pushing, as the frozen-physics procedure requires.

## Effort and value
About 2 to 3 days of focused work for option A with tests. Value case: the spec calls it the cheapest large accuracy gain and the first thing a paying team will test. Its size in seconds is a hypothesis (spec: 0.15 s per 10 mm rear ride height at Spa, 0.9 s error-budget term) until a map and a logged lap exist. The blocker is data: no real aero map is in the repo. Without a team's CFD or wind-tunnel map, the feature can only be shown with a user-supplied map, which is the honest label.

## Open questions for the user
1. Spec section 3.2 (no tire curve): confirm it is outdated.
2. One-node ride-height lag (A) or per-node iteration (B).
3. Who supplies the first real aero map (a recruited team, or published data).
