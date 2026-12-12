# The KIT inner-drum fit: measured against modelled

> **Internal validation only.** This is not product data and nothing in the shipped application reads it. The data it fits is CC BY-NC-SA 4.0, so the fit is a derivative of it and carries the same licence.
>
> Tyre data: KIT inner-drum measurements, Bühler, Zhang and Gießler, Karlsruhe Institute of Technology, DOI 10.35097/p0rr2jc5wmf0drf8, CC BY-NC-SA 4.0.

A full Magic Formula 5.2 (PAC2002) coefficient set was fitted to the KIT inner-drum measurements already vendored at `datasets/kit_inner_drum_2025`, and this is what the fit does against the measurements it was fitted to. It is a fit, not a validation against unseen data: every number below is in-sample, and the only independent check in the archive is the repeat pairs, whose spread sets the tolerance.

The fitted file is `scripts/validation/reference/kit_205_55r17_fit.tir`; `scripts/validation/kit_tyre_fit.py` regenerates it and this report; the figure beside this file (`kit-tyre-fit.png`) is the same numbers drawn.

![measured against modelled](kit-tyre-fit.png)

## The tolerance this is judged against

From the dataset's own repeat pairs, not chosen: about **4.3 percent of peak lateral force** and **18 Nm of aligning moment** (datasets/kit_inner_drum_2025/README.md). A fit that agreed more tightly than that would be reproducing the bench's repeatability rather than the tyre, so nothing below is claimed tighter.

## Lateral force and peak friction

Measured peak is the largest |Fy| in the file's own sweep, which stops at 8 degrees of slip angle. At 1250 and 4000 N both files are still rising at that edge, so the measured peak is a lower bound and the model's own peak sits beyond the sweep; at 6000 N one file peaks inside the sweep at 6.5 degrees and the other is still rising at 8. The two model columns say which question each answers.

| file | Fz (N) | camber (deg) | measured peak \|Fy\| (N) | at (deg) | mu_y measured | model peak in sweep (N) | mu_y model in sweep | model peak (N) | mu_y model | max err (N) | max err (% of peak) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| KIT_SIDE_1FZ250_2P4_12A_0G_0206_19.TDX | 1250 | +0.29 | 1379 | +8.0 | 1.103 | 1348 | 1.078 | 1385 | 1.108 | 60 | 4.3% |
| KIT_SIDE_1FZ250_2P4_12A_0G_0206_20.TDX | 1250 | +0.22 | 1422 | +8.0 | 1.138 | 1348 | 1.078 | 1385 | 1.108 | 74 | 5.2% |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_15.TDX | 4000 | +0.73 | 3986 | +8.0 | 0.997 | 4040 | 1.010 | 4049 | 1.012 | 133 | 3.3% |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_16.TDX | 4000 | +0.74 | 4082 | +8.0 | 1.020 | 4040 | 1.010 | 4049 | 1.012 | 123 | 3.0% |
| KIT_SIDE_6FZ000_2P4_12A_0G_0206_13.TDX | 6000 | +0.71 | 5693 | +6.5 | 0.949 | 5656 | 0.943 | 5656 | 0.943 | 242 | 4.3% |
| KIT_SIDE_6FZ000_2P4_12A_0G_0206_14.TDX | 6000 | +0.76 | 5619 | +8.0 | 0.936 | 5656 | 0.943 | 5656 | 0.943 | 160 | 2.8% |

### Peak friction at the three measured loads

Two quantities get called mu_y and they are not the same number, so both are given. **max |Fy| / Fz** is a force ratio: the largest lateral force seen, divided by the load. **The coefficient** is the Magic Formula's own peak friction (PDY1 + PDY2*dfz), which is what the model calls mu_y. They differ by the ply-steer vertical shift, which adds to the force and can lift max |Fy| slightly above the coefficient, and they differ the other way when the sweep ends before the curve peaks. Only the force ratio is comparable with the measurement, which is why the figure plots that one.

| Fz (N) | measured max \|Fy\|/Fz (in sweep) | model max \|Fy\|/Fz (in sweep) | model max \|Fy\|/Fz (full sweep) | model peak at (deg) | model coefficient mu_y |
|---|---|---|---|---|---|
| 1250 | 1.120 | 1.078 | 1.108 | 13.3 | 1.100 |
| 4000 | 1.008 | 1.010 | 1.012 | 9.0 | 1.006 |
| 6000 | 0.943 | 0.943 | 0.943 | 8.0 | 0.937 |

At 6000 N the model's max |Fy|/Fz (0.943) sits a little above its own coefficient (0.937). That is the ply-steer vertical shift adding to the force, not a fit error.


## Cornering stiffness against load

Measured is a least-squares slope through the seven points nearest zero slip in each file; modelled is the analytic dFy/dalpha at zero slip.

The last two columns are the same difference said in the units the tolerance is quoted in: a stiffness error times one degree of slip is the lateral force it puts into a lap model at small slip, and that is what has to fit inside the 4.3 percent band.

| Fz (N) | C_alpha measured (N/rad) | per repeat (N/rad) | C_alpha model (N/rad) | difference | that difference as force at 1 deg (N) | as % of peak Fy |
|---|---|---|---|---|---|---|
| 1250 | 22315 | 22137 / 22493 | 24538 | +10.0% | +39 | +2.8% |
| 4000 | 70361 | 70584 / 70138 | 72087 | +2.5% | +30 | +0.7% |
| 6000 | 93550 | 94665 / 92434 | 97113 | +3.8% | +62 | +1.1% |

## The one camber pair, about plus and minus 10 degrees at 4000 N

No camber coefficient is fitted. One pair at one load cannot separate a peak change from a camber thrust shift, and what it does show is smaller than the repeat spread: the peak |Fy| moves by 3.6 percent across -9.8, 0.7 and +10.3 degrees of measured inclination (4128 N at -9.8 deg, 3986 and 4082 N at about zero, 4005 N at +10.3), and the whole curve shifts by about 150 N at zero slip. The model carries no camber terms, so what this table shows is how far a camber-blind fit is out at 10 degrees, not a fit quality.

| file | camber (deg) | measured peak \|Fy\| (N) | model peak \|Fy\| (N) | max err (N) | max err (% of peak) |
|---|---|---|---|---|---|
| KIT_SIDE_4FZ000_2P4_12A_-1G_0206_17.TDX | -9.78 | 4128 | 4040 | 148 | 3.6% |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_15.TDX | +0.73 | 3986 | 4040 | 133 | 3.3% |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_16.TDX | +0.74 | 4082 | 4040 | 123 | 3.0% |
| KIT_SIDE_4FZ000_2P4_12A_1G_0206_18.TDX | +10.35 | 4005 | 4040 | 200 | 5.0% |

## Longitudinal force

The drive sweeps run to +34 percent slip at 4000 N and +52 percent at 1250 N, and the measured force is still climbing at the end of them. A pure-slip Magic Formula curve has one peak and then falls, so the fit puts the peak where most of the points are and misses the last of the drive sweep; that is where the largest errors below sit. The brake sweeps, which turn over inside the measured range, fit far better.

| file | Fz (N) | slip ratio range | measured peak \|Fx\| (N) | RMSE (N) | max err (N) | max err (% of peak) |
|---|---|---|---|---|---|---|
| KIT_LONG_1FZ250_2P4_0A_0G_0206_10.TDA | 1250 | -5% to +52% | 1443 | 22 | 44 | 3.1% |
| KIT_LONG_1FZ250_2P4_0A_0G_0206_11.TDB | 1250 | -40% to +4% | 1453 | 39 | 63 | 4.4% |
| KIT_LONG_1FZ250_2P4_0A_0G_0206_12.TDA | 1250 | -6% to +52% | 1440 | 28 | 56 | 3.9% |
| KIT_LONG_1FZ250_2P4_0A_0G_0206_9.TDB | 1250 | -40% to +6% | 1399 | 28 | 57 | 4.1% |
| KIT_LONG_4FZ000_2P4_0A_0G_0206_5.TDB | 4000 | -26% to +1% | 4388 | 78 | 168 | 3.8% |
| KIT_LONG_4FZ000_2P4_0A_0G_0206_6.TDA | 4000 | -2% to +34% | 4362 | 133 | 433 | 9.9% |
| KIT_LONG_4FZ000_2P4_0A_0G_0206_7.TDB | 4000 | -28% to +1% | 4360 | 123 | 326 | 7.5% |
| KIT_LONG_4FZ000_2P4_0A_0G_0206_8.TDA | 4000 | -2% to +32% | 4386 | 135 | 337 | 7.7% |
| KIT_LONG_6FZ000_2P4_0A_0G_0206_1.TDB | 6000 | -14% to +0% | 6464 | 153 | 301 | 4.7% |
| KIT_LONG_6FZ000_2P4_0A_0G_0206_2.TDA | 6000 | -0% to +16% | 6330 | 203 | 549 | 8.7% |
| KIT_LONG_6FZ000_2P4_0A_0G_0206_3.TDB | 6000 | -15% to +0% | 6415 | 190 | 425 | 6.6% |
| KIT_LONG_6FZ000_2P4_0A_0G_0206_4.TDA | 6000 | -0% to +15% | 6274 | 94 | 201 | 3.2% |

## Combined slip

Eight files, two slip angles and two loads. This is the weakest part of the comparison, and for a structural reason worth stating: this model's combined-slip path is PAC2002's similarity weighting followed by a friction-ellipse projection, and at the slip ratios where the measurements were taken the ellipse is what binds. The fit can therefore move the two weighting slopes but cannot reproduce a measured combined-slip curve that the ellipse cuts through. The lateral error below is reported against the pure-slip peak at the same load, because that is the scale the tolerance is quoted in.

| file | Fz (N) | slip angle (deg) | RMSE Fx (N) | RMSE Fy (N) | max err Fy (N) | max err Fy (% of pure peak) |
|---|---|---|---|---|---|---|
| KIT_COMB_4FZ000_2P4_1A_0G_0206_25.TDB | 4000 | 1.14 | 170 | 89 | 146 | 9.3% |
| KIT_COMB_4FZ000_2P4_1A_0G_0206_26.TDA | 4000 | 1.15 | 259 | 107 | 142 | 8.7% |
| KIT_COMB_4FZ000_2P4_5A_0G_0206_27.TDB | 4000 | 5.55 | 153 | 125 | 218 | 5.7% |
| KIT_COMB_4FZ000_2P4_5A_0G_0206_28.TDA | 4000 | 5.56 | 236 | 56 | 133 | 3.4% |
| KIT_COMB_6FZ000_2P4_1A_0G_0206_22.TDA | 6000 | 1.08 | 373 | 143 | 243 | 11.4% |
| KIT_COMB_6FZ000_2P4_1A_0G_0206_21.TDB | 6000 | 1.08 | 244 | 240 | 372 | 17.6% |
| KIT_COMB_6FZ000_2P4_5A_0G_0206_24.TDA | 6000 | 5.18 | 294 | 206 | 290 | 5.3% |
| KIT_COMB_6FZ000_2P4_5A_0G_0206_23.TDB | 6000 | 5.18 | 300 | 145 | 273 | 5.1% |

## The fitted coefficients

Everything the data constrains, and the neutral values for what it does not. The file itself carries the same table with the licence header.

| coefficient | value | how it was obtained |
|---|---|---|
| FNOMIN | 4000 | the middle measured load, a fitting choice |
| LCX | 1 | neutral (Magic Formula definition) |
| LCY | 1 | neutral (Magic Formula definition) |
| LKX | 1 | neutral (Magic Formula definition) |
| LKY | 1 | neutral (Magic Formula definition) |
| LKYG | 1 | neutral (Magic Formula definition) |
| LMUX | 1 | neutral (Magic Formula definition) |
| LMUY | 1 | neutral (Magic Formula definition) |
| LVX | 1 | neutral (Magic Formula definition) |
| LVY | 1 | neutral (Magic Formula definition) |
| PCX1 | 1.46202 | fitted, longitudinal sweep |
| PCY1 | 1.47868 | fitted, lateral sweep |
| PDX1 | 1.07923 | fitted, longitudinal sweep |
| PDX2 | -0.0594962 | fitted, three loads |
| PDX3 | 0 | neutral (Magic Formula definition) |
| PDY1 | 1.00563 | fitted, lateral sweep |
| PDY2 | -0.137946 | fitted, three loads |
| PDY3 | 0 | neutral: one camber pair, effect below the repeat spread |
| PEX1 | 0.631846 | fitted, longitudinal sweep |
| PEX2 | 0.0152587 | fitted, three loads |
| PEX3 | -0.215026 | fitted, three loads |
| PEX4 | 0 | neutral (Magic Formula definition) |
| PEY1 | 0.141036 | fitted, lateral sweep |
| PEY2 | -0.730323 | fitted, three loads |
| PEY3 | 0 | neutral (Magic Formula definition) |
| PEY4 | 0 | neutral (Magic Formula definition) |
| PHX1 | 0.00031374 | fitted, zero-slip offset |
| PHX2 | 0.000839194 | fitted, three loads |
| PHY1 | 0.00123212 | fitted, zero-slip offset |
| PHY2 | 0.000202109 | fitted, three loads |
| PHY3 | 0 | neutral: one camber pair |
| PKX1 | 33.5284 | fitted, initial slope |
| PKX2 | 0.411865 | fitted, three loads |
| PKX3 | 1.04181 | fitted, three loads |
| PKY1 | -31.388 | fitted, initial slope |
| PKY2 | 3.16586 | fitted, three loads |
| PKY3 | 0 | neutral: one camber pair |
| PVX1 | 0.00252835 | fitted, zero-slip offset |
| PVX2 | -0.00762593 | fitted, three loads |
| PVY1 | 0.00659764 | fitted, zero-slip offset |
| PVY2 | -0.00123913 | fitted, three loads |
| PVY3 | 0 | neutral: one camber pair |
| PVY4 | 0 | neutral: one camber pair |
| RBX1 | 32.1716 | fitted, combined slip |
| RBX2 | -12.1049 | fitted, combined slip |
| RBX3 | 0 | neutral: not read by this model |
| RBY1 | 16.8814 | fitted, combined slip |
| RBY2 | 10.1552 | fitted, combined slip |
| RBY3 | 0 | neutral: not read by this model |
| RCX1 | 0.832725 | fitted, combined slip |
| RCY1 | 0.9783 | fitted, combined slip |
| RHX1 | -6.59084e-05 | fitted, combined slip |
| RHY1 | -0.0230002 | fitted, combined slip |
| SECTION_HEIGHT | 0.1046 | geometry from the size designation, (641 - 431.8)/2 |
| UNLOADED_RADIUS | 0.3205 | geometry from the bench deck, 641 mm diameter |

## What this fit cannot tell you

- It is one tyre, at 2.4 bar, on an inner drum, at about 80 km/h, on one surface, at ambient 18.7 to 22.8 C. Nothing here transfers to another size, another pressure, or another surface without being wrong by an amount this data cannot measure.
- The lateral sweeps stop at 8 degrees of slip, so at 1250 and 4000 N the peak friction is extrapolated, not measured. Only at 6000 N is the peak inside the sweep.
- There is no camber sweep. One pair at one load is a check, not a fit, and the shipped file has no camber terms.
- Combined slip is the weakest comparison, for the structural reason given above.
- Aligning moment is not compared here. The moment model against these same curves is a separate artefact (`scripts/validation/tyre_moments_kit.py`), and its tolerance is the 18 Nm the repeat pairs support.
- Every number is in-sample. There is no held-out file to test against: the archive has no repeat at a load or slip range the fit has not seen.


## Licence

Tyre data: KIT inner-drum measurements, Bühler, Zhang and Gießler, Karlsruhe Institute of Technology, DOI 10.35097/p0rr2jc5wmf0drf8, CC BY-NC-SA 4.0. This fit is a derivative of that data: non-commercial, share-alike, and not part of the shipped product. It is not read by any runtime code path and it is not packaged.
