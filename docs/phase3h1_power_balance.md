# SuspensionLab PRO — Phase 3H.1 Power Balance Report
## Crankshaft and Axle Power Delivery Verification

> **Mixed-run results; not a current validation benchmark.** The forensic report includes later
> replay values and older comparison text. The counterfactual deltas, energy figures and
> downstream attribution have not been refreshed as one set. Do not compare them as results
> from the same run. Three reproduction tests in the Phase 3H suites still assert the earlier
> 4.4821 m/s figures and fail against the current model; they are tracked on the
> measured-data worklist and are not evidence of a regression.

---

---

### 1. Independent Power Calculation

Accounting explicitly for transmission ratio and drivetrain efficiency ($\eta = 0.90$):
$$P_{\text{engine}} = T_{\text{engine}} \cdot \omega_{\text{engine}}$$
$$P_{\text{axle}} = T_{\text{axle}} \cdot \omega_{\text{wheel}}$$

| Power Channel | Physical Telemetry | Baseline Simulator | Deficit / Error |
| :--- | :---: | :---: | :---: |
| **Mean Engine Power** | **$44.55\text{ kW}$** | $23.41\text{ kW}$ | $-21.14\text{ kW}$ |
| **Peak Engine Power** | **$177.09\text{ kW}$** | $98.42\text{ kW}$ | $-78.67\text{ kW}$ |
| **Mean Axle Power** | **$40.10\text{ kW}$** | $21.07\text{ kW}$ | **$-19.03\text{ kW}$ ($47.5\%$)** |
| **Peak Axle Power** | **$159.38\text{ kW}$** | $88.58\text{ kW}$ | $-70.80\text{ kW}$ |

- **RMS Power Error**: **$31.00\text{ kW}$**
- **Peak Power Error**: **$104.74\text{ kW}$**
- **Integrated Axle Energy Deficit**: **$169.6\text{ kJ}$**

---

### 2. Energy Closure Language Compliance
- **Compliance Statement**: *"internal energy-balance closure demonstrated to 0.063% in Phase 3H."*
- **Epistemic Principle**: Internal energy-balance closure verifies solver mathematical consistency only; it does not constitute proof of empirical powertrain model validity.
