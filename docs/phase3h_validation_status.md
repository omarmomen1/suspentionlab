# SuspensionLab PRO — Phase 3H Validation Status
## Authoritative Epistemic Ledger & Gate Status

---

### 1. Epistemic Classification of Contributors

| Subsystem / Mechanism | Epistemic Classification | Quantitative Impact |
| :--- | :---: | :--- |
| **Powertrain Tractive Under-Delivery** | **`PRIMARY CONTRIBUTOR`** | Axle torque under-delivered by $786.5\text{ Nm}$ ($74.6\%$); transmission ratio clamped to 4.2 vs 13.585. |
| **Aerodynamic Drag ($F_{drag}$)** | **`NOT SUPPORTED`** | Zero aero reduces the model's RMSE by $2.117\text{ m/s}$ ($47.2\%$ error reduction); the term it removes is $144.6\text{ kJ}$ computed from an assumed drag coefficient and an assumed $1.6\text{ m}^2$ frontal area, not from this car's drag. Withdrawn as a cause of the discrepancy; see section 5. |
| **Road Grade Gravity ($F_{grade}$)** | **`PRIMARY CONTRIBUTOR`** | Zero grade reduces RMSE by $1.694\text{ m/s}$ ($37.8\%$ error reduction); extracts $126.2\text{ kJ}$ of energy. |
| **Rolling Resistance ($F_{rr}$)** | **`NOT SUPPORTED`** | Inactive ($0.0\text{ N}$) in baseline FWD model; zero impact on the discrepancy. |
| **Body Coriolis Scrub ($m \cdot u \cdot r \cdot v$)** | **`MINOR CONTRIBUTOR`** | Contributes $37.0\text{ kJ}$ ($11.6\%$) of chassis speed loss during transient roll reversals. |

---

### 2. Input Independence Verification
- Measured $V_x$, yaw rate $r$, and wheel speeds $\omega_i$ are strictly excluded from state feedback.
- Open-loop forward simulation integrity confirmed.

---

### 3. Gate Status
**PHASE 3H GATE VERDICT: `PASS WITH FINDINGS`**

- Zero production physics modifications made during Phase 3H.
- HighSpeed S-Curves velocity drift decomposed quantitatively across the simulated force terms: powertrain under-delivery, the model's aero drag term, and uphill grade. The aero share rests on assumed coefficients (section 5), so this is a decomposition of the simulation and not a measured attribution for the car.

---

### 4. Aero Map Domain Disclosure
The aero map declares a valid domain of 20.0 to 120.0 mm ride height, and its AFFINE branch carries no bounds check, so the run does not otherwise say when it leaves that domain. Recorded at the call boundary over the baseline window:

- Evaluations: 9000
- Outside the map's domain: 8051 (89.5%)
- Worst front ride height: 5.000 mm (15.000 mm below the floor)
- Worst rear ride height: 55.000 mm (0.000 mm above the ceiling)
- Evaluations at the solver's 5.0 mm clamp: 257

Recorded for disclosure, not gated.

---

### 5. Aero drag attribution: withdrawn 2026-12-14

The aero drag row in section 1 was classified `PRIMARY CONTRIBUTOR` until this revision. It is now `NOT SUPPORTED`. The drag force in this run is a term built from dataclass defaults in `src/suspensionlab/physics/suspension_aero_coupling.py` with no citation, no table and no test data behind them (`cl_base` 3.2, `cd_base` 1.1, `frontal_area` 1.6 m2 at :317-320), and this repo holds no measurement of this car's drag. A term with an assumed coefficient cannot establish that drag caused the discrepancy, and the $2.117\text{ m/s}$ and $144.6\text{ kJ}$ above are properties of that assumed term.

The pre-withdrawal text is in git history, in this file as it stood at commit b90407d6.
