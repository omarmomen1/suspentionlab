# Wave 48: native static camber/toe parity (frozen kinematics.py re-cert)

User approval: WhatsApp, Nov 30 2026 1:30 AM EET, "yes" to "edit 2 lines in the frozen kinematics.py, in its own re-cert PR with golden and parity proof".

## Root cause
`static_camber_deg` and `static_toe_deg` are explicit scalar inputs (not derivable from the 12 hardpoints). The Python reference adds them at every step. The native binding only read 3-vectors, so it silently dropped them: GT3 zero-travel camber was 0.00 native vs -1.20 Python (BENCH-03 failed on native).
Closed-form anchor: at zero travel the spindle rotation is the identity, so camber equals the input static camber, -1.20 deg.

## Changes
1. `src/kinematics_cpp/bindings/pybind_module.cpp` (not frozen): read both scalars, add them in `solve_single_corner` and the LUT sweep.
2. `src/suspensionlab/physics/kinematics.py` (FROZEN, re-cert): remove the 2 additions on the C++ return path of `solve_kinematics` (`+ _static_camber`, `+ _static_toe`, plus the 2 variables). Otherwise the value is counted twice (GT3 -2.40 deg).
3. `pre_phase4_3_hashes.json`: kinematics.py entry updated 665ce227... to 73a83e2b..., old hash kept under `wave48_previous_hashes`. Nothing else in the file changed; all 81 frozen entries re-hash clean.
4. `tests/test_native_python_camber_parity.py` (13 strict cases, 1e-4 deg) and removal of the wave 29 strict xfail in `tests/test_sprint1_fixes.py`.

## Proof (local, native rebuilt with Eigen 3.4)
- native vs Python max abs camber difference on GT3 over -50..+50 mm: 3e-8 deg.
- Parity file: 13 pass with the fixed binary; 6 of 13 fail with the old binary (the other 7 are presets with zero static alignment, where there was nothing to drop).
- Previously failing after the native fix alone and now passing again: `test_golden_file_physics_regression::test_gt3_baseline_benchmarks_5_of_5_zero_warnings` and `test_kinematics_export_and_benchmarks::test_gt3_camber_benchmark_regression`.
- Combined run (parity, sprint1, golden defaults, golden regression, all test_kinematics_*, hand camber reference, native solver production, phase 4.3 backfill): 135 passed, 5 skipped (external dataset), 0 failed.
- 5 other test files (phase 6.3, 7.1 to 7.4): the same 15 failures before and after this change (pre-existing, unrelated), compared on the wave 45 tip with the old binary.

## Deployment caveat
Native and `kinematics.py` must ship together. A new `kinematics.py` with an OLD native binary drops static alignment on the native path. CI and wheel builds compile from source, so they stay consistent.
