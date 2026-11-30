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
