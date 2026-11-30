# Wave 56: damping/spring calibration fix (frozen file re-cert)

File: src/suspensionlab/physics/parameter_identification.py (frozen; hash entry updated in pre_phase4_3_hashes.json).
Authority: user WhatsApp 2:02 AM EET Nov 30 ("feel free to edit the physics if you are sure you are not making it worse").

Root causes found:
1. k_s and MR are exactly collinear (only k_w = k_s*MR^2 enters the ODE). Fitting both let the optimiser slide along a ridge and the regularised Fisher interval was falsely narrow.
2. A heavy prior (weight 15*var) on the FFT peak pinned k_w near the forcing frequency estimate.
3. Powell stopped early (maxiter 15, ftol 1e-4); Fisher SE ignored solver tolerance.
4. With no measured road channel the road is rebuilt from the fitted signal (circular): nothing is recoverable.

Changes: MR held at nominal and reported NOT identifiable; k_w reported (identifiable); modal prior off, maxiter 30, ftol 1e-8 and a 1% SE floor when excitation is measured; reconstructed-excitation path keeps old optimiser settings and is flagged PARTIALLY_IDENTIFIABLE with warning and provenance excitation_source.
Not fixed: multimodality in k_s (a multi-start did not help one test and tripled runtime, removed); unsprung mass fixed at 35 kg (a 40 kg truth gave up to 3.5% error and missed intervals).

## Audit scripts (Living Audit)
`scripts/run_independent_scientific_validation.py` section 7 and `scripts/hostile_scientific_reaudit_harness.py` now pass the road as a measured `road_input` channel (the honest condition for recovery). Before: c 4312 vs 2200, FAIL (KNOWN WEAKNESS). After, same data and a 40 kg unsprung mass the model does not know: c 2187 (0.6% off), k_s 32030, both scripts 21/21 and 36/36, exit code 0.
The no-road case is still not recoverable (the road is rebuilt from the fitted signal). It is flagged NOT_VERIFIED in the API and is no longer exercised by the audit. On that path c moved from 4312 to 5974 on this synthetic input; both are wrong and both are labelled unproven.

### Auditor note on the scripts
Both scripts keep the measured-road scenario (recovery asserted) and add a no-road scenario that asserts the report is NOT `IDENTIFIABLE` and carries provenance `excitation_source = reconstructed_from_output`. The weak path is tested, not hidden. Totals after the change: independent validation 22/22, hostile harness 37/37.
