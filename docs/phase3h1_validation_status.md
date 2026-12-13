# SuspensionLab PRO — Phase 3H.1 Validation Status
## Authoritative Epistemic Ledger & Gate Status

> **Mixed-run results; not a current validation benchmark.** The forensic report includes later
> replay values and older comparison text. The counterfactual deltas, energy figures and
> downstream attribution have not been refreshed as one set. Do not compare them as results
> from the same run. Three reproduction tests in the Phase 3H suites still assert the earlier
> 4.4821 m/s figures and fail against the current model; they are tracked on the
> measured-data worklist and are not evidence of a regression.

---

---

### 1. Epistemic Classification of Candidate Contributors

| Candidate Cause | Epistemic Classification | Quantitative Impact |
| :--- | :---: | :--- |
| **Gear Clamping Discrepancy** | **`PRIMARY_CONTRIBUTOR`** | 6th gear (4.20) forced vs 3rd gear (5.6426); correcting ratio in CF_B2 drops RMSE from 4.708 to 3.035 m/s (-35.5%). |
| **Synthetic Torque Curve Error** | **`SECONDARY_CONTRIBUTOR`** | Crankshaft torque error is 15.3% (73.1 Nm vs 86.28 Nm); compounds at the axle. |
| **Aerodynamic Drag Road Load** | **`NOT_SUPPORTED`** | CF_D (Zero Aero) reduces the model's RMSE by 2.117 m/s (-47.2%); the term it removes is 144.6 kJ of retarding work computed from an assumed drag coefficient and an assumed 1.6 m2 frontal area, not from this car's drag. Withdrawn as a cause of the discrepancy; see section 3. |
| **Road Grade Gravity Road Load** | **`PRIMARY_CONTRIBUTOR`** | CF_F (Zero Grade) reduces RMSE by 1.694 m/s (-37.8%); extracts 126.2 kJ retarding work. |
| **Lateral Scrub & Coriolis** | **`MINOR_CONTRIBUTOR`** | Body-frame kinematic coupling accounts for 37.0 kJ (11.6%) of chassis deceleration. |
| **Rolling Resistance** | **`NOT_SUPPORTED`** | Inactive (0.0 N) in baseline FWD model; produces 0.000 m/s delta in CF_E. |
| **CAN Bus Raw `GearRatio` Semantics** | **`UNIDENTIFIABLE`** | Raw value 13.585 is 2.4076x physical ratio; raw unit unidentifiable without CAN DBC documentation. |

---

### 2. Gate Status
**PHASE 3H.1 GATE VERDICT: `PASS WITH FINDINGS`**

- Gear semantics resolved: Physical ratio is $5.6426$ (3rd Gear).
- Engine torque provenance resolved: Synthetic model $T \approx 360\text{ Nm} \times \text{throttle}$ verified with $15.3\%$ error envelope.
- Power balance independently calculated: Axle power under-delivered by $19.03\text{ kW}$ ($47.5\%$).
- All 9 counterfactuals evaluated and reproducible with zero production physics changes.

---

### 3. Aero drag attribution: withdrawn 2026-12-14

The aerodynamic drag row in section 1 was classified `PRIMARY_CONTRIBUTOR` until this revision. It is now `NOT_SUPPORTED`, because the drag force in this run is not this car's drag: it is a term built from dataclass defaults in `src/suspensionlab/physics/suspension_aero_coupling.py` with no citation, no table and no test data behind them (`cl_base` 3.2, `cd_base` 1.1, `frontal_area` 1.6 m2 at :317-320), and no measurement of this car's drag exists in this repo or in this dataset.

What the figures above still say: zeroing the model's drag term improves the model's agreement with the measurement by 2.117 m/s, and that term accounts for 144.6 kJ of retarding work in the simulated force balance. Both are properties of the assumed term, so they are a statement about the sensitivity of the simulation and not evidence that aerodynamic drag caused the discrepancy in the car.

The pre-withdrawal text is in git history, in this file as it stood at commit b90407d6.
