#!/usr/bin/env bash
# Physics deploy gate.
#
# The deploy path used to verify 7 of 441 test files: one golden file plus six
# unrelated selectors. The golden job's other selectors, the frozen-physics hash
# gate and the physics benchmarks were all outside it, so master could ship a
# broken solver as long as the full suite (40+ minutes) was not the gate.
#
# This runs the physics evidence that matters in one pytest invocation, in the
# shape the deploy path needs: no coverage, no services, no network. It is called
# by .github/workflows/physics-deploy-gate.yml, which deploy-production.yml
# requires before the deploy job starts.
#
# Three suites were missing from this list while the gate claimed to catch exactly
# their class of failure: the ApexSim golden comparison, the recorded-output hash
# guard, and the frozen-physics hash guard inside the hygiene wave66 file. The gate
# could therefore pass on a golden mismatch or a drifted frozen hash. All three are
# below; with them in, a broken golden fails the gate instead of shipping.
#
# Keep this list honest: if a solver file gains tests that matter, add the glob;
# do not add a directory that pulls in unrelated API or E2E tests.
set -euo pipefail

cd "$(dirname "$0")/.."
export PYTHONPATH="${PYTHONPATH:-src}"

SELECTORS=(
  # --- Frozen v1 physics: the 81 protected files and the Phase 3O/4.3 manifests.
  tests/test_phase3p_preregistration.py::test_14_production_physics_hashes_unaltered
  tests/test_phase4_3_historical_backfill.py::test_28_production_physics_unchanged
  tests/test_wave9_audit_gate.py
  # The guard that names a drifted file in the frozen physics block. The rest of the
  # hygiene wave66 file is not the gate's business; this one test is.
  tests/test_hygiene_wave66_followups.py::test_frozen_physics_hashes_are_clean_and_complete
  # The recorded outputs and the tests that pin them (the "tests" block of the manifest).
  tests/test_frozen_test_hashes.py

  # --- Golden files and the selectors the ci.yml golden job runs.
  tests/apexsim/test_golden_engine_defaults.py
  tests/test_golden_file_physics_regression.py
  tests/test_native_solver_production.py::test_native_vs_python_numerical_parity
  tests/test_dynamic_lap_acceptance.py::test_case_b_physical_spin_out_safe_termination
  tests/test_kinematics_export_and_benchmarks.py::test_csv_export_format_and_headers
  tests/test_matlab_toolbox.py::test_quarter_car_params_parity
  tests/test_report_and_artifact_integrity.py::test_decision_report_13_point_provenance_and_headers

  # --- Benchmarks (the same suite the ci.yml physics-benchmarks job runs).
  tests/physics_benchmarks/

  # --- Solver behaviour, by family. Globs so new solver tests join the gate.
  tests/test_physics*.py
  tests/test_quarter_car*.py
  tests/test_half_car*.py
  tests/test_full_car*.py
  tests/test_kinematics*.py
  tests/test_tire*.py
  tests/test_tyre*.py
  tests/test_native*.py
  tests/test_solver_contract.py
  tests/test_solver_serialization.py
  tests/test_dynamic_lap*.py
  tests/test_dynamic_tire*.py
  tests/test_lap_sim_physics_validation.py
  tests/test_lap_sim_dynamic_tire_coeffs.py
  tests/test_lap_sim_tire_calibration.py
  tests/test_14dof*.py
  tests/test_real_vehicle_dynamics_and_lap_sim.py
  tests/test_phase2_physics_enhancements.py
  tests/test_anti_geometry_physics.py
  tests/test_corner_exit_stability.py
)

echo "== physics deploy gate: ${#SELECTORS[@]} selectors =="
python -m pytest -q --no-header -p no:cacheprovider --durations=10 "${SELECTORS[@]}"
