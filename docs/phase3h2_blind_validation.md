# SuspensionLab PRO — Phase 3H.2 Blind Multi-Regime Validation
## Performance on Untouched Authentic Track Maneuvers

---

### 1. Blind Validation Results Table

| Maneuver | Epistemic Role | $V_x$ RMSE | Exit Error | Wheel Speed RMSE | Engine Speed RMSE | Yaw Rate RMSE | Epistemic Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **HighSpeed S-Curves** | Validation Set | **4.3423\text{ m/s}** | +7.0520\text{ m/s} | 14.00\text{ rad/s} | 755.4\text{ RPM} | 0.0215\text{ rad/s} | `MODEL_SUPPORTED` |
| **Turn 2 Complex** | Validation Set | **2.6729\text{ m/s}** | -1.9309\text{ m/s} | 7.50\text{ rad/s} | 399.5\text{ RPM} | 0.0591\text{ rad/s} | `MODEL_SUPPORTED` |
| **Turn 3 Approach** | External Confirmation | **0.5507\text{ m/s}** | -0.7568\text{ m/s} | 1.34\text{ rad/s} | 2107.6\text{ RPM} | 0.0284\text{ rad/s} | `CONFIRMED_ON_UNSEEN_DATA` |
| **Turn 5 Tight Complex** | Discovery Set | **5.6407\text{ m/s}** | -4.4339\text{ m/s} | 17.00\text{ rad/s} | 985.7\text{ RPM} | 0.1343\text{ rad/s} | `DISCOVERY_CALIBRATION` |
| **Turn 9-10 Final Complex** | Validation Set | **1.8843\text{ m/s}** | -5.8890\text{ m/s} | 6.72\text{ rad/s} | 886.4\text{ RPM} | 0.0315\text{ rad/s} | `MODEL_SUPPORTED` |
