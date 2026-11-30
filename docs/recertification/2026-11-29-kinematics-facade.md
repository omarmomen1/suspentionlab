# Baseline re-certification: kinematics_facade.py

Date: 2026-11-29. Approval: owner Omar Momen, WhatsApp message wamid.HBgMMjAxMDAxMjQ0ODQzFQIAEhgWM0VCMDJBNjFBQTdBNTlGQ0E1MzM1MQA= (2026-11-29 07:56 EET), confirming the b3521dc diff matches his intent and signing off this re-certification PR.

## What changed in pre_phase4_3_hashes.json
Exactly one entry:
`src/suspensionlab/physics/kinematics_facade.py`
- recorded: d94e8a3fbd36e86892a6fd05377d795a880fcdf7c801b216012edcbbf3e8df86 (file as of commit 873c50b, Wave 5A-2)
- new:      0963f0b4adfd0730f5c7daf4d339db0ba07eed6a096f6badbefccb5bfde38656 (file as of commit b3521dc)

No other hash, file or physics module is touched by this PR.

## Source commit
b3521dc "fix(kinematics): wave 8 - report active backend, fallback banner, scope notes,
and non-converged step tracking" (2026-11-28). +40/-3 lines in this file.

## Justification
Metadata and ordering only: active-backend reporting, fallback banner, scope notes,
non-converged step counters, and hardpoint validation before backend creation.
Owner statement: zero solver math changed.

## Change-control gap (logged)
The baseline was not re-certified in the same change as b3521dc, so
test_28_production_physics_unchanged was red on master from 2026-11-28 until this PR.

## Test proof (Linux, Python 3.10, native kinematics_core NOT built in this environment)
- tests/test_phase4_3_historical_backfill.py::test_28_production_physics_unchanged: fails on master, passes with this change.
- golden_defaults, golden_file_physics_regression and all tests/test_kinematics_*.py: 74 passed, 1 skipped (native extension absent).
- Strict-mode native kinematics checks run in GitHub Actions with the C++ extension.
- Unrelated failures present before and after this PR (not caused by it): test_phase6_3 test_44 (missing gitignored manifest), test_phase7_1 test_20 (NUL-byte fixture), alembic and FMPy runtime tests.
