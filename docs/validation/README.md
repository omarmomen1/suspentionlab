# Method validation harness (wave 44)

Scope label on every result: **METHOD VALIDATION ON A ROAD CAR, NOT GT3 VALIDATION.**

This is scaffolding. No dataset has been downloaded, no model has been compared, and nothing here claims a validation result yet.

## Sources and licences

| Source | Licence | How it is used |
|---|---|---|
| Stanford "Vehicle Dynamics Dataset for Highly Dynamic Automated Driving" (Mori, Aggarwal, Broadbent, Kobayashi, Gerdes), DOI 10.25740/hh613qz0317, https://purl.stanford.edu/hh613qz0317 | CC BY-SA 4.0 (read on the repository record). 395 MB, CSV. Autonomous VW Golf at Thunderhill. | Downloaded by the user to `data/validation/`, never committed. |
| TUMFTM/Tire_Parameter_and_Uncertainty_Estimation, https://github.com/TUMFTM/Tire_Parameter_and_Uncertainty_Estimation | MIT per the GitHub page. The LICENSE file itself was not opened. | Reference only. No code copied into this repository. |

Excluded on purpose: Formula SAE TTC data and any leaked TTC data (commercial use banned), and the non-commercial sets (DrivAer, RACECAR). None of them may enter this repository or its tests.

## Share-alike

Anything derived from the Stanford data and shared carries CC BY-SA 4.0 and credits the authors. That is why the data and derived files stay outside the repository: `data/` is already git-ignored, and the fetch script refuses to write anywhere else inside the repo.

## What exists

- `scripts/validation/fetch_stanford_thunderhill.py`: prints the licence, requires `--accept-cc-by-sa`, takes file URLs copied from the dataset page (it does not know them), enforces https, records each file's SHA-256 on first download (trust on first use), and stops if a later download differs.
- `scripts/validation/metrics.py`: RMSE, bias, R squared. Stdlib only, no physics.
- `scripts/validation/labels.py`: the fixed scope, source and share-alike wording.
- `tests/test_validation_metrics.py`: metric values and the fetch script's refusals.

## What does not exist yet

The comparison itself. The dataset has vehicle states, control inputs, actuator states and tyre temperature, with no direct tyre-force measurement, so the first comparison has to be a vehicle-level one (for example predicted against measured lateral acceleration from steering and speed). Which channels exist is only known after the first download, so that step waits for the data and for a decision on which model output to compare. No physics file is touched by any of this.
