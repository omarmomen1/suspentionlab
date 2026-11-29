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

## Decision for a clean-clone CI

Either (a) commit the manifests the tests need (they are small JSON, unlike the
SQLite files that motivated ignoring `data/`), or (b) run the phase generators
in the CI job before pytest and fail loudly if a manifest is still absent.
(b) is the honest option when the manifests must reflect a real run; (a) is
cheaper and enough if the manifests are frozen reference data. Not decided here
because it changes what CI costs to run.
