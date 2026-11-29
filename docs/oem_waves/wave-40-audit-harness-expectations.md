# Wave 40: audit harness expectations

Scripts and one test only. No physics, no frozen files, `parameter_identification.py` untouched.

Three harness checks failed on master with the native solver present. Each was a wrong expectation, not a product bug:

- Camber gain rate: expected +0.056 deg/mm, products return -0.0547. Native, the Python reference and a new stdlib hand calculation (`scripts/_hand_kinematics.py`) agree to about 1e-4 deg. The old value had the right size and the opposite sign. The check now uses the hand calculation (tolerance 0.002). `tests/test_hand_camber_reference.py` pins the hand calculation to the Python reference backend.
- Calibration residual reduction: was a two-sided band 10 +/- 15 that failed a better fit (73.5 %). Now a one-sided floor of 50 %. The floor is a judgement call.
- Corrupted-data confidence: was a two-sided band 0.50 +/- 0.45 that failed the correct answer (0.0, UNIDENTIFIABLE). Now a ceiling of 0.30, plus a clean-data floor of 0.70 (clean data scores 0.877) so the gate cannot pass by always returning zero. Both numbers are judgement calls.

Added, and expected to FAIL today: damping recovery (c fitted about 4312 against a true 2200, tolerance 500). It is labelled KNOWN WEAKNESS in the output. Not fixed.

After this: scientific validation 95.2 (1 known failure), hostile re-audit 97.2 (1 known failure).
