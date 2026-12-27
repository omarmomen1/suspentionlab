# Every number on every page, and what stands behind it

**27 December 2026.** Scope: the four datasets we hold, every page that displays a number, and
what each number is. Validation here is calculated, never fitted: a number that has to be tuned
to agree is recorded as a finding, not repaired.

Companion files: `frontend/lib/numberLedger.ts` (the machine-readable version of the table in
§5, enforced by `frontend/tests/numberLedgerCoverage.test.ts`), `scripts/validation/` (the
harnesses that produce the numbers in §3), `docs/validation/published-tyre-235-60r16.md` (the
published reference tyre), `docs/validation/tyre_moments_kit.md` (the KIT moment comparison).

---

## 1. The question this answers

Validation stalled because most of what the app shows cannot be checked against anything we are
allowed to hold: a measured tyre for the fitted sizes, an aero map, damper curves, hardpoints,
per-wheel loads. That is a real limit, not an excuse, and it does not excuse the pages: a number
that rests on an assumed constant and is displayed like a result is a false claim about the car,
whether or not a dataset exists to check it.

So the work is not "validate more". It is: **say, for every displayed number, which of three
things it is** — computed from something we hold, a published reference, or an assumption wearing
a number — and make the third kind say so on the page.

## 2. The data we hold

| Set | What it measures | Where it is | Licence / status |
|---|---|---|---|
| Stanford Vehicle Dynamics Dataset — VW Golf VII GTI, Thunderhill West (Mori, Aggarwal, Broadbent, Kobayashi, Gerdes) | 111.5 s of driving: yaw rate, body speeds, accelerations, roll, wheel speeds, suspension travel, steering, pedals | Not committed. Re-fetched today from `stacks.stanford.edu/file/hh613qz0317/VehicleDynamicsDataset/Nov2023/2023-11.csv`, SHA-256 `489adbf0…74d3` matching the hash pinned in `scripts/validation/measured_vehicle_check.py` | CC BY-SA 4.0; derived output stays out of the repo |
| KIT inner-drum tyre set (TYDEX 1.3, 205/55 R17 91H, dry, 2.4 bar, 1250/4000/6000 N, three cambers, ~80 km/h) | Forces and moments, steady state, on KIT's inner drum | `datasets/kit_inner_drum_2025/` with licence, attribution and checksums | CC BY-NC-SA 4.0; fenced out of anything sold |
| PoliTo SC24 (Squadra Corse PoliTo FSAE car, published MSc thesis: 211 kg, 47.5 % front, 70 N/mm springs, Öhlins TTX25 dyno curves, logged runs) | Mass, distribution, spring rates, damper dyno curves, logged runs | **Not in the repository and not re-checkable today.** The Dec 10 comparison was run by hand from the thesis and its digitised curves; no data file or script for it exists here | Thesis is non-derivatives: private check only, so it cannot be committed |
| Published PAC2002 set, 235/60 R16 91V (Pacejka 2006) | A road tyre's coefficients as printed in three independent publications | `src/suspensionlab/apexsim/tire_model.py` (`ref-pac2006-235-60r16`), comparison in `docs/validation/published-tyre-235-60r16.md` | Published reference; not a measurement of any tyre the app models |

Also held and used in §5: the NHTSA measured-car set (`scripts/validation/reference/nhtsa_reference_cars.json`,
1998 Civic VIMF 452 among others), and the Alfa Giulia on-track set used on 17 Dec (CC BY 4.0),
which is a check on the handling and yaw pages rather than one of the four named today.

## 3. What was run today

All runs are on master `cb7fcab`. Commands are in the repository; nothing was tuned to agree.

### 3.1 NHTSA Civic, vehicle-level (`measured_vehicle_check.py --part a`)

`{'MEASURED_ONLY:PASS': 19, 'MEASURED_ONLY:INFO': 2, 'ASSUMED_DEPENDENT:PASS': 2,
'ASSUMED_DEPENDENT:FAIL': 2, 'ASSUMED_DEPENDENT:INFO': 3, 'SELF_CONSISTENCY:PASS': 22,
'NOT_TESTABLE': 8}`

- Passes against measured mass (1143.8 kg), CG height (0.513 m), mean track (1.4695 m) and the
  measured 0.604 front share: wheel-load sum 11 217 vs 11 220 N; lateral load transfer at 1 g
  3917 vs 3917 N; longitudinal transfer at 0.5 g 1098 vs 1098 N; static front share 0.604 vs
  0.604; ApexSim corner-load sum 11 220 vs 11 220 N and its load transfer at the peak node
  5602 vs 5605 N (−0.06 %).
- Two documented failures, both `ASSUMED_DEPENDENT`, both real findings:
  handling static front share 0.5895 vs 0.604 (−2.4 %, the diagram takes one a/b pair), and the
  handling understeer gradient 0.62 deg/g against the 1–4 deg/g road-car band (the assumed tyre
  set is too stiff).
- Eight things the Civic cannot test at all: kinematics (no hardpoints published), tyre model,
  dampers, powertrain, aero, optimiser/score, per-wheel loads, and any measured lap or skidpad
  time for any preset.

### 3.2 Stanford Golf, 14-DOF replay (`measured_vehicle_check.py --part b`, 21 windows, 5 s stride)

Median correlation between predicted and measured, at four horizons:

| channel | r @0.5 s | r @1 s | r @2 s | r @5 s | NRMSE @0.5 s | NRMSE @5 s |
|---|---|---|---|---|---|---|
| yaw rate | 0.75 | 0.88 | 0.96 | 0.98 | 1.07 | 0.27 |
| lateral accel | 0.03 | 0.07 | 0.24 | 0.58 | 1.02 | 0.83 |
| long speed | 0.99 | 1.00 | 0.99 | 0.98 | 0.86 | 0.87 |
| roll angle (relative) | 0.12 | 0.18 | 0.30 | 0.71 | 17.46 | 2.72 |
| front-left travel | 0.17 | 0.11 | 0.30 | 0.74 | 6.21 | 0.88 |
| front-right travel | 0.13 | 0.18 | 0.32 | 0.77 | 8.13 | 0.71 |
| rear-left travel | −0.28 | −0.13 | 0.37 | 0.77 | 4.30 | 0.76 |

Read it plainly:

- **Gross motion tracks.** Yaw rate and long speed follow the car over seconds. That is the one
  thing the Golf set validates.
- **Lateral acceleration does not.** r = 0.03 at 0.5 s with NRMSE 1.02 — the model is no better
  than predicting the mean. At 5 s it reaches 0.58, which is the window, not the model.
- **Roll and travel track the trend and not the motion.** NRMSE 17× at 0.5 s on roll angle.
- The `shipped_baseline` configuration here is *in-sample*: its tyre scale and steering
  compliance were fitted to this same lap. It still fails lateral acceleration. That is the
  clearest statement of where the 14-DOF path stands: the fit is not buying fidelity, so per the
  rule it is a finding, not a fix. The uncalibrated configuration (tyre scale 1.0, no compliance)
  reads yaw r 0.98 at 5 s and lateral accel 0.58 — indistinguishable at this horizon.
- Note the earlier Phase 3H withdrawal still applies: the Phase 3D-on artefacts ran this car on a
  race-car aero map (drag area 1.78 m² against VW's published 0.70). Nothing here reinstates them.

### 3.3 KIT inner-drum tyre set (`tyre_moments_kit.py`)

Aligning moment against the measured curves, error as a share of measured peak:

| load | camber | peak Mz | max error | error / peak |
|---|---|---|---|---|
| 4000 N | +0.73° | 44.1 Nm | 12.7 Nm | 28.7 % |
| 4000 N | +0.74° | 46.4 Nm | 11.1 Nm | 23.8 % |
| 4000 N | +10.35° | 43.7 Nm | 16.6 Nm | 37.8 % |
| 4000 N | −9.78° | 53.1 Nm | 18.8 Nm | 35.4 % |
| 6000 N | +0.71° | 108.7 Nm | 28.6 Nm | 26.3 % |
| 6000 N | +0.76° | 94.2 Nm | 14.5 Nm | 15.4 % |
| 1250 N | +0.29° | 8.5 Nm | 9.0 Nm | 105.5 % |
| 1250 N | +0.22° | 12.1 Nm | 10.1 Nm | 83.5 % |

Overturning moment is under-predicted on every file (model −14.4 against −22.2 Nm at 4000 N,
−9.8 against −24.8 Nm at 6000 N), which is the geometric camber term the data does not support.
What the data can resolve, from its own repeat pairs: up to 3.9 Nm of Mz at 1250 N, 17.4 Nm at
4000 N and 15.1 Nm at 6000 N. So the 11–19 Nm errors at 4000 N are about one repeat apart — at that
load the comparison cannot tell the model from the bench's own repeatability — while the 15–29 Nm
errors at 6000 N and the 9–10 Nm errors at 1250 N are outside it. The honest summary: at 4000 N
the moment model is unresolved rather than validated; at 6000 N and 1250 N it is wrong by more
than the data's noise. No page displays a tyre moment, so nothing in the app is labelled from
this; the finding is recorded in `docs/validation/tyre_moments_kit.md`.

### 3.4 Published 235/60 R16 set

Re-checked today against the shipped coefficients: all 59 keys in
`docs/validation/published-tyre-235-60r16.md` match the values in `_PAC2006_235_60R16`, including
the one documented disagreement (unloaded radius 0.344 vs 0.352 m, settled at 0.344 by the size
designation). That establishes transmission, not truth: it is a road tyre's published
coefficients, and it says nothing about the FSAE 10" and GT3 18" slicks the app ships, both of
which are `ASSUMED_DEFAULT` in `tire_model.py`.

### 3.5 PoliTo SC24

**Not re-checkable from the repository.** The Dec 10 comparison (211 kg, 47.5 % front, 70 N/mm
springs, damper damping 0.62 of the thesis's equivalent at all three settings, frequencies 2–9 %
low) was run by hand. Because the thesis is non-derivatives, its data cannot be committed, so the
honest status is: *a private check that cannot be reproduced by anyone else, including us on a
clean clone.* The FSAE preset's own numbers are labelled `ASSUMED_DEFAULT` with a stated reason in
`presets.py`, so no page claims the SC24 car. Closing this gap needs a public FSAE dataset (§6).

## 4. How a number is classified

| class | test it has to pass | example |
|---|---|---|
| **MEASURED** | it is a property of data that was recorded | peak lateral g in a telemetry file you uploaded |
| **DERIVED** | computed from inputs on the page or in the account, by arithmetic, geometry or a linear model | quarter-car ride frequency from your spring rate and mass |
| **PUBLISHED** | taken from a named published source | the 235/60 R16 coefficient set (a selectable reference tyre, not a displayed result) |
| **SIMULATION** | its value moves with a constant the app assumed, and no measurement we hold pins that constant | ApexSim lap time, peak lateral g, understeer gradient |
| **COUNT** | a count of records, not an engineering claim | "entries shown", "API keys" |

Each row carries a one-line reason, and every SIMULATION row also carries `closesWith`: the exact
measurement that would end the simulation and where it could come from. A simulation label with
no route out of it is just a longer way of saying "we do not know".

## 5. The table

180 declared numbers on 38 routes: **22 MEASURED, 61 DERIVED, 44 COUNT, 53 SIMULATION, 0 PUBLISHED.**
"Declared" means a number the page names in its cockpit or number column, which is what the app's
own inventories track. Numbers inside charts, tables and test-condition rows are not all declared;
that residual is stated in §7.

### 5.1 Pages whose numbers are simulations

| page | numbers | what they rest on |
|---|---|---|
| `/apexsim` | lap time, peak lateral accel, min plank clearance, min bumpstop margin, understeer gradient, LLTD/aero balance (6 of 7; the conservation check is arithmetic) | assumed tyre coefficients, assumed aero map, chosen static ride-height datum, assumed lltd |
| `/lap-sim` | lap time, top speed, max cornering, max braking, sector times, front LLTD, min ride height, bottoming (8 of 9; energy is arithmetic) | the same, plus a digitised circuit and an assumed powertrain |
| `/14dof` | lap time, top speed, outcome (3 of 4; track length is geometry) | the same |
| `/handling` | understeer gradient, peak lateral grip, yaw time constant, limiting axle | assumed cornering stiffness, missing compliance term |
| `/yaw-dynamics` | yaw natural frequency, yaw damping, understeer gradient, characteristic speed | assumed cornering stiffness, no tyre relaxation |
| `/aero` | CL range, best CL/CD, steepest dCL/mm (3 of 4; point count is a count) | eight uncited linear sensitivities |
| `/tire-load` | lowest wheel friction, worst grip lost (2 of 4) | assumed tyre load-sensitivity curve |
| `/durability` | vibration dose value, durability index, comfort rating, limiting component | ISO 8608 spectrum is a standard shape, not a measured road; assumed dampers |
| `/digital-twin` | model confidence, model divergence (2 of 4) | the model's own belief state until a session is loaded |
| `/sensitivity` | objective score, ride frequency at the best point, best x, best y (4 of 5) | the objective is evaluated by the assumed model |
| `/setup-sensitivity` | front load-transfer delta, downforce delta (2 of 4) | assumed lltd and assumed aero sensitivities |
| `/setup-engineering` | simulated peak roll, engineering decision (2 of 4) | assumed roll-stiffness split and tyre set |
| `/prerace` | session verdict (1 of 4) | the verdict mixes logged deltas with the lap model |
| `/weekend` | qualifying pick, race pick, wet pick, best change per garage minute (4 of 5) | the lap model's assumed tyre and aero set, including a wet tyre nobody has measured |
| `/compare` | verdict (1 of 6) | a comparison of two runs of the same assumed model |
| `/report` | simulated lap delta, front turn-in grip, rear platform stability (3 of 6) | the lap and grip models on the assumed set |

### 5.2 Pages whose numbers are computed from something we hold

| page | numbers | what they are computed from |
|---|---|---|
| `/quarter-car` | sprung frequency, damping ratio, RMS body acceleration (Wk), peak travel | the mass, spring, tyre rate and damper on the page, by the 2-DOF model |
| `/half-car` | heave and pitch frequency, RMS heave, RMS front travel | the same, by the 4-DOF pitch-plane model |
| `/full-car` | heave/roll/pitch frequency, RMS heave acceleration | the same, by the 7-DOF model |
| `/kinematics` | camber, roll-centre height, motion ratio, scrub radius | exact geometry from the hardpoints on the page (the presets' hardpoints are assumed, and say so) |
| `/nvh` | peak transmissibility, peak frequency, boom, roar | the transfer function of the masses, rates and bushings on the page |
| `/active` | passive RMS, active RMS, comfort improvement | two runs of the model on the page's inputs |
| `/investigate` | heave frequency, damping ratio, peak travel, RMS accel | the investigation's own inputs |
| `/optimize` | best spring rate, best damper rate, best RMS, best tyre-load variation | the optimiser's search on the model and the page's constraints |
| `/experiment` | baseline RMS, candidate RMS, peak travel, tyre-load variation, target | the closed-loop run on the page's inputs |
| `/sensitivity` | grid points solved | the sweep's own bookkeeping |
| `/stint` | best without a stop, best one stop, stop lap, gain | lap-by-lap arithmetic on the fuel and wear rates you enter |
| `/setup-sensitivity` | total roll stiffness, front share of roll stiffness | spring rates, motion ratios and ARB rates on the page |
| `/digital-twin` | operating envelope | the model's state against its own envelope |
| `/runs` | lap-time delta, budget off by, seal check, tolerance, hash | subtraction and re-hashing of records the account holds |
| `/cae` | worst channel R² | the imported solver trace against the native model |
| `/telemetry` | channels, duration, sample rate, samples, mean speed | the file you loaded |
| `/correlation` | samples, channels, events, peak G, sample rate, duration, peak lateral G, peak longitudinal G | the file you loaded |
| `/prerace` | baseline best lap, candidate best lap, mean difference | the sessions you uploaded |
| `/setup-engineering` | observed peak lateral accel, holdout R² | your telemetry, and the fit's agreement on held-out rows of it |
| `/report` | heave frequency, damping ratio, telemetry correlation | the vehicle record and the telemetry you uploaded |

### 5.3 Pages whose numbers are record counts

`/audit`, `/garage`, `/settings`, `/timeline`, `/solver-interop`, `/vnv`, `/evaluation`, plus the
counts on `/parameter-trust`, `/cae`, `/optimize`, `/experiment`, `/investigate`, `/sensitivity`,
`/aero`, `/tire-load`, `/weekend`.

### 5.4 Pages with no declared numbers

`/`, `/pricing`, `/status`, `/docs`, `/docs/aero-model`, `/legal/*`, `/auth/*`, `/sign-in`,
`/onboarding`, `/garage` (counts only), `/engineering-memory`, `/setup-reports`, `/trust`,
`/parameter-trust` (reads the register), `/report/[token]`, `/apexsim` panels that show plots.

Two of those are worth naming because they do show figures:

- **The landing page's Benchmark Wall** reads `benchmark-status.json`, which a CI-backed pytest run
  writes, and its own scope note says the tiles are self-consistency checks against exact
  analytical references, not validation against measured data. That is a checked claim and it is
  labelled as such; nothing was changed there.
- **`/report/[token]`** renders a shared report's numbers through the same report builder as
  `/report`, so it inherits §5.1's labels; the ledger covers it by route only through `/report`.

## 6. The remaining gaps, and exactly what would close each one

Every row is the missing measurement, not a request for more work. "Where from" names a route that
exists today.

| gap | what it would close | where it could come from |
|---|---|---|
| Measured tyre for the shipped sizes (FSAE 10" slick, GT3 18" slick) | lap time, peak lateral g, braking g, understeer gradient, limiting axle, yaw damping, tyre-load numbers | A team's own tyre data under a licence we may use (FSAE TTC data is banned for commercial use); a tyre manufacturer's data sheet with force-and-moment curves; KIT-style inner-drum time on a university rig for the specific size |
| Measured aero map against ride height | CL range, best CL/CD, dCL/mm, downforce delta, ride-height-sensitive lap time | A wind-tunnel or track aero test (pressure rake + ride-height logging) on the actual car; CFD correlated against either |
| Measured damper curves for the shipped presets | durability numbers, rear platform stability, min bumpstop margin | A damper dyno sheet for the fitted damper (the PoliTo thesis route, which is why it cannot be committed) |
| Measured static ride height and bump/droop travel at each corner | min plank clearance, min ride height, bottoming count | Four-corner scales plus a travel calibration on the car |
| Measured lltd / per-wheel loads | front LLTD, LLTD/aero balance, front load-transfer delta | Load cells, or a four-corner rig; a measured lltd from a track test with wheel-force transducers |
| Measured hardpoints for a real suspension | the kinematics presets (the maths is exact; the geometry is not a car's) | A team's CAD or a measured pickup-point survey |
| Measured road profile | durability index, comfort rating, VDV | A laser or accelerometer road profile of the route of interest |
| A measured wet tyre | the wet pick on `/weekend` | A wet-weather tyre test; no public set we may use provides one |
| A logged lap for each preset | every lap time and every strategy number | The Stanford Golf lap covers one road car at one circuit; a team's logged lap on the preset's car is the only other route |
| A reproducible SC24 check | the PoliTo comparison, which is currently a private one-off | A public FSAE dataset with parameters, damper curves and logged runs (the WESMO thesis publishes parameters but not its logs, so it is a candidate to ask, not data) |

## 7. What is labelled in the app now, and what is not

`frontend/lib/numberLedger.ts` holds one row per declared number. Two things read it:

- the cockpit marks a number `SIM` when the ledger says SIMULATION and the page has not given the
  number a provenance badge of its own;
- a strip at the top of each route with any simulation numbers says how many, and expands to every
  number with its reason and the measurement that would close it.

`frontend/tests/numberLedgerCoverage.test.ts` fails if a number appears in the app without a row,
if a row names a number the app no longer shows, if a simulation has no closing measurement, or if
a row points at a route that does not exist. So the ledger cannot drift away from the product
without the suite going red.

**What this does not cover.** Numbers inside charts, tables, plot axes and the "test conditions"
blocks are not declared in the inventories and are not in the ledger; they are inputs and traces
rather than headline results. The shared-report route and the ApexSim detail panels inherit their
page's labels rather than carrying their own. And a label is not a check: the 22 MEASURED rows
still depend on the file the user loaded, and the 61 DERIVED rows are exact arithmetic on inputs
that may themselves be assumptions, which is why the inputs carry their own provenance.

## 8. What changed in the product

Nothing in the physics. One ledger, one strip, one badge rule, one test. Every number that was
presented without saying what it rests on now says it.
