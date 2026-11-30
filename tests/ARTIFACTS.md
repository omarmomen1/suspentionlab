# Test artifacts the repo does not carry

`data/` is gitignored (it also holds local SQLite files), so a fresh clone has
none of the JSON manifests that the phase 3g / 3h / 3l provenance, regime,
energy and integrity suites assert against. Those tests fail or error on a clean
clone — including on untouched `master` — with messages like:

    AssertionError: phase3g1_regime_audit.json must exist
    FileNotFoundError: data/phase3h_final_validity_manifest.json

They are not broken code and they are not evidence of a regression. They are
checks whose fixture is a generated artifact, and the artifact lives outside
version control.

## What that means

- A green full-suite run requires the artifacts to be regenerated first, with
  the phase scripts in `scripts/` (`run_phase3_validation.py`,
  `run_phase3c1_integrity_audit.py`, `run_phase3e_blind_validation.py`,
  `freeze_phase3d_baseline.py`, `freeze_phase3e_manifest.py`, and the phase3h
  drivers), then re-running the suites.
- Until then, expect roughly 50 failures/errors concentrated in
  `tests/test_phase3g*`, `tests/test_phase3h*` and `tests/test_phase3l1_*`.
- No test in that group is allowed to be deleted or silently skipped to make the
  suite green: the assertion is the point, the fixture is missing.

## Decision: the hybrid (wave 8)

The user's call is the hybrid, and this is how it is implemented:

1. **Frozen provenance JSON is meant to be committed.** `scripts/ci_generate_fixtures.py --check`
   exits non-zero when a non-external artifact is missing, so a release that
   needs a frozen manifest cannot ship without it. The manifests themselves are
   produced by a real run of the phase scripts; none is fabricated here.
2. **Release-generated artifacts are produced in CI.** `--run` executes the
   producer scripts that own the missing artifacts (`scripts/freeze_phase3d_baseline.py`
   and the phase drivers), then re-reports. CI calls `--run` before pytest.
3. **Binary-gated tests are counted, never hidden.** `tests/artifacts.py` classifies
   each missing fixture, and the pytest hooks in `tests/conftest.py` convert only
   those failures into skips with a printed reason. Every converted test is listed
   under the "clean-clone artifact gate" summary, with separate counts for
   `frozen_json`, `external_dataset` and `binary_runtime` (FMPy, terraform).
   A behavioural failure does not match the classifier and stays red.

`python scripts/ci_generate_fixtures.py --report` prints the full table at any
time; the quality gate runs it so the count is visible on every build.

What is still true: an artifact only exists after a real producer run. If a
manifest is neither committed nor generated, the tests that need it skip with a
reason rather than pretending to pass.
