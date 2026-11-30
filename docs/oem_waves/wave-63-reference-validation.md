# Wave 63 - reference validation against independent references and open data

Goal: prove what can be proved about the physics without inventing anything, and be explicit
about what needs measured data and what no open data can settle.

## 1. What is now proved in CI, with no dataset (`tests/test_reference_validation.py`)

Every expected value is derived inside the test, independently of the app's code path.

| Check | Reference | Result |
| --- | --- | --- |
| Body transmissibility, 3 parameter sets, 0.5-30 Hz | Hand-written 2x2 complex solve of the 2-DOF equations of motion | max relative error 2.4e-15 |
| Wheel transmissibility, same | same | machine precision |
| Low-frequency limit | \|Z_s/Z_r\| -> 1 as f -> 0 | within 2% at 0.05 Hz |
| Ride frequency | sqrt(k_w/m_s)/2pi (undamped closed form) | 1.200 Hz vs 1.235 Hz reference (2.8%) |
| Wheel-hop frequency | sqrt((k_w+k_t)/m_u)/2pi | 12.38 Hz vs 12.56 Hz reference (1.4%) |
| Sprung damping ratio | c_w/(2 sqrt(k_w m_s)) (decoupled estimate) | 0.282 vs 0.318; the gap is the mass coupling, bound is 0.06 absolute |
| ISO 8608 displacement PSD, class C | G_d(n0)(n/n0)^-2, n0 = 0.1 cycles/m, 0.5-4 cycles/m band | median ratio 0.750 (-1.3 dB) |
| ISO 8608 class scaling | class D is 4x class C in G_d(n0) | measured ratio 4.04 |

The ISO 8608 agreement is -1.3 dB, not exact. A single realisation of a stochastic process
scatters, so the test asserts the median ratio inside a factor of 2 (+/-3 dB). The generator is
inside that band; it is not a bit-exact reproduction of the standard, and the test says so.

## 2. Open datasets that were checked, with licences

| Source | DOI | Licence | What it contains | What it can prove |
| --- | --- | --- | --- | --- |
| Benchmark vehicle suspension data based on ISO 8608 road profiles (Foo & Tan, 2025) | 10.5281/zenodo.17242919 | CC BY 4.0 | `suspension_dataset.mat`, 40 MB: measured body and tyre displacements on a Quanser active-suspension rig driven by ISO 8608 class A-E multisine inputs (100k input samples, 400k measured samples), plus the MATLAB scripts that generate them | Measured 2-DOF frequency response against the model's structure: two modes, their frequencies, phase transitions, roll-off between them. A lab rig, not a road car. |
| Acceleration Data at Various Locations on Vehicle On Four Post Test Rig over Different Roads and at Different Tyre Pressures | 10.5281/zenodo.1050977 | CC BY 4.0 | Many `.mat` files (10-25 MB each): accelerations at several vehicle locations for a sport-utility vehicle on a four-post rig, over different roads and tyre pressures | Ride comfort and transmissibility trends on a real vehicle body. The vehicle's suspension parameters are not published with the data, so only relative/structural comparisons are honest. |
| Experimental magnetorheological damper curves (Lopez Boada et al., 2023) | 10.21950/N9TPGI | CC-BY-4.0 | 151 files: applied current, piston displacement, velocity, acceleration and damper force, 10/15/20 mm amplitude, 2-6 Hz, 0-1.8 A | How far a single linear damping coefficient is from a real damper's force-velocity surface, and over what band it is defensible. |

Not usable, and why:

- **FSAE TTC tyre data**: licensed and paid, not openly redistributable. Excluded.
- **GT3 / race-car suspension or tyre data**: no openly licensed set is known to exist. Nothing in
  this repo may be labelled GT3 validation on the strength of a road-car or lab-rig reference.
- **Mendeley "Acceleration Dataset" (v886n2rwp4)**: Quanser rig, passive and controlled cases,
  step/stairs/sine/sweep/bump inputs - a good fit, but the licence was not exposed on the page I
  could read, so it stays out until the licence is confirmed.

## 3. Status of the measured-data step (honest)

Both Zenodo records and the eDatos record are behind bot protection that refuses scripted
downloads from this sandbox (`403` / "Making sure you're not a bot"), and a 40 MB `.mat` cannot be
pulled through a page fetch. The measured-data comparison is therefore staged but **not yet
executed**. It needs either a browser session that downloads the file, or the user dropping the
file into the workspace.

The harness is designed so the data never enters the repo: it reads from a directory given by
`SL_REFDATA_DIR` and skips when that directory is absent.

## 4. What remains unprovable here

- GT3-level correlation: no open data, and inventing a number would be worse than saying so.
- Absolute ride response of any specific road car: needs that car's masses, rates and damper curves.
- Aero: no open measured aero map for any car this app models; the ASSUMED_DEFAULT / REFERENCE_ESTIMATE
  badge stays.

## 5. Labelling fix: the damping probe is self-consistency, not validation

Both audit scripts carried a probe named "Calibrated Damping Recovery (measured road input)" /
"Recovered Damping c (measured road input) (True: 2200)". That name implied the probe validated
the model. It does not. The telemetry is produced by this repository's own forward model
(`simulate_quarter_car_response`) with `c = 2200` as a **generator input**, and then inverted by
this repository's own estimator, so the probe proves the estimator is well-posed - it can recover
a parameter it was given - and says nothing about a real vehicle.

Renamed in both scripts to "Damping Recovery, Self-Consistency on Synthetic Data", with the
reference column reading "Synthetic Parameter Recovery (2200 generator input)", and the scope
stated in both module docstrings. The expected value (2200) and the tolerance (500) are untouched:
the diff against master changes the label and the telemetry dict only.

The no-road path is still exercised: a second probe calls the estimator without an excitation
channel and asserts it reports itself as not verified (`reconstruction_from_output`), so the
circular path stays tested and labelled rather than removed.

## 6. Measured-data harness

`scripts/validate_open_data.py` reads `SL_REFDATA_DIR`, reports which dataset is present and skips
cleanly when it is not. `tests/test_open_data_harness.py` proves the harness on synthetic data with
known ground truth (identified ride frequency within 2.5% of the model's) and proves the clean-skip
behaviour, so the harness is trusted before any measured file arrives.
