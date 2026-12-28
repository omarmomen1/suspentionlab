# Page number ledger

What every studio page's numbers are checked against, generated from
`frontend/lib/pageProvenance.json` by `scripts/validation/page_ledger.py`. The app renders
the same entries as a strip under each page title, so this file is the document of what
the product says about itself, not a separate claim.

Verdicts: **measured** a headline number is checked against measured data we hold;
**mixed** some numbers checked, the rest a model on assumed inputs; **assumed** nothing
measured behind it; **yours** computed from data the user supplied; **derived** a
downstream calculation over another page's output; **record** no physics numbers.

36 pages, 36 rendering the studio shell.

| page | verdict | what backs it | assumed | gap closes with |
|---|---|---|---|---|
| `14dof` | mixed | yaw rate over 5 s windows on the Stanford Thunderhill lap: correlation 0.96, RMSE 0.042 rad/s, 6 windows; wheel loads at t=0 sum to the measured 11,220 N and front share 0.606 against 0.604 measured (NHTSA Civic 452); side-to-side transfer at the end of a 0.73 g step: 2,771 N against 2,875 N from m a_y h / t (-3.6%) | tyre coefficients, damper rates, aero map, steering compliance | a damper dyno set and a measured aero map for the car being replayed (the car's own team; a partner FSAE/GT4 team with a shock dyno and a tunnel or CFD map) |
| `active` | assumed | skyhook law integrated over the 2-DOF quarter car | MR damper force-velocity at each current, wheel rate, unsprung mass, tyre vertical stiffness | a damper dyno curve for the damper at the currents the page sweeps (the damper supplier, or a university with a shock dyno) |
| `aero` | assumed | linear Cl/Cd sensitivities integrated over ride height | the aero map itself, reference area (class-typical 1.70 m2), the ride-height datum | Cl and Cd against front and rear ride height for one car, plus its measured frontal area (a wind tunnel or CFD study from a partner team; a coast-down test gives drag alone) |
| `apexsim` | mixed | corner loads on a flat circle sum to the measured 11,220 N (median over nodes); side-to-side transfer at the peak 1.43 g node: 5,602 N against 5,605 N from m a_y h / t; the solver's own confidence tier on a fully specified measured car reads MIXED_ASSUMED | tyre coefficients and their load sensitivity, aero map, damper rates, grip level | one logged lap and one skidpad test for the car the preset claims to model (a partner team running the same car; no free dataset covers a GT3 or FSAE preset) |
| `audit` | record | hash chain over stored records | - | - |
| `cae` | record | difference between two model outputs | the external model's own fidelity | a measured trace (rig or track) rather than another solver's output (the same partner that supplies vehicle data) |
| `compare` | derived | difference between two runs of the same solver | everything the underlying solver assumes | the same two setups run on the car and logged (the team's own test day) |
| `correlation` | yours | correlation of uploaded channels against solver output | any channel the log does not carry | a log with the channel map the model needs (wheel speeds, yaw rate, accelerations, suspension travel) (the user's own MoTeC/AiM export) |
| `digital-twin` | assumed | state observer run over the model | damper curves, tyre model, aero map | one logged session with the same channel map (the user's telemetry) |
| `durability` | assumed | ISO 8608 spectral classes; ISO 2631-1 weighting for comfort | the road profile, damper curves, the fatigue index definition | a measured road profile and damper dyno curves for the car (a data logger over the circuit, plus the damper supplier) |
| `evaluation` | record | links to solver pages | - | - |
| `experiment` | derived | paired solver runs | everything the underlying solver assumes | the same change made on the car and logged (the team's own test day) |
| `full-car` | mixed | 1 g lateral load transfer, front and rear per-wheel gains: 3,916 N against 3,917 N from m a_y h / t on NHTSA Civic 452; static wheel loads sum to the measured weight; the four modes equal the eigenvalues of the independently built state-space matrix | damper rates, wheel rates, unsprung mass, tyre vertical stiffness, the roll-moment split between axles | corner weights, spring rates and damper dyno curves for one car (the car owner; the PoliTo SC24 thesis already publishes this class of data for an FSAE car) |
| `garage` | record | stored vehicle profiles | - | - |
| `half-car` | assumed | four modes equal the eigenvalues of the independently built 4-DOF system | wheel rates, damper rates, unsprung mass, tyre vertical stiffness | measured corner weights, spring rates and damper dyno curves for one car (the car owner, or a partner team's published setup sheet plus dyno) |
| `handling` | mixed | static wheel loads sum to the measured 11,220 N; 1 g lateral transfer 3,917 N against 3,917 N measured; steady yaw rate after a 2 deg step: 13.70 deg/s against 13.76 from the steady-state relation | tyre cornering stiffness, roll stiffness split, compliance steer | a measured understeer gradient from a steady-state skidpad, and the car's own cornering stiffness (NHTSA handling data for a US car, the Stanford Golf dataset for the Golf, or a partner's skidpad log) |
| `investigate` | derived | runs a solver | the solver's assumptions | the same measurement the chosen solver needs (see that page's entry) |
| `kinematics` | assumed | rigid-body geometry solved from the hardpoints entered | every hardpoint coordinate, bush compliance, the motion ratio unless entered | CAD hardpoints plus a K&C rig sweep for one car (a university FSAE team with a K&C rig (PoliTo, Oxford Brookes, Bath, Eindhoven); the PoliTo SC24 thesis publishes hardpoints) |
| `lap-sim` | mixed | static wheel loads, static front share (0.604), 1 g lateral transfer (3,917 N) and 0.5 g longitudinal transfer (1,098 N) all equal the measured quantities; aero ride-height domain is recorded per run and the fraction outside it is disclosed | grip level 1.38, calibrated so the quasi-steady solver reproduces real GT3 times, the aero map's linear sensitivities, tyre load sensitivity | a measured aero map, a measured tyre for the size in use, and one logged lap on the modelled circuit (a partner team; no free dataset covers a GT3 18 in tyre) |
| `nvh` | assumed | 2-DOF transmissibility with A-weighting | body and tyre stiffness, damping, the boom/roar band edges | measured body and wheel accelerances from an impact test (the car owner with an accelerometer and a hammer) |
| `optimize` | derived | sweep of the quarter-car model | everything the quarter car assumes | the measurement the underlying solver needs (see quarter-car) |
| `prerace` | yours | session entries the user supplies | - | a logged session per stint (the team's own timing and telemetry) |
| `quarter-car` | assumed | sprung and wheel-hop modes and the damping ratio equal the eigenvalues of the independently built 2-DOF system; body settles at the new road height after a step (static equilibrium) | tyre vertical stiffness, unsprung mass, wheel rate unless entered, damper rate unless entered | measured corner weights, spring rates, tyre vertical stiffness and a damper dyno curve (the car owner; the PoliTo SC24 thesis publishes all four for an FSAE car) |
| `report` | record | stored run record | - | - |
| `runs` | record | arithmetic closure of the budget; SHA-256 over the canonical record | - | - |
| `sensitivity` | derived | parameter grid over the quarter-car model | everything the quarter car assumes | the measurement the underlying solver needs (see quarter-car) |
| `settings` | record | Account and workspace. No physics numbers. | - | - |
| `setup-engineering` | derived | paired runs with one isolated intervention | the lap model's assumptions | the same intervention logged on the car (the team's own test day) |
| `setup-sensitivity` | derived | finite differences over the lap model | grip level, aero map, tyre load sensitivity | a measured aero map and one logged lap on the modelled circuit (a partner team) |
| `stint` | yours | fuel burn and wear rates the user supplies | - | measured fuel burn and wear rates per stint (the team's own logs) |
| `telemetry` | yours | uploaded MoTeC/AiM/VBOX sessions with a channel map and QA rows | any channel the log does not carry | a log with wheel speeds, yaw rate, accelerations and suspension travel (the user's own logger) |
| `timeline` | record | stored events | - | - |
| `tire-load` | assumed | the curve the user enters, evaluated at inner and outer wheel loads | the curve itself, the load transfer, load sensitivity shape between the points entered | a measured mu-against-load curve for the tyre in use (KIT inner-drum data covers a 205/55 R17 road tyre; FSAE TTC covers 10 in slicks under a restricted licence; otherwise the tyre supplier) |
| `vnv` | derived | analytical benchmark cases | - | a measured vehicle dataset to run the same cases against (a partner team; the Stanford Golf and KIT sets cover only their own cars and tyres) |
| `weekend` | yours | user-entered session and change costs | - | a logged session per setup change (the team's own test day) |
| `yaw-dynamics` | mixed | steady yaw rate after a 2 deg road-wheel step: 13.70 deg/s against 13.76 from the steady-state relation; bicycle-model understeer gradient and yaw natural frequency equal the closed-form values | tyre cornering stiffness, the compliance steer term (switched off), the stiffness split between axles | a measured understeer gradient and yaw gain against frequency for one car (the Alfa Giulia on-track dataset (CC BY 4.0) covers this for one car; otherwise a partner's skidpad and frequency-response test) |

## Numbers that are wrong today

- `handling`: static front weight fraction reads 0.5895 against 0.604 measured (-2.4%) because HandlingParams splits unsprung mass 50/50 by axle; the linear understeer gradient reads 0.619 deg/g against the 1-4 deg/g road-car band

## What is left

6 of 36 pages carry at least one number checked against measured
data. Every other page is a model on assumed inputs and says so in the app. The four
datasets we hold cover one road car (Stanford Golf at Thunderhill), one road tyre (KIT
inner drum, 205/55 R17), one FSAE car (PoliTo SC24, published thesis figures) and one
published coefficient set (Pacejka 235/60 R16). None of them covers a GT3 car, an aero
map, a damper curve, hardpoint geometry or per-wheel loads, which is why those pages
stay labelled rather than validated.
