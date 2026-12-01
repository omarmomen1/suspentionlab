# Quanser lab rig: why the 2-DOF model disagrees

Scope label: **LAB RIG METHOD VALIDATION, NOT GT3 VALIDATION.**
Nothing in this note changes physics, and no parameter was tuned to fit the data.

## Question

The quarter-car model does not reproduce the recorded response of the Quanser
laboratory-scale active suspension platform. Is that an input/rig mismatch or a real
model error?

## What was compared

- Dataset: Salah, M. (2025), *Acceleration Dataset*, Mendeley Data,
  https://data.mendeley.com/datasets/v886n2rwp4/1 , CC BY 4.0
  (licence record: https://api.datacite.org/dois/10.17632/v886n2rwp4.1 ).
  Recorded on the Quanser active suspension platform at 1 kHz. Six workbooks; the
  comparison uses the passive columns of `Body position.xlsx` (columns
  `Time, Road, passive, PID, Fuzzy, FPID` per profile).
- Model parameters: the nominal set already cited in
  `tests/test_quanser_rig_reference.py` (Ms 2.45 kg, Mu 1 kg, Ks 900 N/m,
  Ku 1250 N/m, Bs 7.5 Ns/m, Bu 5 Ns/m), uniformly scaled 10x so the displacement
  transfer function is unchanged and the road-car stiffness guards still hold.

Recorded disagreement, body displacement RMSE against the passive response:

| Profile | Samples | Body RMSE (mm) |
|---|---:|---:|
| Step | 10409 | 11.65 |
| Stairs | 16384 | 8.92 |
| Variable frequency | 16384 | 11.66 |
| Sine | 10170 | 12.90 |
| Bump | 12245 | 5.45 |

These are large errors. They are not validation, and no pass tolerance was invented
after seeing them.

## Why this is not a solver error

The product solver reproduces an independent `scipy.signal.lsim` of the same nominal
parameters to 0.0012 mm rms. The same differential equations, solved by different
software, agree. The disagreement is therefore in the model inputs or in the model
structure, not in the integration.

## Evidence that the nominal parameters are not this rig's parameters

1. The nominal set is **not** an identification of the hardware. It is the set that
   Quanser publishes as realistic values for their laboratory-scale suspension, and it
   appears in Tan & Foo, *Kernel design for estimation of resonant systems: a case study
   on vehicle suspension*, Mechanical Systems and Signal Processing 234 (2025) 112875,
   section 5, as the *theoretical* model, citing the Quanser *Active Suspension System
   User Manual* (2013). The paper's section 6.1 then runs the real rig and lists how the
   real system differs from that theoretical model.
   Source: https://wrap.warwick.ac.uk/id/eprint/191542/2/WRAP-Kernel-design-estimation-resonant-systems-case-study-vehicle-suspension-25.pdf
   DOI: https://doi.org/10.1016/j.ymssp.2025.112875

2. The same paper documents four deviations of the real rig: nonlinear distortion
   (dominantly linear, but present), time-varying dynamics that depend on road
   roughness, colored noise that is intermittently corrupted, and additional resonances
   at about 40 Hz and 200 Hz attributed to high-frequency vibration in the mechanical
   bars. A passive linear two-degree-of-freedom model cannot produce any of those.

3. The rig's real damping is far from the nominal 0.04 damping ratio. From real-rig data
   the paper reports about 0.70 for ISO class E and about 0.12 for class C. The recorded
   step response here implies 0.24 to 0.38. The rig's damping is both much higher than
   the manual value and excitation-dependent, which a constant-coefficient model cannot
   follow.

4. The recorded body resonance sits at 2.76 and 2.65 Hz against 2.24 Hz from the nominal
   set, i.e. an effective stiffness-to-mass ratio about 1.5x nominal.

## Evidence that the acquisition cannot support a tight tolerance

Checked directly in the workbooks:

- The "Step" profile is a 20 mm square wave (0 to 0.02 m every 1.5 s starting at
  t = 0.099 s), not a single step.
- `vertical displacement error.xlsx` does not equal road minus body. Against
  (road - body) from the body-position workbook it correlates -0.64 to -0.93 on three
  profiles and +0.38 on Sine, with a fitted scale of 0.22 to 0.44. The channel's sign
  and magnitude conventions vary by profile.
- On the Bump profile the body trails the road by about 0.13 s (correlation 0.78 at that
  lag against 0.37 at zero lag).
- Profile labels and header casing vary between workbooks ("Variable freq" / "Variable
  Frequency", "Pssive", "time", "bump"), and `force.xlsx` has no passive column at all.

No acquisition note accompanies the dataset: no identified masses, rates or dampings, no
sensor or actuator specification, no statement of which signal is the commanded road.

## Conclusion

The disagreement is dominated by input and rig mismatch: manual nominal values that are
not this rig's identified parameters, a rig the literature documents as nonlinear and
time-varying with unmodelled high-frequency dynamics, and an acquisition whose channels
are internally inconsistent. A real model error is **not established**, and this dataset
cannot establish one.

No physics was changed. A lagged-input fit that looked better in-sample (about 0.19 s of
input lag) failed on held-out profiles, so it was discarded rather than reported as a fix.

## What would settle it

An acquisition note from the rig owner with the identified parameters and the sensor and
actuator specification, or a dedicated identification on this rig with the measured road
input and an independent check that fails before and passes after. Until then the honest
status of this comparison is: method exercised, model not validated.
