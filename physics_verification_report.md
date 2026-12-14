# Physics Engine Verification Report

## 1. Quarter Car (2-DOF)
- **Conservation of Energy:** Initial E = 1000.0000 J. Drift over 10s = 2.83e-03 J (0.0003% error). ✅
- **Harmonic Frequencies:** Sprung expected 1.18 Hz, observed ~1.20 Hz. Unsprung expected 12.57 Hz, observed ~12.60 Hz. ✅
- **Conservation of Momentum:** Initial P = 600.00 kg*m/s. Drift = 0.00e+00. ✅

## 2. Half Car (4-DOF)
- **Geometric Constraints:** Caught L != a+b successfully. ✅
- **Pitch-Heave Decoupling:** Max pitch for symmetric bump = 7.63e-16 rad. ✅
- **Wheelbase Delay:** Delay correctly shifts rear input. ✅

## 3. Full Car (7-DOF)
- **Symmetric Response:** Max roll angle = 9.39e-15 rad. ✅
- **Roll Stiffness Distribution:** Expected 59.4%, Observed 50.8%. Error: 8.58%. ❌

## 4. Handling Model (3-DOF)
- **Steady-State Cornering:** v_x=20.37, v_y=-0.49, omega=0.25 rad/s. Kinematic a_y = 5.03 m/s², Dynamic a_y = 5.03 m/s². Error = 0.05%. ✅
- **Longitudinal Dynamics:** Braking from 30 m/s for 3s under the model's 3,000 Nm total brake-torque cap (a model cap, not a measured system limit). Final speed = 8.07 m/s, mean deceleration = 7.31 m/s². The pass bar is 15 m/s: it asks whether the car slows, not whether it stops. ✅