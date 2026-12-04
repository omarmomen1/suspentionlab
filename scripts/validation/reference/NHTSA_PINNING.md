# NHTSA measured-vehicle pinning for SuspensionLab vehicle inputs

Sources (both US-government work, public, no licence restriction):
- Light Vehicle Inertial Parameter Database, SAE 1999-01-1336, hosted by NHTSA:
  https://static.nhtsa.gov/nhtsa/downloads/NRD/Research/pre-2026/sae1999-01-1336.pdf
  (496 measured vehicles: mass, wheelbase, track, CG from front axle, CG height,
  pitch/roll/yaw inertia, SSF; rigs: NHTSA IPMD and S.E.A. VIMF, CG error bound ±0.5%.)
- NHTSA NCAP Safercar_data.csv (current):
  https://static.nhtsa.gov/nhtsa/downloads/Safercar/Safercar_data.csv
  (STATIC_STABI_FACTOR and tip/no-tip per model year, 1990s-2026.)

Reference set: six measured C-segment FWD cars (Golf GTI's class), see reference_cars.json.
Measured class ranges (driver-only loading):
  mass 996-1244 kg | wheelbase 2.39-2.64 m | track 1.39-1.48 m
  CG height 0.503-0.543 m | front weight distribution 59.8-65.3%
  pitch inertia 1485-1748 | roll 324-441 | yaw 1519-1945 kg*m^2
Cross-check: CG height derived from each car's tilt-table SSF matches the VIMF/IPMD
measured CG height to <=1 mm on all six cars. Modern NCAP SSF for the same class
(2026 Civic hatch 1.48, Mazda3 1.45, Corolla 1.43) implies CG ~0.52-0.53 m - the
class has not moved in 30 years.

What pinning proves: any SuspensionLab vehicle input set claiming to be a
production C-segment car can be required to sit inside measured ranges above,
and at least one fully measured real car (1998 Civic VIMF #452, the most
complete row) can be run through every solver end-to-end with zero assumed
vehicle-level inputs.

What it does NOT prove:
- Spring, damper, ARB rates: not in these datasets. Stay ASSUMED.
- Tyre forces: untouched by this data.
- The two existing presets (FSAE, GT3): NHTSA measures production cars only.
  GT3/FSAE CG heights remain ASSUMED_DEFAULT; do not let this pinning upgrade
  their labels.
- The Stanford car specifically: the Mk7 Golf GTI is not in the LVIPD (data
  ends 1998) and NCAP did not rate it for SSF. The pinning is by class, not
  by exact model.

Proposed check (no physics change): a reference manifest (JSON) + a test that
(a) asserts each stated production-car input set is inside the measured class
ranges, and (b) runs the quarter/half/full-car and handling solvers on the
Civic #452 parameter set and asserts the outputs are physically sane
(ride frequency 1.0-1.6 Hz, roll gradient 3-7 deg/g - generic road-car
sanity bands, stated as sanity not validation).
