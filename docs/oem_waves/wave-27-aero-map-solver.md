# Wave 27: optional ride-height aero map in the ApexSim lap engine

Option A from `design-aero-tire-solver-integration.md`. Judgment call, reversible: drop the branch and nothing else changes.

## What changed
- `truth_registry.py`: new optional `AeroMapSpec` and `VehicleTruthManifest.aero_map` (default `None`). Caller supplies provenance, source text and the grids (CLA front and rear in m^2 over front/rear ride height). ApexSim ships no map and invents no numbers.
- `run_hash()` and `to_dict()` add an `aero_map` key only when a map is present, so every map-less hash is unchanged. A map is a different run and gets a different hash.
- `validate_manifest()` adds an `AERO_MAP:<provenance> source=...` warning and counts the map's provenance. An `ASSUMED_DEFAULT` map keeps the tier at `MIXED_ASSUMED`.
- New `aero_map.py`: bilinear evaluation.
- `lap_engine.py`: with a map, CLA per node comes from the previous pass's wheel travel at that node (front and rear axle means). Pass 0 uses the static ride height. Drag area stays the manifest's single CdA (not mapped). The GGV envelope uses the static-ride CLA.
- Out of map is refused, never extrapolated: the iteration clamps, then the converged ride heights must sit inside the map or the run raises `LapEngineError`.

## Gate
`tests/apexsim/test_golden_engine_defaults.py` was captured before the change (commit 61388ed) and passes unchanged: run hash, lap time and bit-exact speed, load and ride-height array hashes for both presets on skidpad and circuit.

## New tests (`tests/apexsim/test_aero_map.py`)
Flat map equal to the constants reproduces the default lap time (rel 1e-9) with a different run hash; map changes hash and is labelled; +10% downforce is faster (direction only, no magnitude claim); out-of-range is refused; bad grids rejected. Existing `tests/apexsim`: 69 pass.

## Not done
No API field to upload a map yet. The map source is still to be chosen by the user.
