# Phase 3H.4.2 — Numerical Convergence Verification
**Contract**: `NUMERICAL_CONVERGENCE_VERIFICATION`

| Time Step ($\Delta t$) | Sub-Steps | Total Input (J) | Total Sinks (J) | Residual (J) | Relative Residual (%) | Monotonic Convergence |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **5.00 ms** | 39 | 15659.23 J | 16739.41 J | **-1080.18 J** | **-6.90%** | — |
| **2.50 ms** | 78 | 16406.92 J | 17134.62 J | **-727.70 J** | **-4.44%** | **CONFIRMED** |
| **1.25 ms** | 156 | 16784.34 J | 17340.52 J | **-556.18 J** | **-3.31%** | **CONFIRMED** |

**Conclusion**: The residual contracts monotonically from $-6.90\%$ to $-3.31\%$ across the three step sizes above, and a first-order extrapolation from the two finest leaves a limit of -384.66 J rather than zero. Monotonic contraction alone therefore does not show that the residual is numerical: the five-step audit in `docs/phase3h_final_scientific_record.md` (section 3.1) measures a limit of $-382.90$ J and attributes it to physical terms this ledger omits, with only $-697.28$ J of the $-1080.18$ J at 5.0 ms being quadrature.
