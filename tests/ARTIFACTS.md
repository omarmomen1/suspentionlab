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

## The gate's rule (Dec 8 2026)

A guard whose artifact is present must FAIL. A guard may only skip when the failure message names
an artifact that is (a) absent on disk and (b) declared unprovable in `tests/unproven_artifacts.json`.
Anything else stays red, including a message that names nothing and a message that names an
undeclared file. `tests.artifacts.judge` holds the rule; `classify` is a thin wrapper on it.

The unprovable set is pinned by nodeid in the same ledger, under a ceiling stated here rather than
derived from the pin it bounds:

    unproven guard ceiling: 521

Where that number comes from, with its composition, because a ceiling with a total and no
composition is a number nobody can check:

- 517 is what a full run measured and printed as its observed set (job 147467215398 on 56b0cbe3,
  "artifact gate: 517 guards unproven, 379 of them because the licensed Stanford dataset is
  absent"): 379 external_dataset, 109 frozen_json, 29 binary_runtime.
- No second term, and that is the change. Three guards used to be added on top of the measurement
  because the Physics & Golden Deploy Gate skipped them while a full run proved them. Each one
  constructs CppKinematicsBackend(strict_mode=True) and asserts against the C++ extension, and that
  job did not build the extension, so the pin carried them to keep the job green. The job now
  builds it (ci.yml, "Build native kinematics_core extension"), so each of the three runs and
  passes there instead of skipping, and a full run still proves them:
  tests/test_native_solver_production.py::test_error_injection_singular_geometry_native_exception,
  tests/test_native_solver_production.py::test_native_solver_provenance_and_metadata and
  tests/test_native_solver_production.py::test_native_vs_python_numerical_parity. One set, one
  number, 517 in both jobs.

The pin is that measurement, and the ceiling is the same measurement. The number comes from a run
of the tree, never from `len(unproven_guards)`. It was 317 until Dec 8 2026, which was exactly the
pin's own total wearing the word ceiling, and before that 309, the pin's total minus its
non-licensed subset. Both were numbers compared against themselves, which is the failure this
paragraph exists to prevent. It read 520 for part of Dec 8 2026 while the ledger carried those
three extension guards on top of the measurement; it moved down to 517 when the job that skipped
them was given the extension to build. Down, with the environment gap closed, is the only direction
this number is allowed to move without someone grounding an assertion.

This branch's own full run is the confirming measurement. If it prints a different observed set,
that difference is a guard the tree gained, not a gate that started seeing things, and the number
here moves in that commit with the difference named.

A guard that becomes unproven without being pinned fails the run, on any run. Losing a pinned guard,
or exceeding the ceiling, fails a full run. The summary line a run prints is:

    artifact gate: <N> guards unproven, <M> of them because the licensed Stanford dataset is absent
      ceiling: <N> unproven against a ceiling of <C> (tests/ARTIFACTS.md)

On a partial run the ceiling is not evaluated, and the line says so in words rather than printing a
comparison it did not make:

    ceiling not checked: this was a partial run, so the whole unproven set was not visible (<N> seen here, ceiling <C>). Only new unproven guards are judged.

That tally rides on each report's `user_properties`, so it aggregates across pytest-xdist workers;
a per-process list would print nothing on a parallel run.

## Why CI does not download the dataset

With the Stanford CSV present, the producer chain turned 242 skips into runs, but 24 of them failed on numbers and
service-signature drift that the skips had been hiding. Until those are fixed, CI keeps the counted skips.
The CSV is never committed (CC BY-SA 4.0, DOI 10.25740/hh613qz0317).

### The four guards this ceiling gained on 11 Dec 2026, and why each is legitimate

#617 and #619 added disclosure tests that read artifacts the producer writes, and `data/` is
gitignored, so on a clean clone they cannot be taken and they skip with a stated reason. Four of
them, all named in `tests/unproven_artifacts.json` with this reason beside them:

- `tests/test_phase3h_aero_domain_disclosure.py::test_the_run_record_carries_the_aero_domain_of_the_baseline`
- `tests/test_phase3h_aero_domain_disclosure.py::test_every_counterfactual_carries_its_own_aero_domain_record`
- `tests/test_phase3h_aero_domain_disclosure.py::test_the_validation_status_states_the_fraction_and_the_worst_excursion`
- `tests/test_phase3h_attitude_join_disclosure.py::test_the_run_ledger_carries_the_attitude_join_record`

Each depends on `data/phase3h_longitudinal_ledger.json` or `data/phase3h_counterfactuals.json`, which
exist only after a run of `scripts/run_phase3h_forensic.py`, which in turn needs the licensed Stanford
dataset. They are pinned rather than dropped because the alternative was deleting tests to keep a
number still, which is what this ceiling exists to prevent. 517 + 4 = 521, and the number moves only
with a written reason like this one.
