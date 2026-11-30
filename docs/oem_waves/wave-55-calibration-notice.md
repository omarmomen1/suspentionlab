# Wave 55: honest NOT_VERIFIED status on forward-model calibration (option A, no physics change)

User chose option A (relayed by Main 1:57 AM Nov 30). `parameter_identification.py` (frozen) is untouched.

Finding: on the synthetic recovery check (true k_s 32000, c 2200, MR 1.0; same harness as the Living Audit) the calibrator returns k_s 30069 (95% interval 29904 to 30234), c 4312 (4150 to 4474), MR 1.20, all labelled IDENTIFIABLE with confidence 0.83 to 0.91. The true values lie outside the reported intervals. Cause not proven; hypothesis: the three parameters trade off against each other and the interval ignores it.

Change: `POST /telemetry/calibrate` now returns the same report plus `verification_status: NOT_VERIFIED`, `calibration_notice` (plain text with the numbers above), and per parameter for k_s, c, MR `verification_status` and `interval_trustworthy: false`. No existing value is changed. Helper: `backend/services/calibration_notice.py`.
Tests (`tests/test_wave55_calibration_notice.py`): annotation changes no number; the stated failure is real (this test fails on purpose if the calibrator is later fixed, as the cue to remove the notice); other parameters untouched.
Not covered: internal callers (digital_twin, post_track_loop, ai_engineering_authority) use the report directly; the frontend does not call /calibrate. Option B (frozen-file fix on its own re-cert branch) awaits the user's decision.
