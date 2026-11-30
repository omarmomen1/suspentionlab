# Wave 62 - two CI failures from the bundle, and why master's Living Audit is red

Run 46384621517 (bundle PR #53, commit 3853951) failed `Python Unit Tests`:
**2 failed, 2393 passed, 529 skipped**, and every downstream job was skipped as a result.

## Failure 1 - `test_wave5a2_remediation.py::test_cpp_return_path_applies_static_alignment`

`assert 0.0 == -1.2 +/- 1e-9` on zero-travel camber.

Cause: a stale contract, not a physics regression. Wave 48 (in this bundle) moved the static
alignment offset into the native binding: `kinematics_core` now extracts `static_camber_deg` /
`static_toe_deg` from the hardpoint dict and adds them inside the solver, and
`kinematics.solve_kinematics` no longer adds them again on the C++ return path (adding them in
both places double-counted, giving -2.40 deg instead of -1.20 on the GT3 hardpoints). The old
test asserted the Python-side add, and its fake backend does not emulate the native solver, so
it read 0.0.

Replaced with two tests:

- `test_cpp_return_path_does_not_double_count_static_alignment` - asserts the static values reach
  the backend as inputs and that the return path does not add them a second time.
- `test_cpp_python_static_alignment_parity_real_backend` - end-to-end parity on the real native
  extension: zero-travel camber is -1.2 deg on both backends, and camber/toe agree to 1e-6 at
  every step. Measured agreement on this machine: 1.9e-10 deg.

## Failure 2 - `test_remediation_release_gate.py::test_decision_report_ed25519_api_and_13_attributes`

`Ed25519 independent signature verification failed.`

Cause: the test rebuilt the canonical 13-attribute governance payload with
`report_version="BUILD-REL-2026.1"`. Wave 52 replaced that literal with the real git commit
(`build_id.resolve_build_id()`, `"UNSET"` when nothing is injected), so the rebuilt payload no
longer matched what the API signed. The test now uses `resolve_build_id()` for the same field,
so it signs what the service actually signed.

Not proven locally: this test needs Python 3.11 (`tomllib`) and a Postgres instance, neither of
which is available in this sandbox. CI proves it.

## Master's Living Audit failure (context, not fixed here)

Master CI run 46381750270 is red at `Living Audit Evidence & Compliance Pipeline`. The two failing
probes are the same one, twice:

| Suite | Probe | Expected | Actual | Tolerance |
| --- | --- | --- | --- | --- |
| Independent Scientific & Numerical Validation | KNOWN WEAKNESS: Calibrated Damping Recovery | 2200 Ns/m | 4405.26 | 500 |
| Hostile Scientific Re-Audit Harness | KNOWN WEAKNESS: Recovered Damping c (True: 2200) | 2200 Ns/m | 4405.26 | 500 |

Reproduced on master (88bb2b8) in this sandbox: 20/21 pass, damping recovered 4312 Ns/m, 2x the
true value. On this bundle branch the same harness reports 22/22 pass with 2187 Ns/m (error 13),
because wave 56 fixed the calibration. So master's red is the known damping weakness that #53
already fixes; it is not a new defect.
