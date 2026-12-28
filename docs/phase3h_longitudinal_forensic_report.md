# SuspensionLab PRO — Phase 3H Longitudinal Forensic Report
## Root-Cause Deconstruction of High-Speed S-Curves Velocity Discrepancy

**Audit Mandate**: Audit Only. No physics modifications. No parameter tuning.

---

### 1. Executive Summary & Defect Reproduction

During Phase 3G.1, the High-Speed S-Curves ($t \in [54.0, 63.0]\text{ s}$) exhibited:
- **$V_x\text{ RMSE} = 4.7081\text{ m/s}$** (target $\approx 4.5\text{ m/s}$)
- **Exit Speed Error ($V_{x, meas} - V_{x, sim}) = +7.6564\text{ m/s}$** (target $\approx +7.37\text{ m/s}$)
- Measured Brake Pressure = $0.0000\text{ bar}$
- Predicted Brake Pressure = $0.0000\text{ bar}$

#### The Physical Mystery:
- **Measured Real Car**: Enters at **$27.28\text{ m/s}$**, accelerates under throttle ($20.7\%$ avg), and exits at **$30.33\text{ m/s}$** ($+3.06\text{ m/s}$ gain).
- **Simulated Car**: Enters at **$27.28\text{ m/s}$**, decelerates continuously, and exits at **$22.68\text{ m/s}$** ($-4.28\text{ m/s}$ loss).

---

### 1a. What changed since the 4.4821 run, and why this page does not go back to it

The figures above are the corrected model's, and the agreement with measured $V_x$ got **worse**,
not better. Regenerating this producer at each commit between the freeze `983d92e1` and master, the
figure moves at five commits, each of which corrected the model:

| commit | what it corrected | $V_x$ RMSE |
|---|---|---|
| `983d92e1` | the frozen tree, which is where the 4.4821 figure comes from | $4.4821$ |
| `c88b6939` | Wave 2 remediation; moved the figure by $0.0021$ | $4.4800$ |
| `954be36a` | stopped counting aero downforce twice in the tyre normal loads | $4.5075$ |
| `0e0316af` | removed the quasi-static lateral load transfer that double-counts the spring transfer | $4.5334$ |
| `ef6610de` | stopped counting lateral load transfer twice on the spring path | $4.5320$ |
| `35cc0f7f` | fixed the aero ride-height sign (a sinking body must lower the ride height the aero map sees) | $4.6137$ |
| `5eb86298` | replaced the open-loop corner-exit driver with a closed-loop one, with an explicit spin outcome | $4.7081$ |

The $4.4821$ figure was produced by a model that counted aero downforce twice, counted lateral load
transfer twice, had the aero ride-height sign inverted, and ran an open-loop driver on corner exit.
Four of those five commits removed a double-count or fixed a sign, and every one of them moved the
fit away from the measurement. The measured-torque counterfactual moves with it: **CF_K went from
$2.8177$ to $3.0736\text{ m/s}$** (`data/phase3h2_counterfactuals.json`).

So the older figure is not the better one. It agreed with the measurement more closely because the
model behind it was wrong in four ways that happened to cancel into a smaller error. **$4.7081$ is
not a better number than $4.4821$; it is a worse number produced by a better model**, and those are
different statements. This page makes the second one and does not claim an improvement. Nothing here
is retuned toward the target, because retuning to fit the measurement is what the mandate at the top
of this page forbids, and keeping the number that agreed better by keeping a model we know is wrong
is the same retune by another route.

Two tests fail on purpose because of this, and both are listed in `tests/measured_data_worklist.json`
rather than quietly re-pinned: `test_exact_defect_reproduction` ($4.7081$ against a $4.3$-$4.6$ band)
and `test_road_grade_counterfactual_impact` (CF_F $3.0425$ against a $3.0\text{ m/s}$ bound, which
broke at the same commit). The bounds are not moved to follow the output. When the regression is
explained rather than recorded, the band comes back down.

Both numbers the tests apply are snapshots rather than references. The $4.3$-$4.6$ band and the
$3.0	ext{ m/s}$ bound were read off a run of the model at `983d92e1`, and nothing outside this
dataset says the agreement should be better than that. So they record what the producer emitted
once; they do not certify how well the model ought to fit, and this page reports the agreement
rather than certifying it.

---

### 2. Multi-Factor Quantitative Force Decomposition

The continuous longitudinal force balance on the chassis is governed by:
$$m \cdot \left(\frac{du}{dt} - r \cdot v\right) = \sum F_{x, \text{tires}} - F_{\text{drag}} + F_{\text{grade}}$$

| Longitudinal Term | Mean Force | Total Work Over 9.0s | Cumulative $\Delta V_x$ Effect | Contributor Status |
| :--- | :---: | :---: | :---: | :--- |
| **Powertrain Axle Drive Torque** | $+839.3\text{ N}$ (sim) vs $+3298.5\text{ N}$ (meas) | $+191.3\text{ kJ}$ | Under-delivers by $-8.18\text{ m/s}$ | **`PRIMARY CONTRIBUTOR`** |
| **Aerodynamic Drag ($F_{\text{drag}}$)** | $-637.2\text{ N}$ (model term) | $-144.6\text{ kJ}$ | $-3.75\text{ m/s}$ | **`NOT SUPPORTED`** |
| **Road Grade Gravity ($F_{\text{grade}}$)** | $-563.4\text{ N}$ ($+3.83\%$ uphill) | $-126.2\text{ kJ}$ | $-3.38\text{ m/s}$ | **`PRIMARY CONTRIBUTOR`** |
| **Lateral Scrub & Coriolis ($m \cdot u \cdot r \cdot v$)** | $-161.2\text{ N}$ | $-37.0\text{ kJ}$ | $-0.95\text{ m/s}$ | **`MINOR CONTRIBUTOR`** |
| **Rolling Resistance ($F_{\text{rr}}$)** | $0.0\text{ N}$ (sim) | $0.0\text{ kJ}$ | $0.00\text{ m/s}$ | **`NOT SUPPORTED`** |

---

### 3. Diagnostic Counterfactual Ranking

| Counterfactual Case | Description | $V_x$ RMSE | Exit Speed Error | $\Delta\text{RMSE}$ vs Baseline | Energy Error |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **CF_A** | **Frozen Baseline** | **$4.7081\text{ m/s}$** | **$+7.6564\text{ m/s}$** | **$0.000\text{ m/s}$** | **$1.543\text{ MJ}$** |
| **CF_B1** | Measured $T_{eng}$ (Nominal $gr=4.2$) | $4.0365\text{ m/s}$ | $+6.8820\text{ m/s}$ | $-0.687\text{ m/s}$ | $1.282\text{ MJ}$ |
| **CF_B2** | Measured $T_{eng}$ (True $gr=13.585$) | $3.6515\text{ m/s}$ | $-3.8953\text{ m/s}$ | $-0.491\text{ m/s}$ | $1.488\text{ MJ}$ |
| **CF_C** | Zero Engine Torque | $8.0882\text{ m/s}$ | $+13.1497\text{ m/s}$ | $+3.443\text{ m/s}$ | $2.473\text{ MJ}$ |
| **CF_D** | Zero Aero Drag | $2.4618\text{ m/s}$ | $+4.0167\text{ m/s}$ | **$-2.117\text{ m/s}$** | $0.851\text{ MJ}$ |
| **CF_E** | Zero Rolling Resistance | $4.7081\text{ m/s}$ | $+7.6564\text{ m/s}$ | $0.000\text{ m/s}$ | $1.543\text{ MJ}$ |
| **CF_F** | Zero Grade | $3.0425\text{ m/s}$ | $+4.9680\text{ m/s}$ | **$-1.694\text{ m/s}$** | $1.055\text{ MJ}$ |

---

### 4. Forensic Determination
1. The error does **NOT** stem from braking.
2. In the simulation the net deceleration comes from a **three-way compound interaction**, and the drag share of it is an assumed term rather than a measured one (section 6):
   - The simulator transmission ratio clamps to $gr = 4.2$ instead of the measured total ratio $13.585$, starving axle torque to $268.4\text{ Nm}$ ($839.3\text{ N}$ tractive force).
   - The vehicle faces a steep **$+3.83\%$ uphill road grade** extracting $-563.4\text{ N}$ of continuous gravity retarding force.
   - The simulated car's drag term averages **$-637.2\text{ N}$** over the window. That force is computed from a drag coefficient and a $1.6\text{ m}^2$ frontal area that are model assumptions, and the real car's drag is not measured in this dataset, so the force the real car faced is unknown.
   - Because $839.3\text{ N} < (563.4\text{ N} + 637.2\text{ N} = 1200.6\text{ N})$, the simulated car has negative net acceleration and slows down by $-4.28\text{ m/s}$, while the real car produced enough tractive force ($3298.5\text{ N}$) to accelerate uphill.

---

### 5. Attitude Join Disclosure

The ride-height join applies pitch with the opposite sign to heave, so under braking this run raises the front ride height where a car lowers it. pitch_theta is declared + = nose up at dynamic_lap_sim.py:208, and the join at 1073-1074 reads rh_f = ref_front + (heave - a_m*pitch)*1000 and rh_r = ref_rear + (heave + b_m*pitch)*1000. The same combination drives the per-corner sprung displacements at 1034-1042. This run changes none of it and gates none of it.

Measured on this run's own parameters (80 bar brake from 40 m/s, straight line, 1.0 s, separate simulator instance):

- pitch -1.755 deg, heave -13.743 mm
- heave contribution to the front ride height -13.743 mm
- pitch contribution to the front ride height +32.170 mm
- front ride height handed to the aero map 48.427 mm, rear 5.000 mm
- the rear value is the solver clamp, not a computed clearance: the join gives -7.151 mm there, under the map's declared floor

Independent witness: the handling model carries no pitch state and maps longitudinal load transfer to corner heave instead. Under braking it gives Fz_front 6485.1 N against Fz_rear 5502.5 N, so the front gains load and the front corner goes down. It does not share this join.

Aero floor: the map is AFFINE with a declared domain of 20.0 to 120.0 mm, while the solver clamps at 5.0 mm. Below the declared floor the linearisation keeps its slope, so it has no behaviour of its own there. The authored nonlinear ground-effect branch, which this run never calls, turns at 23.75 mm front ride height.

What-if, not a result: Measured in a scratch copy of the tree, since discarded. Correcting the pitch sign alone, with no change to the aero map, the ride-height datum or any threshold, in the corner geometry (1034-1042), the ride-height join (1073-1074) and the pitch moment (1368-1372) together keeps the pitch mode restoring at -515.3 per rad against -510.8 at master, and the pinned Stanford baseline then diverges after about 3700 aero evaluations, roughly 3.7 s into the 9 s window, instead of completing: the front sits at the 5.0 mm clamp in 2078 of those evaluations and the rear ride height climbs past 200 mm before the tire thermal derivative raises ValueError on a non-finite slip angle. The mechanism is the one docs/physics_error_register.md:106 already names: below 20 mm the affine map keeps adding downforce as the front drops, so a corrected attitude feeds a positive-feedback bottoming collapse. No RMSE exists for the corrected model on this dataset, so this is not an alternative number.

---

### 6. Aero drag attribution: withdrawn 2026-12-14

The aero drag row in section 2 was classified `PRIMARY CONTRIBUTOR` until this revision. It is now `NOT SUPPORTED`, and the drag figures in sections 2 and 4 are labelled as the model's own term. The force is computed from dataclass defaults in `src/suspensionlab/physics/suspension_aero_coupling.py` - `cd_base` 1.1 with a ride-height sensitivity, over `frontal_area` 1.6 m2 (:317-320) - with no citation, no table and no test data behind them. No measurement of this car's drag exists in this repo or in this dataset.

So the force balance in section 4 is a true statement about the simulation and not a statement about the car: the simulated car decelerates because its assumed drag term is large, and how large that term should be is not established here. The $-3.75\text{ m/s}$, the $-144.6\text{ kJ}$ and the $-2.117\text{ m/s}$ RMSE reduction in sections 2 and 3 all measure that assumed term.

The pre-withdrawal text is in git history, in this file as it stood at commit b90407d6.
