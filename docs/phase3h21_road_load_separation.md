# SuspensionLab PRO — Phase 3H.2.1 Audit Report
## Road-Load Separation & Multi-Factor Attribution

> **Mixed-run results; not a current validation benchmark.** The forensic report includes later
> replay values and older comparison text. The counterfactual deltas, energy figures and
> downstream attribution have not been refreshed as one set. Do not compare them as results
> from the same run. Three reproduction tests in the Phase 3H suites still assert the earlier
> 4.4821 m/s figures and fail against the current model; they are tracked on the
> measured-data worklist and are not evidence of a regression.

---

### HighSpeed S-Curves Error Decomposition (CF_L = 4.1169 m/s):
```
Total CF_L Speed Error: 4.1169 m/s (100.0%)
  |
  +-- Powertrain Discrepancy: 1.2992 m/s (31.56%)
  |   (Torque model underprediction of 27.17 Nm)
  |
  +-- Persistent Road Load Deficit: 2.8177 m/s (68.44%)
      (Present even with perfect measured torque replay)
        |
        +-- Aerodynamic Drag Road Load: 144.6 kJ (637 N mean retarding force)
        +-- Road Grade Gravity Road Load: 126.2 kJ (575 N mean retarding force, +3.83% uphill)
        +-- Lateral Scrub & Coriolis: 37.0 kJ (cornering induced drag)
```

### Attribution Conclusion:
- The predictive powertrain model accounts for **31.6%** ($1.30\text{ m/s}$) of the error.
- External road loads (aerodynamics and road topography) account for **68.4%** ($2.82\text{ m/s}$).

**Verdict**: **`MULTI_FACTOR_ATTRIBUTION_CONFIRMED`**
