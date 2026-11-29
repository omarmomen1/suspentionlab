# Wave 29: native vs Python static camber (finding, not fixed)

Found when wave 26 made CI build the native `kinematics_core`.

For the GT3 touring hardpoints, 21-step sweep over +/-50 mm:

| backend | camber at -50 / 0 / +50 mm travel |
|---|---|
| Python reference | +0.63 / -1.20 / -3.60 deg |
| native (`auto` once the .so exists) | +1.83 / 0.00 / -2.40 deg |

The native curve is shifted by about +1.2 deg, which is the static camber. Benchmark BENCH-03 (Static Neutral Camber, reference -1.25 deg, tolerance 35%) therefore PASSes on Python and FAILs on native (error 100%).

Not caused by waves 1-28. The code is in the frozen kinematics area and is the same on master; CI never built the native extension before wave 26.

## What this wave does
Only marks `test_item3_gt3_default_preset_passes_physical_benchmarks` as strict xfail when the native extension is importable, with the reason above. It flips red when the discrepancy is fixed, and it stays a normal test (passing) when native is absent. No frozen file touched.

## Open decision (user)
Fix native or the facade (frozen, own re-cert PR with golden proof), or accept and document. Until then anything computed with the native backend carries camber without the static offset.
