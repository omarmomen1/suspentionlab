# Wave 9: audit gate honesty and Linux hash check

Base: wave 8 (bfe6344). No frozen physics file and no pre_phase4_3_hashes.json change.

## Changes
| Item | Status | Files | Proof |
|---|---|---|---|
| Hardcoded `d:/project` root removed (derived from `__file__`) | DONE | phase3o/phase3p_case_service.py, tests/test_phase3p_preregistration.py | tests/test_wave9_audit_gate.py |
| "missing" vs "modified" physics hash status | DONE | phase3p_case_service.py (`physics_hash_status`), test_phase3p test_14 | test_physics_hash_status_separates_missing_from_modified |
| Classifier: "Missing required deliverable", native kinematics_core unavailable -> binary_runtime | DONE | tests/artifacts.py | test_classifier_widened_but_still_strict |
| Frozen-hash gate runs on Linux CI as its own step | PARTIAL | patch ci-hash-gate-step.patch (not in this PR) | The push token has no `workflow` scope, so a maintainer applies the patch. The full `pytest tests/` step already runs test_14 and test_28 on ubuntu-latest. |

## Change-control finding (logged honestly)
`src/suspensionlab/physics/kinematics_facade.py` differs from the frozen manifest
(actual sha256 prefix 0963f0b4adfd, recorded d94e8a3fbd36). The recorded hash is the
file as of commit 873c50b (Wave 5A-2). Commit b3521dc ("fix(kinematics): wave 8 ...",
2026-11-28) changed it afterwards and the baseline was not re-certified. The change is
stated by the owner to be intended. Hash file is NOT edited here. A separate,
single-purpose Baseline Re-Certification branch is pending the owner's review of the diff.
Until then `test_28_production_physics_unchanged` stays red on purpose.

## Still red on a clean clone, by design
- test_28 (real drift above).
- test_phase3l_fastapi_rest_endpoints: route returns 500 because the external dataset CSV is absent (not distinguishable by message from the assertion; left red).
- 2 kinematics invariance tests: need native kinematics_core (now classified binary_runtime).
