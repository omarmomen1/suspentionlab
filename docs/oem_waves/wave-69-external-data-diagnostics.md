# External data intake and method diagnostics, 2026-12-01

No production physics or preset values changed. No raw data, fitted parameters,
coefficient sets or derived CC BY-SA datasets enter this repository. The diagnostics
report disagreement, not acceptance. This work is method validation on lab rigs
and reference geometry, never GT3 validation.

## Reproducible checks

`scripts/validation/external_data_diagnostics.py` reads externally downloaded
Quanser workbooks and DrivAerML CSVs. Results must be written outside git.
Excel reading needs openpyxl in the research environment. Every input gets a
SHA-256. No fitting, time shifting, phase alignment or parameter adjustment.

```
PYTHONPATH=src python scripts/validation/external_data_diagnostics.py \
  --quanser-dir /external/AccelerationDataset \
  --aero-geometry /external/geo_parameters_all.csv \
  --aero-forces /external/force_mom_all.csv \
  --out /external/diagnostics.json
```

Harness-only synthetic tests check temporal alignment, rejection of interior
missing values, zero-variance metrics and confounded aero groups. Passing those
tests proves harness contracts, not agreement with real data.

### Quanser acceleration dataset

Source: Mohammad Salah (2025), https://data.mendeley.com/datasets/v886n2rwp4/1 .
CC BY 4.0 confirmed through publisher DOI metadata:
https://api.datacite.org/dois/10.17632/v886n2rwp4.1 .

Six workbooks were downloaded. Comparison uses only passive body position,
acceleration and velocity; active-controller cases do not match the passive solver.
The nominal rig values already cited in `tests/test_quanser_rig_reference.py` are
Ms=2.45 kg, Mu=1 kg, Ks=900 N/m, Kt=1250 N/m, Cs=7.5 Ns/m, Ct=5 Ns/m.
Source: https://wrap.warwick.ac.uk/id/eprint/191542/ . These are NOT confirmed as
this acquisition's settings. Uniform 10x M/C/K scaling preserves displacement
transfer functions while satisfying road-car stiffness guards. MR=1; linear
contact retained; zero initial state; measured road input at the actual 1 kHz.

| Profile | Compared samples | Body RMSE (mm) | Acceleration RMSE (m/s²) |
| --- | ---: | ---: | ---: |
| Step | 10408 | 11.650 | 2.509 |
| Stairs | 16383 | 8.920 | 2.034 |
| Variable frequency | 16383 | 11.663 | 2.420 |
| Sine | 10169 | 12.899 | 7.446 |
| Bump | 12244 | 5.445 | 0.971 |

These are large errors, not validation. Sine starts at -7.114 mm body displacement
while the solver starts at zero. Its workbook channels also have negative
velocity/displacement-derivative and acceleration/velocity-derivative correlations
(-0.752 and -0.266). The files have unequal trailing channel lengths. The harness
trims only incomplete suffixes and intersects exact timestamps, never compresses
interior gaps. One final simulation endpoint is excluded rather than clamped.
Without acquisition settings and initial-state/channel reconciliation, these
numbers do not isolate solver error. No pass tolerance was created after the fact.

The existing Foo/Tan ISO8608 rig check still shows model body peak 2.24 Hz vs
measured D/E peaks 2.76/2.65 Hz. Its 30% bound was explicitly selected after
seeing those measurements; passing it is only a sanity check, not agreement.
Source: https://zenodo.org/records/17242919 .

### DrivAerML aero suitability

Sources: https://huggingface.co/datasets/neashton/drivaerml and
https://huggingface.co/datasets/neashton/drivaerml/raw/main/LICENSE.txt .
CC BY-SA 4.0, CFD on morphed road-car geometry, not measured wind-tunnel data.

500 geometry rows and 484 coefficient rows join to 484 cases. Every joined case
has a distinct combination of the other geometry parameters. There are zero
repeated non-height/pitch-geometry groups. A regression might estimate a conditional
trend under additional modelling assumptions; it is not a controlled height sweep
or a fixed GT3 vehicle's measured map. No map or sensitivity was generated.
`ASSUMED_DEFAULT`, `REFERENCE_ESTIMATE`, and `MIXED_ASSUMED` remain unchanged.

## Other downloaded sources, not product data

| Source | Licence and actual scope | Disposition |
| --- | --- | --- |
| TTC examples, https://github.com/teasit/magic-formula-tyre-tool | GPL applies to code; README describes special permission to publish obscured example data for demonstration | Example tyre data is restricted: local exploratory inspection only, excluded from redistribution and from product use; no product coefficient import. Fitted TIR and example MAT may overlap, so not independent holdout. |
| Ohlins, https://github.com/royliu897/Damper-Curves | No data licence shown, so excluded from redistribution and product use; README identifies MKII curves and mm/s velocities | Kept outside git. Interpolation checks alone do not validate damper dynamics or hysteresis. Force unit not established. |
| Terps, https://github.com/brianxshen/FSAE-Damper-Data-Analyzer | No licence shown, so excluded from redistribution and product use; DAT header gives stroke in inches and load in lbf | Kept outside git. 79,999 numeric rows parsed; no product curve imported. |
| Chrono, https://github.com/projectchrono/chrono | BSD-3-Clause reference vehicle geometry | HMMWV hardpoint conversion and five-position rigid-link closure checked locally, residual below 1e-8 mm. No measured camber/toe or independent Chrono-solver comparison. |
| Stanford, https://purl.stanford.edu/hh613qz0317 | CC BY-SA 4.0, autonomous VW Golf at Thunderhill | 22,304 rows, 111.516 s, median 200 Hz inspected. No matched vehicle/tyre parameters or lap-solver correlation established. No derived data committed. |

The external MF6.1 example parses, but simplified ApexSim lateral-force evaluation
refuses 1,432 of 7,481 selected nominal-pressure/near-zero-camber samples because
computed stiffness is non-positive at low load. This is a model applicability or
MF-version mapping gap. Do not interpret parser support as complete MF6.1 equation
support. No frozen file or tire_fitting.py was edited, and no numbers were tuned.

## Draft Limitations wording, not yet inserted in the application

SuspensionLab provides engineering estimates, not a validated digital twin of a
specific vehicle. Open lab-rig checks test selected methods and reveal disagreement;
they do not establish GT3, race-car or on-track correlation. Results depend on
verified vehicle inputs, initial conditions and model applicability.

Published tyre baselines are not measured fits for your tyres. Importing a TIR
file does not establish full Magic Formula version equivalence or validity across
load, pressure, camber, temperature and combined slip. Damper-curve interpolation
does not establish dynamic hysteresis or temperature behaviour.

Reference suspension geometry can check rigid-link closure but is not measured
kinematic validation. Aero remains an unmeasured reference estimate unless a
suitable vehicle-specific map is supplied. Available morphed-road-car CFD does not
provide a controlled GT3 ride-height map. Telemetry import or channel consistency
alone is not lap-time validation. No synthetic telemetry is represented as measured
data, and assumed-input labels remain visible.
