# Aero Model Disclosure — what the Phase 3H baseline actually evaluates

This page is a disclosure, not a correction. It changes no coefficient, no datum, no threshold, no
golden, no frozen file and no solver, and it moves no number in the forensic report.

## 1. There is no measured map

The model this run evaluates is `AFFINE`: an analytical linearisation in which CL, CD and CoP are affine in front ride height, rear ride height, pitch and yaw. Its coefficients
are dataclass defaults at `src/suspensionlab/physics/suspension_aero_coupling.py:317-335` with no
citation, no table and no test data behind them:

- `cl_base` = 3.2
- dCL/d(front ride height) = -0.0150 per mm
- dCL/d(rear ride height) = -0.0080 per mm
- dCL/d(pitch) = +0.0500 per degree
- dCL/d(yaw) = -0.0020 per degree

These are assumed sensitivities, not measurements. The LUT and GRID_5D branches need lut_grid_* or grid_5d, which default to None; no module in src/ or scripts/ supplies one, and the only grids in the repo are the synthetic ones tests/test_nonlinear_ground_effect_aero.py builds.

The drag side is the same set of assumptions, and it is the side the forensic report's figures rest on:

- `cd_base` = 1.1
- dCD/d(mean ride height) = -0.0030 per mm
- dCD/d(yaw) = +0.0050 per degree
- `frontal_area` = 1.6 m2

So the drag force this run reports is an assumption twice over: a coefficient with no citation behind it,
applied over a frontal area that is also a dataclass default. Neither the frontal area, a drag
coefficient, nor a CdA for the car this baseline models appears anywhere in this repository, and none is
claimed here. The share of the HighSpeed S-Curves velocity discrepancy this report attributes to
aerodynamic drag is therefore a statement about this assumed term and not about the car;
`docs/phase3h_longitudinal_forensic_report.md` section 6 records the withdrawal.

## 2. The declared domain is not enforced on the path that runs

The map declares 20.0 to 120.0 mm at
`suspension_aero_coupling.py:354-355`. check_bounds() (:361-373) tests both ends, and it is called in two
places, neither of which refuses a point outside the box on the path this report ran. The first is the 5D
grid map's own evaluate (:243), which only runs when grid_5d is supplied and none is. The second is
evaluate_5d's non-GRID path (:501), where an out-of-range point sets the status EXTRAPOLATED and appends
a warning but still returns a number; evaluate_5d has no caller in src/ or scripts/, so that flag never
runs. The numbers in this report come from evaluate(), which neither checks the box nor refuses. The
AFFINE branch clamps the floor at 5.0 and 10.0 mm in the CL term (:444-445) and never clamps the
ceiling, and its drag term takes the raw front and rear heights with no clamp at all (:451), so the
interval describes nothing the running code can do.

So no number in this report is a statement that the car was inside a validated range. The floor's
only justification is our own numerical experiment on this model: docs/physics_error_register.md:36, evidence class 'Measured against numerical simulation' and 'Inferred from model structure'. No document in the repo justifies the 120 mm ceiling.

## 3. The baseline does not sit inside the declared domain anyway

The static ride heights are 30.0 mm front and 55.0 mm rear, from
dataclass defaults, dynamic_lap_sim.py:670-671: class-typical, no setup sheet, no measurement and no corner weights behind either value.

Measured on this run, from the values handed to the map:

- front 5.000 to 30.000 mm (mean 16.809), rear 36.885 to 55.000 mm (mean 42.548)
- 8051 of 9000 calls to the map below the declared floor, 0 above the declared ceiling
- first map call outside the declared domain: 142

The manufacturer's published figures for the car this baseline models are two, and neither is a
floor-to-ground ride height. VWoA's technical specifications give a minimum ground clearance at curb
weight of 128 mm for the 2017 US Golf GTI and 129 mm for the 2018 US Golf GTI, with the lowest point
specified. The factory repair manual (Golf Mk7 Typ 5G, GTI running gear) gives 368 +/- 10 mm front
and 370 +/- 10 mm rear, or 373/375 mm with DCC, measured hub centre to wheel-arch lip at unladen:
full tank, tools stowed, no occupants. Neither measures the floor's height off the ground, which VW
does not publish for this car, and converting one into the other needs the arch-lip-to-floor
distance, which is not published either, so no conversion is made here.

A car whose lowest point is 128 mm off the ground cannot have a floor at 30 mm, so the datum is not
merely unsourced: it is contradicted by the manufacturer's own figure. The 30 and 55 mm are
class-typical placeholders, not this car's numbers.

## 4. What may not be claimed

- This is not a validated aero map, and it is not wind-tunnel or CFD data. No output of this run may
  be described as validated, certified or wind-tunnel-backed aerodynamics.
- No ride height, downforce or balance figure here is a statement that the aero model was inside a
  range where it is known to be right.
- The static ride heights are assumptions. They are not a setup sheet and they are not a measurement.

## 5. What this disclosure does not do

It does not change the datum, the sign, the sensitivities or the declared domain, and it does not
move a pinned hash. The fix waits on a decision about what the aero model is supposed to be.

## 6. The ApexSim lap path

Sections 1 to 3 describe the Phase 3H baseline. The ApexSim lap engine is a different path, and this
section says what it evaluates, because the product points at this page from that surface too.

It has two shapes. On the default path the engine reads one fixed lift-area coefficient per axle
(`aero_cla_front_m2` / `aero_cla_rear_m2`) and multiplies it by dynamic pressure: there is no
ride-height dependence and nothing to interpolate. When the manifest supplies a ride-height aero map,
front and rear lift coefficient are interpolated bilinearly across a two-axis ride-height grid
(`aero_map.py:55-62`); drag area is not mapped, so the drag side stays the constant it was. A ride
height outside that grid refuses the run rather than extrapolating (`aero_map.py:55-62`,
`lap_engine.py:950-953`).

Neither shape is a measured map. A supplied grid is labelled an unmeasured estimate unless its own
provenance says otherwise, and the scalar coefficients carry the same standing as section 1.
