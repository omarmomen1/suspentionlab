# Wave 31: aero map through the ApexSim API

`vehicle.aero_map` (new, optional) on the `/api/v2/apexsim` run routes. A map can also sit inside `vehicle.manifest`. Supplying both is a 422.

- Validated as `AeroMapSpec` (strictly increasing positive ride-height axes, grid shapes, finite non-negative CLA, provenance and source text required). Bad input is a 422, never a 500.
- The run is labelled `AERO_MAP:<provenance> source=...` in the epistemic warnings and gets a different run hash.
- Out-of-map ride heights refuse the run (422 through the existing simulate error path).
- Without a map nothing changes. No map ships with the product: this is the intake for real CFD or wind-tunnel data.

Files: `apexsim/router.py` only (no physics, no frozen file), plus `tests/apexsim/test_router_aero_map.py`. Existing router tests pass (13 total with the new ones).

Limit: the out-of-range API test only asserts no 500, because a thin map on a skidpad may not move ride height out of range. The engine-level refusal is proven in `test_aero_map.py`.
