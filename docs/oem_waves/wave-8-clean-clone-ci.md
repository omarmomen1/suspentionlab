# OEM wave 8 — clean-clone CI (branch `oem-wave-8-clean-clone-ci`)

Chained off `oem-wave-7-exports-tier` (base commit `40bc60f`). master untouched,
nothing pushed. No frozen physics file touched.

The problem: `data/` is gitignored, so 130 artifacts the phase 3/5 suites assert
against do not exist in a fresh clone. Measured before this wave, a clean-clone
run was red for fixture reasons alone — 375 of 2762 tests, with zero behavioural
failures among them.

The user's decision is the hybrid, and this is it:

| Piece | What it does | File |
|---|---|---|
| Artifact registry | Discovers every `data/...` fixture the tests read (130), names the producer script, classifies it `frozen_json` / `external_dataset` / `binary_runtime` | `tests/artifacts.py` |
| Fixture gate | `--report` prints the table, `--check` fails on a missing non-external artifact, `--run` executes the owning producer scripts first | `scripts/ci_generate_fixtures.py` |
| Skip conversion | Converts *only* missing-fixture failures (collect-time and run-time) into skips with a stated reason, and lists every converted test under a "clean-clone artifact gate" summary with per-class counts | `tests/conftest.py` |
| Quality gate | Adds the fixture report as a gate step, so the missing count is visible on every build | `scripts/quality_gate.py` |
| Docs | Records the decision, the classes, and the rule that an artifact only exists after a real run | `tests/ARTIFACTS.md` |

## Why the classifier cannot hide a real failure

`tests/artifacts.py` converts a failure only when the reason matches a
missing-fixture pattern (`must exist`, `Missing deliverable|file|manifest|ledger`,
`FileNotFoundError`, `No such file or directory`, `dataset not found`,
`where False = exists()|is_file()`) **and** names a data artifact. Everything
else, including `assert 3 == 4` and `KeyError: 'v1.optimize'`, returns `None` and
stays red. `test_classifier_never_hides_a_behavioural_failure` pins both sides of
that boundary.

## pytest (exact tail)

```
10 passed in 0.60s
```

(wave 8 + wave 7 suites.)

Proof the gate changes the right thing, same module that was red before:

```
$ python -m pytest tests/test_phase3h_energy_balance.py -q
sss
=========================== clean-clone artifact gate ===========================
frozen_json: 3 test(s) skipped — artifact gate [frozen_json]: fixture not in a clean clone
  SKIP[frozen_json] tests/test_phase3h_energy_balance.py::test_energy_artifacts_exist
  SKIP[frozen_json] tests/test_phase3h_energy_balance.py::test_first_principles_energy_closure
  SKIP[frozen_json] tests/test_phase3h_energy_balance.py::test_work_components_magnitudes
3 skipped in 0.27s
```

Before wave 8 the same file was `1 failed, 2 errors` on both this branch and on
untouched master.

Quality gate after the change: 4/4 PASS (release manifest, SBOM drift,
clean-clone fixtures, tenant-isolation suite).

## Caveats, stated plainly

- **Nothing is fabricated.** All 130 artifacts are still missing in this clone.
  The gate makes that visible and survivable; it does not make the provenance
  checks real. To get real checks, either commit the frozen JSON (the hybrid's
  first half) or run the producers in CI (`--run`, second half). Both paths are
  implemented; neither has been exercised here because the producers need
  licensed telemetry this box does not have.
- **CI wiring is not added to `.github/workflows/ci.yml` in this wave.** The
  script and the gate step exist and are tested; calling `--run` in the workflow
  should land once the user confirms which artifacts are frozen reference data,
  because that decides whether CI must generate them at all.
- Frontend still not compiled here; unchanged by this wave.
