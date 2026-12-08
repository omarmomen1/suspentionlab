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

## Decision: the hybrid (Omar, Nov 29 2026, WhatsApp)

Commit small frozen provenance JSON, generate fixtures deterministically in CI, count binary-gated
skips, and give external-dataset tests an explicit counted skip, never hidden. What that means in
practice today (Dec 3 2026, `python scripts/ci_generate_fixtures.py --report`):

- 130 artifacts declared, 130 missing.
- 100 have a producer script, and every one of those producers needs
  `data/external/stanford_vw_golf_thunderhill_2023_11.csv` (Stanford, CC-BY-SA; whether to ship it
  is Omar's licence decision). Without it they cannot run, so none can be generated in CI today.
  The `freeze_*` producers would also rewrite tracked manifests under `docs/` from a partial file set.
- 29 have no producer script in the repo (phase3k1/3l/3l1/3l2/3m/3m1/3n/3o/3p results and manifests).
- 1 is the dataset itself.

So no frozen JSON can be committed or generated honestly yet; nothing is fabricated. The skips are
converted by `tests/conftest.py` with a stated reason and printed, per class and per test, in the
"clean-clone artifact gate" summary:

- `frozen_json`: provenance JSON missing; producer needs the dataset or does not exist.
- `external_dataset`: the Stanford CSV itself.
- `binary_runtime`: FMPy / terraform / native binary missing.

CI runs `python scripts/ci_generate_fixtures.py --run` before pytest. With the dataset absent it
runs nothing and prints which producers it skipped and why. Once the dataset is available in CI
(or the manifests are committed), the same step generates them and the skip count drops without any
test change. A behavioural failure does not match the classifier and stays red.

## Dataset in CI (option A, restored)

CI downloads the one Stanford file the fixtures use (`Nov2023/2023-11.csv`, CC BY-SA 4.0, DOI 10.25740/hh613qz0317)
and checks its SHA-256 against `docs/phase3_dataset_manifest.md`. It is never committed. If the download or the
hash check fails the step fails the job: a suite that skips when its data is wrong reads as green, and that is worse
than a suite that fails.

With the file present the producer chain turns 242 skips into runs, and 23 of those runs fail on numbers and
service-signature drift that the skips had been hiding. Those failures are the point of this change: they are
visible in CI now instead of hidden behind a skip, and they are the current work list. Do not make the suite
green by editing an expected value or adding a skip - fix the defect, or record the drift honestly.
