# Method validation harness (wave 44)

Scope label on every result: **METHOD VALIDATION ON A ROAD CAR, NOT GT3 VALIDATION.**

This is scaffolding. Nothing here claims a validation result.

One comparison has been run: the Quanser laboratory rig, written up in
[quanser-rig-disagreement.md](quanser-rig-disagreement.md). The short version is that the
model does not reproduce that rig, the disagreement is dominated by input and rig mismatch,
and the dataset cannot support a tighter conclusion.

## Sources and licences

| Source | Licence | How it is used |
|---|---|---|
| Stanford "Vehicle Dynamics Dataset for Highly Dynamic Automated Driving" (Mori, Aggarwal, Broadbent, Kobayashi, Gerdes), DOI 10.25740/hh613qz0317, https://purl.stanford.edu/hh613qz0317 | CC BY-SA 4.0 (read on the repository record). 395 MB, CSV. Autonomous VW Golf at Thunderhill. | Downloaded by the user to `data/validation/`, never committed. |
| Salah, M. (2025), *Acceleration Dataset*, https://data.mendeley.com/datasets/v886n2rwp4/1 | CC BY 4.0, confirmed through publisher DOI metadata https://api.datacite.org/dois/10.17632/v886n2rwp4.1 | Quanser active suspension rig, 1 kHz, passive columns. Diagnostic only; workbooks and derived files stay outside the repository. See [quanser-rig-disagreement.md](quanser-rig-disagreement.md). |
| TUMFTM/Tire_Parameter_and_Uncertainty_Estimation, https://github.com/TUMFTM/Tire_Parameter_and_Uncertainty_Estimation | MIT per the GitHub page. The LICENSE file itself was not opened. | Reference only. No code copied into this repository. |

Excluded on purpose: Formula SAE TTC data and any leaked TTC data (commercial use banned), and the non-commercial sets (DrivAer, RACECAR). None of them may enter this repository or its tests.

## Share-alike

Anything derived from the Stanford data and shared carries CC BY-SA 4.0 and credits the authors. That is why the data and derived files stay outside the repository: `data/` is already git-ignored, and the fetch script refuses to write anywhere else inside the repo.

## What exists

- `scripts/validation/fetch_stanford_thunderhill.py`: prints the licence, requires `--accept-cc-by-sa`, takes file URLs copied from the dataset page (it does not know them), enforces https, records each file's SHA-256 on first download (trust on first use), and stops if a later download differs.
- `scripts/validation/metrics.py`: RMSE, bias, R squared. Stdlib only, no physics.
- `scripts/validation/labels.py`: the fixed scope, source and share-alike wording.
- `tests/test_validation_metrics.py`: metric values and the fetch script's refusals.

## Wave 45: first comparison (method, not product)

`scripts/validation/bicycle_holdout.py` fits a steady-state bicycle model with an understeer gradient on one Thunderhill file and tests it on a different file it has not seen. Inputs are measured channels only (yaw rate, forward speed, road wheel angle, lateral acceleration). Wheelbase and understeer gradient are fitted, so no vehicle parameter is assumed. Samples are limited to the linear range (|ay| < 4 m/s^2, quasi-steady, speed above 10 m/s).

Why this one: the data has no tyre-force channel, so a tyre-model test is not possible. A vehicle-level yaw response is the cleanest check the data supports, and it tests the method (fit, hold out, report error against a do-nothing baseline) before any repository model is compared.

Downloaded outside the repo into `data/validation/stanford_thunderhill/` (git-ignored): `Nov2023/2023-11.csv` and `Nov2023/2023-11_1.csv`, 2 of the 22 files. Both MD5 values matched the repository record's checksums (2006d1e0... and 3728156e...). Results are printed, not committed, because they are derived from share-alike data. The synthetic-data test in `tests/test_validation_metrics.py` shows the fit recovers known parameters.

It does not test this repository's solver, and says nothing about GT3 cars.

## What does not exist yet

A comparison against this repository's own handling model. The dataset has vehicle states, control inputs, actuator states and tyre temperature, with no direct tyre-force measurement, so the first comparison has to be a vehicle-level one (for example predicted against measured lateral acceleration from steering and speed). Which channels exist is only known after the first download, so that step waits for the data and for a decision on which model output to compare. No physics file is touched by any of this.
