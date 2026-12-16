# Giulia reference dataset: what the yaw and handling pages are worth against a real car

One command, from the repository root:

```
python3 scripts/validation/giulia/run.py
```

It fetches what is missing, verifies every file against `manifest.json` by size and sha256, and only then
compares. A hash that does not match stops the run with exit code 2 and compares nothing. That is deliberate: a
verdict that cannot be reproduced is only our word for it.

```
python3 scripts/validation/giulia/run.py --offline          # use files already in data/
python3 scripts/validation/giulia/run.py --data-dir /tmp    # somewhere else
```

## The dataset

Sideslip estimation dataset, acquired on a sensorised Alfa Romeo Giulia during on-track tests at 1 kHz:
https://github.com/Marco-cortese/PINN-Sideslip-Dataset, licensed CC BY 4.0.

It is **not vendored here**. `run.py` fetches it, `manifest.json` pins it by size and sha256, and `data/` is
gitignored. The car enters as a reference dataset that a comparison run names. It is not a preset: nothing in
this repository ships the Giulia as a selectable vehicle, and the app never presents it as one.

The dataset's tyre set is the authors' **estimated** Magic Formula 6.2 set, not a measured tyre. It is labelled
estimated everywhere it appears here and in the page text that quotes a result from it.

## What it compares, in the units a reader sees on the page

| check | page | the number the page shows | what the car did |
| --- | --- | --- | --- |
| frequency response, SWEEP_1 at 37 km/h | /yaw-dynamics | yaw gain within 2% and phase within 3 deg at about 1.2 Hz; 13 to 23% low in gain above 2 Hz, with the car lagging up to 50 deg more | measured yaw rate per unit steer |
| limit manoeuvres, DWELL_1/2 and SINE_1/2 | /yaw-dynamics | 2.0 to 2.1x over-prediction of peak yaw rate in the 0.7 Hz sine-with-dwell files | peak yaw rate, deg/s |
| understeer gradient, LAPS_2 quasi-steady | /handling, /yaw-dynamics | 0.197 deg/g from the published tyre set | 2.216 deg/g, R2 0.850, 100,650 of 562,165 samples |
| the two understeer numbers on the page | /handling | band mean 0.251 deg/G, local at 1 G 0.645 deg/G, ratio 2.57x | not a measurement: this check shows the two quantities are different |

The first two are MISMATCHED above 2 Hz and in the limit manoeuvres. The third is MISMATCHED by 11.3x. No
parameter was adjusted to close any of them: the tyre coefficients are the dataset's own, evaluated at the
published static axle loads.

## What it does not do

- It does not fit. There is no least-squares on the app's stiffnesses anywhere in this directory. An earlier
  pass did fit them and returned non-physical values (rear below front); that result is recorded in the
  validation evidence sheet as a model-order artefact and is not used.
- It does not change the app. No physics constant, no solver parameter, no hash manifest.
- It does not claim the Giulia is a car the app models. /handling needs spring rates, which the dataset does not
  publish, so the handling comparison is limited to the understeer gradient; the roll-stiffness-derived wheel
  rates are printed for a reader who wants them.

## Assumptions, per page

`tyre_mapping.json` carries every number with its kind: measured, estimated, derived or assumed. The assumed
entries name the pages they touch.

| assumption | pages | why it matters |
| --- | --- | --- |
| unsprung mass not published | /handling | the app adds its own default; that double-count is the /handling front-share defect |
| no aero terms, ClA not published | /yaw-dynamics, /handling | the yaw model has none at all; any high-speed figure from these files would be an assumption |
| tyre relaxation length absent | /yaw-dynamics | the likely cause of the high-frequency phase shortfall, which is reported rather than tuned away |
| ESC state not stated | /yaw-dynamics, /handling | if ESC intervened in the limit manoeuvre, the car's peak is not a free-car response |

## Worked example: why the mapping is data with provenance

Cornering stiffness for an axle is two tyres at half the axle load each, not the published curve evaluated once at
the axle load. The Magic Formula's D is quadratic in Fz, so the two are not the same:

| | front | rear | app gradient for this car |
| --- | --- | --- | --- |
| D evaluated once at the axle load, no factor of two | 67,832 N/rad | 65,684 N/rad | 0.752 deg/g |
| two tyres at half the axle load each (correct) | 96,912 N/rad | 87,885 N/rad | 0.197 deg/g |

Nothing else changed between those two rows. The gradient moves by a factor of 3.8, which is enough to change the
verdict on the page from "wrong" to "wrong by 11x". An error of this shape is invisible in prose and invisible in a
spreadsheet nobody re-derives; it is caught by writing each number down with its formula and asserting it in a
test. That is why `tyre_mapping.json` exists and why `tests/validation/test_giulia_reference.py` re-derives the
page's 0.20 deg/g from the published coefficients.

## Checking the failure path

Corrupt one byte of any file in `data/` and re-run: the hash check fails, the run exits non-zero, and no
comparison is printed. `tests/validation/test_giulia_reference.py` guards the manifest and mapping shape and
re-derives the page's 0.20 deg/g figure from the published coefficients, so the number on the page cannot drift
away from the data without a test failing.
