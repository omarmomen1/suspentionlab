# Aero Model Disclosure — what the Phase 3H baseline actually evaluates

This page is a disclosure, not a correction. It changes no coefficient, no datum, no threshold, no
golden, no frozen file and no solver, and it moves no number in the forensic report.

## 1. There is no measured map

The model this run evaluates is `AFFINE`: an analytical linearisation in which CL, CD and CoP are affine in front ride height, rear ride height, pitch and yaw. Its coefficients
are dataclass defaults at `src/suspensionlab/physics/suspension_aero_coupling.py:312-332` with no
citation, no table and no test data behind them:

- `cl_base` = 3.2
- dCL/d(front ride height) = -0.0150 per mm
- dCL/d(rear ride height) = -0.0080 per mm
- dCL/d(pitch) = +0.0500 per degree
- dCL/d(yaw) = -0.0020 per degree

These are assumed sensitivities, not measurements. The LUT and GRID_5D branches need lut_grid_* or grid_5d, which default to None; no module in src/ or scripts/ supplies one, and the only grids in the repo are the synthetic ones tests/test_nonlinear_ground_effect_aero.py builds.

## 2. The declared domain is not enforced on the path that runs

The map declares 20.0 to 120.0 mm at
`suspension_aero_coupling.py:347-348`. check_bounds() (:354-361) tests both ends and is called only from the GRID_5D branch (:238 and :488). The AFFINE branch clamps the floor at 5.0 and 10.0 mm (:431-432) and never clamps the ceiling, so the interval describes nothing the running code can do.

So no number in this report is a statement that the car was inside a validated range. The floor's
only justification is our own numerical experiment on this model: docs/physics_error_register.md:36, evidence class 'Measured against numerical simulation' and 'Inferred from model structure'. No document in the repo justifies the 120 mm ceiling.

## 3. The baseline does not sit inside the declared domain anyway

The static ride heights are 30.0 mm front and 55.0 mm rear, from
dataclass defaults, dynamic_lap_sim.py:670-671: class-typical, no setup sheet, no measurement and no corner weights behind either value.

Measured on this run, from the values handed to the map:

- front 5.000 to 30.000 mm (mean 16.809), rear 36.885 to 55.000 mm (mean 42.548)
- 8051 of 9000 calls to the map below the declared floor, 0 above the declared ceiling
- first map call outside the declared domain: 142

The manufacturer's published clearance for the car this baseline models is
133 mm at the lowest point (Golf VII GTI Performance and GTD; Golf R 128 mm, base / Trendline 142 mm, GTE 140 mm).
A car whose lowest point is 133 mm off the ground cannot have a floor at
30 mm, so the datum is not merely unsourced: it is contradicted by the
manufacturer. The 128 mm figure belongs to the Golf R, not the GTI. The hub-centre-to-arch figures in circulation are owner measurements, not manufacturer data, and no published distance from the arch lip to the underbody exists, so no arch-lip-to-floor conversion is made here.

## 4. What may not be claimed

- This is not a validated aero map, and it is not wind-tunnel or CFD data. No output of this run may
  be described as validated, certified or wind-tunnel-backed aerodynamics.
- No ride height, downforce or balance figure here is a statement that the aero model was inside a
  range where it is known to be right.
- The static ride heights are assumptions. They are not a setup sheet and they are not a measurement.

## 5. What this disclosure does not do

It does not change the datum, the sign, the sensitivities or the declared domain, and it does not
move a pinned hash. The fix waits on a decision about what the aero model is supposed to be.
